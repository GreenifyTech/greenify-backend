"""Reading and editing the AI doctor's knowledge base.

The doctor answers from PLANTS and RULES written in app/services/plant_knowledge.py.
An admin edit is stored as an override in the ai_knowledge table and applied on
top of the written default, so the default stays in the repository and a reset
is always possible.
"""
import json
from typing import Optional

from sqlalchemy.orm import Session

from app.models.ai_knowledge import AiKnowledgeEntry
from app.services.plant_knowledge import PLANTS, RULES

RULE_FIELDS = ("title", "cause", "treatment")
PLANT_FIELDS = ("note", "light", "soil", "size")

# Where an entry came from, and the sentence exactly as the source states it.
# Internal only: the admin editor and a person reviewing an answer read these.
# No public answer ever carries them, and nothing here is advice to a customer:
# a dose stored verbatim is a reference, not a recommendation.
REFERENCE_FIELDS = ("ref_document", "ref_page", "ref_text")

FIELD_LABELS = {
    "title": "Title",
    "cause": "Cause",
    "treatment": "Treatment",
    "note": "Note",
    "light": "Light",
    "soil": "Soil",
    "size": "Size",
}


def overrides(db: Session) -> dict:
    """Every override as {key: {field_en: value, field_ar: value}}."""
    result = {}
    for entry in db.query(AiKnowledgeEntry).all():
        try:
            result[entry.key] = json.loads(entry.payload or "{}")
        except ValueError:
            continue
    return result


def apply_overrides(rule: Optional[dict], plants: list[str], edited: dict) -> tuple:
    """Return the rule and plant notes with any admin edit applied."""
    if rule is not None:
        index = RULES.index(rule) if rule in RULES else None
        if index is not None:
            edit = edited.get(f"rule:{index}", {})
            rule = dict(rule)
            for field, value in edit.items():
                if field in rule and isinstance(value, str) and value.strip():
                    rule[field] = value
    notes_en, notes_ar = [], []
    for slug in plants[:2]:
        plant = PLANTS.get(slug, {})
        edit = edited.get(f"plant:{slug}", {})
        note_en = edit.get("note_en") or plant.get("note_en", "")
        note_ar = edit.get("note_ar") or plant.get("note_ar", "")
        if note_en:
            notes_en.append(note_en)
        if note_ar:
            notes_ar.append(note_ar)
    return rule, " ".join(notes_en), " ".join(notes_ar)


def catalogue(db: Session) -> list[dict]:
    """Every editable entry: the written default, the override, and the result."""
    edits = overrides(db)
    entries = []
    for index, rule in enumerate(RULES):
        key = f"rule:{index}"
        edit = edits.get(key, {})
        fields = {}
        for field in RULE_FIELDS:
            for lang in ("en", "ar"):
                name = f"{field}_{lang}"
                default = rule.get(name, "")
                fields[name] = {"default": default, "value": edit.get(name, default), "edited": edit.get(name, "") != ""}
        entries.append({
            "key": key,
            "kind": "rule",
            "reference": {name: edit.get(name, "") for name in REFERENCE_FIELDS},
            "label": rule.get("title_en", key),
            "label_ar": rule.get("title_ar", ""),
            "keywords": ", ".join(rule.get("keywords", [])[:6]),
            "fields": fields,
            "edited": bool(edit),
        })
    for slug, plant in PLANTS.items():
        key = f"plant:{slug}"
        edit = edits.get(key, {})
        fields = {}
        for field in PLANT_FIELDS:
            for lang in ("en", "ar"):
                name = f"{field}_{lang}"
                default = plant.get(name, "")
                fields[name] = {"default": default, "value": edit.get(name, default), "edited": edit.get(name, "") != ""}
        entries.append({
            "key": key,
            "kind": "plant",
            "reference": {name: edit.get(name, "") for name in REFERENCE_FIELDS},
            "label": slug.replace("_", " ").title(),
            "label_ar": (plant.get("ar") or [""])[0],
            "keywords": ", ".join((plant.get("en") or [])[:4]),
            "fields": fields,
            "edited": bool(edit),
        })
    return entries


def save_entry(db: Session, key: str, values: dict, actor) -> dict:
    """Store only the fields that differ from the written default.

    Reference fields are stored exactly as given: they are a record of what a
    document says and where it says it, so they are never compared against a
    default and never trimmed into a sentence.
    """
    entries = {entry["key"]: entry for entry in catalogue(db)}
    if key not in entries:
        return None
    entry = entries[key]
    payload = {}
    for name, data in entry["fields"].items():
        value = values.get(name)
        if value is None:
            continue
        value = str(value)
        if value.strip() and value != data["default"]:
            payload[name] = value
    for name in REFERENCE_FIELDS:
        value = values.get(name)
        if value is None:
            continue
        value = str(value).strip()
        if value:
            payload[name] = value
    row = db.query(AiKnowledgeEntry).filter(AiKnowledgeEntry.key == key).first()
    if not payload:
        if row:
            db.delete(row)
            db.commit()
        return next(item for item in catalogue(db) if item["key"] == key)
    if not row:
        row = AiKnowledgeEntry(key=key, kind=entry["kind"], payload="{}")
        db.add(row)
    row.payload = json.dumps(payload, ensure_ascii=False)
    row.updated_by = (getattr(actor, "full_name", "") or getattr(actor, "email", ""))[:160]
    db.commit()
    # Read the entry back so the caller sees the saved values, not the old ones.
    return next(item for item in catalogue(db) if item["key"] == key)
