"""Deterministic bakery engine: Arabic normalization, menu/zone lookup, JOD pricing, BOM, oven slots."""

from __future__ import annotations

import calendar
import json
import math
import re
from datetime import date, datetime, timedelta, timezone, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rapidfuzz import fuzz

from src.models import (
    DeliveryMode,
    DeliveryZone,
    IngredientNeed,
    InventoryCheck,
    MenuItem,
    OrderLine,
    OvenSlot,
    Pricing,
)

# --- Money & Pricing Constants ---

_JOD_QUANT = Decimal("0.001")
_HALF_JOD = Decimal("0.5")
DEPOSIT_THRESHOLD_JOD = Decimal("25.0")
DEPOSIT_RATE = Decimal("0.30")


def _dec(val: float | int | str | Decimal) -> Decimal:
    return val if isinstance(val, Decimal) else Decimal(str(val))


def quantize_jod(val: float | int | str | Decimal) -> Decimal:
    return _dec(val).quantize(_JOD_QUANT, rounding=ROUND_HALF_UP)


def round_to_half_jod(val: float | int | str | Decimal) -> float:
    return float((_dec(val) / _HALF_JOD).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * _HALF_JOD)


# --- Arabic Normalization & Allergy Detection ---

_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_PUNCT_RE = re.compile(r"[^\w\s\u0600-\u06FF]")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

_COLLOQUIAL_MAP: tuple[tuple[str, str], ...] = (
    ("صواني", "صينيه"),
    ("فانيليا", "فانيلا"),
    ("بسبوسه", "هريسه"),
    ("محشي ورق عنب", "ورق دوالي"),
    ("ورق عنب", "ورق دوالي"),
    ("فطاير", "معجنات"),
    ("تورته", "كيكه"),
    ("عشرين نفر", "20 شخص"),
    ("عشر اشخاص", "10 اشخاص"),
    ("خمسطاعش نفر", "15 شخص"),
)

_WHOLE_WORD_MAP: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<!\S)شوكو(?!\S)"), "شوكولاته"),
    (re.compile(r"(?<!\S)بكره(?!\S)"), "بكرا"),
)

_ALLERGY_RE = re.compile(
    r"(?:حساسيه|حساسية|بدون\s+جوز|بلا\s+جوز|بدون\s+فستق|بدون\s+مكسرات|"
    r"فول\s+سوداني|فستق\s+عبيد|جلوتين|غلوتين|لاكتوز|مكسرات|"
    r"\ballerg(?:y|ic)\b|\bgluten[\s-]*free\b|\bgluten\b|\blactose\b|\bnuts?\b|\bpeanuts?\b)",
    re.IGNORECASE,
)


@lru_cache(maxsize=2048)
def normalize_arabic(text: str) -> str:
    """Normalize Arabic/Levantine text for deterministic catalog and date matching."""
    if not text:
        return ""
    s = text.translate(_ARABIC_DIGITS).strip().lower()
    s = _DIACRITICS_RE.sub("", s)
    s = re.sub(r"([\u0600-\u06FF])\1{2,}", r"\1", s)
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي"), ("ؤ", "و"), ("ئ", "ي")):
        s = s.replace(src, dst)
    s = _PUNCT_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    for pat, dst in _WHOLE_WORD_MAP:
        s = pat.sub(dst, s)
    for src, dst in _COLLOQUIAL_MAP:
        s = s.replace(src, dst)
    return re.sub(r"\s+", " ", s).strip()


def detect_allergy_keywords(text: str) -> list[str]:
    found: list[str] = []
    for cand in (text, normalize_arabic(text)):
        for m in _ALLERGY_RE.finditer(cand or ""):
            tok = m.group(0).strip()
            if tok and tok not in found:
                found.append(tok)
    return found


# --- Menu & Delivery Zone Catalog ---


class MenuCatalog:
    """Authoritative catalog and delivery zone matcher backed by JSON files."""

    def __init__(self, items: list[MenuItem], zones: list[DeliveryZone]) -> None:
        self.items = items
        self.zones = zones
        self._by_id = {i.item_id.upper(): i for i in items}
        self._zones_by_id = {z.zone_id.upper(): z for z in zones}
        self._item_norms = [
            (
                item,
                [n for s in (item.name_ar, item.name_en, *item.aliases) if (n := normalize_arabic(s))],
            )
            for item in items
        ]
        self._zone_norms = [
            (
                zone,
                [n for s in (zone.name_ar, zone.name_en, *zone.aliases) if (n := normalize_arabic(s))],
            )
            for zone in zones
        ]

    @classmethod
    def from_files(cls, catalog_path: Path, zones_path: Path) -> MenuCatalog:
        items = [MenuItem.model_validate(x) for x in json.loads(catalog_path.read_text(encoding="utf-8"))]
        zones = [DeliveryZone.model_validate(x) for x in json.loads(zones_path.read_text(encoding="utf-8"))]
        return cls(items=items, zones=zones)

    def resolve_item(self, item_ref: str) -> MenuItem | None:
        """Resolve an item by exact item_id or high-confidence Arabic/English match."""
        ref = (item_ref or "").strip()
        if not ref:
            return None
        exact = self._by_id.get(ref.upper())
        if exact is not None:
            return exact
        matches = self.search_menu(ref, limit=1, min_score=72.0)
        return matches[0] if matches else None

    def search_menu(self, query: str = "", limit: int = 8, min_score: float = 55.0) -> list[MenuItem]:
        """Return matching items for a query, or the full catalog if query is empty/'all'."""
        q = normalize_arabic(query)
        if not q or q in {"all", "menu", "المنيو", "القائمه", "الكل", "كل الاصناف"}:
            return list(self.items)

        scored: list[tuple[float, MenuItem]] = []
        for item, norms in self._item_norms:
            if q == item.item_id.lower():
                scored.append((100.0, item))
                continue
            best = 0.0
            for cand in norms:
                if q == cand:
                    best = 100.0
                    break
                if q in cand or cand in q:
                    best = max(best, 90.0)
                best = max(best, float(fuzz.token_set_ratio(q, cand)))
            if best >= min_score:
                scored.append((best, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def resolve_zone(self, zone_query: str) -> DeliveryZone | None:
        """Match a delivery zone by ID, alias, or fuzzy name."""
        raw = (zone_query or "").strip()
        if not raw:
            return None
        exact = self._zones_by_id.get(raw.upper())
        if exact is not None:
            return exact
        q = normalize_arabic(raw)
        if not q:
            return None
        best_zone: DeliveryZone | None = None
        best_score = 0.0
        for zone, norms in self._zone_norms:
            for cand in norms:
                if q == cand:
                    return zone
                score = 92.0 if (cand in q or q in cand) else float(fuzz.ratio(q, cand))
                if score > best_score:
                    best_score = score
                    best_zone = zone
        return best_zone if best_score >= 76.0 else None

    def supported_zones(self) -> list[DeliveryZone]:
        return [z for z in self.zones if z.available and z.zone_id != "PICKUP"]


# --- Deterministic Pricing ---


def calculate_pricing(
    lines: list[OrderLine],
    delivery_mode: DeliveryMode,
    zone: DeliveryZone | None = None,
) -> Pricing:
    """Compute exact JOD subtotal, delivery fee, total, and 30% deposit tier (zero discounts)."""
    subtotal_dec = quantize_jod(
        sum(
            (quantize_jod(_dec(line.unit_price_jod) * _dec(line.quantity)) for line in lines),
            start=Decimal(0),
        )
    )
    fee_dec = quantize_jod(zone.fee_jod) if (delivery_mode == "delivery" and zone) else Decimal(0)
    total_dec = quantize_jod(subtotal_dec + fee_dec)

    has_cake = any(line.is_custom_cake for line in lines)
    if total_dec >= DEPOSIT_THRESHOLD_JOD or has_cake:
        deposit = round_to_half_jod(total_dec * DEPOSIT_RATE)
        reason = "30% advance deposit required (custom cake or order >= 25 JOD)"
    else:
        deposit = 0.0
        reason = "No advance deposit required (under 25 JOD)"

    remaining = float(quantize_jod(max(Decimal(0), total_dec - _dec(deposit))))
    return Pricing(
        subtotal_jod=float(subtotal_dec),
        delivery_fee_jod=float(fee_dec),
        total_jod=float(total_dec),
        deposit_required_jod=deposit,
        deposit_reason=reason,
        remaining_jod=remaining,
    )


# --- Recipe BOM Inventory ---


class InventoryBOM:
    """Expands menu items into ingredient BOM requirements and detects shortages."""

    def __init__(self, ingredients_meta: dict[str, dict[str, Any]], recipes: dict[str, dict[str, float]]) -> None:
        self.ingredients_meta = ingredients_meta
        self.recipes = recipes

    @classmethod
    def from_file(cls, bom_path: Path) -> InventoryBOM:
        data = json.loads(bom_path.read_text(encoding="utf-8"))
        meta = {ing["ingredient_id"]: ing for ing in data.get("ingredients", [])}
        recipes = {
            item_id: {k: float(v) for k, v in bom.items()}
            for item_id, bom in data.get("recipes", {}).items()
        }
        return cls(ingredients_meta=meta, recipes=recipes)

    def expand_deltas(self, lines: list[OrderLine]) -> dict[str, float]:
        totals: dict[str, float] = {}
        for line in lines:
            for ing_id, qty in self.recipes.get(line.item_id, {}).items():
                totals[ing_id] = round(totals.get(ing_id, 0.0) + qty * line.quantity, 3)
        return totals

    def check_bom(self, lines: list[OrderLine], current_stock: dict[str, float]) -> InventoryCheck:
        totals = self.expand_deltas(lines)
        requirements: list[IngredientNeed] = []
        shortages: list[IngredientNeed] = []
        cost = 0.0
        for ing_id in sorted(totals):
            req_qty = totals[ing_id]
            meta = self.ingredients_meta.get(ing_id, {})
            avail = round(float(current_stock.get(ing_id, 0.0)), 3)
            shortage = round(max(0.0, req_qty - avail), 3)
            unit_cost = float(meta.get("unit_cost_jod", 0.0))
            need = IngredientNeed(
                ingredient_id=ing_id,
                name_ar=str(meta.get("name_ar", ing_id)),
                name_en=str(meta.get("name_en", ing_id)),
                unit=str(meta.get("unit", "unit")),
                required_qty=req_qty,
                available_qty=avail,
                shortage_qty=shortage,
                unit_cost_jod=unit_cost,
            )
            requirements.append(need)
            if shortage > 0:
                shortages.append(need)
                cost += shortage * unit_cost
        return InventoryCheck(
            sufficient=len(shortages) == 0,
            shortages=shortages,
            requirements=requirements,
            procurement_cost_jod=round(cost, 2),
        )


# --- Oven Capacity Scheduler ---

_WEEKDAY_MAP: dict[str, int] = {
    "الاثنين": 0, "اثنين": 0, "الاتنين": 0, "اتنين": 0, "monday": 0,
    "الثلاثاء": 1, "ثلاثاء": 1, "التلاتاء": 1, "تلاتاء": 1, "التلات": 1, "تلات": 1, "tuesday": 1,
    "الاربعاء": 2, "اربعاء": 2, "الاربع": 2, "اربع": 2, "wednesday": 2,
    "الخميس": 3, "خميس": 3, "thursday": 3,
    "الجمعه": 4, "جمعه": 4, "friday": 4,
    "السبت": 5, "سبت": 5, "saturday": 5,
    "الاحد": 6, "احد": 6, "الحد": 6, "حد": 6, "sunday": 6,
}

_AR_NUM_WORDS: dict[str, int] = {
    "واحد": 1, "واحده": 1, "اثنين": 2, "اتنين": 2, "ثنتين": 2,
    "ثلاثه": 3, "تلاته": 3, "ثلاث": 3, "تلات": 3,
    "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5,
    "سته": 6, "ست": 6, "سبعه": 7, "سبع": 7,
    "ثمانيه": 8, "تمانيه": 8, "ثمان": 8, "تمن": 8,
    "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10,
    "حداشر": 11, "احد عشر": 11, "اتناشر": 12, "اثنا عشر": 12,
}


def _next_occurrence_of_day(day_num: int, ref_date: date) -> date:
    """Resolve a day-of-month (1..31) to the nearest upcoming date."""
    year, month = ref_date.year, ref_date.month
    if day_num <= ref_date.day:
        month += 1
        if month > 12:
            month = 1
            year += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day_num, last_day))


class OvenScheduler:
    """Flexible oven slot parser & advisory capacity calculator (accepts any requested time)."""

    def __init__(self, timezone_name: str = "Asia/Amman", max_units: int = 6) -> None:
        self.tz: tzinfo = self._resolve_tz(timezone_name)
        self.max_units = max_units

    @staticmethod
    def _resolve_tz(name: str) -> tzinfo:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError:
            return timezone(timedelta(hours=3), name="Asia/Amman")

    def now(self, ref: datetime | None = None) -> datetime:
        if ref is None:
            return datetime.now(self.tz)
        return ref.replace(tzinfo=self.tz) if ref.tzinfo is None else ref.astimezone(self.tz)

    def parse_window(
        self,
        date_raw: str | None,
        time_raw: str | None,
        reference_now: datetime | None = None,
    ) -> tuple[datetime, datetime]:
        now = self.now(reference_now)
        d_raw = (date_raw or "").translate(_ARABIC_DIGITS)
        t_raw = (time_raw or "").translate(_ARABIC_DIGITS)
        d_norm = normalize_arabic(date_raw or "")
        t_norm = normalize_arabic(time_raw or "")
        combined = f"{d_norm} {t_norm}".strip()
        combined_low = f"{d_raw} {t_raw}".lower()

        # Relative lead-time ("بعد ساعتين", "in 2 hours")
        rel_hours: float | None = None
        m_ar = re.search(
            r"(?:بعد|خلال)\s*(?:(ساعتين)|(ساعه)|(نص\s*ساعه|نصف\s*ساعه)|(\d+)\s*(?:ساعه|ساعات))",
            combined,
        )
        if m_ar:
            rel_hours = 2.0 if m_ar.group(1) else (1.0 if m_ar.group(2) else (0.5 if m_ar.group(3) else float(m_ar.group(4))))
        else:
            m_en = re.search(r"\bin\s+(?:(an?|one)|(two)|(\d+(?:\.\d+)?))\s+hours?\b", combined_low)
            if m_en:
                rel_hours = 1.0 if m_en.group(1) else (2.0 if m_en.group(2) else float(m_en.group(3)))
        if rel_hours is not None:
            start = (now + timedelta(hours=rel_hours)).replace(second=0, microsecond=0)
            return start, start + timedelta(hours=2)

        # Target date (default tomorrow)
        target_date = (now + timedelta(days=1)).date()
        iso_m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", d_raw)
        dm_m = re.search(r"\b(\d{1,2})[/\-](\d{1,2})\b", d_raw)
        if iso_m:
            target_date = datetime.strptime(iso_m.group(1), "%Y-%m-%d").date()
        elif dm_m:
            day_i, mon_i = int(dm_m.group(1)), int(dm_m.group(2))
            if 1 <= mon_i <= 12 and 1 <= day_i <= 31:
                year = now.year
                last_d = calendar.monthrange(year, mon_i)[1]
                cand = date(year, mon_i, min(day_i, last_d))
                if cand < now.date():
                    last_d = calendar.monthrange(year + 1, mon_i)[1]
                    cand = date(year + 1, mon_i, min(day_i, last_d))
                target_date = cand
        elif d_norm:
            if "اليوم" in d_norm or "النهارده" in d_norm or "today" in d_norm:
                target_date = now.date()
            elif "بعد بكرا" in d_norm or "بعد غد" in d_norm:
                target_date = (now + timedelta(days=2)).date()
            elif "بكرا" in d_norm or "غدا" in d_norm or "tomorrow" in d_norm:
                target_date = (now + timedelta(days=1)).date()
            else:
                matched_weekday = False
                for day_name, weekday in _WEEKDAY_MAP.items():
                    if re.search(rf"(?<!\S){re.escape(day_name)}(?!\S)", d_norm):
                        ahead = (weekday - now.weekday()) % 7 or 7
                        target_date = (now + timedelta(days=ahead)).date()
                        matched_weekday = True
                        break
                if not matched_weekday:
                    # Day-of-month ("يوم 6", "يوم ستة", or bare day number "6")
                    dom_m = re.search(r"\b(\d{1,2})\b", d_raw)
                    dom_num: int | None = int(dom_m.group(1)) if dom_m else None
                    if dom_num is None:
                        for w, val in _AR_NUM_WORDS.items():
                            if re.search(rf"(?<!\S){re.escape(w)}(?!\S)", d_norm):
                                dom_num = val
                                break
                    if dom_num is not None and 1 <= dom_num <= 31:
                        target_date = _next_occurrence_of_day(dom_num, now.date())

        # Target clock time — accept ANY requested hour/minute (00:00..23:59)
        slot_hour = 16
        slot_min = 0
        is_am = any(k in combined or k in combined_low for k in ("صباح", "الصبح", "صبح", "فجر", "morning", " am")) or bool(re.search(r"\d\s*am\b", combined_low))
        is_pm = any(k in combined or k in combined_low for k in ("العصر", "عصر", "مسا", "المسا", "مساء", "بعد الظهر", "ليل", "بالليل", " pm")) or bool(re.search(r"\d\s*pm\b", combined_low))
        hm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\b", t_raw)
        parsed_hour: int | None = None
        if hm:
            parsed_hour = int(hm.group(1))
            slot_min = min(59, max(0, int(hm.group(2) or 0)))
        else:
            for w, val in _AR_NUM_WORDS.items():
                if re.search(rf"(?<!\S){re.escape(w)}(?!\S)", t_norm):
                    parsed_hour = val
                    break

        if parsed_hour is not None:
            h = parsed_hour
            if is_pm and 1 <= h <= 11:
                h += 12
            elif is_am and h == 12:
                h = 0
            elif not is_am and 1 <= h <= 7:
                h += 12
            slot_hour = max(0, min(23, h))
        elif any(k in combined for k in ("الصبح", "صباح", "صبح", "morning")):
            slot_hour = 10
        elif any(k in combined for k in ("الظهر", "ضهر", "noon")):
            slot_hour = 12
        elif "بعد الظهر" in combined:
            slot_hour = 14
        elif any(k in combined for k in ("العصر", "عصر", "afternoon")):
            slot_hour = 16
        elif any(k in combined for k in ("المسا", "مساء", "مسا", "ليل", "evening")):
            slot_hour = 19

        start = datetime(
            target_date.year, target_date.month, target_date.day, slot_hour, slot_min, tzinfo=self.tz
        )
        return start, start + timedelta(hours=2)

    def _used_units(self, slot_start: datetime, bookings: list[dict[str, Any]]) -> int:
        slot_end = slot_start + timedelta(hours=2)
        used = 0
        for b in bookings:
            if str(b.get("status", "confirmed")) != "confirmed":
                continue
            try:
                bs = datetime.fromisoformat(str(b["slot_start"]))
                be = datetime.fromisoformat(str(b["slot_end"]))
                if bs.tzinfo is None:
                    bs = bs.replace(tzinfo=self.tz)
                if be.tzinfo is None:
                    be = be.replace(tzinfo=self.tz)
            except (KeyError, ValueError, TypeError):
                continue
            if bs < slot_end and be > slot_start:
                used += int(b.get("required_units") or 1)
        return used

    def evaluate_slot(
        self,
        lines: list[OrderLine],
        catalog_by_id: dict[str, MenuItem],
        date_raw: str | None,
        time_raw: str | None,
        bookings: list[dict[str, Any]],
        reference_now: datetime | None = None,
    ) -> OvenSlot:
        """Accept any requested date/time; compute advisory prep/oven notes for the Owner."""
        now = self.now(reference_now)
        start, end = self.parse_window(date_raw, time_raw, reference_now=now)
        req_units = 0
        min_lead = 4.0
        for line in lines:
            cat = catalog_by_id.get(line.item_id)
            if cat:
                req_units += math.ceil(cat.oven_units * max(1.0, line.quantity))
                min_lead = max(min_lead, float(cat.prep_hours))
            else:
                req_units += max(1, math.ceil(line.quantity))
        req_units = max(1, req_units)

        used = self._used_units(start, bookings)
        hours_until = (start - now).total_seconds() / 3600.0
        lead_ok = hours_until >= min_lead

        notes: list[str] = []
        if not lead_ok:
            notes.append(f"Short prep window ({hours_until:.1f}h < {min_lead:.0f}h typical)")
        if (used + req_units) > self.max_units:
            notes.append(f"High oven load ({used}+{req_units} units; owner to schedule batches)")

        return OvenSlot(
            slot_start=start.isoformat(),
            slot_end=end.isoformat(),
            available=True,
            required_units=req_units,
            used_units=used,
            max_units=self.max_units,
            lead_time_ok=lead_ok,
            min_lead_hours=min_lead,
            conflict_reason="; ".join(notes) if notes else None,
            suggested_slots=[],
        )
