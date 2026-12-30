from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = Field(default="sqlite:///./repoguardian-dev.db")
    data_backend: str = "sqlite"
    vector_backend: str = "local"
    deployment_mode: str = "LIGHTWEIGHT_LOCAL"
    postgres_runtime_mode: str = "local"
    redis_url: str | None = None
    queue_backend: str = "local"
    cors_origins: str = ""
    public_analysis_mode: bool = False
    enable_public_write_actions: bool = False
    # Read-only by default: external GitHub writes need an explicit opt-in.
    github_write_mode: str = "disabled"
    # Optional shared token. When set, every /api route needs "Authorization: Bearer <token>".
    api_access_token: str | None = None
    trusted_hosts: str = ""
    trust_proxy_headers: bool = False
    allow_unsigned_webhooks: bool = False
    background_jobs_enabled: bool = True
    rate_limit_window_seconds: int = 60
    rate_limit_max_requests: int = 120
    rate_limit_expensive_max_requests: int = 8
    database_pool_size: int = 2
    database_max_overflow: int = 2
    database_pool_timeout_seconds: int = 5
    database_pool_recycle_seconds: int = 300
    run_startup_migrations: bool = False
    enable_startup_schema_create: bool = True
    github_token: str | None = None
    openai_api_key: str | None = None
    ai_provider_mode: str = "auto"
    ai_provider_priority: str = "ollama,groq,openrouter,openai,deterministic"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:1.7b"
    ollama_timeout_seconds: int = 60
    groq_api_key: str | None = None
    groq_model: str = "llama-3.1-8b-instant"
    openrouter_api_key: str | None = None
    openrouter_model: str = "openrouter/auto"
    openai_model: str = "gpt-4o-mini"
    allow_external_model_for_private_repos: bool = False
    github_auth_mode: str = "cli"
    github_app_id: str | None = None
    github_app_private_key_path: str | None = None
    github_app_installation_id: str | None = None
    github_webhook_secret: str | None = None
    demo_github_repository: str | None = None
    app_env: str = "development"
    frontend_url: str = "http://localhost:3000"
    repo_sync_interval_minutes: int = 0
    github_cli_path: str | None = None
    max_investigation_steps: int = 12
    duplicate_possible_threshold: float = 0.45
    duplicate_very_likely_threshold: float = 0.72
    security_escalation_threshold: float = 0.7
    stale_issue_days: int = 30
    high_priority_score_threshold: float = 0.62
    critical_priority_score_threshold: float = 0.82
    allow_label_actions: bool = True
    allow_comment_actions: bool = True
    require_human_approval: bool = True
    allowed_write_repository: str = "romil569/RepoGuardian-Demo"
    max_comment_length: int = 1200
    duplicate_comment_threshold: float = 0.45
    needs_info_comment_threshold: int = 35
    security_actions_require_manual_review: bool = True
    job_max_retries: int = 3
    job_timeout_seconds: int = 300
    max_initial_code_files: int = 500
    max_initial_code_bytes: int = 5_000_000
    max_public_issues: int = 35
    max_public_prs: int = 35
    max_public_releases: int = 15
    max_public_comments_per_issue: int = 0
    max_sync_issues: int = 300
    max_sync_prs: int = 200
    # Open work decides every finding, so it is read first and has its own, higher limit.
    max_sync_open: int = 1000
    max_sync_releases: int = 50
    max_sync_commits: int = 200
    max_sync_comments: int = 500
    max_pr_file_lookups: int = 25  # one request each. Without a sign-in GitHub allows 60 an hour
    max_pr_file_lookups_signed_in: int = 100
    github_max_retries: int = 2
    github_max_wait_seconds: int = 8
    max_source_files_read: int = 600
    max_single_file_requests: int = 40
    max_archive_bytes: int = 40_000_000
    max_code_chunks: int = 1500
    serverless_job_lease_seconds: int = 45
    max_rhd_steps: int = 12
    max_retrieval_results: int = 8
    max_code_file_bytes: int = 200_000
    # Where handoff files for HDR are written. Empty means hdr-work beside the backend folder.
    hdr_work_dir: str = ""
    code_scan_allowed_roots: str = ""
    max_ai_calls_per_investigation: int = 4
    max_tokens_per_review: int = 6000

    def validate_policy(self) -> None:
        if not 0 <= self.duplicate_possible_threshold < self.duplicate_very_likely_threshold <= 1:
            raise ValueError("Duplicate thresholds must satisfy 0 <= possible < very_likely <= 1")
        if not 0 <= self.security_escalation_threshold <= 1:
            raise ValueError("Security threshold must be between 0 and 1")
        if self.stale_issue_days < 1:
            raise ValueError("Stale issue days must be positive")
        if not 0 <= self.high_priority_score_threshold < self.critical_priority_score_threshold <= 1:
            raise ValueError("Priority thresholds must satisfy 0 <= high < critical <= 1")
        if "/" not in self.allowed_write_repository:
            raise ValueError("Allowed write repository must be in owner/name format")
        if self.max_comment_length < 80:
            raise ValueError("Max comment length must allow a useful maintainer message")
        if not 0 <= self.duplicate_comment_threshold <= 1:
            raise ValueError("Duplicate comment threshold must be between 0 and 1")
        if not 0 <= self.needs_info_comment_threshold <= 100:
            raise ValueError("Needs-info comment threshold must be between 0 and 100")
        if self.ai_provider_mode not in {"auto", "deterministic", "openai", "ollama", "groq", "openrouter"}:
            raise ValueError("AI provider mode must be auto, deterministic, openai, ollama, groq, or openrouter")
        if self.github_auth_mode not in {"auto", "cli", "app", "token"}:
            raise ValueError("GitHub auth mode must be auto, cli, app, or token")
        if self.deployment_mode not in {"LIGHTWEIGHT_LOCAL", "INDUSTRY_LOCAL", "MANAGED_CLOUD", "ENTERPRISE_AWS"}:
            raise ValueError("Deployment mode must be LIGHTWEIGHT_LOCAL, INDUSTRY_LOCAL, MANAGED_CLOUD, or ENTERPRISE_AWS")
        if self.postgres_runtime_mode not in {"local", "managed"}:
            raise ValueError("Postgres runtime mode must be local or managed")
        if self.queue_backend not in {"local", "postgres", "redis"}:
            raise ValueError("Queue backend must be local, postgres, or redis")
        if self.github_write_mode not in {"enabled", "disabled"}:
            raise ValueError("GitHub write mode must be enabled or disabled")
        if self.rate_limit_window_seconds < 1:
            raise ValueError("Rate limit window must be positive")
        if self.rate_limit_max_requests < 1:
            raise ValueError("Rate limit max requests must be positive")
        if self.rate_limit_expensive_max_requests < 1:
            raise ValueError("Expensive rate limit max requests must be positive")
        if self.job_max_retries < 0:
            raise ValueError("Job max retries cannot be negative")
        if self.job_timeout_seconds < 1:
            raise ValueError("Job timeout must be positive")
        if self.database_pool_size < 1 or self.database_max_overflow < 0:
            raise ValueError("Database pool sizing must be bounded and positive")
        if self.max_public_issues < 1 or self.max_public_prs < 1 or self.max_public_releases < 1:
            raise ValueError("Public GitHub sync limits must be positive")
        if min(self.max_sync_open, self.max_sync_issues, self.max_sync_prs, self.max_sync_releases, self.max_sync_commits) < 1:
            raise ValueError("GitHub sync limits must be positive")
        if self.api_access_token is not None and self.api_access_token and len(self.api_access_token) < 16:
            raise ValueError("API access token must be at least 16 characters")
        if self.public_analysis_mode and self.enable_public_write_actions and not self.api_access_token:
            raise ValueError("ENABLE_PUBLIC_WRITE_ACTIONS needs API_ACCESS_TOKEN, or every visitor could approve GitHub writes")
        if self.max_public_comments_per_issue < 0:
            raise ValueError("Public comments per issue cannot be negative")

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def sync_limits(self) -> dict[str, int]:
        public = self.public_analysis_mode
        return {
            "issues": self.max_public_issues if public else self.max_sync_issues,
            "pull_requests": self.max_public_prs if public else self.max_sync_prs,
            "open_issues": self.max_public_issues if public else self.max_sync_open,
            "open_pull_requests": self.max_public_prs if public else self.max_sync_open,
            "releases": self.max_public_releases if public else self.max_sync_releases,
            "commits": min(self.max_sync_commits, 100) if public else self.max_sync_commits,
            "comments": 0 if public and not self.max_public_comments_per_issue else self.max_sync_comments,
            "pr_files_signed_in": min(self.max_pr_file_lookups, 10) if public else max(self.max_pr_file_lookups, self.max_pr_file_lookups_signed_in),
            "pr_files": min(self.max_pr_file_lookups, 10) if public else self.max_pr_file_lookups,
        }

    @property
    def allowed_hosts(self) -> list[str]:
        """Host names the API answers to. Local installs reject foreign names, which stops DNS rebinding."""
        configured = [item.strip() for item in self.trusted_hosts.split(",") if item.strip()]
        if configured:
            return configured
        return ["*"] if self.is_managed_cloud or self.app_env == "production" else ["localhost", "127.0.0.1", "[::1]", "testserver"]

    @property
    def runs_background_jobs(self) -> bool:
        return self.background_jobs_enabled and not self.is_serverless

    @property
    def is_managed_cloud(self) -> bool:
        return self.deployment_mode == "MANAGED_CLOUD" or self.postgres_runtime_mode == "managed"

    @property
    def is_serverless(self) -> bool:
        return self.is_managed_cloud and self.public_analysis_mode

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
settings.validate_policy()
