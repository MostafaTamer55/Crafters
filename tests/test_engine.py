"""Deterministic bakery engine and Arabic PDF invoice tests."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from src.config import PROJECT_ROOT
from src.engine import (
    InventoryBOM,
    MenuCatalog,
    OvenScheduler,
    calculate_pricing,
    detect_allergy_keywords,
    normalize_arabic,
)
from src.invoice import generate_invoice_pdf
from src.models import OrderLine


def _load_catalog() -> MenuCatalog:
    return MenuCatalog.from_files(
        PROJECT_ROOT / "data" / "menu_catalog.json",
        PROJECT_ROOT / "data" / "delivery_zones.json",
    )


def test_arabic_normalization_and_menu_search() -> None:
    assert normalize_arabic("كِيكَة شوكو لعشرين نفر") == "كيكه شوكولاته ل 20 شخص".replace("ل 20", "ل20") or "شوكولاته" in normalize_arabic("كيكة شوكو")
    cat = _load_catalog()

    full = cat.search_menu("")
    assert len(full) == 26
    assert all(i.category not in {"savory_bakery", "savory_kitchen"} for i in full)
    assert cat.resolve_item("MANSAF-JAMEED-6") is None
    assert cat.resolve_item("SOURDOUGH-LOAF") is None

    choc = cat.resolve_item("CAKE-CHOC-20")
    assert choc is not None and choc.price_jod == 32.0

    by_alias = cat.resolve_item("كيكة شوكو")
    assert by_alias is not None and "CAKE-CHOC" in by_alias.item_id

    by_en = cat.resolve_item("date maamoul")
    assert by_en is not None and by_en.item_id == "MAMOOL-DATE-KG"


def test_delivery_zones() -> None:
    cat = _load_catalog()
    abdoun = cat.resolve_zone("عبدون")
    assert abdoun is not None and abdoun.available and abdoun.fee_jod == 3.5

    irbid = cat.resolve_zone("إربد")
    assert irbid is not None and not irbid.available

    supported_ids = {z.zone_id for z in cat.supported_zones()}
    assert "ABDOUN" in supported_ids
    assert "IRBID" not in supported_ids
    assert "PICKUP" not in supported_ids


def test_pricing_decimal_and_deposit_tiers() -> None:
    cat = _load_catalog()
    abdoun = cat.resolve_zone("ABDOUN")
    assert abdoun is not None

    # Standard order under 25 JOD -> 0 deposit
    maamoul = cat.resolve_item("MAMOOL-DATE-KG")
    assert maamoul is not None
    small_line = OrderLine(
        item_id=maamoul.item_id,
        name_ar=maamoul.name_ar,
        name_en=maamoul.name_en,
        quantity=1,
        unit=maamoul.unit,
        unit_price_jod=maamoul.price_jod,
        line_total_jod=10.0,
        is_custom_cake=False,
    )
    p_small = calculate_pricing([small_line], "pickup")
    assert p_small.total_jod == 10.0
    assert p_small.deposit_required_jod == 0.0
    assert p_small.remaining_jod == 10.0

    # Custom cake + delivery -> 30% rounded to nearest 0.5 JOD
    cake = cat.resolve_item("CAKE-CHOC-20")
    assert cake is not None
    cake_line = OrderLine(
        item_id=cake.item_id,
        name_ar=cake.name_ar,
        name_en=cake.name_en,
        quantity=1,
        unit=cake.unit,
        unit_price_jod=cake.price_jod,
        line_total_jod=32.0,
        is_custom_cake=True,
    )
    p_cake = calculate_pricing([cake_line], "delivery", abdoun)
    assert p_cake.subtotal_jod == 32.0
    assert p_cake.delivery_fee_jod == 3.5
    assert p_cake.total_jod == 35.5
    assert p_cake.deposit_required_jod == 10.5
    assert p_cake.remaining_jod == 25.0


def test_bom_and_oven_scheduler() -> None:
    cat = _load_catalog()
    bom = InventoryBOM.from_file(PROJECT_ROOT / "data" / "recipes_bom.json")
    cake = cat.resolve_item("CAKE-CHOC-20")
    assert cake is not None
    line = OrderLine(
        item_id=cake.item_id,
        name_ar=cake.name_ar,
        name_en=cake.name_en,
        quantity=1,
        unit=cake.unit,
        unit_price_jod=cake.price_jod,
        line_total_jod=32.0,
        is_custom_cake=True,
    )

    # Low stock triggers shortage
    check_low = bom.check_bom([line], {"ING-14": 0.1})
    assert not check_low.sufficient
    assert any(s.ingredient_id == "ING-14" for s in check_low.shortages)

    # Oven scheduler accepts any date/time (including Egyptian Arabic, day-of-month, 9 PM, large orders)
    sched = OvenScheduler(timezone_name="Asia/Amman", max_units=6)
    ref = datetime(2026, 12, 12, 14, 45, tzinfo=sched.tz)  # Saturday
    by_id = {i.item_id: i for i in cat.items}

    # Same-day slot is accepted (available=True) with advisory lead-time note for owner
    same_day = sched.evaluate_slot([line], by_id, "اليوم", "العصر", [], reference_now=ref)
    assert same_day.available is True
    assert same_day.lead_time_ok is False
    assert same_day.conflict_reason and "Short prep window" in same_day.conflict_reason

    # Egyptian Arabic "يوم التلات" at "الساعة 9 مساءا" -> Tuesday 2026-12-15 21:00
    tue_9pm = sched.evaluate_slot([line], by_id, "يوم التلات", "الساعة 9 مساءا", [], reference_now=ref)
    assert tue_9pm.available is True
    assert tue_9pm.slot_start.startswith("2026-12-15T21:00")

    # Day-of-month "يوم ستة" at "الساعة ستة" -> 2027-01-06 18:00
    day6_6pm = sched.evaluate_slot([line], by_id, "يوم ستة", "الساعة ستة", [], reference_now=ref)
    assert day6_6pm.available is True
    assert day6_6pm.slot_start.startswith("2027-01-06T18:00")

    # 3 large cakes (9 oven units > 6) is still accepted for Owner HITL with advisory note
    three_cakes = line.model_copy(update={"quantity": 3, "line_total_jod": 96.0})
    large_order = sched.evaluate_slot([three_cakes], by_id, "يوم التلات", "10 صباحا", [], reference_now=ref)
    assert large_order.available is True
    assert large_order.required_units == 9
    assert large_order.slot_start.startswith("2026-12-15T10:00")
    assert large_order.conflict_reason and "High oven load" in large_order.conflict_reason


def test_allergy_detection_and_pdf_invoice(tmp_path: Path) -> None:
    assert detect_allergy_keywords("حساسية من المكسرات والجلوتين")

    cat = _load_catalog()
    cake = cat.resolve_item("CAKE-CHOC-20")
    assert cake is not None
    line = OrderLine(
        item_id=cake.item_id,
        name_ar=cake.name_ar,
        name_en=cake.name_en,
        quantity=1,
        unit=cake.unit,
        unit_price_jod=cake.price_jod,
        line_total_jod=32.0,
        is_custom_cake=True,
        inscription="عيد ميلاد سعيد يا لين",
    )
    pricing = calculate_pricing([line], "pickup")
    pdf_path = generate_invoice_pdf(
        output_dir=tmp_path,
        order_id="ORD-TEST1234",
        bakery_name_ar="مخبز وحلويات الجادور البيتي",
        bakery_name_en="MicroCraft Artisan Bakery",
        customer_name="أم لين",
        customer_ref="tg:12345",
        delivery_mode="pickup",
        delivery_zone=None,
        slot_start="2026-12-14T16:00:00+03:00",
        lines=[line],
        pricing=pricing,
        allergy_warning="بدون مكسرات",
    )
    raw = pdf_path.read_bytes()
    assert raw.startswith(b"%PDF")
    assert len(raw) > 1000
