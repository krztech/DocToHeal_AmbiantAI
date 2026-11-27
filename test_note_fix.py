"""The note repair: a medicine may not be renamed, moved to current, or kept in an eat list; a negation may not flip."""
import note_fix as nf

SEGS = [
    dict(start=1, end=8, role="Patient",
         english="For the palpitations I bought Atenolol twenty five at the shop and took it for one week. "
                 "For hair fall I take Biotin one daily for two months. I drank a seaweed kelp supplement for three weeks."),
    dict(start=9, end=15, role="Doctor",
         english="Stop the Atenolol. Biotin stop. Seaweed kelp stop both."),
    dict(start=16, end=26, role="Doctor",
         english="Carbimazole 15 mg two times daily after food. After 4 to 6 weeks we will check the blood tests. "
                 "You may need the medicine for a total of 12 to 18 months."),
    dict(start=27, end=33, role="Doctor",
         english="Propranolol 20 mg three times daily after food."),
    dict(start=34, end=40, role="Doctor",
         english="If you are pregnant, switch to Propylthiouracil; it is safe in pregnancy."),
    dict(start=41, end=45, role="Doctor", english="It is not cancer."),
]

NOTE = """Chief complaint
Weight loss, palpitations

Assessment
Cancer can be controlled with drugs.

Plan and advice
Eat enough calories, protein, eggs, milk, seaweed/kelp supplement. Start Carbimazole 50 mg twice daily.

Medicines
- Carbamazepine 50 mg twice a day
- Atenolol (current)
- Biotin (current)

Unclear in transcript
"carbamazepine fifty"
"""


def _by_key(meds):
    return {m["key"]: m for m in meds}


def test_medicines_are_rebuilt_from_the_transcript():
    r = nf.apply(NOTE, "", SEGS)
    meds = _by_key(r["medicines"])
    assert meds["carbimazole"]["dose"] == "15mg" and meds["carbimazole"]["status"] == "prescribed"
    assert meds["carbimazole"]["total"] == "12 to 18 months"
    assert meds["propranolol"]["dose"] == "20mg"
    assert meds["atenolol"]["status"] == "stopped"
    assert meds["biotin"]["status"] == "stopped"
    assert meds["kelp"]["status"] == "stopped"
    assert meds["propylthiouracil"]["status"] == "conditional"


def test_the_stopped_medicines_are_not_current_and_not_in_an_eat_list():
    note = nf.apply(NOTE, "", SEGS)["note"]
    med = nf._section(note, "Medicines")
    block = note[med[1]:med[2]]
    assert "Stopped / do not take" in block
    assert "Atenolol" in block.split("Stopped / do not take")[1]
    plan = nf._section(note, "Plan and advice")
    plan_text = note[plan[1]:plan[2]]
    assert "seaweed" not in plan_text.lower()
    assert "Eat enough calories" in plan_text


def test_the_drug_name_and_dose_in_the_prose_are_corrected_but_the_quote_is_kept():
    note = nf.apply(NOTE, "", SEGS)["note"]
    assert "Carbimazole 15mg" in note
    assert "Carbamazepine 50 mg" not in note
    assert '"carbamazepine fifty"' in note               # verbatim quote under "Unclear" is not rewritten


def test_cancer_is_never_asserted():
    note = nf.apply(NOTE, "", SEGS)["note"]
    assert "Not cancer." in note
    assert "Cancer can be controlled" not in note
    assert nf.audit(note, nf.extract_medicines("", SEGS))["cancer_asserted"] is False


def test_a_clean_fill_does_nothing_when_the_note_has_no_medicines_section():
    out = nf.apply("Chief complaint\nHeadache for 2 days.\n", "", SEGS)
    assert out["note"].startswith("Chief complaint")
    assert out["flags"]["ok"] is True


def test_a_prescription_is_not_downgraded_when_diarization_says_patient():
    # The old flow labels almost every turn Patient; a dose + frequency with no past tense is still a prescription.
    segs = [dict(start=1, end=9, role="Patient",
                 english="Carbimazole 15 mg two times daily after food. Propranolol 20 mg three times daily.")]
    meds = _by_key(nf.extract_medicines("", segs))
    assert meds["carbimazole"]["status"] == "prescribed"
    assert meds["carbimazole"]["verify"] is True
    assert meds["propranolol"]["status"] == "prescribed"


def test_applying_the_repair_twice_changes_nothing():
    once = nf.apply(NOTE, "", SEGS)["note"]
    assert nf.apply(once, "", SEGS)["note"] == once
    assert "/seaweed" not in once                      # the canonical phrase is never doubled
    assert "supplement supplement" not in once


def test_the_audit_sees_a_stopped_medicine_inside_a_positive_clause():
    meds = nf.extract_medicines("", SEGS)
    bad = ("Plan and advice\nEat enough calories, protein, eggs, milk, seaweed/kelp supplement. "
           "Avoid high iodine drugs, biotin.\n")
    assert nf.audit(bad, meds)["stop_in_plan"] == ["Seaweed / kelp supplement"]


def test_iodine_is_not_recommended_when_the_kelp_supplement_is_stopped():
    segs = SEGS
    note = ("Plan and advice\nEat enough calories, protein, eggs, milk, iodine, no overdoses. "
            "Avoid high iodine drugs.\n\nMedicines\n- Atenolol (current)\n")
    out = nf.apply(note, "", segs)
    plan = nf._section(out["note"], "Plan and advice")
    text = out["note"][plan[1]:plan[2]]
    assert "milk, no overdoses" in text and "milk, iodine" not in text
    assert "Avoid high iodine drugs" in text              # the avoid line is untouched


def test_a_run_on_line_does_not_shield_a_later_cancer_clause():
    note = "History\nNo asthma, no diabetes, cancer that can be controlled with drugs.\n"
    assert nf.audit(note, [])["cancer_asserted"] is True         # a negation elsewhere on the line is not enough
    out = nf.apply(note, "", SEGS)["note"]
    assert "cancer that can be controlled" not in out
    assert "Not cancer." in out
    assert "No asthma" in out                                    # the rest of the line is kept
    assert nf.audit(out, [])["cancer_asserted"] is False


def test_the_cancer_fix_does_not_restyle_the_rest_of_the_line():
    note = ("History\nNo asthma, no diabetes, cancer that can be controlled with drugs. "
            "BP normal, sugar normal, weight 52 kg.\n")
    out = nf.apply(note, "", SEGS)["note"]
    assert "BP normal, sugar normal, weight 52 kg." in out      # commas outside the cancer clause stay commas


def test_a_cancer_quote_under_unclear_is_neither_rewritten_nor_audited():
    note = ('Chief complaint\nWeight loss\n\nAssessment\nNo cancer.\n\n'
            'Unclear in transcript\n"cancer that can be controlled with drugs"\n')
    out = nf.apply(note, "", SEGS)["note"]
    assert '"cancer that can be controlled with drugs"' in out   # verbatim ASR quote
    assert nf.audit(out, [])["cancer_asserted"] is False


def test_the_plan_section_keeps_the_line_before_the_next_heading():
    note = NOTE.replace("Plan and advice\n", "Plan and advice\n").replace("\n\nMedicines", "\nMedicines")
    out = nf.apply(note, "", SEGS)["note"]
    assert nf._section(out, "Medicines") is not None
    assert "Medicines" in out and "\nMedicines" in out
