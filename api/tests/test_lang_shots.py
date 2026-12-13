import json
from pathlib import Path

from app import explain
from app.explain import LANG_NAME, style_note

SHOTS = json.loads((Path(explain.__file__).parent / "shots_lang.json").read_text(encoding="utf-8"))


def test_shots_cover_the_seven_translated_languages():
    assert set(SHOTS) == set(LANG_NAME) - {"en"}
    for lang, v in SHOTS.items():
        assert len(v["explain"]) > 200 and len(v["ask"]) > 50, lang
        assert not any(ch in v["ask"] + v["explain"] for ch in "०१२३४५६७८९০১২৩৪৫৬৭৮৯"), lang  # digits are 0-9


def test_style_note_marks_numbers_as_not_facts():
    assert style_note("en", "ask") == ""
    note = style_note("hi", "ask")
    assert "STYLE EXAMPLE in Hindi" in note and "not a fact about this one" in note


def test_rewrite_and_ask_prompts_carry_the_example(monkeypatch):
    seen = []
    monkeypatch.setattr(explain.llm, "complete", lambda ins, payload, **k: seen.append(ins))
    from app.extract import extract_from_text
    n = extract_from_text("Form GST ASMT-10\nGSTIN: 04LAUPP9256L1ZI\n", use_model=False)
    explain._llm_rewrite(n, explain.template_en(n), "ta")
    from app import ask
    ask._model_answer(n, "When must I reply?", "ta")
    assert len(seen) == 2 and all("STYLE EXAMPLE in Tamil" in s for s in seen)
    seen.clear()
    explain._llm_rewrite(n, explain.template_en(n), "en")
    assert "STYLE EXAMPLE" not in seen[0]
