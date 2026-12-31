"""Reads a repository's source tree and records what is actually in it.

Everything here comes from files: directories, manifests, imports and symbols. Code is
parsed, never executed, and archives are read in memory, never unpacked to disk.
"""

from __future__ import annotations

import ast
import hashlib
import io
import json
import posixpath
import re
import tarfile
import tomllib
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import CodeSymbolIndex, Repository
from app.github.client import GitHubEmptyRepositoryError, GitHubNotFoundError, GitHubRestService, github_service
from app.services.code_intelligence import IGNORED_DIRS, LANGUAGE_BY_EXTENSION, extract_python_symbols, extract_regex_symbols
from app.services.indexing import SOURCE_TYPES, build_document, clear_documents
from app.services.security_intelligence import SECRET_PATTERNS

CHUNK_LINES = 60
DOC_EXTENSIONS = {".md", ".markdown", ".mdx", ".rst", ".txt"}
MANIFEST_NAMES = {"package.json", "requirements.txt", "pyproject.toml", "go.mod", "cargo.toml", "pom.xml", "build.gradle", "gemfile", "composer.json", "dockerfile", "docker-compose.yml", "docker-compose.yaml", "vercel.json", "makefile"}
SKIPPED_PARTS = IGNORED_DIRS | {"third_party", ".next", "target", "out", "generated", "__snapshots__", "site-packages"}
SKIPPED_FILES = re.compile(r"(?:\.min\.(?:js|css)|\.d\.ts|\.lock|-lock\.(?:json|yaml)|\.map|_pb2\.py|\.pb\.go)$", re.I)
TEST_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?|e2e|testdata|fixtures?)(?:/|$)|(?:^|/)test_[^/]+$|[._](?:test|spec)\.[a-z]+$|\.test-d\.ts$|_test\.(?:go|py)$", re.I)
EXAMPLE_RE = re.compile(r"(?:^|/)_?(?:examples?|samples?|demos?)/", re.I)
SENSITIVE_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.(?:local|production|prod))?|id_rsa|id_ed25519|[^/]+\.(?:pem|key|p12|pfx|keystore))$", re.I)
SPECIFIC_SECRETS = [(name, pattern) for name, pattern in SECRET_PATTERNS if name not in {"generic_api_key", "url_credentials", "jwt"}]
REQUIREMENTS_FILE = re.compile(r"^requirements[\w.-]*\.txt$")
TODO_RE = re.compile(r"(?:(?:^|\s)(?:#+|//+!?|/\*+|<!--|--)|^\s*\*)\s*(TODO|FIXME|HACK|XXX)\b(?!\.\w)[:( ]*(.{0,120})")

# Directory name -> role. A role is an interpretation of the name, and is labelled as such.
ROLES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (role, re.compile(rf"(?:^|/)(?:{names})(?:/|$)", re.I))
    for role, names in (
        ("Tests", r"tests?|__tests__|specs?|e2e"),
        ("CI/CD", r"\.github|\.circleci|\.gitlab|ci"),
        ("Documentation", r"docs?|documentation|examples?|samples?|demo"),
        ("Infrastructure", r"infra|infrastructure|terraform|k8s|kubernetes|helm|deploy(?:ment)?|docker"),
        ("Data", r"db|database|models?|migrations?|alembic|schemas?|entities|repositories|prisma"),
        ("API", r"api|routes?|routers?|controllers?|handlers?|endpoints|views|graphql"),
        ("AI/ML", r"rag|ml|ai|agents?|llm|embeddings?|inference"),
        ("Backend", r"backend|(?:[\w]+-)?server|services?|core|domain|internal|cmd|pkg|workers?|jobs?|platform"),
        ("Frontend", r"frontend|web|client|ui|pages|components|hooks|styles|public"),
        ("Tooling", r"scripts?|tools?|bin|build"),
    )
)
TECHNOLOGIES = {
    "react": "React", "next": "Next.js", "vue": "Vue", "svelte": "Svelte", "@angular/core": "Angular", "express": "Express", "fastify": "Fastify", "@nestjs/core": "NestJS", "tailwindcss": "Tailwind CSS", "vite": "Vite",
    "typescript": "TypeScript", "jest": "Jest", "vitest": "Vitest", "@playwright/test": "Playwright", "prisma": "Prisma", "fastapi": "FastAPI", "django": "Django", "flask": "Flask", "sqlalchemy": "SQLAlchemy", "alembic": "Alembic",
    "pydantic": "Pydantic", "pytest": "pytest", "numpy": "NumPy", "pandas": "pandas", "torch": "PyTorch", "tensorflow": "TensorFlow", "scikit-learn": "scikit-learn", "transformers": "Transformers", "celery": "Celery", "redis": "Redis",
    "psycopg": "PostgreSQL driver", "psycopg2": "PostgreSQL driver", "psycopg2-binary": "PostgreSQL driver", "pg": "PostgreSQL driver", "mongoose": "MongoDB", "openai": "OpenAI SDK", "@anthropic-ai/sdk": "Anthropic SDK", "anthropic": "Anthropic SDK", "langchain": "LangChain",
    "github.com/gin-gonic/gin": "Gin", "tokio": "Tokio", "axum": "Axum", "actix-web": "Actix Web",
}


def role_for(path: str) -> str:
    """Role suggested by directory names, most specific directory first."""
    parts = path.strip("/").split("/")
    for depth in range(len(parts), 0, -1):
        for role, pattern in ROLES:
            if pattern.fullmatch(parts[depth - 1]):
                # frontend/services and frontend/lib/api belong to the frontend.
                in_frontend = any(part.lower() in {"frontend", "client", "web", "webapp"} for part in parts[: depth - 1])
                return "Frontend" if in_frontend and role in {"Backend", "API", "Data"} else role
    return "Code"


def _skipped(path: str) -> bool:
    return any(part in SKIPPED_PARTS for part in path.split("/")[:-1]) or bool(SKIPPED_FILES.search(path))


def language_of(path: str) -> str | None:
    return LANGUAGE_BY_EXTENSION.get(PurePosixPath(path).suffix.lower())


def _rank(path: str) -> tuple[int, int, str]:
    name = PurePosixPath(path).name.lower()
    if name.startswith("readme") or name in MANIFEST_NAMES or REQUIREMENTS_FILE.match(name):
        tier = 0
    elif TEST_RE.search(path):
        tier = 3
    elif language_of(path):
        tier = 1
    else:
        tier = 2
    return (tier, path.count("/"), path)


def _wanted(entry: dict[str, Any]) -> bool:
    path = str(entry.get("path") or "")
    if entry.get("type") != "blob" or not path or _skipped(path) or int(entry.get("size") or 0) > settings.max_code_file_bytes:
        return False
    name = PurePosixPath(path)
    return bool(language_of(path)) or name.suffix.lower() in DOC_EXTENSIONS or name.name.lower() in MANIFEST_NAMES or bool(REQUIREMENTS_FILE.match(name.name.lower())) or path.startswith(".github/workflows/")


def read_sources(github: GitHubRestService, full_name: str, ref: str, selected: list[str]) -> dict[str, str]:
    """Text of the selected files, from one archive when possible, else a few single requests."""
    fetch_archive = getattr(github, "get_archive", None)
    archive = fetch_archive(full_name, ref, settings.max_archive_bytes) if fetch_archive else None
    texts: dict[str, str] = {}
    if archive:
        wanted, total = set(selected), 0
        try:
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r|gz") as tar:
                for member in tar:
                    path = member.name.partition("/")[2]
                    if not member.isfile() or path not in wanted or member.size > settings.max_code_file_bytes:
                        continue
                    total += member.size
                    if total > settings.max_initial_code_bytes:
                        break
                    handle = tar.extractfile(member)
                    if handle:
                        texts[path] = handle.read().decode("utf-8", errors="replace")
        except (tarfile.TarError, OSError, EOFError):
            texts = {}
    if texts:
        return texts
    for path in selected[: settings.max_single_file_requests]:
        try:
            text = github.get_file_text(full_name, path, ref)
        except GitHubNotFoundError:
            continue
        if text:
            texts[path] = text
    return texts


# Changes with the rules themselves, so that a new version of RepoGuardian reads the code again.
RULES = hashlib.sha256(b"".join((Path(__file__).parent / name).read_bytes() for name in ("source_analysis.py", "code_intelligence.py"))).hexdigest()[:16]


def read_before(repo: Repository) -> str | None:
    """The commit whose files are already indexed with the present rules."""
    profile = repo.profile or {}
    return profile.get("head_sha") if (profile.get("source") or {}).get("rules") == RULES else None


def analyze_repository_source(db: Session, repository_id: int, github: GitHubRestService | None = None) -> dict[str, Any]:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    github = github or github_service()
    # The head commit pins every source link, so cited lines keep matching what was read.
    try:
        heads = github.get_commits(repo.full_name, repo.default_branch, limit=1)
    except GitHubEmptyRepositoryError:
        heads = []
    if heads and heads[0]["sha"] == read_before(repo):
        return {**repo.profile["source"]["result"], "unchanged": True}
    try:
        tree = github.get_tree(repo.full_name, repo.default_branch)
    except GitHubEmptyRepositoryError:
        tree = {"entries": [], "truncated": False, "sha": None}
    heads = heads if tree["entries"] else []
    ref = heads[0]["sha"] if heads else repo.default_branch
    blobs = [entry for entry in tree["entries"] if entry.get("type") == "blob"]
    candidates = sorted((str(entry["path"]) for entry in blobs if _wanted(entry)), key=_rank)
    texts = read_sources(github, repo.full_name, ref, candidates[: settings.max_source_files_read]) if candidates else {}
    profile = build_profile(blobs, texts, repo.name)
    profile |= {"head_sha": ref if heads else None, "tree_truncated_by_github": tree["truncated"], "files_eligible": len(candidates), "files_read": len(texts), "limited": len(texts) < len(candidates)}
    symbols = _index_sources(db, repo, ref, texts)
    result = {
        "tree_files_seen": len(blobs),
        "files_analyzed": len(texts),
        "symbols_indexed": symbols,
        "languages": [item["name"] for item in profile["languages"]],
        "bounded": bool(profile["limited"] or tree["truncated"]),
        "default_branch": repo.default_branch,
        "head_sha": profile["head_sha"],
    }
    whole = bool(texts) or not candidates  # a failed download is not remembered as read
    repo.profile = profile | ({"source": {"rules": RULES, "result": result}} if whole else {})
    db.commit()
    return result


def _index_sources(db: Session, repo: Repository, ref: str, texts: dict[str, str]) -> int:
    clear_documents(db, repo.id, SOURCE_TYPES)
    db.execute(delete(CodeSymbolIndex).where(CodeSymbolIndex.repository_id == repo.id))
    documents: dict[int, Any] = {}
    symbol_count = 0
    for path, text in texts.items():
        language = language_of(path)
        symbols = []
        if language:
            symbols = extract_python_symbols(repo.id, path, text) if language == "Python" else extract_regex_symbols(repo.id, path, language, text)
            unique = {(item.symbol_name[:255], item.start_line): item for item in symbols}
            db.add_all(CodeSymbolIndex(**(item.__dict__ | {"symbol_name": name})) for (name, _), item in unique.items())
            symbol_count += len(unique)
        lines = text.splitlines()
        for start in range(0, len(lines), CHUNK_LINES):
            if len(documents) >= settings.max_code_chunks:
                break
            chunk = "\n".join(lines[start : start + CHUNK_LINES])
            if not chunk.strip():
                continue
            end = min(start + CHUNK_LINES, len(lines))
            names = " ".join(dict.fromkeys(item.symbol_name for item in symbols if start < item.start_line <= end))[:400]
            source_id = source_id_for(f"{path}#{start}")
            documents[source_id] = build_document(
                repo.id, "CODE" if language else "DOC", source_id, path, f"{chunk}\n{names}", github_number=None, file_path=path, start_line=start + 1, end_line=end,
                source_url=f"{repo.html_url}/blob/{ref}/{path}#L{start + 1}-L{end}",
            )
    db.add_all(documents.values())
    return symbol_count


def source_id_for(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 2_147_483_647


def build_profile(blobs: list[dict[str, Any]], texts: dict[str, str], name: str = "") -> dict[str, Any]:
    paths = [str(entry["path"]) for entry in blobs]
    kept = [path for path in paths if not _skipped(path)]
    languages: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for entry in blobs:
        path = str(entry["path"])
        language = None if _skipped(path) else language_of(path)
        if language:
            languages[language][0] += 1
            languages[language][1] += int(entry.get("size") or 0)
    imports = resolve_imports(texts)
    modules, edges, cycles = module_graph([path for path in kept if language_of(path)], imports)
    manifests = parse_manifests(texts)
    dependents = Counter(target for targets in imports.values() for target in targets)
    return {
        "files_total": len(paths),
        "languages": [{"name": name, "files": files, "bytes": size} for name, (files, size) in sorted(languages.items(), key=lambda item: -item[1][1])][:8],
        "directories": _directories(kept),
        "summary": _readme_summary(texts, name),
        "entry_points": _entry_points(kept),
        "manifests": manifests,
        "technologies": _technologies(manifests, paths),
        "hygiene": _hygiene(paths),
        "imports": {path: targets for path, targets in imports.items() if targets},
        "modules": modules,
        "edges": edges,
        "cycles": cycles,
        "most_imported": [{"path": path, "imported_by": count} for path, count in dependents.most_common(8) if count >= 2],
        "largest_files": _largest_files(texts)[:8],
        "long_files": sum(item["lines"] > 600 for item in _largest_files(texts)),
        "too_large_to_read": sum(bool(language_of(str(entry["path"]))) and not _skipped(str(entry["path"])) and int(entry.get("size") or 0) > settings.max_code_file_bytes for entry in blobs),
        "todos": _todos(texts),
        "secret_findings": _secret_findings(paths, texts),
    }


def _directories(paths: list[str]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for path in paths:
        parts = path.split("/")[:-1]
        for depth in range(1, min(len(parts), 3) + 1):
            counts["/".join(parts[:depth])] += 1
    return [{"path": path, "files": count, "role": role_for(path)} for path, count in sorted(counts.items(), key=lambda item: (item[0].count("/"), -item[1]))][:60]


# Headings, lists, tables, images, HTML, quotes, link definitions and attributes of a tag that spans several lines.
NOT_PROSE = re.compile(r"#|!\[|\[!\[|<|\||---|===|- |\* |>|\.\.|==|\[[^\]]+\]:\s|[\w-]+=[\"']|/?>$")


def _readme_summary(texts: dict[str, str], name: str = "") -> dict[str, Any] | None:
    """The README's first paragraph that names the project, quoted with its line number, or else its first paragraph."""
    readmes = sorted((path for path in texts if PurePosixPath(path).name.lower().startswith("readme")), key=lambda path: (path.count("/"), len(path), path))
    if not readmes or "/" in readmes[0]:
        return None  # a README in a folder describes that folder
    found: list[tuple[int, str]] = []
    paragraph: list[str] = []
    start, fenced, inside_tag = 0, False, False
    for number, raw in enumerate([*texts[readmes[0]].splitlines()[:1500], ""], start=1):
        line = raw.strip()
        if line.startswith("```"):
            fenced = not fenced
            continue
        inside_tag = line.rfind("<") > line.rfind(">") or (inside_tag and ">" not in line)
        if inside_tag or fenced or not line or NOT_PROSE.match(line):
            if len(" ".join(paragraph)) >= 60:
                found.append((start, re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(paragraph))))
            paragraph = []
            continue
        if not paragraph:
            start = number
        paragraph.append(line)
    word = re.sub(r"[^a-z0-9]", "", re.sub(r"[.-]?(?:js|py|rs|rb|go)$", "", name.lower()))
    names = [item for item in found if word and word in re.sub(r"[^a-z0-9]", "", item[1].lower())]
    if not found:
        return None
    start, text = (names or found)[0]
    return {"text": text[:600], "path": readmes[0], "line": start, "names_project": bool(names)}


def _entry_points(paths: list[str]) -> list[str]:
    pattern = re.compile(r"(?:^|/)(?:__main__\.py|main\.(?:py|go|rs|ts|js|tsx)|manage\.py|app\.py|cli\.py|server\.(?:ts|js|py)|index\.(?:ts|js|tsx)|app/(?:page|layout)\.tsx|Program\.cs)$")
    return sorted((path for path in paths if pattern.search(path) and not TEST_RE.search(path) and not EXAMPLE_RE.search(path)), key=lambda path: (path.count("/"), path))[:10]


def _hygiene(paths: list[str]) -> dict[str, str | None]:
    def first(pattern: str) -> str | None:
        regex = re.compile(pattern, re.I)
        return next((path for path in sorted(paths, key=lambda item: (item.count("/"), item)) if regex.search(path)), None)

    return {
        "readme": first(r"^readme(?:\.\w+)?$"),
        "license": first(r"^(?:[\w.]+[-_])?(?:un)?(?:licen[cs]es?|copying)(?:[-_.][\w.-]+)?$|^licenses/"),
        "contributing": first(r"^(?:\.github/|docs/(?:[\w-]+/)*)?contributing(?:\.\w+)?$"),
        "security_policy": first(r"^(?:\.github/|docs/(?:[\w-]+/)*)?security(?:\.\w+)?$"),
        "changelog": first(r"^(?:docs/(?:[\w-]+/)*)?(?:changelog|changes|history|releases|release[-_]?notes|news)(?:\.\w+)?$"),
        "ci": first(r"^\.github/workflows/.+\.ya?ml$|^\.gitlab-ci\.yml$|^\.circleci/|^azure-pipelines\.yml$|^Jenkinsfile$"),
        "tests": next((path for path in paths if TEST_RE.search(path) and language_of(path)), None),
    }


def _dependency(name: str, spec: str, dev: bool = False) -> dict[str, Any]:
    spec = spec.strip()
    exact = bool(re.match(r"^(?:==\s*)?v?\d+(?:\.\d+)+[\w.+-]*$", spec))
    kind = "pinned" if exact else "unbounded" if spec in {"", "*", "latest"} or (spec.startswith(">") and "<" not in spec) else "range"
    return {"name": name, "spec": spec, "dev": dev, "constraint": kind}


def parse_manifests(texts: dict[str, str]) -> list[dict[str, Any]]:
    result = []
    for path, text in sorted(texts.items(), key=lambda item: (item[0].count("/"), item[0])):
        name = PurePosixPath(path).name.lower()
        dependencies: list[dict[str, Any]] = []
        try:
            if name == "package.json":
                ecosystem, data = "npm", json.loads(text)
                for section, dev in (("dependencies", False), ("devDependencies", True)):
                    dependencies += [_dependency(key, str(value), dev) for key, value in (data.get(section) or {}).items()]
            elif REQUIREMENTS_FILE.match(name):
                ecosystem = "PyPI"
                dependencies = [_requirement(line, bool(re.search(r"dev|test|doc|lint", name))) for line in text.splitlines() if re.match(r"^\s*[A-Za-z0-9]", line)]
            elif name == "pyproject.toml":
                ecosystem, data = "PyPI", tomllib.loads(text)
                project = data.get("project") or {}
                dependencies = [_requirement(str(item)) for item in project.get("dependencies") or []]
                dependencies += [_requirement(str(item), True) for group in (project.get("optional-dependencies") or {}).values() for item in group]
                dependencies += [_requirement(item, True) for group in (data.get("dependency-groups") or {}).values() for item in group if isinstance(item, str)]
                poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
                dependencies += [_dependency(key, value if isinstance(value, str) else str(value.get("version", ""))) for key, value in poetry.items() if key != "python" and isinstance(value, (str, dict))]
            elif name == "go.mod":
                ecosystem = "Go"
                dependencies = [_dependency(module, version) for module, version in re.findall(r"^\s*(?:require\s+)?([\w.-]+\.[\w./-]+)\s+(v[\w.+-]+)(?!.*// indirect)", text, re.M)]
            elif name == "cargo.toml":
                ecosystem, data = "crates.io", tomllib.loads(text)
                for section, dev in (("dependencies", False), ("dev-dependencies", True)):
                    dependencies += [_dependency(key, value if isinstance(value, str) else str(value.get("version", "")), dev) for key, value in (data.get(section) or {}).items() if isinstance(value, str) or (isinstance(value, dict) and value.get("version"))]
            else:
                continue
        except (ValueError, AttributeError, TypeError):
            result.append({"path": path, "ecosystem": "unknown", "dependencies": [], "error": "This manifest could not be parsed"})
            continue
        result.append({"path": path, "ecosystem": ecosystem, "dependencies": dependencies[:200]})
    return result[:20]


def _requirement(line: str, dev: bool = False) -> dict[str, Any]:
    line = re.split(r"\s#|;", line)[0].strip()
    match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?\s*(.*)$", line)
    return _dependency(match.group(1).lower() if match else line, match.group(2) if match else "", dev)


def _technologies(manifests: list[dict[str, Any]], paths: list[str]) -> list[dict[str, str]]:
    found: dict[str, str] = {}
    for manifest in manifests:
        for dependency in manifest["dependencies"]:
            label = TECHNOLOGIES.get(dependency["name"])
            if label:
                found.setdefault(label, manifest["path"])
    for label, pattern in (("Docker", r"(?:^|/)dockerfile(?:\.\w+)?$"), ("Docker Compose", r"(?:^|/)docker-compose[\w.-]*\.ya?ml$"), ("Terraform", r"\.tf$"), ("GitHub Actions", r"^\.github/workflows/"), ("Vercel", r"(?:^|/)vercel\.json$")):
        path = next((item for item in paths if re.search(pattern, item, re.I)), None)
        if path:
            found.setdefault(label, path)
    return [{"name": name, "evidence": path} for name, path in found.items()][:24]


def _largest_files(texts: dict[str, str]) -> list[dict[str, Any]]:
    rows = [{"path": path, "lines": len(text.splitlines())} for path, text in texts.items() if language_of(path) and not TEST_RE.search(path)]
    return sorted(rows, key=lambda item: -item["lines"])


def _todos(texts: dict[str, str]) -> dict[str, Any]:
    examples, count = [], 0
    for path, text in texts.items():
        if not language_of(path):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if match := TODO_RE.search(line):
                count += 1
                if len(examples) < 8:
                    examples.append({"path": path, "line": number, "kind": match.group(1), "text": match.group(2).strip()})
    return {"count": count, "examples": examples}


def _secret_findings(paths: list[str], texts: dict[str, str]) -> list[dict[str, Any]]:
    """Credential-shaped strings and sensitive file names. The matched value is never stored."""
    findings: list[dict[str, Any]] = [{"path": path, "line": None, "type": "sensitive_file", "in_tests": bool(TEST_RE.search(path))} for path in paths if SENSITIVE_FILE.search(path)]
    for path, text in texts.items():
        for name, pattern in SPECIFIC_SECRETS:
            if match := pattern.search(text):
                findings.append({"path": path, "line": text.count("\n", 0, match.start()) + 1, "type": name, "in_tests": bool(TEST_RE.search(path))})
    return sorted(findings, key=lambda item: (item["in_tests"], item["path"]))[:20]


JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\(\s*)["']([^"'\n]+)["']""")
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;?", re.M)


def resolve_imports(texts: dict[str, str]) -> dict[str, list[str]]:
    """File -> files it imports, limited to files of this repository that were read."""
    files = {path for path in texts if language_of(path)}
    python_index: dict[str, list[str]] = defaultdict(list)
    java_index = {path.rsplit(".", 1)[0].replace("/", "."): path for path in files if path.endswith((".java", ".kt"))}
    for path in files:
        if path.endswith(".py"):
            dotted = re.sub(r"(?:/__init__)?\.py$", "", path).replace("/", ".")
            parts = dotted.split(".")
            for index in range(len(parts)):
                python_index[".".join(parts[index:])].append(path)
    go_modules = {posixpath.dirname(path): match.group(1) for path, text in texts.items() if path.endswith("go.mod") and (match := re.search(r"^module\s+(\S+)", text, re.M))}
    result: dict[str, list[str]] = {}
    for path in sorted(files):
        language, text = language_of(path), texts[path]
        if language == "Python":
            targets = _python_imports(path, text, python_index)
        elif language in {"JavaScript", "TypeScript", "Vue", "Svelte"}:
            targets = (_resolve_js(path, spec, files) for spec in JS_IMPORT.findall(text))
        elif language == "Go":
            targets = _go_imports(text, go_modules, files)
        elif language in {"Java", "Kotlin"}:
            targets = (next((file for dotted, file in java_index.items() if dotted.endswith(f".{name}")), None) for name in JAVA_IMPORT.findall(text))
        else:
            continue
        result[path] = sorted({target for target in targets if target and target != path})
    return result


def _python_imports(path: str, text: str, index: dict[str, list[str]]) -> Iterable[str | None]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    names: list[str] = []
    package = path.split("/")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[: len(package) - node.level + 1]) + ("." if node.module else "") if node.level else ""
            module = f"{base}{node.module or ''}"
            children = [f"{module}.{alias.name}" for alias in node.names if f"{module}.{alias.name}" in index]
            names += children or [module]

    def closest(name: str) -> str | None:
        matches = index.get(name) or []
        # Several packages may share a module name; prefer the one nearest to the importing file.
        return max(matches, key=lambda item: (len(posixpath.commonprefix([item, path])), -len(item)), default=None)

    # A bare one-word import that matches a nested file is usually a library of the same name.
    return [closest(name) for name in names if "." in name or any(posixpath.dirname(item) in {"", posixpath.dirname(path)} for item in index.get(name, []))]


def _resolve_js(path: str, spec: str, files: set[str]) -> str | None:
    if spec.startswith("."):
        bases = [posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))]
    elif spec.startswith(("@/", "~/")):
        parts = path.split("/")[:-1]
        bases = [posixpath.join(*parts[:depth], extra, spec[2:]) if depth or extra else spec[2:] for depth in range(len(parts), -1, -1) for extra in ("", "src")]
    else:
        return None
    for base in bases:
        stripped = re.sub(r"\.(?:js|jsx|mjs)$", "", base)
        for candidate in (base, *(f"{stripped}{ext}" for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", ".svelte")), *(f"{'' if base == '.' else base + '/'}index{ext}" for ext in (".ts", ".tsx", ".js", ".jsx"))):
            if candidate in files:
                return candidate
    return None


def _go_imports(text: str, modules: dict[str, str], files: set[str]) -> Iterable[str | None]:
    for spec in re.findall(r'"([\w.-]+(?:/[\w.-]+)+)"', text):
        for root, module in modules.items():
            if spec.startswith(f"{module}/"):
                folder = posixpath.join(root, spec[len(module) + 1 :])
                yield next((file for file in sorted(files) if posixpath.dirname(file) == folder and not file.endswith("_test.go")), None)


def _common_directory(paths: list[str]) -> str:
    folders = [path.split("/")[:-1] for path in paths]
    common = []
    for parts in zip(*folders):  # noqa: B905 - stops at the shallowest file on purpose
        if len(set(parts)) > 1:
            break
        common.append(parts[0])
    return "/".join(common)


def module_graph(code_paths: list[str], imports: dict[str, list[str]], target: int = 12) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[list[str]]]:
    """Group files into directories of useful size, then count the imports between them."""
    groups: dict[str, list[str]] = defaultdict(list)
    for path in code_paths:
        groups[path.split("/")[0] if "/" in path else "(root)"].append(path)
    blocked: set[str] = set()
    while len(groups) < target:
        splittable = [name for name, members in groups.items() if name not in blocked and name != "(root)" and len(members) >= 3 and any(item.count("/") > name.count("/") + 1 for item in members)]
        if not splittable:
            break
        name = max(splittable, key=lambda item: (len(groups[item]), item))
        children: dict[str, list[str]] = defaultdict(list)
        for path in groups[name]:
            parts, depth = path.split("/"), name.count("/") + 1
            children["/".join(parts[: depth + 1]) if len(parts) > depth + 1 else name].append(path)
        if len(groups) + len(children) - 1 > target + 4:
            blocked.add(name)
            continue
        del groups[name]
        if name in children:
            blocked.add(name)
        groups.update(children)
    group_of = {path: name for name, members in groups.items() for path in members}
    counts: Counter[tuple[str, str]] = Counter()
    examples: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for source, targets in imports.items():
        for destination in targets:
            pair = (group_of.get(source, ""), group_of.get(destination, ""))
            if all(pair) and pair[0] != pair[1]:
                counts[pair] += 1
                if len(examples[pair]) < 3:
                    examples[pair].append({"from": source, "to": destination})
    modules = [{"id": name, "files": len(members), "role": role_for(_common_directory(members) or name)} for name, members in sorted(groups.items(), key=lambda item: -len(item[1]))][:18]
    kept = {module["id"] for module in modules}
    edges = [{"source": source, "target": destination, "imports": count, "examples": examples[(source, destination)]} for (source, destination), count in counts.most_common(60) if source in kept and destination in kept]
    pairs = {(edge["source"], edge["target"]) for edge in edges}
    cycles = sorted([source, destination] for source, destination in pairs if source < destination and (destination, source) in pairs)
    return modules, edges, cycles
