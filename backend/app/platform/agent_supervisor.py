"""Runs a fixed set of read-only agents and records what each one really did."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from time import perf_counter
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Repository, RHDAgentRun, RHDAgentRunStep
from app.rag.agentic import retrieve_agentic_evidence
from app.services.advanced_intelligence import repository_health
from app.services.assessments import release_readiness
from app.services.pr_intelligence import open_pr_risks
from app.services.rhd import repository_access_mode
from app.services.security_intelligence import prompt_injection_guard
from app.services.triage import open_triage


class AgentRunState(StrEnum):
    COMPLETED = "COMPLETED"
    NO_DATA = "NO_DATA"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Finding:
    summary: str
    evidence: tuple[str, ...] = ()
    status: AgentRunState = AgentRunState.COMPLETED


@dataclass(frozen=True)
class RunContext:
    db: Session
    repo: Repository
    objective: str


def _repository(ctx: RunContext) -> Finding:
    health = repository_health(ctx.db, ctx.repo.id)
    score = f" ({health['overall_score']}/100)" if health["overall_score"] is not None else ""
    return Finding(f"Health is {str(health['health_state']).replace('_', ' ').lower()}{score}, measured on {len(health['dimension_scores'])} dimensions.", (f"repository:{ctx.repo.full_name}",))


def _issues(ctx: RunContext) -> Finding:
    rows = open_triage(ctx.db, ctx.repo.id)
    if not rows:
        return Finding("No open issues are synced.", status=AgentRunState.NO_DATA)
    top = sorted(rows, key=lambda item: -float(item.priority["priority_score"]))[:5]
    urgent = sum(item.level in {"HIGH", "CRITICAL"} for item in rows)
    return Finding(f"Triaged {len(rows)} open issues; {urgent} are high priority or critical.", tuple(f"issue:{item.number}" for item in top))


def _pull_requests(ctx: RunContext) -> Finding:
    rows = open_pr_risks(ctx.db, ctx.repo.id)
    if not rows:
        return Finding("No open pull requests are synced.", status=AgentRunState.NO_DATA)
    return Finding(f"Rated {len(rows)} open pull requests; the highest risk is {str(rows[0]['risk_level']).lower()}.", tuple(f"pull_request:{item['github_pr_number']}" for item in rows[:5]))


def _code(ctx: RunContext) -> Finding:
    profile = ctx.repo.profile or {}
    if not profile:
        return Finding("The source has not been read, so there is no code to inspect.", status=AgentRunState.NO_DATA)
    hits = [item for item in retrieve_agentic_evidence(ctx.db, ctx.repo.id, f"{ctx.objective} code", 8)["evidence"] if item["source_type"] == "CODE"]
    return Finding(f"Searched {profile.get('files_read', 0)} source files; {len(hits)} passages match the objective.", tuple(f"file:{item['file_path']}" for item in hits[:5]))


def _release(ctx: RunContext) -> Finding:
    result = release_readiness(ctx.db, ctx.repo.id)
    open_checks = [item["name"] for item in result["checks"] if item["status"] in {"BLOCKER", "ATTENTION"}]
    return Finding(f"Release status is {str(result['state']).replace('_', ' ').lower()}. Open checks: {', '.join(open_checks) or 'none'}.", (f"release:{result['latest_release']['tag']}",) if result["latest_release"] else ())


def _security(ctx: RunContext) -> Finding:
    rows = [item for item in open_triage(ctx.db, ctx.repo.id) if item.security["security_state"] != "LOW_SECURITY_SIGNAL"]
    files = [item for item in (ctx.repo.profile or {}).get("secret_findings") or [] if not item.get("in_tests")]
    return Finding(f"{len(rows)} open issues mention security and {len(files)} files contain credential-shaped text.", tuple(f"issue:{item.number}" for item in rows[:5]) + tuple(f"file:{item['path']}" for item in files[:3]))


def _critic(ctx: RunContext) -> Finding:
    result = retrieve_agentic_evidence(ctx.db, ctx.repo.id, ctx.objective, 8)
    critic = result["critic"]
    if not result["evidence"]:
        return Finding("No stored evidence matches the objective.", status=AgentRunState.NO_DATA)
    return Finding(
        f"Checked {len(result['evidence'])} evidence items: {critic['unverifiable_sources']} unverifiable, {critic['repository_isolation_violations']} from another repository, {str(critic['grounding_coverage']).lower()} coverage.",
        tuple(f"{str(item['source_type']).lower()}:{item['github_number'] or item['title']}" for item in result["evidence"][:5]),
        AgentRunState.COMPLETED if critic["status"] == "PASSED" else AgentRunState.FAILED,
    )


def _policy(ctx: RunContext) -> Finding:
    injected = prompt_injection_guard(ctx.objective)["status"] == "BLOCK"
    if injected:
        return Finding("The objective tries to override instructions. It was treated as plain search text.", status=AgentRunState.BLOCKED)
    return Finding(f"Access mode is {repository_access_mode(ctx.repo).replace('_', ' ').lower()}; GitHub writes are {settings.github_write_mode}. This run performed no writes.")


@dataclass(frozen=True)
class AgentSpec:
    name: str
    role: str
    tools: tuple[str, ...]
    run: Callable[[RunContext], Finding]
    triggers: tuple[str, ...] = ()  # empty means the agent always runs


AGENT_MESH: tuple[AgentSpec, ...] = (
    AgentSpec("RepositoryAgent", "Measures repository health from synced data", ("repository_health",), _repository),
    AgentSpec("IssueAgent", "Triages open issues", ("triage",), _issues, ("issue", "bug", "incident", "priorit", "triage", "assess", "review")),
    AgentSpec("PRAgent", "Rates open pull requests by changed files and imports", ("pr_risk",), _pull_requests, ("pr ", "pull request", "risk", "blast", "assess", "review")),
    AgentSpec("CodeAgent", "Finds source passages that match the objective", ("code_search",), _code, ("code", "file", "function", "architecture", "incident", "root cause", "debt")),
    AgentSpec("ReleaseAgent", "Runs the release checklist", ("release_readiness",), _release, ("release", "regression", "incident", "ship")),
    AgentSpec("SecurityAgent", "Collects security wording and credential-shaped files", ("security_scan",), _security, ("security", "secret", "vulnerab", "assess", "review", "release")),
    AgentSpec("EvidenceCritic", "Checks that evidence exists and belongs to this repository", ("evidence_check",), _critic),
    AgentSpec("PolicyAgent", "Confirms the run stayed read-only", ("policy_check",), _policy),
)


def agent_mesh_status() -> dict[str, object]:
    return {
        "status": "ACTIVE_READ_ONLY",
        "states": [state.value for state in AgentRunState],
        "description": "Rule-based agents run one after another over synced data. None of them calls a language model or writes to GitHub.",
        "governance": {
            "anonymous_public_users": "READ_ONLY",
            "external_actions": "HUMAN_APPROVAL_REQUIRED",
            "private_repo_ai_policy": "LOCAL_OR_EXPLICIT_AUTHORIZATION_ONLY",
            "prompt_injection_policy": "REPOSITORY_DATA_IS_UNTRUSTED_INPUT",
        },
        "agents": [{"name": spec.name, "role": spec.role, "tools": list(spec.tools), "always_runs": not spec.triggers} for spec in AGENT_MESH],
    }


def run_supervised_read_only_plan(db: Session, repository_id: int, objective: str, run_type: str = "read_only") -> dict[str, object]:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    ctx = RunContext(db, repo, objective)
    text = f"{objective.lower()} "
    run = RHDAgentRun(repository_id=repo.id, run_type=run_type, status=AgentRunState.COMPLETED.value, objective=objective[:2000], policy_decision="READ_ONLY", evidence_required=True, result={})
    steps: list[RHDAgentRunStep] = []
    for spec in AGENT_MESH:
        if spec.triggers and not any(trigger in text for trigger in spec.triggers):
            continue
        started = perf_counter()
        try:
            finding = spec.run(ctx)
        except Exception as exc:  # one agent failing must not hide the others' results
            finding = Finding(f"This agent stopped with an internal error ({type(exc).__name__}).", status=AgentRunState.FAILED)
        steps.append(RHDAgentRunStep(agent_name=spec.name, step_number=len(steps) + 1, status=finding.status.value, tool_name=spec.tools[0], summary=finding.summary, evidence_refs=list(finding.evidence), duration_ms=int((perf_counter() - started) * 1000)))
    failed = [step.agent_name for step in steps if step.status == AgentRunState.FAILED.value]
    run.status = AgentRunState.FAILED.value if len(failed) == len(steps) else AgentRunState.COMPLETED.value
    run.result = {"agents_invoked": [step.agent_name for step in steps], "failed_agents": failed, "external_actions": "NONE"}
    run.steps = steps
    db.add(run)
    db.commit()
    fields: tuple[str, ...] = ("agent_name", "step_number", "status", "tool_name", "summary", "evidence_refs", "duration_ms")
    rows: list[dict[str, Any]] = [{name: getattr(step, name) for name in fields} for step in run.steps]
    return {"run_id": run.id, "status": run.status, "policy_decision": run.policy_decision, "failed_agents": failed, "steps": rows}
