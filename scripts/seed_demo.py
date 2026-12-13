"""Fill the local SQLite store with clearly synthetic demo data for the dashboard.

Usage:  python scripts/seed_demo.py            (adds demo approvals, orders and oven bookings)
        python scripts/seed_demo.py --approvals-only
Synthetic names and phone refs only. Never put real customer data here.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import get_settings  # noqa: E402
from src.models import ApprovalCard, OrderLine, Pricing  # noqa: E402
from src.store import Store  # noqa: E402

CUSTOMERS = ["ليلى", "أبو خالد", "رنا", "محمد", "سلمى", "عمر"]


def _line(item_id: str, ar: str, en: str, qty: float, unit: str, price: float, allergens: list[str]) -> OrderLine:
    return OrderLine(
        item_id=item_id, name_ar=ar, name_en=en, quantity=qty, unit=unit,
        unit_price_jod=price, line_total_jod=round(qty * price, 2), contains_allergens=allergens,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approvals-only", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    settings.ensure_runtime_dirs()
    store = Store(
        settings.sqlite_db_file,
        settings.resolve_path(settings.recipes_bom_path),
        database_url=settings.database_url,
    )
    now = datetime.now(UTC)

    kunafa = _line("KUNAFA-KHISHNA-TRAY", "صينية كنافة خشنة بالجبنة النابلسية (كبيرة)", "Coarse Nabulsi Cheese Kunafa Tray", 1, "tray", 15.0, ["gluten", "dairy"])
    harisa = _line("HARISA-TRAY", "صينية هريسة باللوز والسمن البلدي", "Almond Semolina Harissa Tray", 1, "tray", 11.0, ["gluten", "dairy", "almond"])
    cake = _line("CAKE-CHOC-20", "كيكة شوكولاتة بلجيكية (20 شخص)", "Belgian Chocolate Cake (20)", 1, "cake", 32.0, ["gluten", "dairy", "eggs"])

    def pricing(lines: list[OrderLine], fee: float) -> Pricing:
        sub = round(sum(x.line_total_jod for x in lines), 2)
        total = round(sub + fee, 2)
        dep = round(total * 0.3, 2) if sub >= 30 else 0.0
        return Pricing(subtotal_jod=sub, delivery_fee_jod=fee, total_jod=total,
                       deposit_required_jod=dep, deposit_reason="30% for orders over 30 JOD" if dep else "none",
                       remaining_jod=round(total - dep, 2))

    cards = [
        ("ليلى", [kunafa, harisa], 3.5, "عبدون", "شارع محمد صلاح، عمارة 5", None),
        ("أبو خالد", [cake], 4.0, "الجبيهة", "قرب الجامعة الأردنية", "الكيكة مخصصة لعيد ميلاد: يرجى كتابة اسم خالد"),
    ]
    for i, (name, lines, fee, zone, addr, notes) in enumerate(cards):
        tid = f"demo-{uuid.uuid4().hex[:6]}"
        store.create_approval(ApprovalCard(
            approval_id=f"APR-DEMO-{i + 1}-{uuid.uuid4().hex[:4].upper()}", thread_id=tid, channel="telegram",
            summary_ar=f"طلب جديد من {name}", customer_name=name, customer_ref=tid,
            delivery_mode="delivery", delivery_zone=zone, delivery_address=addr, lines=lines,
            pricing=pricing(lines, fee), notes=notes, created_at=(now - timedelta(minutes=12 * (i + 1))).isoformat(),
            allergy_warning="يحتوي الطلب على لوز" if any("almond" in x.contains_allergens for x in lines) else None,
        ))

    if not args.approvals_only:
        for d in range(6, -1, -1):
            for k in range(1 + (d % 3)):
                lines = [kunafa] if (d + k) % 2 == 0 else [harisa, kunafa]
                oid = f"ORD-DEMO{d}{k}"
                created = now - timedelta(days=d, hours=k * 2)
                store.save_order(
                    order_id=oid, thread_id=f"demo-o{d}{k}", customer_ref=f"demo-o{d}{k}",
                    customer_name=CUSTOMERS[(d + k) % len(CUSTOMERS)], status="confirmed",
                    delivery_mode="delivery", delivery_zone="عبدون", delivery_address="عمّان",
                    slot_start=(created + timedelta(days=1)).isoformat(), slot_end=(created + timedelta(days=1, hours=2)).isoformat(),
                    lines=lines, pricing=pricing(lines, 3.5),
                )
        # created_at is set to "now" by save_order; shift a few rows back so the 7-day chart has shape.
        import contextlib
        with contextlib.closing(store._connect()) as conn, conn:  # noqa: SLF001
            rows = conn.execute("SELECT order_id FROM orders WHERE order_id LIKE 'ORD-DEMO%'").fetchall()
            for r in rows:
                day = int(r["order_id"][8])
                conn.execute("UPDATE orders SET created_at = ? WHERE order_id = ?",
                             ((now - timedelta(days=day, hours=1)).isoformat(), r["order_id"]))
        for j in range(3):
            start = (now + timedelta(hours=6 + j * 5)).replace(minute=0, second=0, microsecond=0)
            store.book_oven_slot(order_id=f"ORD-DEMO0{j}", customer_name=CUSTOMERS[j], slot_start=start.isoformat(),
                                 slot_end=(start + timedelta(hours=2)).isoformat(), required_units=1 + j, summary="كنافة وهريسة")
    print("Demo data added.")


if __name__ == "__main__":
    main()
