"""Shipping terms the admin sets, and what an order does while they are unset.

Four facts make the terms: the fee, the order total above which delivery is
free (or an explicit "no free shipping"), the delivery days, and the
governorates served. Until all four are set the shop says its terms are being
finalised and no order gets an invented fee: it is marked "to be confirmed".
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.setting import ShopSetting

KEYS = ("fee", "free_over", "no_free_shipping", "days_min", "days_max", "governorates", "rates")
PREFIX = "shipping."
TO_BE_CONFIRMED = "to_be_confirmed"
QUOTED = "quoted"


def _read(db: Session) -> dict:
    rows = db.query(ShopSetting).filter(ShopSetting.key.like(f"{PREFIX}%")).all()
    return {row.key[len(PREFIX):]: row.value for row in rows}


def _money(value) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None
    return number.quantize(Decimal("0.01")) if number >= 0 else None


def _rates(raw_value) -> list[dict]:
    """The per-governorate tiers, as stored. Anything malformed is dropped, not guessed."""
    try:
        rows = json.loads(raw_value or "[]")
    except ValueError:
        return []
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        fee = _money(row.get("fee"))
        governorates = [str(item).strip() for item in (row.get("governorates") or []) if str(item).strip()]
        if fee is not None and governorates:
            out.append({"fee": fee, "governorates": governorates})
    return out


def get_terms(db: Session) -> dict:
    raw = _read(db)
    fee = _money(raw.get("fee")) if raw.get("fee") not in (None, "") else None
    free_over = _money(raw.get("free_over")) if raw.get("free_over") not in (None, "") else None
    no_free = raw.get("no_free_shipping") == "1"
    try:
        days_min = int(raw["days_min"]) if raw.get("days_min") not in (None, "") else None
        days_max = int(raw["days_max"]) if raw.get("days_max") not in (None, "") else None
    except ValueError:
        days_min = days_max = None
    try:
        governorates = json.loads(raw.get("governorates") or "[]")
    except ValueError:
        governorates = []
    rates = _rates(raw.get("rates"))
    # One lookup from governorate to fee, so every screen resolves the same number.
    fees = {gov: row["fee"] for row in rates for gov in row["governorates"]}
    if fees:
        governorates = sorted(fees)
    configured = (
        (bool(fees) or fee is not None)
        and (free_over is not None or no_free)
        and days_min is not None
        and days_max is not None
        and bool(governorates)
    )
    return {
        "configured": configured,
        "fee": fee,
        "rates": [{"fee": row["fee"], "governorates": row["governorates"]} for row in rates],
        "fees": fees,
        "free_over": free_over,
        "no_free_shipping": no_free,
        "days_min": days_min,
        "days_max": days_max,
        "governorates": governorates,
    }


def save_terms(db: Session, data: dict) -> dict:
    """Write only the fields given. An explicit None clears a field back to unset."""
    for name, value in data.items():
        if name not in KEYS:
            continue
        key = PREFIX + name
        row = db.get(ShopSetting, key)
        if value is None or value == "" or value == []:
            if row:
                db.delete(row)
            continue
        if name == "rates":
            clean = _rates(json.dumps(value, ensure_ascii=False, default=str))
            stored = json.dumps(
                [{"fee": str(row["fee"]), "governorates": sorted(row["governorates"])} for row in clean],
                ensure_ascii=False,
            )
        elif name == "governorates":
            stored = json.dumps(sorted({str(item).strip() for item in value if str(item).strip()}), ensure_ascii=False)
        elif name == "no_free_shipping":
            stored = "1" if value else "0"
        else:
            stored = str(value)
        if row:
            row.value = stored
        else:
            db.add(ShopSetting(key=key, value=stored))
    db.commit()
    return get_terms(db)


def quote(db: Session, items_total: Decimal, governorate: str | None) -> tuple[str, Decimal | None]:
    """(shipping_status, fee) for an order. Never invents a number."""
    terms = get_terms(db)
    if not terms["configured"]:
        return TO_BE_CONFIRMED, None
    fees = terms["fees"]
    if governorate and governorate not in terms["governorates"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We do not deliver to that governorate yet",
        )
    if terms["free_over"] is not None and items_total >= terms["free_over"]:
        return QUOTED, Decimal("0.00")
    if fees:
        # A tiered shop quotes the tier the address falls in. No address yet is
        # not a fee: it stays to be confirmed rather than charging the highest tier.
        if not governorate:
            return TO_BE_CONFIRMED, None
        return QUOTED, fees[governorate]
    return QUOTED, terms["fee"]
