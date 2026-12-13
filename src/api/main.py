"""Minimal FastAPI server: Web Console API + Telegram Polling/Webhook."""

from __future__ import annotations

import hmac
import json
import logging
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.agent import MicroCraftAgent
from src.api.dashboard import build_router as build_dashboard_router
from src.config import Settings, get_settings
from src.llm import LLMClient, LLMError
from src.stt import STTClient, STTError
from src.telegram import TelegramBot, TelegramError

logger = logging.getLogger(__name__)
STATIC_CONSOLE_DIR = Path(__file__).resolve().parent / "static" / "console"
WEB_DIST_DIR = Path(__file__).resolve().parents[2] / "web" / "dist"


class ChatRequest(BaseModel):
    thread_id: str | None = None
    text: str = Field(min_length=1)
    is_owner: bool = False


class DecisionRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: str | None = None


def create_app(
    settings_override: Settings | None = None,
    *,
    llm_transport: httpx.AsyncBaseTransport | None = None,
    stt_transport: httpx.AsyncBaseTransport | None = None,
    telegram_transport: httpx.AsyncBaseTransport | None = None,
    enable_telegram_poller: bool = True,
) -> FastAPI:
    """Create a configured FastAPI application instance."""
    settings = settings_override or get_settings()

    runtime_lock = threading.Lock()

    def ensure_runtime(application: FastAPI) -> None:
        """Build agent + Telegram bot once. Called from lifespan and, lazily, per request.

        Serverless hosts (Vercel) may skip ASGI lifespan events, so requests must be able to
        initialise the runtime themselves.
        """
        if getattr(application.state, "agent", None) is not None:
            return
        with runtime_lock:
            if getattr(application.state, "agent", None) is not None:
                return
            agent = MicroCraftAgent(
                settings,
                llm=LLMClient(settings, transport=llm_transport),
                stt=STTClient(settings, transport=stt_transport),
            )
            application.state.settings = settings
            application.state.telegram_bot = TelegramBot(
                agent, settings, transport=telegram_transport
            )
            application.state.agent = agent

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        await run_in_threadpool(ensure_runtime, application)
        tg_bot: TelegramBot = application.state.telegram_bot

        # Long polling and boot-time webhook registration only make sense on a long-lived
        # server; on Vercel the webhook is registered once with scripts/set_webhook.py.
        if enable_telegram_poller and tg_bot.client.configured and not settings.serverless:
            if settings.telegram_mode.lower() == "webhook":
                if settings.telegram_webhook_url.strip() and settings.telegram_webhook_secret.strip():
                    await tg_bot.client.set_webhook(
                        settings.telegram_webhook_url.strip(),
                        settings.telegram_webhook_secret.strip(),
                    )
            else:
                await tg_bot.start_polling()
        try:
            yield
        finally:
            await tg_bot.stop_polling()

    application = FastAPI(
        title="MicroCraft",
        version="1.0.0",
        description="Minimal voice-to-order bakery AI agent with Telegram & Owner HITL.",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def lazy_runtime(request: Request, call_next):  # type: ignore[no-untyped-def]
        if getattr(request.app.state, "agent", None) is None:
            await run_in_threadpool(ensure_runtime, request.app)
        return await call_next(request)

    if STATIC_CONSOLE_DIR.exists():
        application.mount(
            "/static/console",
            StaticFiles(directory=str(STATIC_CONSOLE_DIR)),
            name="console-static",
        )

    application.include_router(build_dashboard_router(settings.timezone))

    if (WEB_DIST_DIR / "index.html").exists():
        # Built dashboard SPA (cd web && npm run build). Console stays at /console.
        if (WEB_DIST_DIR / "assets").exists():
            application.mount(
                "/assets", StaticFiles(directory=str(WEB_DIST_DIR / "assets")), name="web-assets"
            )

        def _spa(request_path: str) -> FileResponse:
            candidate = (WEB_DIST_DIR / request_path).resolve()
            if candidate.is_file() and WEB_DIST_DIR.resolve() in candidate.parents:
                return FileResponse(str(candidate))
            return FileResponse(str(WEB_DIST_DIR / "index.html"), headers={"Cache-Control": "no-store"})

        @application.get("/app", include_in_schema=False)
        @application.get("/app/{path:path}", include_in_schema=False)
        async def web_app(path: str = "") -> FileResponse:
            return _spa(path)

    def _agent(req: Request) -> MicroCraftAgent:
        return req.app.state.agent

    @application.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/console")

    @application.get("/console", response_class=HTMLResponse)
    async def console() -> HTMLResponse:
        index = STATIC_CONSOLE_DIR / "index.html"
        if not index.exists():
            raise HTTPException(status_code=404, detail="Console UI not found")
        return HTMLResponse(
            index.read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store"},
        )

    @application.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        agent = _agent(request)
        base_url, api_key, model = settings.resolved_llm
        return {
            "status": "ok",
            "llm_configured": bool(base_url and api_key and model),
            "llm_model": model,
            "telegram_configured": bool(settings.telegram_bot_token.strip()),
            "pending_approvals": len(agent.store.list_pending_approvals()),
        }

    @application.post("/api/chat")
    async def chat(payload: ChatRequest, request: Request) -> dict[str, Any]:
        agent = _agent(request)
        thread_id = payload.thread_id or f"web-{uuid.uuid4().hex[:10]}"
        try:
            turn = await agent.handle_message(
                thread_id=thread_id,
                customer_ref=thread_id,
                text=payload.text,
                channel="console",
                is_owner=payload.is_owner,
            )
            return turn.model_dump()
        except (LLMError, TelegramError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/voice")
    async def voice(
        request: Request,
        audio_file: Annotated[UploadFile, File()],
        thread_id: Annotated[str | None, Form()] = None,
    ) -> dict[str, Any]:
        agent = _agent(request)
        tid = thread_id or f"web-{uuid.uuid4().hex[:10]}"
        raw = await audio_file.read()
        try:
            turn = await agent.handle_voice(
                thread_id=tid,
                customer_ref=tid,
                audio_bytes=raw,
                filename=audio_file.filename or "voice.wav",
                channel="console",
            )
            return turn.model_dump()
        except (STTError, LLMError, TelegramError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @application.post("/api/threads/{thread_id}/reset")
    async def reset_thread(thread_id: str, request: Request) -> dict[str, str]:
        _agent(request).store.clear_thread(thread_id)
        return {"status": "ok", "thread_id": thread_id}

    @application.get("/api/approvals")
    async def list_approvals(request: Request) -> list[dict[str, Any]]:
        return [c.model_dump() for c in _agent(request).store.list_pending_approvals()]

    @application.post("/api/approvals/{approval_id}/decision")
    async def decide_approval(
        approval_id: str, payload: DecisionRequest, request: Request
    ) -> dict[str, Any]:
        try:
            return await _agent(request).decide_approval(
                approval_id=approval_id,
                action=payload.action,
                decided_by="console",
                reason=payload.reason,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except TelegramError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @application.get("/api/orders")
    async def list_orders(request: Request) -> list[dict[str, Any]]:
        return _agent(request).store.list_orders()

    @application.get("/api/oven")
    async def list_oven(request: Request) -> list[dict[str, Any]]:
        return _agent(request).store.list_oven_bookings()

    @application.get("/api/invoices/{filename}")
    async def download_invoice(filename: str, request: Request) -> Response:
        safe = Path(filename).name
        if not safe.endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Invalid filename")
        headers = {"Content-Disposition": f'attachment; filename="{safe}"'}
        # PDFs live in the database (works on serverless); old local files are a fallback.
        data = await run_in_threadpool(_agent(request).store.get_invoice_pdf, safe[:-4])
        if data is not None:
            return Response(content=data, media_type="application/pdf", headers=headers)
        pdf = settings.invoice_dir_path / safe
        if not pdf.exists():
            raise HTTPException(status_code=404, detail="Invoice not found")
        return FileResponse(path=str(pdf), media_type="application/pdf", filename=safe)

    @application.post("/webhook/telegram")
    async def telegram_webhook(request: Request) -> dict[str, Any]:
        expected = settings.telegram_webhook_secret.strip()
        provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not expected or not hmac.compare_digest(provided, expected):
            raise HTTPException(status_code=403, detail="Invalid webhook secret")
        try:
            update = json.loads((await request.body()).decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        return await request.app.state.telegram_bot.process_update(update)

    return application


app = create_app()
