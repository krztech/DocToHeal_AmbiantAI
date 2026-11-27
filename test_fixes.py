"""Regression tests for the clinical-text, evaluation and note-safety fixes (no models, no GPU).
Run:  python -m unittest test_fixes -v        (or:  python test_fixes.py)"""
import unittest

import code_mix
import note_guard as ng
import post_edit as pe


class Numbers(unittest.TestCase):
    def test_thousand_and_hundred(self):
        self.assertEqual(code_mix.numerize("one thousand two hundred mg"), "1200 mg")
        self.assertEqual(code_mix.numerize("two thousand five hundred mg"), "2500 mg")
        self.assertEqual(code_mix.numerize("one thousand"), "1000")
        self.assertEqual(code_mix.numerize("five hundred mg"), "500 mg")
        self.assertEqual(code_mix.numerize("one hundred and thirty by eighty"), "130 by 80")
        self.assertEqual(code_mix.numerize("two hundred thousand tablets"), "200000 tablets")

    def test_foreign_scripts_need_translation(self):
        for w in ("జ్వరం", "ಜ್ವರ", "പനി", "জ্বর", "તાવ", "ਬੁਖਾਰ", "ଜ୍ୱର", "بخار", "காய்ச்சல்", "बुखार"):
            self.assertTrue(code_mix.needs_translation(w), w)
        self.assertFalse(code_mix.needs_translation("fever 500 mg"))


class NoteGuard(unittest.TestCase):
    def test_bill_amount_does_not_support_a_dose(self):
        tr = "[00:01] Doctor: Your bill is 500 rupees.\n[00:05] Patient: ok"
        self.assertTrue(ng.invented_dose("Medicines: Paracetamol 500 mg", tr))

    def test_timestamp_does_not_support_a_dose(self):
        tr = "[00:50] Doctor: Take the tablet after food.\n[10:30] Patient: ok"
        self.assertTrue(ng.invented_dose("Paracetamol 50 mg", tr))
        self.assertTrue(ng.invented_dose("Paracetamol 30 mg", tr))

    def test_said_dose_is_supported_in_every_spelling(self):
        for said in ("Take 500 mg twice", "Take five hundred milligrams twice", "Take five hundred mg twice"):
            self.assertFalse(ng.invented_dose("Paracetamol 500 mg", f"[00:01] Doctor: {said}"), said)
        self.assertFalse(ng.invented_dose("Amoxicillin 1200 mg", "[00:01] Doctor: one thousand two hundred mg"))

    def test_other_number_is_still_withheld(self):
        self.assertTrue(ng.invented_dose("Paracetamol 650 mg", "[00:01] Doctor: take 500 mg"))


class PostEdit(unittest.TestCase):
    def test_1500_is_not_500(self):
        self.assertFalse(pe.numbers_preserved("take 500 mg", "take 1500 mg"))

    def test_swapped_doses_rejected(self):
        self.assertFalse(pe.numbers_preserved("Paracetamol 500 mg and Cetirizine 10 mg",
                                              "Paracetamol 10 mg and Cetirizine 500 mg"))
        self.assertFalse(pe.numbers_preserved("Paracetamol 500 mg, Cetirizine 10 mg",
                                              "Cetirizine 500 mg, Paracetamol 10 mg"))

    def test_unchanged_or_reworded_numbers_ok(self):
        self.assertTrue(pe.numbers_preserved("Paracetamol 500 mg twice a day", "Take Paracetamol 500 mg twice a day"))

    def test_reversed_meaning_rejected(self):
        self.assertFalse(pe.meaning_preserved("headache increased since morning", "headache decreased since morning"))
        self.assertFalse(pe.meaning_preserved("pain in the left arm", "pain in the right arm"))
        self.assertFalse(pe.meaning_preserved("take it before food", "take it after food"))
        self.assertTrue(pe.meaning_preserved("headache for two days", "I have had a headache for two days"))


class Eval(unittest.TestCase):
    def test_f1_is_zero_not_none(self):
        import eval_recordings as er
        self.assertEqual(er.prf(0, 3, 2)["f1"], 0.0)
        self.assertEqual(er.prf(0, 0, 2)["f1"], 0.0)
        self.assertEqual(er.prf(2, 0, 0)["f1"], 1.0)
        self.assertIsNone(er.prf(0, 0, 0)["f1"])

    def test_dose_is_whole_number(self):
        import eval_recordings as er
        self.assertEqual(er.drug_found({"name": "Metformin", "dose": "50 mg"}, "Metformin 500 mg"), (True, False))
        self.assertEqual(er.drug_found({"name": "Metformin", "dose": "500mg"}, "Metformin 500 mg"), (True, True))
        self.assertEqual(er.drug_found({"name": "Metformin", "dose": "500mg"}, "Metformin 1500 mg"), (True, False))

    def test_prediction_outside_reference_counts(self):
        import eval_recordings as er
        ref = [{"start": 0, "end": 5, "role": "Doctor"}]
        hyp = [{"start": 0, "end": 5, "role": "Doctor"}, {"start": 5, "end": 10, "role": "Doctor"}]
        r = er.role_scores(ref, hyp)
        self.assertGreater(r["extra"], 0)
        self.assertGreater(r["fp"], 0)
        self.assertLess(r["ok"] / r["tot"], 1.0)

    def test_empty_output_and_empty_reference(self):
        import eval_recordings as er
        r = er.error_rates(["one two three four"], [""])
        self.assertEqual(r["wer"], 1.0)                      # all deleted, no invented insertion
        self.assertEqual((r["dels"], r["ins"]), (4, 0))
        r = er.error_rates(["one two", ""], ["one two", "hallucinated words here"])
        self.assertEqual(r["ins"], 3)                        # text where nothing was said is counted
        self.assertIsNone(er.error_rates([""], [""]))

    def test_found_matches_whole_numbers(self):
        import eval_dialogues as ed
        self.assertFalse(ed.found(["50"], "take 500 mg"))
        self.assertFalse(ed.found(["500"], "take 1500 mg"))
        self.assertTrue(ed.found(["500"], "take 500 mg"))
        self.assertTrue(ed.found(["paracetamol"], "Paracetamol 500"))


class Assist(unittest.TestCase):
    def test_unverified_lines_are_tagged(self):
        import clinical_assist as ca
        hits = [{"text": "Paracetamol 500 mg every 6 hours for 3 days."}, {"text": "Rest and fluids."}]
        ans = ("3. Investigations: complete blood count [S2]\n"
               "4. Treatment: Paracetamol 650 mg every 6 hours [S1]\n"
               "4. Treatment: Paracetamol 500 mg every 6 hours [S1]\n"
               "4. Treatment: Azithromycin 500 mg once daily for three days\n"
               "4. Treatment: something cited wrongly [S9]\n")
        out, problems = ca.verify_answer(ans, hits)
        self.assertEqual(len(problems), 3)          # wrong dose, no citation, a citation that was not retrieved
        self.assertIn("'650 mg' is not in the cited excerpt", out)
        self.assertIn("no citation", out)
        self.assertIn("not retrieved", out)
        self.assertNotIn("Paracetamol 500 mg every 6 hours [S1]   [UNVERIFIED", out)


if __name__ == "__main__":
    unittest.main()
