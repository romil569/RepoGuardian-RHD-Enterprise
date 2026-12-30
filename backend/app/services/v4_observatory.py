"""Counts and status shown on the settings page."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import ActionRecommendation, AuditLogEvent, ConversationMessage, IncidentInvestigation, Issue, ModelProviderTelemetry, PRRiskAssessment, PullRequest, Repository
from app.ml.registry import model_status_cards
from app.platform.model_gateway import ModelTask, get_gateway
from app.services.architecture_inference import module_map


def _count(db: Session, model: Any) -> int:
    return db.query(func.count(model.id)).scalar() or 0


def mission_control(db: Session) -> dict[str, object]:
    pending = db.query(func.count(ActionRecommendation.id)).filter(ActionRecommendation.status == "PENDING").scalar() or 0
    return {
        "positioning": {"name": "RepoGuardian", "powered_by": "RHD - Repository Health Director", "tagline": "Repository answers with their sources. You approve every action."},
        "operating_mode": "HUMAN_REVIEW_REQUIRED" if pending else "READ_ONLY",
        "inventory": {"repositories": _count(db, Repository), "issues": _count(db, Issue), "pull_requests": _count(db, PullRequest), "pending_human_actions": pending},
        "v4_capabilities": [
            {"name": "Read-only agents", "status": "ACTIVE_RULE_BASED"},
            {"name": "Evidence search", "status": "ACTIVE_BM25_AND_TFIDF"},
            {"name": "Pull request risk", "status": "ACTIVE_RULE_BASED"},
            {"name": "Incident timeline", "status": "ACTIVE_RULE_BASED"},
            {"name": "Trained prediction models", "status": "NOT_IMPLEMENTED"},
        ],
    }


def neural_map(db: Session, repository_id: int) -> dict[str, object]:
    modules, edges = module_map(db, repository_id)
    return {
        "repository_id": repository_id,
        "status": "GRAPH_AVAILABLE" if modules else "AWAITING_GRAPH_OR_CODE_INDEX",
        "nodes": [{"node_id": item["id"], "labels": ["Module"], "properties": {"role": item["role"], "files": item["files"]}} for item in modules],
        "edges": [{"source": item["source"], "target": item["target"], "type": "IMPORTS", "properties": {"imports": item["imports"]}} for item in edges],
    }


def model_lab(db: Session) -> dict[str, object]:
    gateway = get_gateway()
    calls = db.query(ModelProviderTelemetry.provider, ModelProviderTelemetry.status, func.count(ModelProviderTelemetry.id), func.avg(ModelProviderTelemetry.latency_ms)).group_by(ModelProviderTelemetry.provider, ModelProviderTelemetry.status)
    return {
        "gateway": {"active": gateway.active_provider(), "priority": gateway.priority, "providers": gateway.status(), "tasks": [task.value for task in ModelTask]},
        "calls": [{"provider": provider, "status": status, "count": count, "average_latency_ms": round(latency or 0)} for provider, status, count, latency in calls],
        "model_cards": [card.__dict__ | {"status": card.status.value} for card in model_status_cards()],
        "telemetry_rows": _count(db, ModelProviderTelemetry),
        "truth_policy": "No custom training metrics are reported until training and validation data exists.",
    }


def observatory(db: Session) -> dict[str, object]:
    return {
        "events": {
            "audit_log": _count(db, AuditLogEvent),
            "conversations": _count(db, ConversationMessage),
            "model_telemetry": _count(db, ModelProviderTelemetry),
            "pr_risk_assessments": _count(db, PRRiskAssessment),
            "incident_investigations": _count(db, IncidentInvestigation),
        },
        "guarantees": {"external_actions": "human_gated", "ai_provider_failure": "deterministic_answers_continue"},
    }
