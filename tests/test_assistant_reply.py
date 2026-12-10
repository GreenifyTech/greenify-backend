"""A cut reply must never reach a customer as half a word.

The model occasionally stops mid-sentence. The shop answers with complete
sentences or with the honest fallback, never with a sentence that breaks off.
"""

from app.services import assistant_service as service


def test_a_complete_reply_is_left_alone():
    assert service.ends_a_sentence("عندنا بوتس بـ 140 جنيه ومتاح منه 18 قطعة.")
    assert service.ends_a_sentence("We have a pothos in stock.")
    assert service.ends_a_sentence("هل تحب أشوف لك نبات تاني؟")
    assert not service.ends_a_sentence("ديمو، الكتالوج فيه نباتات. عايز أستعرض كل الأق")


def test_a_cut_reply_trims_to_its_last_whole_sentence():
    cut = "ديمو، الكتالوج فيه نباتات وبذور. عايز أستعرض كل الأق"
    assert service.last_full_sentence(cut) == "ديمو، الكتالوج فيه نباتات وبذور."
    assert service.last_full_sentence("نص بلا نهاية") == ""


def test_a_cut_reply_is_asked_for_once_more(monkeypatch):
    answers = iter(["عايز أستعرض كل الأق", "عايز أستعرض كل الأقسام؟ أقدر أوريك المتاح."])
    calls = []

    def fake_post(body, timeout):
        calls.append(body)
        return next(answers)

    monkeypatch.setattr(service, "_post", fake_post)
    reply = service._ask_model({"model": "x"}, 5)
    assert reply == "عايز أستعرض كل الأقسام؟ أقدر أوريك المتاح."
    assert len(calls) == 2


def test_a_reply_cut_twice_shows_only_whole_sentences(monkeypatch):
    monkeypatch.setattr(service, "_post", lambda body, timeout: "الكتالوج فيه نباتات. والباقي مش ظا")
    reply = service._ask_model({"model": "x"}, 5)
    assert reply == "الكتالوج فيه نباتات."


def test_a_reply_with_no_whole_sentence_falls_back(monkeypatch):
    monkeypatch.setattr(service, "_post", lambda body, timeout: "الكتالوج فيه نبا")
    assert service._ask_model({"model": "x"}, 5) is None


def test_an_unreachable_model_still_returns_none(monkeypatch):
    monkeypatch.setattr(service, "_post", lambda body, timeout: None)
    assert service._ask_model({"model": "x"}, 5) is None
