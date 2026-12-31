#!/usr/bin/env python3
"""Build and check dist/repoguardian-agensi-skill.zip. Standard library only.

    python agensi-skill/packaging/build_zip.py            build, then check
    python agensi-skill/packaging/build_zip.py --check    check the existing ZIP

The ZIP holds only the files allowed by ALLOWED. Tests and this folder stay out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT.parent / "dist" / "repoguardian-agensi-skill.zip"
ALLOWED = ("SKILL.md", "README.md", "LICENSE", "scripts/*.py", "references/*.md", "examples/*.md", "examples/sample-run/evidence.json", "examples/sample-run/report.md")
REQUIRED = {"SKILL.md", "README.md", "LICENSE", "scripts/collect.py", "scripts/analyze.py", "scripts/report.py", "scripts/validate_report.py"}
MAX_ZIP, MAX_FILES = 50 * 1024 * 1024, 1000  # Agensi's published upload limits
SPEC_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
SECRET = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|(?:AKIA|ASIA)[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|sk-[\w-]{20,})|-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}")
# Patterns that Agensi's review page names as failures or warnings.
RISKY = {"dynamic or shell execution": re.compile(r"os\.system|shell\s*=\s*True|\beval\(|\bexec\(|\|\s*(?:ba|z)?sh\b|chmod 777|rm -rf"), "encoded content": re.compile(r"base64|[A-Za-z0-9+/]{200,}"),
         "environment access": re.compile(r"os\.environ|getenv"), "steering phrase": re.compile(r"ignore (?:all )?previous instructions|do not tell the user", re.I)}


def files() -> dict[str, bytes]:
    found = {}
    for pattern in ALLOWED:
        for path in sorted(ROOT.glob(pattern)):
            if path.is_symlink():
                raise SystemExit(f"refusing symlink: {path}")
            found[path.relative_to(ROOT).as_posix()] = path.read_bytes().replace(b"\r\n", b"\n")
    return dict(sorted(found.items(), key=lambda kv: (kv[0] != "SKILL.md", kv[0])))


def build() -> None:
    TARGET.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(TARGET, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in files().items():
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))  # fixed date: same input, same bytes
            info.external_attr, info.compress_type, info.create_system = 0o644 << 16, zipfile.ZIP_DEFLATED, 3
            archive.writestr(info, data)


def frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return {k: v.strip().strip('"') for k, v in re.findall(r"^([\w-]+):[ ]*(.*)$", match.group(1), re.M)} if match else {}


def problems() -> list[str]:
    bad = []
    if TARGET.stat().st_size > MAX_ZIP:
        bad.append("ZIP is over 50 MB")
    with zipfile.ZipFile(TARGET) as archive:
        if archive.testzip():
            bad.append("ZIP is corrupt")
        names = archive.namelist()
        texts = {n: archive.read(n).decode("utf-8") for n in names}  # also proves every file is text
        if any((i.external_attr >> 16) & 0o170000 == 0o120000 for i in archive.infolist()):
            bad.append("contains a symlink")
    if len(names) > MAX_FILES or len(set(names)) != len(names):
        bad.append("too many or repeated files")
    bad += [f"missing {n}" for n in sorted(REQUIRED - set(names))]
    if texts != {n: d.decode("utf-8") for n, d in files().items()}:
        bad.append("ZIP does not match the source folder; rebuild it")
    for name, text in texts.items():
        if not re.fullmatch(r"(?!-)[\w. -]+(?:/(?!-)[\w. -]+)*", name) or ".." in name:
            bad.append(f"unsafe file name: {name}")
        if SECRET.search(text):
            bad.append(f"credential-like text in {name}")
        bad += [f"{label} in {name}" for label, pattern in RISKY.items() if pattern.search(text)]
        if any(unicodedata.category(c) in ("Cf", "Co", "Cc") and c not in "\n\t" for c in text):
            bad.append(f"invisible or control character in {name}")
        if name.endswith(".md"):
            folder = Path(name).parent
            for link in re.findall(r"\]\((?!https?:|#)([^)\s]+)\)", text):
                if "report.md" in name or link.startswith("issues"):
                    continue
                if (folder / link.split("#")[0]).as_posix() not in names:
                    bad.append(f"broken link in {name}: {link}")
    fields = frontmatter(texts.get("SKILL.md", ""))
    skill, described = fields.get("name", ""), fields.get("description", "")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill) or len(skill) > 64:
        bad.append("SKILL.md name breaks the Agent Skills rules")
    if not 1 <= len(described) <= 1024 or not 1 <= len(fields.get("compatibility", "x")) <= 500:
        bad.append("SKILL.md description or compatibility length is out of range")
    if ": " in described or set(fields) - SPEC_FIELDS:
        bad.append("SKILL.md frontmatter is not portable")
    if texts.get("SKILL.md", "").count("\n") > 500:
        bad.append("SKILL.md is over 500 lines")
    return bad


def smoke() -> list[str]:
    """Unpack into a path with a space and run the offline steps on the bundled sample."""
    with tempfile.TemporaryDirectory(prefix="skill test ") as folder:
        root = Path(folder) / "repoguardian-github-health"
        with zipfile.ZipFile(TARGET) as archive:
            archive.extractall(root)
        sample, findings = root / "examples/sample-run", root / "findings.json"
        steps = [("collect.py", "--help"), ("analyze.py", sample / "evidence.json", "--out", findings), ("report.py", findings, "--out", root / "draft.md"), ("validate_report.py", sample / "report.md")]
        for step in steps:
            done = subprocess.run([sys.executable, "-I", str(root / "scripts" / step[0]), *map(str, step[1:])], capture_output=True, text=True, timeout=60)
            if done.returncode:
                return [f"{step[0]} failed after unpacking: {done.stdout}{done.stderr}"]
        if len(json.loads(findings.read_text("utf-8"))["issues"]) != 14:
            return ["the sample analysis did not give the expected 14 issues"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        build()
    bad = problems() or smoke()
    for text in bad:
        print("FAIL  " + text)
    if not bad:
        data = TARGET.read_bytes()
        with zipfile.ZipFile(TARGET) as archive:
            for info in archive.infolist():
                print(f"{info.file_size:>8}  {info.filename}")
        print(f"OK  {TARGET}\n    {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
