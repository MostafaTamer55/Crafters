"""Real Telegram Bot API client, long-poller, voice handler, and inline Owner HITL cards."""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
from pathlib import Path
from typing import Any

import httpx

from src.agent import MicroCraftAgent
from src.config import Settings
from src.models import ApprovalCard

logger = logging.getLogger(__name__)


class TelegramError(RuntimeError):
    """Raised on any Telegram Bot API error or missing token."""


def _redact(text: str, token: str) -> str:
    return text.replace(token, "[REDACTED]") if token else text


def _split_chunks(text: str, max_len: int = 4000) -> list[str]:
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    rest = text
    while rest:
        if len(rest) <= max_len:
            chunks.append(rest)
            break
        cut = rest.rfind("\n", 0, max_len)
        if cut <= 0:
            cut = max_len
        chunks.append(rest[:cut])
        rest = rest[cut:].lstrip("\n")
    return chunks


class TelegramClient:
    """Thin async Telegram Bot API client — strict errors, zero mock fallbacks."""

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._transport = transport

    @property
    def token(self) -> str:
        return self.settings.telegram_bot_token.strip()

    @property
    def configured(self) -> bool:
        return bool(self.token)

    def _url(self, method: str) -> str:
        if not self.token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured")
        return f"{self.settings.telegram_api_base_url.rstrip('/')}/bot{self.token}/{method}"

    def _file_url(self, file_path: str) -> str:
        if not self.token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not configured")
        return f"{self.settings.telegram_api_base_url.rstrip('/')}/file/bot{self.token}/{file_path.lstrip('/')}"

    def _client_kwargs(self, timeout: float) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"timeout": httpx.Timeout(timeout)}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return kwargs

    async def api_call(
        self,
        method: str,
        *,
        json_payload: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> Any:
        url = self._url(method)
        try:
            async with httpx.AsyncClient(**self._client_kwargs(timeout)) as client:
                if files is not None:
                    resp = await client.post(url, data=data or {}, files=files)
                else:
                    resp = await client.post(url, json=json_payload or {})
        except httpx.HTTPError as exc:
            raise TelegramError(_redact(f"Telegram HTTP error on {method}: {exc}", self.token)) from exc

        try:
            body = resp.json()
        except ValueError as exc:
            raise TelegramError(
                _redact(f"Telegram invalid JSON ({resp.status_code}) on {method}", self.token)
            ) from exc

        if resp.status_code >= 400 or not body.get("ok"):
            desc = _redact(str(body.get("description") or resp.text[:200]), self.token)
            raise TelegramError(f"Telegram API error ({resp.status_code}) on {method}: {desc}")
        return body.get("result")

    async def send_message(
        self,
        chat_id: str,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        last: dict[str, Any] = {}
        chunks = _split_chunks(text)
        for idx, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": parse_mode,
            }
            if reply_markup and idx == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            res = await self.api_call("sendMessage", json_payload=payload)
            last = dict(res or {})
        return last

    async def edit_message_text(
        self,
        chat_id: str,
        message_id: str,
        text: str,
        *,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        res = await self.api_call(
            "editMessageText",
            json_payload={
                "chat_id": chat_id,
                "message_id": int(message_id),
                "text": text[:4096],
                "parse_mode": parse_mode,
            },
        )
        return dict(res or {}) if isinstance(res, dict) else {}

    async def send_document(self, chat_id: str, file_path: Path, caption: str = "") -> dict[str, Any]:
        pdf_bytes = file_path.read_bytes()
        res = await self.api_call(
            "sendDocument",
            data={"chat_id": chat_id, "caption": caption[:1024]},
            files={"document": (file_path.name, pdf_bytes, "application/pdf")},
            timeout=30.0,
        )
        return dict(res) if isinstance(res, dict) else {}

    async def answer_callback(
        self, callback_query_id: str, text: str = "", *, show_alert: bool = False
    ) -> bool:
        res = await self.api_call(
            "answerCallbackQuery",
            json_payload={
                "callback_query_id": callback_query_id,
                "text": text[:200],
                "show_alert": show_alert,
            },
        )
        return bool(res)

    async def send_typing(self, chat_id: str) -> None:
        with contextlib.suppress(TelegramError):
            await self.api_call(
                "sendChatAction",
                json_payload={"chat_id": chat_id, "action": "typing"},
                timeout=5.0,
            )

    async def download_file(self, file_id: str) -> tuple[bytes, str]:
        meta = await self.api_call("getFile", json_payload={"file_id": file_id})
        file_path = str((meta or {}).get("file_path") or "")
        if not file_path:
            raise TelegramError("Telegram getFile response missing file_path")
        url = self._file_url(file_path)
        try:
            async with httpx.AsyncClient(**self._client_kwargs(30.0)) as client:
                resp = await client.get(url)
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise TelegramError(_redact(f"Telegram file download failed: {exc}", self.token)) from exc
        return resp.content, Path(file_path).name or "voice.ogg"

    async def get_updates(self, offset: int | None = None, timeout: int = 25) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        res = await self.api_call("getUpdates", json_payload=payload, timeout=float(timeout + 10))
        return list(res or [])

    async def set_webhook(self, url: str, secret_token: str) -> bool:
        res = await self.api_call(
            "setWebhook",
            json_payload={
                "url": url,
                "secret_token": secret_token,
                "allowed_updates": ["message", "callback_query"],
            },
        )
        return bool(res)

    async def delete_webhook(self) -> bool:
        res = await self.api_call("deleteWebhook", json_payload={"drop_pending_updates": False})
        return bool(res)


def _format_approval_card_html(card: ApprovalCard, status_label: str | None = None) -> str:
    title = "🚨 تصعيد للمالك" if card.card_type == "escalation" else "🧾 طلبية جديدة بانتظار الاعتماد"
    lines = [f"<b>{title}</b>", f"<code>{html.escape(card.approval_id)}</code>"]
    if card.allergy_warning:
        lines.append(f"⚠️ <b>تنبيه حساسية:</b> {html.escape(card.allergy_warning)}")
    lines.append("")
    lines.append(html.escape(card.summary_ar))
    if status_label:
        lines.append("")
        lines.append(f"<b>الحالة:</b> {html.escape(status_label)}")
    return "\n".join(lines)


class TelegramBot:
    """Bridges Telegram updates & inline HITL approval buttons to MicroCraftAgent."""

    def __init__(
        self,
        agent: MicroCraftAgent,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.agent = agent
        self.settings = settings
        self.client = TelegramClient(settings, transport=transport)
        self._poll_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._offset: int | None = None

        # Wire bidirectional HITL hooks so Console & Telegram stay in sync
        self.agent.on_approval_created = self.notify_owner_card
        self.agent.on_approval_decided = self.notify_after_decision

    def _is_owner(self, user_id: str) -> bool:
        owner_id = self.settings.owner_telegram_chat_id.strip()
        return bool(owner_id and user_id == owner_id)

    async def notify_owner_card(self, card: ApprovalCard) -> None:
        owner_chat = self.settings.owner_telegram_chat_id.strip()
        if not (self.client.configured and owner_chat):
            return
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "✅ اعتماد", "callback_data": f"hitl:{card.approval_id}:approve"},
                    {"text": "❌ رفض", "callback_data": f"hitl:{card.approval_id}:reject"},
                ]
            ]
        }
        sent = await self.client.send_message(
            owner_chat,
            _format_approval_card_html(card),
            reply_markup=keyboard,
        )
        msg_id = str(sent.get("message_id") or "")
        if msg_id:
            self.agent.store.attach_telegram_card_message(card.approval_id, owner_chat, msg_id)

    async def notify_after_decision(
        self, record: dict[str, Any], customer_msg: str, pdf_path: Path | None
    ) -> None:
        if not self.client.configured:
            return
        card: ApprovalCard = record["card"]
        status_label = "✅ معتمد" if record["status"] == "approved" else "❌ مرفوض"

        owner_chat = record.get("owner_chat_id")
        owner_msg_id = record.get("owner_message_id")
        if owner_chat and owner_msg_id:
            await self.client.edit_message_text(
                str(owner_chat),
                str(owner_msg_id),
                _format_approval_card_html(card, status_label=status_label),
            )

        cust_chat = self.agent.store.get_telegram_chat_id(card.thread_id)
        if cust_chat:
            await self.client.send_message(cust_chat, html.escape(customer_msg))
            if pdf_path is not None and pdf_path.exists():
                await self.client.send_document(
                    cust_chat,
                    pdf_path,
                    caption=f"فاتورة الطلب {card.approval_id}",
                )

    async def process_update(self, update: dict[str, Any]) -> dict[str, Any]:
        uid = update.get("update_id")
        if uid is not None and not self.agent.store.claim_telegram_update(int(uid)):
            return {"status": "duplicate", "update_id": int(uid)}

        if "callback_query" in update:
            return await self._handle_callback(update["callback_query"])

        msg = update.get("message")
        if not isinstance(msg, dict):
            return {"status": "ignored"}

        chat = msg.get("chat") or {}
        chat_id = str(chat.get("id") or "")
        if not chat_id:
            return {"status": "ignored"}
        if str(chat.get("type", "private")) != "private":
            return {"status": "group_ignored"}

        sender_id = str((msg.get("from") or {}).get("id") or chat_id)
        is_owner = self._is_owner(sender_id)
        thread_id = f"tg:{chat_id}"
        self.agent.store.bind_telegram_chat(thread_id, chat_id)

        try:
            voice = msg.get("voice") or msg.get("audio")
            if isinstance(voice, dict):
                await self.client.send_typing(chat_id)
                audio_bytes, filename = await self.client.download_file(str(voice.get("file_id") or ""))
                turn = await self.agent.handle_voice(
                    thread_id=thread_id,
                    customer_ref=thread_id,
                    audio_bytes=audio_bytes,
                    filename=filename,
                    channel="telegram",
                    is_owner=is_owner,
                )
                await self.client.send_message(chat_id, html.escape(turn.reply))
                return {"status": "ok", "thread_id": thread_id, "reply": turn.reply}

            text = str(msg.get("text") or "").strip()
            if not text:
                await self.client.send_message(
                    chat_id,
                    html.escape("أهلاً بك! أدعم حالياً الرسائل النصية والصوتية فقط."),
                )
                return {"status": "unsupported_media"}

            if text.startswith("/"):
                cmd_reply = self._handle_command(text, thread_id=thread_id, is_owner=is_owner)
                if cmd_reply is not None:
                    await self.client.send_message(chat_id, html.escape(cmd_reply))
                    return {"status": "command", "reply": cmd_reply}

            await self.client.send_typing(chat_id)
            turn = await self.agent.handle_message(
                thread_id=thread_id,
                customer_ref=thread_id,
                text=text,
                channel="telegram",
                is_owner=is_owner,
            )
            await self.client.send_message(chat_id, html.escape(turn.reply))
            return {"status": "ok", "thread_id": thread_id, "reply": turn.reply}

        except Exception as exc:  # noqa: BLE001
            logger.exception("Telegram update failed [chat=%s]: %s", chat_id, exc)
            err_msg = _redact(str(exc), self.client.token)
            with contextlib.suppress(TelegramError):
                await self.client.send_message(chat_id, html.escape(f"⚠️ Error: {err_msg}"))
            return {"status": "error", "error": err_msg}

    def _handle_command(self, text: str, *, thread_id: str, is_owner: bool) -> str | None:
        cmd = text.split(maxsplit=1)[0].lower().split("@")[0]
        if cmd == "/start":
            return (
                f"أهلاً بك في {self.settings.bakery_name_ar}! 🧁\n"
                "نقدم الكيك والحلويات البيتية الطازجة فقط.\n\n"
                "البيانات المطلوبة لتنفيذ طلبك (تقدر تبعتها نص أو فويس):\n"
                "• الصنف والكمية\n"
                "• الاستلام من المطبخ (مجاني) أو التوصيل (المنطقة + العنوان بالتفصيل)\n"
                "• التاريخ والوقت المطلوب\n"
                "• الاسم\n"
                "• الكتابة على الكيكة (لو كيكة مناسبات، أو بدون كتابة)\n\n"
                "الأوامر: /status — حالة الطلب | /reset — محادثة جديدة"
            )
        if cmd == "/reset":
            self.agent.store.clear_thread(thread_id)
            return "تم بدء محادثة جديدة بنجاح."
        if cmd == "/status":
            order = self.agent.store.get_customer_order(thread_id)
            pending = self.agent.store.get_latest_pending_for_thread(thread_id)
            if pending:
                return f"⏳ طلبك {pending.approval_id} بانتظار موافقة المالك."
            if order:
                return (
                    f"📦 آخر طلب: {order['order_id']}\n"
                    f"الحالة: {order['status']} | الإجمالي: {order['pricing']['total_jod']:.2f} د.أ\n"
                    f"الموعد: {order['slot_start']}"
                )
            return "لا توجد طلبيات مسجلة لك حالياً."
        if cmd == "/pending":
            if not is_owner:
                return "هذا الأمر للمالك فقط."
            items = self.agent.store.list_pending_approvals()
            if not items:
                return "لا توجد طلبات معلقة."
            return "الطلبات المعلقة:\n" + "\n".join(
                f"• {c.approval_id} ({c.card_type}) — {c.customer_name or c.customer_ref}"
                for c in items[:10]
            )
        if cmd == "/today":
            if not is_owner:
                return "هذا الأمر للمالك فقط."
            orders = self.agent.store.list_orders(status="confirmed")
            bookings = self.agent.store.list_oven_bookings()
            return f"📊 ملخص المخبز:\n• طلبيات مؤكدة: {len(orders)}\n• حجوزات الفرن: {len(bookings)}"
        return None

    async def _handle_callback(self, cb: dict[str, Any]) -> dict[str, Any]:
        cb_id = str(cb.get("id") or "")
        sender_id = str((cb.get("from") or {}).get("id") or "")
        data = str(cb.get("data") or "")

        if not self._is_owner(sender_id):
            if cb_id:
                await self.client.answer_callback(cb_id, "للمالك فقط.", show_alert=True)
            return {"status": "unauthorized"}

        parts = data.split(":")
        if len(parts) != 3 or parts[0] != "hitl" or parts[2] not in {"approve", "reject"}:
            if cb_id:
                await self.client.answer_callback(cb_id, "إجراء غير صالح.")
            return {"status": "invalid_callback"}

        approval_id, action = parts[1], parts[2]
        try:
            res = await self.agent.decide_approval(
                approval_id=approval_id,
                action=action,  # type: ignore[arg-type]
                decided_by=f"telegram:{sender_id}",
            )
            if cb_id:
                await self.client.answer_callback(
                    cb_id, "✅ تم الاعتماد" if action == "approve" else "❌ تم الرفض"
                )
            return res
        except (KeyError, ValueError) as exc:
            if cb_id:
                await self.client.answer_callback(cb_id, str(exc), show_alert=True)
            return {"status": "rejected_callback", "error": str(exc)}

    async def start_polling(self) -> None:
        if not self.client.configured or self._poll_task is not None:
            return
        self._stop_event.clear()
        await self.client.delete_webhook()
        self._poll_task = asyncio.create_task(self._poll_loop(), name="telegram-poller")

    async def stop_polling(self) -> None:
        self._stop_event.set()
        if self._poll_task is not None:
            self._poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poll_task
            self._poll_task = None

    async def _poll_loop(self) -> None:
        logger.info("Telegram long-polling started.")
        while not self._stop_event.is_set():
            try:
                updates = await self.client.get_updates(offset=self._offset, timeout=25)
                for upd in updates:
                    uid = upd.get("update_id")
                    if uid is not None:
                        self._offset = int(uid) + 1
                    await self.process_update(upd)
            except asyncio.CancelledError:
                break
            except Exception as exc:  # noqa: BLE001
                logger.error("Telegram polling error: %s", exc)
                await asyncio.sleep(3.0)
