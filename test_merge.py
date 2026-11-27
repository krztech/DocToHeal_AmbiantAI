"""Speaker merging must never turn a two-person consultation into one speaker."""
import numpy as np

import scribe_core as sc


def _turns(labels_and_seconds):
    t, raw = 0.0, []
    for lab, secs in labels_and_seconds:
        raw.append((t, t + secs, lab))
        t += secs
    return raw


SIMILAR = np.array([[1.0, 0.0], [0.8, 0.6]])      # two clusters, cosine similarity 0.8 (similar voices)


def test_two_similar_sounding_speakers_stay_two():
    """Regression: a real doctor/patient recording (centroids 0.5+ alike) came back as ONE speaker."""
    raw = _turns([("A", 30), ("B", 30)])
    out = sc._merge_same_voice(raw, ["A", "B"], SIMILAR, 0.5, floor=2)
    assert {x[2] for x in out} == {"A", "B"}


def test_a_split_third_cluster_is_still_merged_down_to_two():
    emb = np.array([[1.0, 0.0], [0.0, 1.0], [0.98, 0.2]])      # C is another piece of A
    raw = _turns([("A", 20), ("B", 30), ("C", 6)])
    out = sc._merge_same_voice(raw, ["A", "B", "C"], emb, 0.5, floor=2)
    assert len({x[2] for x in out}) == 2


def test_one_speaker_is_allowed_only_when_the_floor_says_so():
    raw = _turns([("A", 30), ("B", 30)])
    assert len({x[2] for x in sc._merge_same_voice(raw, ["A", "B"], SIMILAR, 0.5, floor=1)}) == 1


def test_one_person_split_in_two_is_merged_even_below_the_floor():
    """A doctor-only recording forced into 2 speakers must come back as 1: otherwise the fake 'patient' gets words."""
    same_voice = np.array([[1.0, 0.0], [0.99, 0.14]])           # cosine similarity about 0.99
    out = sc._merge_same_voice(_turns([("A", 20), ("B", 15)]), ["A", "B"], same_voice, 0.5, floor=2)
    assert len({x[2] for x in out}) == 1
