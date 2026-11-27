// Node client for the DoctoHeal scribe API (Node 18+; uses built-in fetch, FormData, Blob).
// Use it from your BACKEND only, so the API key never reaches a browser.
//   SCRIBE_URL      default http://127.0.0.1:4011
//   SCRIBE_API_KEY  the same secret the scribe API was started with
const fs = require("fs");
const path = require("path");

const BASE = process.env.SCRIBE_URL || "http://127.0.0.1:4011";
const KEY = process.env.SCRIBE_API_KEY;
if (!KEY) throw new Error("Set SCRIBE_API_KEY (same value as the scribe API).");

async function call(method, url, body) {
  const r = await fetch(BASE + url, { method, headers: { "X-API-Key": KEY }, body,
    signal: AbortSignal.timeout(Number(process.env.SCRIBE_TIMEOUT_S || 60) * 1000) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.detail || r.statusText), { status: r.status });
  return data;
}

// Upload audio. `consent` must be true (your app collects and stores the patient's consent).
// patientRef is an opaque id from your system: no names or phone numbers.
// speakers = 0 lets diarization find 2 to 5 voices, which is what allows a third person walking in
// mid-consultation to be detected. Pinning a number hides them.
async function createConsultation(filePath, { patientRef, consent, languages = "en,ta", engine = "indic",
  notes = true, assist = false, doctor = "first", speakers = 0, filename,
  doctorRef, translate = true, postEdit = false, testStore = false, testConsent = false } = {}) {
  const form = new FormData();
  // The API checks the file extension, so pass a real filename (multer uploads have none).
  form.append("audio", new Blob([await fs.promises.readFile(filePath)]), filename || path.basename(filePath));
  form.append("consent", String(Boolean(consent)));
  form.append("patient_ref", patientRef);
  form.append("languages", languages);
  form.append("engine", engine);
  form.append("notes", String(notes));
  form.append("assist", String(assist));
  form.append("doctor", doctor);
  form.append("speakers", String(speakers));
  form.append("translate", String(translate));
  form.append("post_edit", String(postEdit));
  form.append("test_store", String(testStore));      // keep a test copy; needs testConsent = true
  form.append("test_consent", String(testConsent));
  if (doctorRef) form.append("doctor_ref", doctorRef);
  return call("POST", "/v1/consultations", form);
}

const getConsultation = (id) => call("GET", `/v1/consultations/${id}`);

async function waitForResult(id, { intervalMs = 4000, timeoutMs = 15 * 60 * 1000 } = {}) {
  const t0 = Date.now();
  for (;;) {
    const job = await getConsultation(id);
    if (job.status === "done" || job.status === "failed") return job;
    if (Date.now() - t0 > timeoutMs) throw new Error("Timed out waiting for the consultation.");
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

// Save the note the doctor approved (kept next to the AI draft for audit).
const approve = (id, approvedBy, finalNote) =>
  call("PUT", `/v1/consultations/${id}/approval`, new URLSearchParams({ approved_by: approvedBy, final_note: finalNote }));

// Erase everything for this consultation (consent withdrawal). A kept test copy stays unless eraseTestRecording is true.
const remove = (id, { eraseTestRecording = false } = {}) =>
  call("DELETE", `/v1/consultations/${id}?erase_test_recording=${eraseTestRecording}`);

module.exports = { createConsultation, getConsultation, waitForResult, approve, remove };

// Quick test:  node scribe_client.js consult.wav
if (require.main === module) {
  (async () => {
    const { id } = await createConsultation(process.argv[2], { patientRef: "demo-001", consent: true });
    console.log("job", id);
    const job = await waitForResult(id, { intervalMs: 2000 });
    console.log(job.status, job.error || "");
    if (job.result) {
      console.log(job.result.transcript_english, "\n---\n", job.result.draft_note);
      // Not part of this patient's record: show it to the doctor separately.
      if (job.result.interruptions?.length) console.log("\n--- interruptions ---\n", job.result.interruptions_report);
    }
  })().catch((e) => { console.error(e.message); process.exit(1); });
}
