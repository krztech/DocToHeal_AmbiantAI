"""Unit tests for the post-edit safety checks. No GPU, models or Ollama needed.

    python test_post_edit.py          (or: pytest test_post_edit.py)

The cases live in test_dialogues.py (NEGATION_CASES, NUMBER_CASES).
"""
import os
from collections import Counter

import post_edit as pe

HERE = os.path.dirname(os.path.abspath(__file__))


def _cases():
    ns = {"Counter": Counter, "MAX_DIALOGUES": None}          # names test_dialogues.py expects
    with open(os.path.join(HERE, "test_dialogues.py"), encoding="utf-8") as fh:
        exec(fh.read(), ns)
    return ns["NEGATION_CASES"], ns["NUMBER_CASES"]


NEGATION_CASES, NUMBER_CASES = _cases()


def test_negation_parity():
    bad = [(n, lang, src, lit, edit, want) for n, lang, src, lit, edit, want in NEGATION_CASES
           if pe.verify_negation_parity(src, lit, edit, lang) != want]
    assert not bad, "\n".join(f"{b[0]}: expected accepted={b[5]}" for b in bad)


def test_dropped_and_invented_are_both_rejected():
    assert not pe.verify_negation_parity("வாந்தி இல்ல", "No vomiting.", "Vomiting.", "ta")          # dropped
    assert not pe.verify_negation_parity("காய்ச்சல் இருக்கு", "I have fever.", "I have no fever.", "ta")  # invented


def test_numbers():
    for lit, edit, want in NUMBER_CASES:
        assert pe.numbers_preserved(lit, edit) == want, (lit, edit)


def test_lost_negation_in_the_translation_itself_is_flagged():
    assert pe.negation_review("வாந்தி இல்ல", "Vomiting.", "ta")
    assert not pe.negation_review("வாந்தி இல்ல", "No vomiting.", "ta")
    assert not pe.negation_review("தண்ணீர் வேண்டும்", "Needs water.", "ta")      # வேண்டும் is affirmative
    assert not pe.negation_review("बुखार नहीं है", "Fever.", "hi")               # only Tamil roots are known


def test_length_guard():
    assert pe.sane_length("Mild cough, no vomiting.", "She has a mild cough and no vomiting.")
    assert not pe.sane_length("Mild cough, no vomiting.", "")
    assert not pe.sane_length("Mild cough and no vomiting at all.", "Cough.")
    assert not pe.sane_length("Fever.", "Fever " + "and chills " * 10)


def test_only_reviewed_exact_glossary_entries_reach_the_prompt():
    terms = [{"english": "headache", "matched": "தலைவலி", "exact": True, "reviewed": False},
             {"english": "fever", "matched": "காய்ச்சல்", "exact": True, "reviewed": True},
             {"english": "cough", "matched": "இருமல", "exact": False, "reviewed": True}]
    out = pe.reviewed_glossary(terms)
    assert "fever" in out and "headache" not in out and "cough" not in out
    assert pe.reviewed_glossary([]) == "(none)"


def test_llm_line_cleaning():
    assert pe.clean_llm_line('Corrected English Text: "No vomiting."') == "No vomiting."
    assert pe.clean_llm_line("No vomiting.\nNote: I kept it.") == ""          # several lines -> reject


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok  ", name)
    print(f"{len(NEGATION_CASES)} negation cases, {len(NUMBER_CASES)} number cases passed")
