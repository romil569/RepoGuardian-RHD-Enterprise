/** SAMPLE DATA for the Gate 2 prototype. No repository, model or test run is behind it. */

export const REPOSITORY = "sample/parcel-tracker";
export const MODEL = "qwen3.5:9b";
export const TESTS_BEFORE = 41;

/** Commits per day for 84 invented days. The beam draws one beat for each day with commits. */
export const COMMITS = [2, 0, 1, 4, 3, 0, 0, 1, 5, 2, 0, 3, 0, 0, 4, 6, 1, 2, 0, 0, 0, 0, 2, 3, 7, 4, 0, 0, 1, 0, 2, 2, 5, 0, 0, 3, 8, 4, 1, 0, 0, 0, 2, 0, 1, 3, 2, 0, 0, 5, 4, 2, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2, 3, 1, 4, 0, 0, 0, 6, 9, 3, 2, 0, 0, 1, 2, 4, 3, 5, 0, 0, 2];

export type Stage = 0 | 1 | 2 | 3 | 4;
export const STAGES = ["Plan", "Failing test", "Fix", "Tests pass", "Commit"] as const;

export type Line = { kind: "same" | "add" | "cut"; text: string };
export type Sample = {
  id: string;
  title: string;
  priority: "Critical" | "High" | "Medium" | "Low";
  decision: "Can be fixed" | "Needs information" | "Possible duplicate" | "Already in a pull request" | "Needs your decision";
  reason: string;
  fix?: { docs?: boolean; file: string; line: number; cause: string; change: string; risk: string; testFile?: string; test?: string[]; failure?: string[]; diff: Line[]; message: string; branch: string; commit: string };
};

export const FINDINGS: Sample[] = [
  {
    id: "ISSUE-21", title: "Tracking page crashes when a parcel has no delivery date", priority: "Critical", decision: "Can be fixed", reason: "eta.py subtracts a date that can be missing.",
    fix: {
      file: "tracker/eta.py", line: 12, branch: "hdr/issue-21", commit: "4be1c07",
      cause: "days_left() subtracts today from the delivery date. A new parcel has no delivery date yet, so Python stops with a TypeError.",
      change: "Return no estimate when the date is missing.",
      risk: "The page must already handle an empty estimate. It does, in tracking.html line 31.",
      testFile: "tests/test_eta.py",
      test: ["def test_days_left_without_delivery_date():", "    parcel = Parcel(id=\"P-7\", delivery_date=None)", "    assert days_left(parcel, date(2026, 12, 1)) is None"],
      failure: ["tests/test_eta.py F", "TypeError: unsupported operand type(s) for -:", "           'NoneType' and 'datetime.date'", "1 failed in 0.08s"],
      diff: [{ kind: "same", text: "def days_left(parcel, today):" }, { kind: "add", text: "    if parcel.delivery_date is None:" }, { kind: "add", text: "        return None" }, { kind: "same", text: "    return (parcel.delivery_date - today).days" }],
      message: "Handle parcels without a delivery date"
    }
  },
  {
    id: "ISSUE-18", title: "Weight is rounded down, so some parcels are billed too low", priority: "High", decision: "Can be fixed", reason: "pricing.py cuts off the decimals before it looks up the price.",
    fix: {
      file: "tracker/pricing.py", line: 27, branch: "hdr/issue-18", commit: "a92f5d3",
      cause: "billable_weight() uses int(), which drops the decimals. A parcel of 2.4 kg is billed as 2 kg.",
      change: "Round up to the next full kilogram, as the price list in docs/prices.md says.",
      risk: "Prices rise for parcels with a part kilogram. Tell support before the release.",
      testFile: "tests/test_pricing.py",
      test: ["def test_part_kilograms_are_billed_as_full():", "    assert billable_weight(2.4) == 3"],
      failure: ["tests/test_pricing.py F", "assert 2 == 3", " +  where 2 = billable_weight(2.4)", "1 failed in 0.05s"],
      diff: [{ kind: "same", text: "def billable_weight(kilograms):" }, { kind: "cut", text: "    return int(kilograms)" }, { kind: "add", text: "    return math.ceil(kilograms)" }],
      message: "Bill part kilograms as full kilograms"
    }
  },
  {
    id: "DOCS-2", title: "README asks for Python 3.9, but the code needs 3.11", priority: "Low", decision: "Can be fixed", reason: "config.py imports tomllib, which Python 3.9 does not have.",
    fix: {
      docs: true, file: "README.md", line: 14, branch: "hdr/docs-2", commit: "0d7c6ea",
      cause: "tracker/config.py imports tomllib. That module came with Python 3.11.",
      change: "Correct the version in the README.",
      risk: "None for the code. Only a document changes.",
      diff: [{ kind: "same", text: "## Install" }, { kind: "cut", text: "You need Python 3.9 or newer." }, { kind: "add", text: "You need Python 3.11 or newer." }],
      message: "Correct the Python version in the README"
    }
  },
  { id: "ISSUE-16", title: "Login takes long on some days", priority: "Medium", decision: "Needs information", reason: "The report has no time, size or steps to repeat it." },
  { id: "ISSUE-9", title: "No arrival date shown for new parcels", priority: "Medium", decision: "Possible duplicate", reason: "It may describe the same crash as ISSUE-21." },
  { id: "ISSUE-12", title: "Label printer prints two copies", priority: "Medium", decision: "Already in a pull request", reason: "Open pull request #30 changes the same function." },
  { id: "ISSUE-5", title: "Support parcels with several stops", priority: "Low", decision: "Needs your decision", reason: "This is a new feature, not a bug." }
];

export type Outcome = "connects" | "no-ollama" | "no-model" | "slow";
export const OUTCOMES: { value: Outcome; label: string }[] = [
  { value: "connects", label: "Connects" }, { value: "no-ollama", label: "Ollama is off" }, { value: "no-model", label: "Model missing" }, { value: "slow", label: "Too slow" }
];
export const PROBLEMS: Record<Exclude<Outcome, "connects"> | "cancelled" | "lost", { reason: string; next: string }> = {
  "no-ollama": { reason: "Ollama is not running on this computer, so HDR could not connect.", next: "Open Ollama from the Start menu, then connect again. Your report is unchanged." },
  "no-model": { reason: `Ollama is running, but the model ${MODEL} is not installed.`, next: "Choose an installed model in Settings, or download this one there. It is 6.6 GB. Nothing downloads without your yes." },
  slow: { reason: `${MODEL} did not answer in time.`, next: "Close programs that use a lot of memory, or choose a smaller model. Then connect again." },
  cancelled: { reason: "You cancelled the connection.", next: "Nothing was changed. Connect again when you are ready." },
  lost: { reason: "HDR stopped answering, so the Command Deck closed.", next: "Your progress is saved. Connect again to continue at the same place." }
};
