"""Persistence layer for MicroCraft: SQLite locally, Postgres (Supabase) via DATABASE_URL."""

from __future__ import annotations

import contextlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.db import Database
from src.models import ApprovalCard, ApprovalStatus, OrderLine, Pricing


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id {AUTO_PK},
    thread_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_thread
    ON messages(thread_id, id DESC);

CREATE TABLE IF NOT EXISTS inventory (
    ingredient_id TEXT PRIMARY KEY,
    name_ar TEXT NOT NULL,
    name_en TEXT NOT NULL,
    unit TEXT NOT NULL,
    available_qty DOUBLE PRECISION NOT NULL,
    reorder_threshold DOUBLE PRECISION NOT NULL,
    unit_cost_jod DOUBLE PRECISION NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    customer_ref TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    status TEXT NOT NULL,
    delivery_mode TEXT NOT NULL,
    delivery_zone TEXT,
    delivery_address TEXT,
    slot_start TEXT,
    slot_end TEXT,
    lines_json TEXT NOT NULL,
    pricing_json TEXT NOT NULL,
    allergy_warning TEXT,
    notes TEXT,
    invoice_path TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_customer
    ON orders(customer_ref, created_at DESC);

CREATE TABLE IF NOT EXISTS oven_bookings (
    event_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    slot_start TEXT NOT NULL,
    slot_end TEXT NOT NULL,
    required_units INTEGER NOT NULL,
    summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oven_active
    ON oven_bookings(slot_start, status);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    status TEXT NOT NULL,
    card_json TEXT NOT NULL,
    owner_chat_id TEXT,
    owner_message_id TEXT,
    decided_by TEXT,
    decision_reason TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_approvals_status
    ON approvals(status, created_at DESC);

CREATE TABLE IF NOT EXISTS telegram_updates (
    update_id BIGINT PRIMARY KEY,
    processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telegram_chats (
    thread_id TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS thread_quotes (
    thread_id TEXT PRIMARY KEY,
    quote_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    order_id TEXT PRIMARY KEY,
    pdf {BLOB} NOT NULL,
    created_at TEXT NOT NULL
);
"""

# Supabase exposes `public` tables through its Data API. Row Level Security with no policies
# blocks the public anon key; the server connects with the database role, which is unaffected.
_RLS = """
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE oven_bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE telegram_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE telegram_chats ENABLE ROW LEVEL SECURITY;
ALTER TABLE thread_quotes ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
"""


class Store:
    """Store for conversations, inventory, orders, oven slots, invoices, and HITL approvals."""

    def __init__(
        self,
        db_path: str | Path,
        bom_path: str | Path | None = None,
        *,
        database_url: str = "",
    ) -> None:
        self.db_path = Path(db_path)
        self.db = Database(sqlite_path=self.db_path, database_url=database_url)
        self._init_schema()
        if bom_path is not None:
            self.seed_inventory_if_empty(Path(bom_path))

    def _connect(self) -> Any:
        return self.db.connect()

    def _init_schema(self) -> None:
        script = _SCHEMA.replace(
            "{AUTO_PK}",
            "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
            if self.db.is_postgres
            else "INTEGER PRIMARY KEY AUTOINCREMENT",
        ).replace("{BLOB}", "BYTEA" if self.db.is_postgres else "BLOB")
        if self.db.is_postgres:
            # Serialise concurrent cold starts, and keep the Supabase Data API (anon key) out.
            script = "SELECT pg_advisory_xact_lock(727274);\n" + script + _RLS
        with contextlib.closing(self._connect()) as conn, conn:
            conn.executescript(script)


    # --- Conversation History ---

    def get_history(self, thread_id: str, limit: int = 16) -> list[dict[str, str]]:
        with contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT role, content FROM messages
                WHERE thread_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (thread_id, limit),
            ).fetchall()
        return [{"role": str(r["role"]), "content": str(r["content"])} for r in reversed(rows)]

    def append_turn(self, thread_id: str, user_text: str, assistant_text: str) -> None:
        now = _now_iso()
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO messages (thread_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
                (thread_id, user_text, now),
            )
            conn.execute(
                "INSERT INTO messages (thread_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
                (thread_id, assistant_text, now),
            )

    def clear_thread(self, thread_id: str) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM messages WHERE thread_id = ?", (thread_id,))
            conn.execute("DELETE FROM thread_quotes WHERE thread_id = ?", (thread_id,))

    def save_thread_quote(self, thread_id: str, quote: dict[str, Any]) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO thread_quotes (thread_id, quote_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT (thread_id) DO UPDATE SET
                    quote_json = excluded.quote_json, updated_at = excluded.updated_at
                """,
                (thread_id, json.dumps(quote, ensure_ascii=False), _now_iso()),
            )

    def get_thread_quote(self, thread_id: str) -> dict[str, Any] | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT quote_json FROM thread_quotes WHERE thread_id = ?", (thread_id,)
            ).fetchone()
        return json.loads(row["quote_json"]) if row else None

    def clear_thread_quote(self, thread_id: str) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM thread_quotes WHERE thread_id = ?", (thread_id,))

    # --- Inventory ---

    def seed_inventory_if_empty(self, bom_path: Path) -> None:
        if not bom_path.exists():
            return
        data = json.loads(bom_path.read_text(encoding="utf-8"))
        now = _now_iso()
        with contextlib.closing(self._connect()) as conn, conn:
            count = int(conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0])
            if count > 0:
                return
            for ing in data.get("ingredients", []):
                conn.execute(
                    """
                    INSERT INTO inventory (
                        ingredient_id, name_ar, name_en, unit,
                        available_qty, reorder_threshold, unit_cost_jod, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ing["ingredient_id"],
                        ing["name_ar"],
                        ing["name_en"],
                        ing["unit"],
                        float(ing["initial_stock"]),
                        float(ing["reorder_threshold"]),
                        float(ing["unit_cost_jod"]),
                        now,
                    ),
                )

    def get_inventory(self) -> dict[str, float]:
        with contextlib.closing(self._connect()) as conn:
            rows = conn.execute("SELECT ingredient_id, available_qty FROM inventory").fetchall()
        return {str(r["ingredient_id"]): float(r["available_qty"]) for r in rows}

    def deduct_inventory(self, deltas: dict[str, float]) -> None:
        if not deltas:
            return
        now = _now_iso()
        if self.db.is_postgres:
            deduct_sql = (
                "UPDATE inventory SET available_qty = "
                "GREATEST(0.0, ROUND((available_qty - ?)::numeric, 3)), updated_at = ? "
                "WHERE ingredient_id = ?"
            )
        else:
            deduct_sql = (
                "UPDATE inventory SET available_qty = MAX(0.0, ROUND(available_qty - ?, 3)), "
                "updated_at = ? WHERE ingredient_id = ?"
            )
        with contextlib.closing(self._connect()) as conn, conn:
            for ing_id, qty in deltas.items():
                conn.execute(
                    deduct_sql,
                    (float(qty), now, ing_id),
                )

    # --- Orders ---

    def save_order(
        self,
        *,
        order_id: str,
        thread_id: str,
        customer_ref: str,
        customer_name: str,
        status: str,
        delivery_mode: str,
        delivery_zone: str | None,
        delivery_address: str | None,
        slot_start: str | None,
        slot_end: str | None,
        lines: list[OrderLine],
        pricing: Pricing,
        allergy_warning: str | None = None,
        notes: str | None = None,
        invoice_path: str | None = None,
    ) -> dict[str, Any]:
        now = _now_iso()
        lines_data = [line.model_dump() for line in lines]
        pricing_data = pricing.model_dump()
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO orders (
                    order_id, thread_id, customer_ref, customer_name, status,
                    delivery_mode, delivery_zone, delivery_address,
                    slot_start, slot_end, lines_json, pricing_json,
                    allergy_warning, notes, invoice_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (order_id) DO UPDATE SET
                    thread_id = excluded.thread_id, customer_ref = excluded.customer_ref,
                    customer_name = excluded.customer_name, status = excluded.status,
                    delivery_mode = excluded.delivery_mode, delivery_zone = excluded.delivery_zone,
                    delivery_address = excluded.delivery_address, slot_start = excluded.slot_start,
                    slot_end = excluded.slot_end, lines_json = excluded.lines_json,
                    pricing_json = excluded.pricing_json,
                    allergy_warning = excluded.allergy_warning, notes = excluded.notes,
                    invoice_path = excluded.invoice_path, created_at = excluded.created_at
                """,
                (
                    order_id,
                    thread_id,
                    customer_ref,
                    customer_name,
                    status,
                    delivery_mode,
                    delivery_zone,
                    delivery_address,
                    slot_start,
                    slot_end,
                    json.dumps(lines_data, ensure_ascii=False),
                    json.dumps(pricing_data, ensure_ascii=False),
                    allergy_warning,
                    notes,
                    invoice_path,
                    now,
                ),
            )
        return {
            "order_id": order_id,
            "thread_id": thread_id,
            "customer_ref": customer_ref,
            "customer_name": customer_name,
            "status": status,
            "delivery_mode": delivery_mode,
            "delivery_zone": delivery_zone,
            "delivery_address": delivery_address,
            "slot_start": slot_start,
            "slot_end": slot_end,
            "lines": lines_data,
            "pricing": pricing_data,
            "allergy_warning": allergy_warning,
            "notes": notes,
            "invoice_path": invoice_path,
            "invoice_url": f"/api/invoices/{order_id}.pdf" if invoice_path else None,
            "created_at": now,
        }

    @staticmethod
    def _decode_order(row: Any) -> dict[str, Any]:
        d = dict(row)
        d["lines"] = json.loads(d.pop("lines_json"))
        d["pricing"] = json.loads(d.pop("pricing_json"))
        d["invoice_url"] = f"/api/invoices/{d['order_id']}.pdf" if d.get("invoice_path") else None
        return d

    def list_orders(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with contextlib.closing(self._connect()) as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM orders WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._decode_order(r) for r in rows]

    def get_customer_order(
        self, customer_ref: str, order_id: str | None = None
    ) -> dict[str, Any] | None:
        with contextlib.closing(self._connect()) as conn:
            if order_id:
                row = conn.execute(
                    "SELECT * FROM orders WHERE order_id = ? AND customer_ref = ?",
                    (order_id, customer_ref),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM orders WHERE customer_ref = ? ORDER BY created_at DESC LIMIT 1",
                    (customer_ref,),
                ).fetchone()
        return self._decode_order(row) if row else None

    # --- Oven Bookings ---

    def book_oven_slot(
        self,
        *,
        order_id: str,
        customer_name: str,
        slot_start: str,
        slot_end: str,
        required_units: int,
        summary: str,
    ) -> dict[str, Any]:
        event_id = f"OVEN-{order_id}"
        now = _now_iso()
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO oven_bookings (
                    event_id, order_id, customer_name, slot_start, slot_end,
                    required_units, summary, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
                ON CONFLICT (event_id) DO UPDATE SET
                    order_id = excluded.order_id, customer_name = excluded.customer_name,
                    slot_start = excluded.slot_start, slot_end = excluded.slot_end,
                    required_units = excluded.required_units, summary = excluded.summary,
                    status = 'confirmed', created_at = excluded.created_at
                """,
                (event_id, order_id, customer_name, slot_start, slot_end, required_units, summary, now),
            )
        return {
            "event_id": event_id,
            "order_id": order_id,
            "customer_name": customer_name,
            "slot_start": slot_start,
            "slot_end": slot_end,
            "required_units": required_units,
            "summary": summary,
            "status": "confirmed",
            "created_at": now,
        }

    def list_oven_bookings(self) -> list[dict[str, Any]]:
        with contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM oven_bookings WHERE status = 'confirmed' ORDER BY slot_start ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    # --- HITL Approvals (Atomic CAS) ---

    def create_approval(self, card: ApprovalCard) -> ApprovalCard:
        now = card.created_at or _now_iso()
        stored = card.model_copy(update={"created_at": now, "status": "pending"})
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO approvals (
                    approval_id, thread_id, status, card_json, created_at
                ) VALUES (?, ?, 'pending', ?, ?)
                """,
                (stored.approval_id, stored.thread_id, stored.model_dump_json(), now),
            )
        return stored

    def attach_telegram_card_message(
        self, approval_id: str, owner_chat_id: str, owner_message_id: str
    ) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                UPDATE approvals
                SET owner_chat_id = ?, owner_message_id = ?
                WHERE approval_id = ?
                """,
                (owner_chat_id, owner_message_id, approval_id),
            )

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["card"] = ApprovalCard.model_validate_json(d.pop("card_json"))
        return d

    def get_latest_pending_for_thread(self, thread_id: str) -> ApprovalCard | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT card_json FROM approvals
                WHERE thread_id = ? AND status = 'pending'
                ORDER BY created_at DESC LIMIT 1
                """,
                (thread_id,),
            ).fetchone()
        return ApprovalCard.model_validate_json(row["card_json"]) if row else None

    def list_pending_approvals(self) -> list[ApprovalCard]:
        with contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT card_json FROM approvals WHERE status = 'pending' ORDER BY created_at DESC"
            ).fetchall()
        return [ApprovalCard.model_validate_json(r["card_json"]) for r in rows]

    def claim_approval(
        self,
        approval_id: str,
        new_status: ApprovalStatus,
        *,
        decided_by: str,
        reason: str | None = None,
    ) -> tuple[bool, dict[str, Any] | None]:
        """Atomically transition a pending approval to approved/rejected (replay-safe CAS)."""
        now = _now_iso()
        with contextlib.closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                UPDATE approvals
                SET status = ?, decided_by = ?, decision_reason = ?, decided_at = ?
                WHERE approval_id = ? AND status = 'pending'
                """,
                (new_status, decided_by, reason, now, approval_id),
            )
            claimed = cur.rowcount == 1
            row = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
            ).fetchone()
        if not row:
            return False, None
        d = dict(row)
        card = ApprovalCard.model_validate_json(d.pop("card_json"))
        d["card"] = card.model_copy(update={"status": d["status"]})
        return claimed, d

    # --- Telegram State ---

    def claim_telegram_update(self, update_id: int) -> bool:
        """Return True on first sight of update_id, False on duplicates."""
        with contextlib.closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "INSERT INTO telegram_updates (update_id, processed_at) VALUES (?, ?) "
                "ON CONFLICT (update_id) DO NOTHING",
                (update_id, _now_iso()),
            )
            return cur.rowcount == 1

    def bind_telegram_chat(self, thread_id: str, chat_id: str) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO telegram_chats (thread_id, chat_id, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT (thread_id) DO UPDATE SET
                    chat_id = excluded.chat_id, updated_at = excluded.updated_at
                """,
                (thread_id, chat_id, _now_iso()),
            )

    def get_telegram_chat_id(self, thread_id: str) -> str | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT chat_id FROM telegram_chats WHERE thread_id = ?", (thread_id,)
            ).fetchone()
        return str(row["chat_id"]) if row else None

    # --- Invoices (PDF bytes live in the database so serverless hosts need no disk) ---

    def save_invoice_pdf(self, order_id: str, pdf: bytes) -> None:
        with contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO invoices (order_id, pdf, created_at) VALUES (?, ?, ?)
                ON CONFLICT (order_id) DO UPDATE SET
                    pdf = excluded.pdf, created_at = excluded.created_at
                """,
                (order_id, pdf, _now_iso()),
            )

    def get_invoice_pdf(self, order_id: str) -> bytes | None:
        with contextlib.closing(self._connect()) as conn:
            row = conn.execute("SELECT pdf FROM invoices WHERE order_id = ?", (order_id,)).fetchone()
        return bytes(row["pdf"]) if row else None
