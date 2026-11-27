"""
Who is in the room, and which words belong in THIS patient's record.

A clinic consultation is not always two people. Three cases have to be told apart, because they are
documented differently:

  Patient    the person being seen. Everything they say belongs in the note.
  Companion  a parent, spouse or attendant who is there for the whole consultation and answers for
             the patient ("the baby has had fever for two days"). Their words belong in the note too.
  Third party someone who walks in mid-consultation to ask the doctor something of their own -- a
             previous patient checking a dose, a relative collecting a report. Their question and the
             doctor's answer are about a DIFFERENT person, so they must be kept out of this patient's
             history, assessment and prescription. They are reported separately instead.

The third one is the dangerous case: left unlabelled, a walk-in's "doctor, should I take this before
food?" and the doctor's reply end up in this patient's plan.

How a third party is told apart from a companion, from diarization timings alone:
  late    the consultation was already under way when they first spoke - the patient had taken at
          least two turns, or at least `late_onset` seconds had passed since the patient started;
  brief   they take only a small share of the non-doctor speech, or only a few seconds in total;
  bounded their whole contribution sits in one short window, after which the consultation resumes.
A companion normally fails "late" (they are there from the first question) or "brief" (they do most
of the talking, because the patient is a child or is too unwell to answer).

The doctor's replies inside that window are marked as part of the aside too, with the same test the
ear uses: everything the doctor says between the walk-in's first word and shortly after their last,
with no word from the patient in between, is an answer to the walk-in.

Known failure mode: a companion who says one short thing late in the consultation looks exactly like
a walk-in in the timings, and content is not a reliable way to tell them apart. That is why an aside
is REPORTED and never deleted - the transcript marks it inline, `interruptions()` lists it in full,
and the doctor can move it back. Treat the split as a suggestion to check, not a fact.
"""

DEFAULTS = dict(
    late_onset=15.0,      # seconds after the patient started; or two patient turns, whichever first
    min_patient_turns=2,  # ... the patient had already taken this many turns
    max_share=0.30,       # a third party takes at most this share of all non-doctor speech ...
    brief_speech=25.0,    # ... or is simply this short: one question and a thank-you
    max_speech=60.0,      # hard ceiling: anyone talking longer than this is not "passing through"
    max_window=0.40,      # their turns span at most this fraction of the consultation
    answer_tail=20.0,     # doctor speech up to this long after the aside still belongs to it
)


def stats(segs):
    out = {}
    for s in segs:
        d = out.setdefault(s["spk"], {"first": s["start"], "last": s["end"], "speech": 0.0, "turns": 0})
        d["first"] = min(d["first"], s["start"])
        d["last"] = max(d["last"], s["end"])
        d["speech"] += max(0.0, s["end"] - s["start"])
        d["turns"] += 1
    return out


def _order(segs):
    seen = []
    for s in sorted(segs, key=lambda x: x["start"]):
        if s["spk"] not in seen:
            seen.append(s["spk"])
    return seen


def assign_roles(segs, doctor="first", **kw):
    """Give every segment a `role`, and mark third-party asides. Returns {speaker: role}."""
    cfg = {**DEFAULTS, **{k: v for k, v in kw.items() if v is not None}}
    if not segs:
        return {}
    order = _order(segs)
    if doctor == "none":          # the enrolled doctor's voice was compared and is not in this recording
        doc, roles = None, {}
    else:
        doc = order[0] if doctor == "first" else order[int(doctor) % len(order)]
        roles = {doc: "Doctor"}
    others = [s for s in order if s != doc]
    st = stats(segs)

    if others:
        # the patient is whoever does the most non-doctor talking, not merely whoever speaks first
        patient = max(others, key=lambda s: (st[s]["speech"], -st[s]["first"]))
        roles[patient] = "Patient"
        span = max(s["end"] for s in segs) - min(s["start"] for s in segs)
        non_doc = sum(st[s]["speech"] for s in others) or 1.0
        pat_first = st[patient]["first"]
        n_third, n_comp = 0, 0
        for spk in others:
            if spk == patient:
                continue
            d = st[spk]
            before = sum(1 for x in segs if x["spk"] == patient and x["start"] < d["first"])
            late = (d["first"] >= pat_first + cfg["late_onset"]
                    or before >= cfg["min_patient_turns"])
            brief = d["speech"] <= cfg["max_speech"] and (
                d["speech"] <= cfg["max_share"] * non_doc or d["speech"] <= cfg["brief_speech"])
            window = (d["last"] - d["first"]) <= cfg["max_window"] * span
            resumed = any(x["spk"] == patient and x["start"] >= d["last"] for x in segs)
            if late and brief and (window or resumed):
                n_third += 1
                roles[spk] = f"Third party {n_third}" if n_third > 1 or len(others) > 2 else "Third party"
            else:
                n_comp += 1
                roles[spk] = f"Companion {n_comp}" if n_comp > 1 else "Companion"

    for s in segs:
        s["role"] = roles[s["spk"]]
    mark_asides(segs, roles, cfg["answer_tail"])
    return roles


def mark_asides(segs, roles, answer_tail=DEFAULTS["answer_tail"]):
    """Set s["aside"] = 1, 2, ... on a third party's turns and on the doctor's replies to them."""
    for s in segs:
        s["aside"] = None
    third = [spk for spk in roles if roles[spk].startswith("Third party")]
    if not third:
        return
    in_order = sorted(third, key=lambda spk: min(s["start"] for s in segs if s["spk"] == spk))
    ordered = sorted(segs, key=lambda s: s["start"])
    for n, spk in enumerate(in_order, 1):
        own = [s for s in segs if s["spk"] == spk]
        a, b = min(s["start"] for s in own), max(s["end"] for s in own)
        for s in own:
            s["aside"] = n
        for s in ordered:                       # the doctor's answer to the walk-in
            if roles.get(s["spk"]) != "Doctor" or s.get("aside") or s["start"] < a:
                continue
            if s["start"] > b + answer_tail:
                break
            if any(roles.get(o["spk"]) in ("Patient",) or str(roles.get(o["spk"], "")).startswith("Companion")
                   for o in ordered if a <= o["start"] < s["start"]):
                break                           # the consultation resumed, so this is not the aside
            s["aside"] = n


def interruptions(segs):
    """-> [{"id", "speaker", "start", "end", "lines"}] for every aside found, for the report."""
    out = {}
    for s in sorted(segs, key=lambda x: x["start"]):
        n = s.get("aside")
        if not n or not s.get("text"):
            continue
        d = out.setdefault(n, {"id": n, "start": s["start"], "end": s["end"], "lines": [],
                               "speakers": []})
        d["end"] = max(d["end"], s["end"])
        d["lines"].append({"role": s.get("role"), "start": s["start"],
                           "text": s.get("text", ""), "english": s.get("english") or s.get("text", "")})
        if s.get("role") not in d["speakers"]:
            d["speakers"].append(s.get("role"))
    return [out[k] for k in sorted(out)]
