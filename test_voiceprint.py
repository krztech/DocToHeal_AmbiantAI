"""Doctor voice matching: which diarized speaker is the doctor, and when may clusters be folded together."""
import numpy as np

import voiceprint as vp

SR = vp.SR


def _fake(monkeypatch_vecs, per_speaker_seconds):
    """Audio where speaker k's segments are filled with the constant k+1, so a fake embedder can tell them apart."""
    audio, segs, t = [], [], 0.0
    for k, (spk, secs) in enumerate(per_speaker_seconds.items()):
        n = int(secs * SR)
        audio.append(np.full(n, float(k + 1), np.float32))
        segs.append({"start": t, "end": t + secs, "spk": spk})
        t += secs
    return np.concatenate(audio), segs


def _run(vecs, secs, thr=0.45):
    keys = list(secs)
    real = vp.speaker_embedding
    vp.speaker_embedding = lambda wave, token=None: vecs[keys[int(round(float(wave[0]))) - 1]]
    try:
        audio, segs = _fake(vecs, secs)
        return vp.match_speakers(audio, segs, np.array([1.0, 0.0, 0.0]), thr)
    finally:
        vp.speaker_embedding = real


DOC = np.array([0.722, np.sqrt(1 - 0.722 ** 2), 0.0])
PATIENT_LIKE_DOCTOR = np.array([0.531, 0.5, np.sqrt(1 - 0.531 ** 2 - 0.25)])      # cos with DOC about 0.73


def test_similar_sounding_patient_with_real_speech_is_not_folded_into_the_doctor():
    """Regression: a real job (doctor 0.72, patient 0.53) ended with one speaker and every line under Doctor."""
    r = _run({"A": DOC, "B": PATIENT_LIKE_DOCTOR}, {"A": 30.0, "B": 30.0})
    assert r["speaker"] == "A" and r["same"] == []


def test_small_fragment_of_the_doctor_is_still_folded_in():
    r = _run({"A": DOC, "B": PATIENT_LIKE_DOCTOR}, {"A": 40.0, "B": 4.0})
    assert r["speaker"] == "A" and r["same"] == ["B"]


def test_near_identical_cluster_is_folded_even_when_long():
    twin = DOC + np.array([0.0, 0.02, 0.0])
    twin = twin / np.linalg.norm(twin)
    r = _run({"A": DOC, "B": twin}, {"A": 30.0, "B": 30.0})
    assert r["same"] == ["B"]


def test_a_different_person_is_never_the_doctor():
    other = np.array([0.1, 0.1, np.sqrt(1 - 0.02)])
    r = _run({"A": other, "B": other}, {"A": 20.0, "B": 20.0})
    assert r["speaker"] is None
