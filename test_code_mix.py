"""Tests for number-word recovery in code_mix.py (pure Python, no models).

    python test_code_mix.py          (or: pytest test_code_mix.py)
"""
import code_mix as cm


def text_of(s):
    return cm.normalize(s)[0]


def test_six_hundred_and_fifty_in_both_asr_spellings():
    # The benchmark's ASR wrote fifty as பிப்டி (no ஃ) and the dose came out as "600 and பிப்டி mg".
    assert text_of("பாராசிட்டமால் சிக்ஸ் ஹண்ட்ரட் அண்ட் பிப்டி மில்லிகிராம்") == "Paracetamol 650 mg"
    assert text_of("பாராசிட்டமால் சிக்ஸ் ஹண்ட்ரட் அண்ட் ஃபிப்டி மில்லிகிராம்") == "Paracetamol 650 mg"


def test_existing_blood_pressure_conversion_still_works():
    assert text_of("ஒன் ஹண்ட்ரட் அண்ட் தேர்ட்டி பை எயிட்டி") == "130 by 80"


def test_an_unrecognised_last_part_of_a_number_is_flagged_not_silent():
    # Same sentence with a spelling nobody has listed: it must surface in `unresolved` for the doctor.
    text, _, unresolved = cm.normalize("பாராசிட்டமால் சிக்ஸ் ஹண்ட்ரட் அண்ட் பிப்டிடி மில்லிகிராம்")
    assert "பிப்டிடி" in unresolved, (text, unresolved)


def test_clean_numbers_are_not_flagged():
    assert cm.normalize("பாராசிட்டமால் சிக்ஸ் ஹண்ட்ரட் அண்ட் ஃபிப்டி மில்லிகிராம்")[2] == []
    assert cm.normalize("ஒன் ஹண்ட்ரட் அண்ட் தேர்ட்டி பை எயிட்டி")[2] == []


def test_latin_script_text_is_out_of_scope_and_left_alone():
    # code_mix repairs Indic-SCRIPT ASR output. Latin Hinglish ("teen din", "do tablets") never reaches it.
    s = "fever teen din se hai and do tablets daily"
    assert cm.normalize(s) == (s, [], [])




def test_left_side_is_not_turned_into_oily_food():
    """Regression: a skeleton collision once rewrote லெஃப்ட் (left) as "oily food" and the note repeated it."""
    out, fixes, _ = cm.recover("ஸ்டமக் பெயின் ஸோ லெஃப்ட் சைட் மட்டும் வலிக்குது")
    assert "left side" in out and "oily" not in out and "food" not in out


def test_one_spoken_word_never_becomes_a_phrase():
    out, fixes, unresolved = cm.recover("ஃபுட் சாப்பிட்டேன்")
    assert not any(" " in f["english"] for f in fixes)


def test_loanword_with_tamil_adverb_ending_is_still_recovered():
    out, _, _ = cm.recover("இவ்வளோ சிவியராக இல்லை டாக்டர்")
    assert "severe" in out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok  ", name)
