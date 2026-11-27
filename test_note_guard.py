"""When the draft note must NOT be given to the doctor, and when it is shown with highlights only."""
import note_guard as ng

GREETING_ONLY = ("[00:00] Doctor: Good morning. Please sit down and tell me what has been troubling you. I will ask a "
                 "few questions about your symptoms, how long they have lasted, and whether you take any regular medicine.")

FABRICATED = """**Draft Consultation Note**
1. **Chief Complaint:**
   - Patient: "I have been feeling unwell for the past few days."
2. **History:**
   - Companion: "He has a history of asthma, but no other significant medical history."
6. **Medicines:**
   | Paracetamol   | 500 mg | QID | 3 days  | Take with food       |
   | Cough Syrup  | 10 ml | TID | 3 days  | Follow label         |
"""

CONSULT = ("[00:00] Patient: I have severe stomach pain since last night, only on the left side, for three days.\n"
           "[00:08] Doctor: Okay, let's take a test and a scan. Take paracetamol five hundred milligram after food.\n"
           "[00:16] Patient: Okay doctor.")
GOOD_NOTE = ("**Draft Consultation Note**\n1. Chief Complaint:\n   - Severe stomach pain on the left side for 3 days.\n"
             "5. Plan:\n   - Doctor suggested a test and a scan.\n6. Medicines:\n   - Paracetamol 500 mg after food.")


def test_a_doctor_greeting_is_too_short_for_a_note():
    """Regression: this exact recording once produced a note with fever, asthma and a medicine table."""
    assert not ng.enough_to_draft(GREETING_ONLY)
    assert ng.transcript_words(GREETING_ONLY) < ng.MIN_WORDS


def test_a_conversation_where_everyone_is_labelled_doctor_still_gets_a_note():
    """Regression: 665e7c01 had 125 words but all under Doctor, so the old patient-word rule refused a note."""
    lumped = "\n".join(f"[00:{i:02d}] Doctor: " + "some words about the problem and the treatment plan " * 2 for i in range(6))
    assert ng.enough_to_draft(lumped)


def test_the_fabricated_note_is_withheld():
    assert ng.invented_dose(FABRICATED, GREETING_ONLY) and ng.invented_role(FABRICATED, GREETING_ONLY)
    assert ng.should_withhold(FABRICATED, GREETING_ONLY)


def test_a_dose_the_doctor_said_in_words_is_supported():
    """'five hundred milligram' in the transcript supports '500 mg' in the note; '3 days' is supported by 'three days'."""
    assert not ng.invented_dose(GOOD_NOTE, CONSULT)
    assert not ng.should_withhold(GOOD_NOTE, CONSULT)
    assert ng.check(GOOD_NOTE, CONSULT) == []


def test_paraphrase_alone_never_withholds_a_note():
    """Regression: 6 of 10 real notes were withheld because 4 or more lines used words not in the transcript."""
    paraphrased = GOOD_NOTE + "\n   - The individual described discomfort exacerbating overnight.\n   - Examination deferred pending diagnostics."
    assert not ng.should_withhold(paraphrased, CONSULT)
    assert len(ng.check(paraphrased, CONSULT)) >= 1          # still highlighted for the doctor


def test_a_quote_from_a_speaker_who_never_spoke_is_detected():
    note = '- Patient: "Severe pain on the left side."\n- Companion: "He has asthma."'
    assert ng.invented_role(note, CONSULT)
    assert not ng.invented_role('- Patient: "Severe pain."\n- Doctor: "A test."', CONSULT)


def test_a_dose_nobody_said_is_detected():
    assert ng.invented_dose("- Paracetamol 650 mg twice daily", CONSULT)
    assert not ng.invented_dose("- Paracetamol 500 mg after food", CONSULT)
