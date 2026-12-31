export type Repo = {
  id: number;
  full_name: string;
  owner: string;
  name: string;
  html_url: string;
  description: string | null;
  default_branch: string;
  language: string | null;
  stars: number;
  is_private: boolean | null;
  last_synced_at: string | null;
  access_mode: "WRITE_WITH_APPROVAL" | "READ_ONLY_PRIVATE" | "READ_ONLY_PUBLIC";
  open_issues: number;
  open_pull_requests: number;
  source_analyzed: boolean;
  files_read: number;
  coverage: Record<string, { limit: number; limit_reached: boolean; open_limit_reached?: boolean }>;
};

export type JobStage = { name: string; label: string; status: "DONE" | "RUNNING" | "WAITING" | "FAILED" | "SKIPPED"; result: Record<string, unknown> | null };
export type Job = { id?: string; job_id?: string; status: "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED"; stages: JobStage[]; progress: number; error: string | null; completed_at?: string | null; repository?: Repo };

export type Ref = { source_type: string; source_id: number | null; github_number: number | null; title: string; source_url: string | null };

export type Health = {
  overall_score: number | null;
  health_state: string;
  dimension_scores: Record<string, number>;
  dimension_info: Record<string, string>;
  not_measured: string[];
  method: string;
  signals: Record<string, number | null>;
  history: { weekly: { week_start: string; opened: number; closed: number; merged: number; commits: number }[]; partial: boolean };
};

export type Review = {
  executive_assessment: { state: string; health_score: number | null };
  health: Health;
  top_risks: string[];
  recommended_action_plan: { priority: string; reason: string; affected: { type: "issue" | "pull_request"; number: number; id: number; title: string; url: string }; recommended_human_action: string }[];
};

export type Issue = {
  id: number;
  github_issue_number: number;
  title: string;
  body: string | null;
  state: string;
  author: string | null;
  labels: string[];
  html_url: string;
  last_investigation_id: number | null;
  classification: string;
  priority: string;
  escalation: string;
  created_at: string | null;
  priority_score: number;
  priority_signals: string[];
  completeness_score: number;
  duplicate_state: string;
  security_state: string;
  release_state: string;
  comment_count: number;
};

export type Investigation = {
  investigation_id: number;
  summary: string;
  recommended_action: string;
  classification: { category: string; explanation: string };
  priority: { priority: string; explanation: string; contributions: { signal: string; weight: number }[] };
  completeness: { score: number; missing_information: string[]; recommended_follow_up_questions: string[] };
  similar_issues: { github_issue_number: number; title: string; url: string; state: string; duplicate_state: string; why_similar: string; final_duplicate_score: number }[];
  related_pull_requests: { number: number; title: string; url: string; state: string; why_relevant: string }[];
  security_analysis: { security_state: string; matched_text: string[]; recommended_handling: string; limitation: string };
  release_regression_analysis: { regression_state: string; explanation: string; matching_releases: { tag: string; url: string; basis: string }[] };
  evidence: (Ref & { why_relevant: string })[];
  investigation_trace: { step_number: number; tool_name: string; status: string; summary: string; duration_ms: number }[];
  action_recommendations: Recommendation[];
};

export type Recommendation = {
  id: number;
  repository_id: number;
  repository: string;
  issue_id: number;
  issue_number: number;
  issue_title: string;
  issue_url: string;
  priority: string;
  escalation: string;
  action_type: string;
  status: string;
  recommended_payload: { label?: string; comment_body?: string };
  reason: string;
  created_at: string;
  execution_status: string | null;
  failure_reason: string | null;
  security_signal: string;
  policy_validation?: { decision: string; reason: string };
};

export type PullRequest = { id: number; github_pr_number: number; title: string; body: string | null; state: string; author: string | null; is_draft: boolean | null; changed_files: number | null; html_url: string; updated_at: string | null; risk_level?: string; risk_score?: number };
export type PrRisk = {
  title: string;
  url: string;
  risk_level: string;
  risk_score: number;
  basis: string;
  factors: { reason: string; weight: number; files?: string[] }[];
  changed_files: { path: string; additions: number; deletions: number }[];
  dependent_files: string[];
  recommended_reviewers: string[];
  test_recommendations: string[];
  limitations: string[];
};

export type Release = { id: number; tag: string; name: string | null; body: string | null; html_url: string; published_at: string | null };
export type Readiness = {
  state: string;
  summary: string;
  checks: { name: string; status: "OK" | "ATTENTION" | "BLOCKER" | "UNKNOWN"; summary: string; evidence: Ref[] }[];
  since_last_release: { merged_pull_requests: number; merged_capped: boolean; commits: number; commits_capped: boolean; items: Ref[] } | null;
  limitations: string[];
};
export type Maintenance = {
  source_analyzed: boolean;
  findings: { area: string; severity: string; title: string; detail: string; recommended_action: string; evidence: Ref[] }[];
  dependencies: { path: string; ecosystem: string; count: number }[];
  todos: { count: number; examples: { path: string; line: number; kind: string; text: string }[] };
  largest_files: { path: string; lines: number }[];
  limitations: string[];
};
export type Brief = {
  period: { start: string; end: string };
  summary: string;
  quiet: boolean;
  issues_opened: Dated[];
  issues_closed: Dated[];
  pull_requests_merged: Dated[];
  pull_requests_opened: Dated[];
  releases: Dated[];
  commits: Dated[];
  needs_attention: (Ref & { priority: string; why: string })[];
};
type Dated = Ref & { at: string | null };

export type Graph = { nodes: { id: string; label: string; detail: string; role: string; x: number; y: number; width: number; height: number }[]; edges: { source: string; target: string; imports: number }[]; width: number; height: number };
export type Artifact = { id: string; title: string; artifact_type: string; mermaid: string; svg: string; graph: Graph | null; generated_at: string; commit_sha: string | null; grounding: string };
export type Architecture = { status: string; artifacts: Artifact[]; cycles: string[][]; most_imported: { path: string; imported_by: number }[]; largest_files: { path: string; lines: number }[] };

export type Source = { id: number; source_type: string; source_id: number | null; github_number: number | null; title: string; source_url: string | null; file_path: string | null; start_line: number | null; end_line?: number | null; snippet?: string | null };
export type ReportLabel = "fact" | "interpretation" | "hypothesis" | "unknown";
export type ReportStatement = { id: string; label: ReportLabel; text: string; sources: number[] };
export type Report = {
  repository: { full_name: string; url: string; private: boolean };
  created_at: string;
  counts: Record<ReportLabel | "possible" | "left_out", number>;
  left_out: { reason: string; count: number }[];
  sections: { key: string; title: string; note: string | null; statements: ReportStatement[]; not_listed: number }[];
  sources: Source[];
  recommendations: { text: string; because: string }[];
};
export type SavedReport = { id: string; repository_id: number | null; full_name: string; origin: "scan" | "import"; created_at: string; counts: Report["counts"]; first: string | null };
export type Statement = { text: string; sources: number[] };
export type Answer = {
  intent: string;
  answer: string;
  narrative: { text: string; provider: string; model: string } | null;
  verified_facts: Statement[];
  interpretations: Statement[];
  hypotheses: Statement[];
  unknowns: string[];
  sources: Source[];
  recommended_actions: string[];
  artifacts: Artifact[];
  confidence: string;
  confidence_reason: string;
  follow_ups: string[];
  generated_by: string;
  trace: { step: string; status: string; summary: string; duration_ms: number }[];
};
export type Message = { id: number | string; role: "user" | "assistant" | "system"; content: string; answer: Answer | null; created_at: string };
export type Conversation = { id: string; repository_id: number; repository: string | null; title: string; updated_at: string; message_count?: number };

export type Status = {
  database: string;
  database_kind: string;
  app_env: string;
  demo_repository: string | null;
  search: string;
  queue: string;
  background_jobs: string;
  mode: string;
  ai_provider: string;
  ai_model: string;
  live_ai_provider: string;
  github_writes: string;
  write_repository: string | null;
  webhooks: string;
};
export type Notice = { id: string; kind: "decision" | "running" | "failed"; title: string; detail: string | null; repository: string | null; href: string; at: string | null };
export type AuditEvent = { id: number; repository_id: number | null; actor: string; event_type: string; safe_summary: string; metadata: Record<string, unknown>; created_at: string };

export type HdrFinding = {
  id: string;
  source: "RHD" | "HDR";
  type: string;
  priority: string | null;
  title: string;
  url: string | null;
  category: string | null;
  reason: string | null;
  file: string | null;
  line: number | null;
  proof: string | null;
  possible: boolean;
  status: string;
  branch: string | null;
  commit: string | null;
  note: string | null;
  diff: string | null;
  test: { command: string | null; before_summary: string | null; after_summary: string | null; suite_after_summary: string | null } | null;
};
export type Hdr = {
  available: boolean;
  analyzed: boolean;
  mode: "REPORT_ONLY" | "REPORT_AND_FIX";
  handoff: { id: string; created_at: string; commit: string | null; findings: number; older_than_report: boolean } | null;
  result: { stage: string; updated_at: string | null; changed_since_report: boolean; warnings: string[] } | null;
  problem: string | null;
  findings: HdrFinding[];
  command: string | null;
  clone_command: string | null;
  report_path: string | null;
};

/** One HDR run with a local model, as the server reports it. */
export type HdrPhase = "connecting" | "refused" | "sorting" | "choose" | "working" | "commit" | "stopped" | "gaveup" | "undone" | "plans" | "report";
export type HdrItem = {
  id: string; source: "RHD" | "HDR"; title: string; type: string | null; priority: string | null; category: string; reason: string | null; file: string | null; line: number | null; proof: string | null; change: string | null; certainty: string | null; pull_request: number | null; duplicate_of: string | null;
  docs: boolean; url: string | null; status: string; cause: string | null; risk: string | null; test_file: string | null; test: string | null; failure: string | null; diff: string | null; whole: string | null;
  tries: { diff: string | null; cause: string | null; result: string; output: string }[]; stopped_because: string | null; patch: string | null; not_back: boolean; message: string | null; print: string | null; files: string[]; branch: string | null; commit: string | null;
  proven: { command: string; before_summary: string; after_summary: string; suite_before_summary: string; suite_after_exit: number; suite_after_summary: string } | null;
};
export type HdrLog = { id: number; actor: "RHD" | "HDR" | "YOU"; text: string; tone: "proven" | "failed" | null; up: boolean };
export type HdrSession = {
  id: string; repository: string; model: string; plan_only: boolean; clone: string; phase: HdrPhase; checks: { name: "ollama" | "clone" | "model"; state: "waiting" | "asking" | "ok" | "failed" | "skipped"; text?: string }[];
  problem: { reason: string; next: string } | null; lost: { reason: string; next: string } | null; sorting: { id: string; title: string; done: number; total: number } | null; warnings: string[]; test_command: string | null; tests_before: string | null;
  commits_per_day: number[]; findings: HdrItem[]; chosen: string[]; at: number; stage: number; attempt: number; max_attempts: number; speed: "fast" | "careful"; careful: string | null; failing: boolean; undone: string[]; log: HdrLog[]; seconds: number | null; limit_seconds: number; folder: string;
};
export type HdrModel = { name: string; size: number; license: string | null; note: string };
export type HdrSetup = {
  memory: number | null; graphics: { name: string; memory: number } | null; ollama: string | null; models: HdrModel[]; clones: string[]; choice: { clone?: string; model?: string; plan_only?: boolean; speed?: "fast" | "careful" };
  suggestions: Record<"fast" | "careful", { model: string; plan_only: boolean; reason: string; size: number; license: string; command: string }>;
};
