from app.services.ai_service import _model_payload, _rules_payload
from app.services.dose_guard import LABEL_AR, LABEL_EN, guard_text, is_dose
from app.services.plant_knowledge import RULES


def test_dose_sentences_are_replaced_and_care_kept():
    text = "Wash the leaves with water. Mix 5 ml of neem oil per litre and spray weekly. Move it to brighter light."
    out, hit = guard_text(text, "en")
    assert hit and "5 ml" not in out and LABEL_EN in out
    assert "Wash the leaves with water." in out and "brighter light" in out


def test_arabic_dose_with_arabic_digits():
    out, hit = guard_text("اخلط ٥ مل من زيت النيم مع لتر ماء ثم رش النبات. أبعده عن النباتات الأخرى.", "ar")
    assert hit and "مل" not in out.split(LABEL_AR)[0] and LABEL_AR in out
    assert "أبعده عن النباتات الأخرى" in out


def test_ratio_and_percent_forms():
    assert is_dose("Dilute the fungicide 1:100 before spraying.")
    assert is_dose("Use a 2% soap solution.")
    assert is_dose("Add one 5 ml cap of fertiliser to each litre of water.")


def test_plain_watering_numbers_are_not_doses():
    assert not is_dose("Water with 250 ml every ten days in winter.")
    assert not is_dose("Keep it 30 cm from the window and repot every 2 years.")


def test_model_payload_passes_through_guard():
    result = {"answer": "Spray neem oil at 10 ml per litre. Isolate the plant.", "possible_disease": "Aphids",
              "cause": "Sap feeders.", "treatment": "Use 10 ml neem per litre.", "confidence": "high",
              "follow_up": [], "model": "m"}
    payload = _model_payload(result, "en", 5)
    assert "10 ml" not in payload["answer"] and "10 ml" not in payload["treatment"]
    assert payload["label_notice"] is True and "Isolate the plant." in payload["answer"]


def test_written_rules_carry_no_dose():
    for rule in RULES:
        for key in ("treatment_en", "treatment_ar", "cause_en", "cause_ar"):
            assert not is_dose(rule[key]), (rule.get("title_en"), key)


def test_rules_payload_flag_off_when_clean():
    assert _rules_payload("my pothos has yellow leaves", "en")["label_notice"] is False


def test_rules_first_model_only_without_match(monkeypatch):
    from app.services import ai_service
    ai_service.reset_state()
    called = []
    import dataclasses
    monkeypatch.setattr(ai_service, "settings", dataclasses.replace(ai_service.settings, openrouter_api_key="k"))
    monkeypatch.setattr(ai_service, "ask_model", lambda q, l, t, *rest, **kw: called.append(q) or None)
    r = ai_service.answer_plant_question("my plant has yellow leaves", "en", "model")
    assert r["source"] == "rules" and not called
    r = ai_service.answer_plant_question("my car makes a strange noise", "en", "fast")
    assert r["source"] == "rules" and r["reason"] == "no_rule_match" and not called
    ai_service.answer_plant_question("my car makes a strange noise", "en", "model")
    assert called


def test_a_greeting_greets_back_instead_of_asking_questions(monkeypatch):
    """Saying hello is not a question: greet back with the name, no report card."""
    from app.services import ai_service
    ai_service.reset_state()
    called = []
    monkeypatch.setattr(ai_service, "ask_model", lambda *a, **k: called.append(a) or None)
    arabic = ai_service.answer_plant_question("مساء الخير", "ar", "fast", user_name="Khalid Samy")
    assert arabic["source"] == "greeting"
    assert "Khalid" in arabic["answer"] and "مساء النور" in arabic["answer"]
    assert arabic["follow_up"] == [] and not arabic["possible_disease"]
    english = ai_service.answer_plant_question("hello", "en", "model", user_name="Khalid Samy")
    assert english["source"] == "greeting" and "Khalid" in english["answer"]
    # A greeting never spends a model call, and a real question is still a question.
    assert not called
    assert ai_service.answer_plant_question("my pothos has yellow leaves", "en", "fast")["source"] == "rules"
    assert not ai_service.is_smalltalk("good morning, my basil is yellowing")
