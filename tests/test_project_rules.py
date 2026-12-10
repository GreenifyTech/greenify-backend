"""The doctor answers from the project's own documents, not only from a model.

Five rules carry the graduation project's material: the soilless-culture deck
and the ornamental-flowers chapter. These tests lock in that a question in
either language lands on the document's own fact, and that the general
"annual or perennial" rule does not swallow a question about winter or summer
annuals.
"""

from app.services.ai_service import _rules_payload, answer_plant_question
from app.services.dose_guard import is_dose
from app.services.plant_knowledge import RULES


PROJECT_IDS = {
    "soilless_culture",
    "winter_annuals",
    "summer_annuals",
    "annual_vs_perennial",
    "flowering_bulbs",
}


def _rule(title_en: str) -> dict:
    for rule in RULES:
        if rule["title_en"] == title_en:
            return rule
    raise AssertionError(title_en)


def test_the_five_project_rules_are_in_the_base_and_kept_as_reference():
    found = {rule["id"]: rule for rule in RULES if rule["id"] in PROJECT_IDS}
    assert set(found) == PROJECT_IDS
    for rule in found.values():
        assert rule["kind"] == "project"
        assert rule["ref_document"] and rule["ref_text"]


def test_soilless_question_answers_from_the_deck_in_both_languages():
    ar = answer_plant_question("ايه هي الزراعة بدون تربة؟", "ar", mode="fast")
    assert ar["source"] == "rules"
    assert ar["possible_disease_ar"] == "الزراعة بدون تربة"
    assert "90%" in ar["treatment_ar"] and ar["label_notice"] is False
    en = answer_plant_question("what is soilless culture", "en", mode="fast")
    assert en["possible_disease"] == "Growing without soil"
    assert "90%" in en["treatment"] and en["label_notice"] is False


def test_winter_and_summer_annuals_are_not_swallowed_by_the_general_rule():
    winter = answer_plant_question("امتى أزرع الحوليات الشتوية؟", "ar", mode="fast")
    assert winter["possible_disease_ar"].startswith("الحوليات الشتوية")
    assert "ديسمبر" in winter["treatment_ar"]
    summer = answer_plant_question("when do I sow summer annuals", "en", mode="fast")
    assert summer["possible_disease"].startswith("Summer annuals")
    assert "June to November" in summer["treatment"]
    general = answer_plant_question("الفرق بين الحولي والمعمر ايه", "ar", mode="fast")
    assert general["possible_disease_ar"] == "حولي أم معمر"


def test_bulbs_and_the_comparison_rule_answer_from_the_chapter():
    bulbs = answer_plant_question("ازرع الأبصال المزهرة ازاي", "ar", mode="fast")
    assert bulbs["possible_disease_ar"] == "الأبصال المزهرة"
    assert "التكاثر الخضري" in bulbs["treatment_ar"]
    compare = answer_plant_question("what is the difference between annual and perennial", "en", mode="fast")
    assert compare["possible_disease"] == "Annual or perennial"
    assert "December to May" in compare["treatment"]


def test_project_rules_never_carry_a_dose_or_a_product_rate():
    for rule_id in PROJECT_IDS:
        rule = next(r for r in RULES if r["id"] == rule_id)
        for key in ("cause_en", "cause_ar", "treatment_en", "treatment_ar"):
            assert not is_dose(rule[key]), (rule_id, key)
        for lang in ("en", "ar"):
            payload = _rules_payload(
                rule["title_ar"] if lang == "ar" else rule["title_en"], lang
            )
            assert payload["label_notice"] is False


# The shop's "what's in the store for this case" line belongs to a plant
# condition, not to a question about a concept. These two go through the real
# endpoint, because the choice is made in the router.
import os
import uuid
from decimal import Decimal

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_greenify.db")

import pytest
from fastapi.testclient import TestClient

from app.core.arabic import build_search_text
from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.product import Product
from app.models.user import User


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        category = db.query(Category).filter(Category.name == "Care").first()
        if not category:
            category = Category(name="Care", name_ar="رعاية")
            db.add(category)
            db.flush()
        seller = db.query(User).filter(User.email == "doctor.rules@example.com").first()
        if not seller:
            seller = User(
                full_name="Rules Seller",
                email="doctor.rules@example.com",
                password=hash_password("Passw0rd!x"),
                role="seller",
                is_active=True,
            )
            db.add(seller)
            db.flush()
        if not db.query(Product).filter(Product.name == "Seaweed Extract 250 ml").first():
            db.add(Product(
                category_id=category.id,
                name="Seaweed Extract 250 ml",
                name_ar="مستخلص طحالب بحرية 250 مل",
                price=Decimal("140.00"),
                stock=5,
                seller_id=seller.id,
                search_text=build_search_text("Seaweed Extract 250 ml", "مستخلص طحالب بحرية 250 مل"),
            ))
        db.commit()
    finally:
        db.close()
    return TestClient(app)


def _headers(client: TestClient) -> dict:
    email = f"rules.{uuid.uuid4().hex[:8]}@example.com"
    body = {"full_name": "Rules Doctor", "email": email, "password": "Passw0rd!x"}
    reg = client.post("/api/auth/register", json=body)
    assert reg.status_code in (200, 201), reg.text
    r = client.post("/api/auth/login", json={"email": email, "password": body["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_a_concept_question_gets_no_product_beside_it(client):
    r = client.post(
        "/api/ai/diagnose",
        json={"symptoms": "ايه هي الزراعة بدون تربة؟", "lang": "ar", "mode": "fast"},
        headers=_headers(client),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["possible_disease_ar"] == "الزراعة بدون تربة"
    assert body["product"] is None


def test_a_plant_condition_still_gets_its_product(client):
    r = client.post(
        "/api/ai/diagnose",
        json={"symptoms": "my monstera has yellow leaves", "lang": "en", "mode": "fast"},
        headers=_headers(client),
    )
    assert r.status_code == 200, r.text
    assert r.json()["product"] is not None
