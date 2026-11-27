"""Example client and CLI.   python client_example.py consult.wav [--doctor-ref dr_...] [--test-store] [--post-edit]
Environment: SCRIBE_API_KEY (required) and SCRIBE_URL (default http://127.0.0.1:4011), the same names as scribe_client.js.
Import it as a module (create / wait / approve / remove) from your backend; never ship the key to a browser."""
import argparse
import os
import sys
import time

import requests

URL = os.environ.get("SCRIBE_URL", "http://127.0.0.1:4011")
TIMEOUT = float(os.environ.get("SCRIBE_TIMEOUT_S", "60"))          # per request; a result can take minutes, so poll


def _headers():
    key = os.environ.get("SCRIBE_API_KEY")
    if not key:
        raise SystemExit("Set SCRIBE_API_KEY (the same value the scribe API was started with).")
    return {"X-API-Key": key}


def _check(r):
    if not r.ok:
        try:
            detail = r.json().get("detail", r.text)
        except ValueError:
            detail = r.text
        raise RuntimeError(f"{r.status_code}: {detail}")
    return r


def create(path, patient_ref, consent, languages="en,ta", engine="indic", notes=True, assist=False, doctor="first",
           doctor_ref=None, speakers=0, translate=True, post_edit=False, test_store=False, test_consent=False):
    """Upload a recording. `consent` must be True. test_store keeps a copy for testing and needs test_consent=True."""
    data = {"consent": str(bool(consent)).lower(), "patient_ref": patient_ref, "languages": languages, "engine": engine,
            "notes": str(notes).lower(), "assist": str(assist).lower(), "doctor": doctor, "speakers": str(speakers),
            "translate": str(translate).lower(), "post_edit": str(post_edit).lower(),
            "test_store": str(test_store).lower(), "test_consent": str(test_consent).lower()}
    if doctor_ref:
        data["doctor_ref"] = doctor_ref
    with open(path, "rb") as fh:
        r = requests.post(f"{URL}/v1/consultations", headers=_headers(), data=data, timeout=TIMEOUT,
                          files={"audio": (os.path.basename(path), fh)})
    return _check(r).json()["id"]


def get(job_id):
    return _check(requests.get(f"{URL}/v1/consultations/{job_id}", headers=_headers(), timeout=TIMEOUT)).json()


def wait(job_id, interval_s=4, timeout_s=15 * 60):
    t0 = time.time()
    while True:
        job = get(job_id)
        if job["status"] in ("done", "failed"):
            return job
        if time.time() - t0 > timeout_s:
            raise TimeoutError("Timed out waiting for the consultation.")
        time.sleep(interval_s)


def approve(job_id, approved_by, final_note):
    """approved_by must equal the doctor_ref the consultation was recorded for, when it had one."""
    return _check(requests.put(f"{URL}/v1/consultations/{job_id}/approval", headers=_headers(), timeout=TIMEOUT,
                               data={"approved_by": approved_by, "final_note": final_note})).json()


def remove(job_id, erase_test_recording=False):
    """Erase everything for the consultation. The test copy is kept unless erase_test_recording=True."""
    return _check(requests.delete(f"{URL}/v1/consultations/{job_id}", headers=_headers(), timeout=TIMEOUT,
                                  params={"erase_test_recording": str(erase_test_recording).lower()})).json()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--patient-ref", default="demo-001")
    ap.add_argument("--languages", default="en,ta")
    ap.add_argument("--doctor-ref")
    ap.add_argument("--post-edit", action="store_true")
    ap.add_argument("--test-store", action="store_true", help="keep a test copy (also sends test_consent=true)")
    a = ap.parse_args()
    job_id = create(a.audio, a.patient_ref, True, a.languages, doctor_ref=a.doctor_ref, post_edit=a.post_edit,
                    test_store=a.test_store, test_consent=a.test_store)
    print("job", job_id)
    job = wait(job_id)
    if job["status"] == "failed":
        sys.exit("failed: " + str(job["error"]))
    res = job["result"]
    print(res["transcript"], "\n\n--- English ---\n", res["transcript_english"],
          f"\n\n--- Draft note ({res['draft_note_status']}) ---\n", res["draft_note"])
    if res.get("interruptions"):          # a different person: not in the note above; show it to the doctor separately
        print("\n--- Interruptions (a different person) ---\n", res["interruptions_report"])
    print("warnings:", res["warnings"])
