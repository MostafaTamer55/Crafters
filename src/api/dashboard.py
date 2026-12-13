"""Owner dashboard API: email/password auth (stdlib JWT) plus read-only analytics.

Additive module. It only reads the existing SQLite store and keeps its own
`dashboard_users` / `dashboard_meta` tables, so the agent and Telegram flows are untouched.
"""

import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from src.db import IntegrityError

TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}

# Very small in-memory throttle: failed logins per email.
_FAILED: dict[str, list[float]] = defaultdict(list)
_MAX_FAILS = 8
_FAIL_WINDOW = 300.0


class SignupRequest(BaseModel):
    bakery_name: str = Field(min_length=2, max_length=80)
    owner_name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=160)
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: str = Field(max_length=160)
    password: str = Field(min_length=1, max_length=72)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class AuthService:
    """User table + HS256 tokens, backed by the agent's SQLite file."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()
        self._secret = self._load_secret()

    def _connect(self) -> Any:
        return self.store._connect()  # noqa: SLF001 - same DB file and pragmas as the agent

    def _init_schema(self) -> None:
        postgres = bool(getattr(self.store.db, "is_postgres", False))
        with contextlib.closing(self._connect()) as conn, conn:
            conn.executescript(
                ("SELECT pg_advisory_xact_lock(727275);" if postgres else "")
                + """
                CREATE TABLE IF NOT EXISTS dashboard_users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    owner_name TEXT NOT NULL,
                    bakery_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dashboard_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
                + (
                    "ALTER TABLE dashboard_users ENABLE ROW LEVEL SECURITY;"
                    "ALTER TABLE dashboard_meta ENABLE ROW LEVEL SECURITY;"
                    if postgres
                    else ""
                )
            )

    def _load_secret(self) -> bytes:
        env = os.environ.get("DASHBOARD_JWT_SECRET", "").strip()
        if env:
            return env.encode("utf-8")
        with contextlib.closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT value FROM dashboard_meta WHERE key = 'jwt_secret'"
            ).fetchone()
            if row:
                return str(row["value"]).encode("utf-8")
            fresh = secrets.token_hex(32)
            conn.execute(
                "INSERT INTO dashboard_meta (key, value) VALUES ('jwt_secret', ?) "
                "ON CONFLICT (key) DO NOTHING",
                (fresh,),
            )
            row = conn.execute(
                "SELECT value FROM dashboard_meta WHERE key = 'jwt_secret'"
            ).fetchone()
            fresh = str(row["value"])
            return fresh.encode("utf-8")

    # --- passwords ---

    @staticmethod
    def hash_password(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
        return f"scrypt${_b64(salt)}${_b64(digest)}"

    @staticmethod
    def verify_password(password: str, stored: str) -> bool:
        try:
            scheme, salt_b64, digest_b64 = stored.split("$")
            if scheme != "scrypt":
                return False
            digest = hashlib.scrypt(password.encode("utf-8"), salt=_unb64(salt_b64), **_SCRYPT)
            return hmac.compare_digest(digest, _unb64(digest_b64))
        except (ValueError, TypeError):
            return False

    # --- tokens ---

    def issue_token(self, user: dict[str, Any]) -> str:
        header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
        body = _b64(
            json.dumps(
                {"sub": user["user_id"], "exp": int(time.time()) + TOKEN_TTL_SECONDS}
            ).encode()
        )
        sig = hmac.new(self._secret, f"{header}.{body}".encode(), hashlib.sha256).digest()
        return f"{header}.{body}.{_b64(sig)}"

    def verify_token(self, token: str) -> dict[str, Any] | None:
        try:
            header, body, sig = token.split(".")
            expected = hmac.new(self._secret, f"{header}.{body}".encode(), hashlib.sha256).digest()
            if not hmac.compare_digest(expected, _unb64(sig)):
                return None
            claims = json.loads(_unb64(body))
            if int(claims["exp"]) < time.time():
                return None
            return self.get_user(str(claims["sub"]))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return None

    # --- users ---

    @staticmethod
    def _public(row: Any) -> dict[str, Any]:
        d = dict(row)
        return {
            "user_id": d["user_id"],
            "email": d["email"],
            "owner_name": d["owner_name"],
            "bakery_name": d["bakery_name"],
            "created_at": d["created_at"],
        }

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM dashboard_users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return self._public(row) if row else None

    def signup(self, req: SignupRequest) -> dict[str, Any]:
        email = req.email.strip().lower()
        if not EMAIL_RE.match(email):
            raise HTTPException(status_code=422, detail="invalid_email")
        user_id = f"usr-{uuid.uuid4().hex[:12]}"
        now = datetime.now(UTC).isoformat()
        try:
            with contextlib.closing(self._connect()) as conn, conn:
                conn.execute(
                    """
                    INSERT INTO dashboard_users
                        (user_id, email, owner_name, bakery_name, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        email,
                        req.owner_name.strip(),
                        req.bakery_name.strip(),
                        self.hash_password(req.password),
                        now,
                    ),
                )
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail="email_taken") from exc
        user = self.get_user(user_id)
        assert user is not None
        return {"token": self.issue_token(user), "user": user}

    def login(self, req: LoginRequest) -> dict[str, Any]:
        email = req.email.strip().lower()
        now = time.time()
        recent = [t for t in _FAILED[email] if now - t < _FAIL_WINDOW]
        _FAILED[email] = recent
        if len(recent) >= _MAX_FAILS:
            raise HTTPException(status_code=429, detail="rate_limited")
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM dashboard_users WHERE email = ?", (email,)
            ).fetchone()
        if row is None or not self.verify_password(req.password, row["password_hash"]):
            _FAILED[email].append(now)
            raise HTTPException(status_code=401, detail="invalid_credentials")
        _FAILED.pop(email, None)
        user = self._public(row)
        return {"token": self.issue_token(user), "user": user}


def build_router(timezone_name: str = "Asia/Amman") -> APIRouter:
    """Routes are resolved lazily against `request.app.state.agent` (set in lifespan)."""
    router = APIRouter()
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        tz = timezone(timedelta(hours=3))

    def _auth(request: Request) -> AuthService:
        svc = getattr(request.app.state, "dashboard_auth", None)
        if svc is None:
            svc = AuthService(request.app.state.agent.store)
            request.app.state.dashboard_auth = svc
        return svc

    def current_user(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="missing_token")
        user = _auth(request).verify_token(authorization[7:].strip())
        if user is None:
            raise HTTPException(status_code=401, detail="invalid_token")
        return user

    @router.post("/api/auth/signup", status_code=201)
    async def signup(payload: SignupRequest, request: Request) -> dict[str, Any]:
        return _auth(request).signup(payload)

    @router.post("/api/auth/login")
    async def login(payload: LoginRequest, request: Request) -> dict[str, Any]:
        return _auth(request).login(payload)

    @router.get("/api/auth/me")
    async def me(user: Annotated[dict[str, Any], Depends(current_user)]) -> dict[str, Any]:
        return user

    @router.get("/api/menu")
    async def menu(request: Request) -> list[dict[str, Any]]:
        settings = request.app.state.settings
        items = json.loads(
            settings.resolve_path(settings.menu_catalog_path).read_text(encoding="utf-8")
        )
        return [
            {
                "item_id": i["item_id"],
                "name_ar": i["name_ar"],
                "name_en": i["name_en"],
                "category": i["category"],
                "unit": i["unit"],
                "price_jod": i["price_jod"],
            }
            for i in items
        ]

    @router.get("/api/dashboard/inventory")
    async def inventory(
        request: Request, _user: Annotated[dict[str, Any], Depends(current_user)]
    ) -> list[dict[str, Any]]:
        store = request.app.state.agent.store
        with contextlib.closing(store._connect()) as conn:  # noqa: SLF001
            rows = conn.execute(
                "SELECT * FROM inventory ORDER BY lower(name_ar)"
            ).fetchall()
        out = []
        for r in rows:
            qty = float(r["available_qty"])
            thr = float(r["reorder_threshold"])
            out.append(
                {
                    "ingredient_id": r["ingredient_id"],
                    "name_ar": r["name_ar"],
                    "name_en": r["name_en"],
                    "unit": r["unit"],
                    "available_qty": qty,
                    "reorder_threshold": thr,
                    "unit_cost_jod": float(r["unit_cost_jod"]),
                    "status": "out" if qty <= 0 else ("low" if qty <= thr else "ok"),
                    "updated_at": r["updated_at"],
                }
            )
        return out

    @router.get("/api/dashboard/summary")
    async def summary(
        request: Request, _user: Annotated[dict[str, Any], Depends(current_user)]
    ) -> dict[str, Any]:
        store = request.app.state.agent.store
        orders = store.list_orders(limit=500)
        pending = store.list_pending_approvals()
        now_local = datetime.now(tz)
        today = now_local.date()

        def local_date(iso: str | None) -> Any:
            if not iso:
                return None
            try:
                dt = datetime.fromisoformat(iso)
            except ValueError:
                return None
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.astimezone(tz).date()

        revenue_by_day: dict[Any, float] = defaultdict(float)
        orders_by_day: dict[Any, int] = defaultdict(int)
        item_counts: dict[str, dict[str, Any]] = {}
        deposits_due = 0.0
        for o in orders:
            if o.get("status") == "rejected":
                continue
            d = local_date(o.get("created_at"))
            pricing = o.get("pricing") or {}
            total = float(pricing.get("total_jod") or 0.0)
            if d is not None:
                revenue_by_day[d] += total
                orders_by_day[d] += 1
            deposits_due += float(pricing.get("deposit_required_jod") or 0.0)
            for ln in o.get("lines") or []:
                slot = item_counts.setdefault(
                    ln["item_id"],
                    {"item_id": ln["item_id"], "name_ar": ln["name_ar"], "qty": 0.0, "revenue": 0.0},
                )
                slot["qty"] += float(ln.get("quantity") or 0.0)
                slot["revenue"] += float(ln.get("line_total_jod") or 0.0)

        series = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            series.append(
                {
                    "date": day.isoformat(),
                    "revenue_jod": round(revenue_by_day.get(day, 0.0), 2),
                    "orders": orders_by_day.get(day, 0),
                }
            )

        with contextlib.closing(store._connect()) as conn:  # noqa: SLF001
            inv_rows = conn.execute(
                "SELECT available_qty, reorder_threshold FROM inventory"
            ).fetchall()
        low_stock = sum(
            1 for r in inv_rows if float(r["available_qty"]) <= float(r["reorder_threshold"])
        )

        oven_today = [
            b
            for b in store.list_oven_bookings()
            if local_date(b.get("slot_start")) == today
        ]

        top_items = sorted(item_counts.values(), key=lambda x: x["revenue"], reverse=True)[:5]
        for t in top_items:
            t["qty"] = round(t["qty"], 2)
            t["revenue"] = round(t["revenue"], 2)

        return {
            "generated_at": now_local.isoformat(),
            "pending_approvals": len(pending),
            "orders_today": orders_by_day.get(today, 0),
            "revenue_today_jod": round(revenue_by_day.get(today, 0.0), 2),
            "revenue_7d_jod": round(sum(s["revenue_jod"] for s in series), 2),
            "orders_total": len([o for o in orders if o.get("status") != "rejected"]),
            "deposits_due_jod": round(deposits_due, 2),
            "low_stock_count": low_stock,
            "oven_bookings_today": len(oven_today),
            "series_7d": series,
            "top_items": top_items,
        }

    return router
