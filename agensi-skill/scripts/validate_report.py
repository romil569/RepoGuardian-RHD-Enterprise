#!/usr/bin/env python3
"""Check that a report only cites things that exist in evidence.json.

Standalone: Python 3.9+ standard library only. No network access. This proves
that citations are real. It cannot prove that a sentence reads them correctly.

Exit codes: 0 passed, 1 errors found, 2 a file is missing or not usable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

SECTIONS = ("Executive summary", "Repository overview", "Repository health indicators", "Key issues", "Duplicate and incomplete issue signals", "Pull request risks",
            "Release-related observations", "Security-related signals", "Prioritized recommendations", "Supporting evidence", "Limitations and confidence")
CAUSAL = re.compile(r"\b(?:(?:was|is|were|are) (?:caused|introduced) by|root cause is|proves that|is a confirmed (?:bug|defect|vulnerability)|guaranteed)\b", re.I)
OVERCLAIM = re.compile(r"\b(?:is secure|no vulnerabilities|production[- ]ready|fully compliant)\b", re.I)
CREDENTIAL = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|(?:AKIA|ASIA)[0-9A-Z]{16})\b|-{5}BEGIN [A-Z ]*PRIVATE KEY")


def check(report: str, e: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    base = e["repository"]["url"].rstrip("/")
    issues, pulls = {i["number"] for i in e["issues"]}, {p["number"] for p in e["pulls"]}
    tags, paths = {r["tag"] for r in e["releases"]}, set(e["tree"]["paths"])
    changed = {f["path"] for p in e["pulls"] for f in (p["detail"] or {}).get("files", [])}
    shas = [c["sha"] for c in (e["commits"] or {}).get("items", [])] + [p["head_sha"] for p in e["pulls"]] + [e["tree"]["commit"] or ""]
    folders = {"/".join(p.split("/")[:n]) for p in paths for n in range(1, p.count("/") + 1)}

    sections = {}
    for part in re.split(r"^## ", report, flags=re.M)[1:]:
        title, _, body = part.partition("\n")
        sections[re.sub(r"^\d+\.\s*", "", title).strip().lower()] = body
    errors += [f"missing section: {name}" for name in SECTIONS if name.lower() not in sections]

    for at, line in enumerate(report.splitlines(), 1):
        if "[AGENT:" in line:
            errors.append(f"line {at}: an [AGENT: ...] passage was not replaced")
        if CREDENTIAL.search(line):
            errors.append(f"line {at}: contains text that looks like a credential")
        for url in re.findall(r"https?://[^\s)>\]\"']+", line):
            url = url.rstrip(".,;")
            if not (url.lower() == base.lower() or url.lower().startswith(base.lower() + "/")):
                warnings.append(f"line {at}: link outside the investigated repository, not verified: {url}")
                continue
            where, _, anchor = unquote(url[len(base):].strip("/")).partition("#")
            kind, _, rest = where.partition("/")
            if kind in ("issues", "pull") and re.match(r"\d+", rest):
                number, wanted = int(re.match(r"\d+", rest).group()), issues if kind == "issues" else pulls
                if number not in wanted:
                    other = "it is a pull request" if number in pulls else "it is an issue" if number in issues else "it was not collected"
                    errors.append(f"line {at}: {kind}/{number} is not in the evidence ({other})")
            elif where.startswith("releases/tag/"):
                if where[len("releases/tag/"):] not in tags:
                    errors.append(f"line {at}: release {where[13:]} is not in the evidence")
            elif kind in ("blob", "tree"):
                name = next((p for p in (rest.partition("/")[2], *(rest.split("/", n)[-1] for n in range(2, 5))) if p in paths or p in folders), None)
                if name is None and e["coverage"].get("source_tree", {}).get("status") != "complete":
                    warnings.append(f"line {at}: the file list is incomplete, so this path was not verified: {rest}")
                elif name is None:
                    errors.append(f"line {at}: file is not in the collected tree: {rest}")
                elif anchor:
                    warnings.append(f"line {at}: line numbers in {name} cannot be checked from the evidence")
            elif kind == "commit":
                if len(rest) < 7 or not any(sha.startswith(rest) for sha in shas):
                    errors.append(f"line {at}: commit {rest} is not in the evidence")
            elif kind == "compare":
                if not e["unreleased"] or unquote(e["unreleased"]["url"]) != unquote(url):
                    errors.append(f"line {at}: this comparison was not collected: {url}")
            elif where:
                warnings.append(f"line {at}: link type not verified: {url}")
        prose = re.sub(r"\]\([^)]*\)|https?://\S+|`[^`]*`", " ", line)
        for number in map(int, re.findall(r"(?<![\w&/])#(\d+)\b", prose)):
            if number not in issues | pulls:
                errors.append(f"line {at}: #{number} is not in the evidence. Collect it with --issue {number} or --pr {number}, or remove it")
        for span in re.findall(r"`([\w.@+-]+(?:/[\w.@+-]+)+)`", line):
            if span not in paths | changed | folders and span != e["repository"]["full_name"]:
                warnings.append(f"line {at}: `{span}` looks like a path but is not in the collected tree")
        if CAUSAL.search(line):
            warnings.append(f"line {at}: states a cause or proof. Reword unless the linked evidence shows it")
        if OVERCLAIM.search(line):
            warnings.append(f"line {at}: makes a claim this evidence cannot support")

    for block in re.split(r"^### ", sections.get("prioritized recommendations", ""), flags=re.M)[1:]:
        title = re.sub(r"\]\([^)]*\)|\[", "", block.split("\n", 1)[0])[:70]
        fields = dict(re.findall(r"^- \*\*(\w+):\*\*[ \t]*(.*)$", block, flags=re.M))
        for name in ("Basis", "Why", "Evidence", "Confidence", "Limits"):
            if not fields.get(name, "").strip():
                errors.append(f"recommendation '{title}' has no {name}")
        if fields.get("Evidence") and base.lower() not in fields["Evidence"].lower():
            errors.append(f"recommendation '{title}' links no evidence from the repository")
        if fields.get("Basis") and not re.match(r"(Fact|Interpretation|Hypothesis|Unknown)\b", fields["Basis"]):
            errors.append(f"recommendation '{title}': Basis must be Fact, Interpretation, Hypothesis or Unknown")
        if fields.get("Confidence") and not re.match(r"(High|Medium|Low)\b", fields["Confidence"]):
            errors.append(f"recommendation '{title}': Confidence must be High, Medium or Low")

    cited = {int(n) for n in re.findall(r"#(\d+)\b|/(?:issues|pull)/(\d+)", report) for n in n if n}
    left_out = sorted(p["number"] for p in e["pulls"] if p["state"] == "open" and p["number"] not in cited)
    if left_out:
        warnings.append("open PRs in the evidence that the report never mentions: " + ", ".join(f"#{n}" for n in left_out[:30]))

    limits = sections.get("limitations and confidence", "").lower()
    for name, item in e["coverage"].items():
        if item["status"] != "complete" and f"{name.replace('_', ' ')} ({item['status']})" not in limits:
            errors.append(f"the limitations section must list '{name.replace('_', ' ')} ({item['status']})'")
    return errors, warnings


def main(argv=None) -> int:
    getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")  # Windows consoles may lack a character
    parser = argparse.ArgumentParser(description="Check a report's citations against evidence.json. No network access.")
    parser.add_argument("report")
    parser.add_argument("--evidence", help="path to evidence.json (default: beside the report)")
    args = parser.parse_args(argv)
    try:
        report = Path(args.report).read_text(encoding="utf-8")
        evidence = json.loads((Path(args.evidence) if args.evidence else Path(args.report).with_name("evidence.json")).read_text(encoding="utf-8"))
        errors, warnings = check(report, evidence)
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        print(f"ERROR: cannot validate: {exc}", file=sys.stderr)
        return 2
    for text in errors:
        print("ERROR  " + text)
    for text in warnings:
        print("WARN   " + text)
    print(f"{'FAILED' if errors else 'PASSED'}: {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
