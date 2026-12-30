export const API = "http://127.0.0.1:8010";
export const SAMPLE = "repoguardian-sample/parcel-tracker";

/** Analyzes the synthetic repository once, so that every test starts with data. */
export default async function setup() {
  const started = (await fetch(`${API}/api/v5/repositories/analyze`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ repository: SAMPLE }) }).then((response) => response.json())) as { job_id: string };
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const job = (await fetch(`${API}/api/v5/jobs/${started.job_id}`).then((response) => response.json())) as { status: string; error?: string };
    if (job.status === "COMPLETED") return;
    if (job.status === "FAILED") throw new Error(job.error);
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("The sample analysis did not finish");
}
