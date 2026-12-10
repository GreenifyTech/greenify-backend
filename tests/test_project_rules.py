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
