"""Architecture diagrams drawn from the source profile.

Boxes are real directories and arrows are counted imports. When no import could be
resolved the diagram has no arrows, and says why.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from html import escape
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import ArchitectureArtifact, CodeSymbolIndex, Repository
from app.services.source_analysis import module_graph

BOX_WIDTH, BOX_HEIGHT, GAP_X, GAP_Y, MARGIN = 210, 64, 48, 76, 40
LAYER_ORDER = ["Frontend", "API", "Backend", "AI/ML", "Data", "Code", "Tooling", "Infrastructure", "CI/CD", "Tests", "Documentation"]


def _repo(db: Session, repository_id: int) -> Repository:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    return repo


def _files(count: int) -> str:
    return f"{count} file{'' if count == 1 else 's'}"


def _graph(db: Session, repo: Repository) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    profile = repo.profile or {}
    if profile.get("modules"):
        return list(profile["modules"]), list(profile.get("edges") or [])
    paths = [path for (path,) in db.query(CodeSymbolIndex.file_path).filter_by(repository_id=repo.id).distinct()]
    modules, edges, _ = module_graph(paths, {})
    return modules, edges


def generate_architecture_artifacts(db: Session, repository_id: int, conversation_id: str | None = None, again: bool = True) -> dict[str, Any]:
    repo = _repo(db, repository_id)
    modules, edges = _graph(db, repo)
    if not modules:
        return {"status": "INSUFFICIENT_CODE_EVIDENCE", "repository_id": repository_id, "evidence_version": None, "artifacts": []}
    version = hashlib.sha256(json.dumps([modules, edges], sort_keys=True).encode()).hexdigest()[:16]
    layers: dict[str, dict[str, Any]] = {}
    for module in modules:
        layer = layers.setdefault(module["role"], {"id": module["role"], "files": 0, "paths": []})
        layer["files"] += module["files"]
        layer["paths"].append(module["id"])
    role_of = {module["id"]: module["role"] for module in modules}
    between: Counter[tuple[str, str]] = Counter()
    for edge in edges:
        pair = (role_of[edge["source"]], role_of[edge["target"]])
        if pair[0] != pair[1]:
            between[pair] += edge["imports"]
    system_nodes = [{"id": name, "label": name, "detail": f"{', '.join(layer['paths'][:2])}{'…' if len(layer['paths']) > 2 else ''} · {_files(layer['files'])}", "role": name} for name, layer in layers.items()]
    system_edges = [{"source": source, "target": target, "imports": count} for (source, target), count in between.items()]
    module_nodes = [{"id": module["id"], "label": module["id"], "detail": f"{module['role']} · {_files(module['files'])}", "role": module["role"]} for module in modules]
    try:
        artifacts = [
            _persist(db, repo, conversation_id, "SYSTEM", "Layers", system_nodes, system_edges, version),
            _persist(db, repo, conversation_id, "MODULES", "Module dependencies", module_nodes, edges, version),
        ]
        db.commit()
    except IntegrityError:  # another request drew the same version a moment earlier, so update its rows
        db.rollback()
        if not again:
            raise
        return generate_architecture_artifacts(db, repository_id, conversation_id, again=False)
    return {"status": "EVIDENCE_GROUNDED", "repository_id": repository_id, "evidence_version": version, "artifacts": artifacts}


def architecture_payload(db: Session, repository_id: int) -> dict[str, Any]:
    repo = _repo(db, repository_id)
    latest: dict[str, ArchitectureArtifact] = {}
    for row in db.query(ArchitectureArtifact).filter_by(repository_id=repository_id).order_by(ArchitectureArtifact.generated_at.desc()):
        if row.artifact_type in {"SYSTEM", "MODULES"}:
            latest.setdefault(row.artifact_type, row)
    profile = repo.profile or {}
    return {
        "repository": {"id": repo.id, "full_name": repo.full_name, "last_synced_at": repo.last_synced_at},
        "status": "EVIDENCE_GROUNDED" if latest else "NO_ARCHITECTURE_ARTIFACT",
        "artifacts": [_row(latest[kind]) for kind in ("SYSTEM", "MODULES") if kind in latest],
        "cycles": profile.get("cycles") or [],
        "most_imported": profile.get("most_imported") or [],
        "largest_files": profile.get("largest_files") or [],
    }


def layout(nodes: list[dict[str, Any]], edges: list[dict[str, Any]], columns: int = 4) -> dict[str, Any]:
    """Rows by dependency depth, so arrows mostly point down. Cycles do not break it."""
    ids = [node["id"] for node in nodes]
    order = {role: index for index, role in enumerate(LAYER_ORDER)}
    depth = dict.fromkeys(ids, 0)
    weight: dict[tuple[str, str], int] = {(edge["source"], edge["target"]): edge["imports"] for edge in edges}
    # Of two modules importing each other, only the heavier direction shapes the layout.
    forward = [pair for pair, count in weight.items() if count > weight.get((pair[1], pair[0]), 0) or (count == weight.get((pair[1], pair[0]), 0) and pair[0] < pair[1])]
    for _ in range(min(len(ids), 6)):
        for source, target in forward:
            if depth[target] <= depth[source] < 5:
                depth[target] = depth[source] + 1
    connected = {item for pair in weight for item in pair}
    lowest = max(depth.values(), default=0)
    rows: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for node in nodes:
        rows[depth[node["id"]] if node["id"] in connected else lowest + 1].append(node)
    positioned, y = [], MARGIN
    width = columns * BOX_WIDTH + (columns - 1) * GAP_X + 2 * MARGIN
    for level in sorted(rows):
        members = sorted(rows[level], key=lambda node: (order.get(node["role"], 99), node["id"]))
        for start in range(0, len(members), columns):
            line = members[start : start + columns]
            offset = (width - (len(line) * BOX_WIDTH + (len(line) - 1) * GAP_X)) // 2
            positioned += [node | {"x": offset + index * (BOX_WIDTH + GAP_X), "y": y, "width": BOX_WIDTH, "height": BOX_HEIGHT} for index, node in enumerate(line)]
            y += BOX_HEIGHT + GAP_Y
    return {"nodes": positioned, "edges": edges, "width": width, "height": max(y - GAP_Y + MARGIN, 160)}


def _persist(db: Session, repo: Repository, conversation_id: str | None, kind: str, title: str, nodes: list[dict[str, Any]], edges: list[dict[str, Any]], version: str) -> dict[str, Any]:
    row = db.query(ArchitectureArtifact).filter_by(repository_id=repo.id, artifact_type=kind, evidence_version=version).one_or_none()
    if row is None:
        row = ArchitectureArtifact(id=str(uuid.uuid4()), repository_id=repo.id, artifact_type=kind, evidence_version=version)
        db.add(row)
    graph = layout(nodes, edges)
    row.conversation_id = conversation_id
    row.commit_sha = (repo.profile or {}).get("head_sha")
    row.title = title
    row.diagram_source = _mermaid(nodes, edges)
    row.svg = _svg(title, graph)
    row.metadata_json = graph
    row.generated_at = datetime.now(UTC)
    return _row(row)


def _row(row: ArchitectureArtifact) -> dict[str, Any]:
    metadata = row.metadata_json or {}
    has_edges = bool(metadata.get("edges"))
    return {
        "id": row.id,
        "repository_id": row.repository_id,
        "conversation_id": row.conversation_id,
        "commit_sha": row.commit_sha,
        "artifact_type": row.artifact_type,
        "title": row.title,
        "mermaid": row.diagram_source,
        "svg": row.svg,
        "graph": metadata,
        "evidence_version": row.evidence_version,
        "generated_at": row.generated_at,
        "grounding": "Boxes are directories in the source tree; arrows are import statements that resolve to files in this repository. Roles are inferred from directory names."
        if has_edges
        else "Boxes are directories in the source tree. No imports between them could be resolved, so no relationships are drawn. Roles are inferred from directory names.",
    }


def _mermaid(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> str:
    ids = {node["id"]: f"n{index}" for index, node in enumerate(nodes)}
    clean = lambda value: re.sub(r'["\[\]{}<>|`]', "", str(value))  # noqa: E731
    lines = ["flowchart TD", *(f'  {ids[node["id"]]}["{clean(node["label"])}<br/>{clean(node["detail"])}"]' for node in nodes)]
    return "\n".join(lines + [f"  {ids[edge['source']]} -->|{edge['imports']}| {ids[edge['target']]}" for edge in edges])


def _svg(title: str, graph: dict[str, Any]) -> str:
    position = {node["id"]: node for node in graph["nodes"]}
    lines = []
    for edge in graph["edges"]:
        source, target = position[edge["source"]], position[edge["target"]]
        down = target["y"] >= source["y"]
        x1, y1 = source["x"] + BOX_WIDTH / 2, source["y"] + (BOX_HEIGHT if down else 0)
        x2, y2 = target["x"] + BOX_WIDTH / 2, target["y"] + (0 if down else BOX_HEIGHT)
        bend = (y2 - y1) / 2 or 40
        lines.append(f'<path d="M{x1},{y1} C{x1},{y1 + bend} {x2},{y2 - bend} {x2},{y2}" fill="none" stroke="#8a94a6" stroke-width="{min(1 + edge["imports"] / 8, 3.5):.1f}" marker-end="url(#a)"/>')
    boxes = [
        f'<g><rect x="{node["x"]}" y="{node["y"]}" width="{BOX_WIDTH}" height="{BOX_HEIGHT}" rx="10" fill="#fff" stroke="#cfd6e1"/>'
        f'<text x="{node["x"] + 14}" y="{node["y"] + 27}" font-size="13" font-weight="600" fill="#12151c">{escape(node["label"][-27:])}</text>'
        f'<text x="{node["x"] + 14}" y="{node["y"] + 46}" font-size="11" fill="#5b6474">{escape(node["detail"][:34])}</text></g>'
        for node in graph["nodes"]
    ]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{graph["width"]}" height="{graph["height"]}" viewBox="0 0 {graph["width"]} {graph["height"]}" role="img" aria-label="{escape(title)}" font-family="Inter, Arial, sans-serif">'
        '<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#8a94a6"/></marker></defs>'
        f'<rect width="100%" height="100%" fill="#f6f8fb"/>{"".join(lines)}{"".join(boxes)}</svg>'
    )


def module_map(db: Session, repository_id: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _graph(db, _repo(db, repository_id))
