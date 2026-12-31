#!/usr/bin/env python3
"""Render findings.json as a draft Markdown report.

Standalone: Python 3.9+ standard library only. No network access. The draft
holds every rule-based finding with links. Passages marked [AGENT: ...] need
a reader's judgement and must be replaced before the report is delivered.

Exit codes: 0 done, 2 the findings file is missing or not usable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote


def safe(text, limit=110):
    """Show repository text as inert text: no markup, mentions, or issue references."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = text[: limit - 3] + "..." if len(text) > limit else text
    for old, new in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("#", "&#35;"), ("@", "(at)")):
        text = text.replace(old, new)
    return re.sub(r"([\\`*_\[\]|~])", r"\\\1", text)


class Report:
    def __init__(self, f: dict) -> None:
        self.f, self.repo, self.out = f, f["repository"], []
        self.issues = {i["number"]: i for i in f["issues"]}
        self.pulls = {p["number"]: p for p in f["pull_requests"]}

    def ref(self, number):
        kind = "pull" if number in self.pulls else "issues"
        return f"[#{number}]({self.repo['url']}/{kind}/{number})"

    def path(self, name):
        shown = name.replace("`", "'").replace("|", "/")
        if not self.f["commit"]:
            return f"`{shown}`"
        return f"[`{shown}`]({self.repo['url']}/blob/{self.f['commit']}/{quote(name)})"

    def tag(self, name):
        return f"[{safe(name)}]({self.repo['url']}/releases/tag/{quote(name, safe='')})"

    def add(self, *lines):
        self.out += lines

    def table(self, head, rows):
        self.add("| " + " | ".join(head) + " |", "|" + " --- |" * len(head))
        self.add(*("| " + " | ".join(str(c) for c in row) + " |" for row in rows), "")

    def more(self, total, shown, what):
        if total > shown:
            self.add(f"{total - shown} more {what} are in `findings.json` and not shown here.", "")

    def gap(self, *names):
        """State missing evidence where the reader would otherwise read an empty list as good news."""
        for name in names:
            item = self.f["coverage"].get(name, {})
            if item.get("status") in ("partial", "failed", "skipped", "empty"):
                self.add(f"> Evidence is **{item['status']}** for {name.replace('_', ' ')}: {item['note']}", "")

    def recommendations(self):
        f, rows = self.f, []
        def rec(title, basis, why, evidence, confidence, limits):
            rows.append((title, basis, why, evidence, confidence, limits))
        signals = {r["number"]: r for r in f["release_signals"] if r["strength"] != "change wording only"}
        for issue in [i for i in f["issues"] if i["tier"] == "P1"][:3]:
            here, why = self.ref(issue["number"]), safe("; ".join(issue["reasons"]), 300)
            if "vulnerability identifier" in issue["security"]:
                rec(f"Check what {here} says about a published vulnerability", "Interpretation", why, here, "Medium", "It names a public vulnerability ID. It may ask for tests or cleanup rather than report a new problem.")
                continue
            if issue["security"]:
                rec(f"Review the possible security report {here} privately", "Interpretation", why, here, "Medium",
                    "Matched on labels and wording. This is not a confirmed vulnerability. Keep exploit details out of public comments.")
                continue
            signal, limits = signals.pop(issue["number"], None), "The label shows what the maintainers decided. It does not show the cause."
            tags = [self.tag(t) for t in signal["releases"]] if signal else []
            if tags:
                why += f". Next step: test it against {', '.join(tags)}"
                limits += " The link to a release is a hypothesis."
            rec(f"Triage {here} first", "Fact", why, ", ".join([here, *tags]), "High", limits)
        risky = [p for p in f["pull_requests"] if p["state"] == "open" and p["level"] in ("high", "medium")]
        for pull in risky[:2]:
            tests = ", ".join(self.path(t) for t in pull["suggested_tests"][:3])
            rec(f"Review {self.ref(pull['number'])} with extra care", "Interpretation", safe("; ".join(pull["reasons"]), 300) + (f". Related tests: {tests}" if tests else ""), self.ref(pull["number"]), "Medium",
                "Based on which files changed, not on running the code. A risk is not a defect." + (" Also: " + "; ".join(pull["limits"]) + "." if pull["limits"] else ""))
        for group in f["families"][:2]:
            refs = [self.ref(n) for n in group]
            rec(f"Consider {' and '.join(refs)} as one update", "Hypothesis", "They update packages whose names share a prefix, and such packages often need matching versions.", ", ".join(refs), "Low", "Based on package names only. Check the packages' own version requirements.")
        for signal in [s for s in signals.values() if s["releases"]][:1]:
            why = {"labelled regression": "A label calls it a regression, and it was opened shortly after this release", "names a published release": "It describes a change in behaviour and names this release"}
            rec(f"Test {self.ref(signal['number'])} against {', '.join(self.tag(t) for t in signal['releases'])}", "Hypothesis", why.get(signal["strength"], "It describes a change in behaviour and was opened shortly after this release") + ".",
                ", ".join([self.ref(signal["number"])] + [self.tag(t) for t in signal["releases"]]), "Low", signal["caution"])
        thin = [i for i in f["issues"] if i["missing"]]
        if thin:
            rec(f"Ask for the missing details on {len(thin)} thin report(s)", "Interpretation", "The issue text has no match for most of the details a bug report needs.", ", ".join(self.ref(i["number"]) for i in thin[:6]), "Medium", "Pattern match only. Read each issue before asking.")
        return rows

    def render(self) -> str:
        f, repo = self.f, self.repo
        self.add(f"# Repository health report: {repo['full_name']}", "", f"Evidence collected {f['collected_at'][:16].replace('T', ' ')} UTC from [{repo['full_name']}]({repo['url']})" + (f" at commit `{f['commit'][:12]}`" if f["commit"] else "") + ". Read-only: nothing in the repository was changed.", "")
        if repo["private"]:
            self.add("> **Private repository.** This report quotes private titles and paths. Share it only with people who already have access.", "")

        self.add("## 1. Executive summary", "", "[AGENT: three to five sentences. What this project is, its overall condition, the one or two things to act on first with links, and the biggest gap in the evidence.]", "")

        self.add("## 2. Repository overview", "", "[AGENT: what the project does, its main components and how they connect. Use only the README, manifests and paths in the evidence, link the files you rely on, and mark anything inferred as an interpretation.]", "")
        s, totals = f["structure"], f["totals"]
        shown = lambda v: "unknown" if v is None else v
        self.table(("Fact", "Value"), [
            ("Description", safe(repo["description"], 200) or "none"), ("Primary language", safe(repo["language"] or "not detected")), ("License", repo["license"] or "none detected by GitHub"),
            ("Default branch", f"`{repo['default_branch']}`"), ("State", ", ".join(k for k in ("private", "archived", "fork") if repo[k]) or "public, active"),
            ("Open issues / open PRs", f"{shown(totals['open_issues'])} / {shown(totals['open_prs'])}"), ("Files / test files", f"{s['files']} / {s['test_files']}"),
            ("Source files", ", ".join(f"{n} .{ext}" for ext, n in s["source_files_by_extension"].items()) or "none recognised"), ("Top level", ", ".join(f"`{n}`" for n in s["top_level"][:14]) or "unknown")])
        self.gap("source_tree", "key_files")

        self.add("## 3. Repository health indicators", "", "Each row is a separate measurement. There is no combined score, because one number would hide which parts are unknown.", "")
        self.table(("Indicator", "State", "Measured", "Rule"), [(r["name"], f"**{r['state']}**", safe(r["value"], 200), r["rule"] or "-") for r in f["indicators"]])

        self.add("## 4. Key issues", "")
        self.gap("issues", "requested_items")
        notable = [i for i in f["issues"] if i["tier"] != "P3"]
        if notable:
            self.table(("Tier", "Issue", "Kind", "Why it is here", "Age"), [(i["tier"], f"{self.ref(i['number'])} {safe(i['title'])}", f"{i['kind']} ({i['kind_basis']})", safe("; ".join(i["reasons"]), 300), f"{i['age_days']} days") for i in notable[:15]])
            self.more(len(notable), 15, "issues")
        elif f["issues"]:
            self.add("No open issue matched a priority rule. That means no signal was found, not that no issue matters.", "")
        if f["issues"]:
            self.add(f"{len(notable)} of {len(f['issues'])} collected open issues matched a priority rule.", "")
        elif f["coverage"]["issues"]["status"] == "complete":
            self.add("There are no open issues. That can mean few problems, few users, or that problems are tracked elsewhere.", "")

        self.add("## 5. Duplicate and incomplete issue signals", "")
        if len(f["issues"]) < 2:
            self.add("There are not enough open issues to compare.", "")
        else:
            self.add("[AGENT: duplicates are found by reading, not by a rule. Go through the issue titles, then compare the bodies of any that sound alike. findings.json lists pairs with similar wording under similar_wording, but most of those are separate problems. List each pair you believe in with links, mark it as an interpretation and say what the two share. Otherwise say you found none, and how many titles you read.]", "")
        thin = [i for i in f["issues"] if i["missing"]]
        if thin:
            self.table(("Issue", "Details not found in the text"), [(f"{self.ref(i['number'])} {safe(i['title'])}", ", ".join(i["missing"])) for i in thin[:12]])
            self.more(len(thin), 12, "issues with missing details")
        elif f["issues"]:
            self.add("No collected issue was flagged as incomplete.", "")

        self.add("## 6. Pull request risks", "")
        self.gap("pull_requests", "pull_request_details")
        if repo.get("pr_policy") == "collaborators_only":
            self.add("GitHub is set to let only collaborators open pull requests here.", "")
        if f["pull_requests"]:
            shown, live = f["pull_requests"][:25], [p for p in f["pull_requests"] if p["state"] == "open"]
            read = [p for p in shown if p["level"] != "not assessed"]
            common = set.intersection(*(set(p["limits"]) for p in read)) if len(read) > 1 else set()
            self.table(("PR", "Risk", "Reasons", "Related tests", "Not known"), [(f"{self.ref(p['number'])} {safe(p['title'])}" + (" (draft)" if p["draft"] else "") + ("" if p["state"] == "open" else " (closed)"), f"**{p['level']}**", safe("; ".join(p["reasons"]), 300),
                       ", ".join(self.path(t) for t in p["suggested_tests"][:3]) or "none matched by name", "; ".join(x for x in p["limits"] if x not in common) or "-") for p in shown])
            self.more(len(f["pull_requests"]), 25, "pull requests")
            if common:
                self.add("True of every PR read above: " + "; ".join(sorted(common)) + ".", "")
            bots = sum(p["bot"] for p in live)
            if bots:
                self.add(f"{bots} of {len(live)} open PRs were opened by bots.", "")
            for path, numbers in list(f["shared_manifests"].items())[:6]:
                self.add(f"- {self.path(path)} is changed by {len(numbers)} open PRs: " + ", ".join(self.ref(n) for n in numbers[:12]) + ". Merging one may conflict with the others.")
            self.add("")
            self.add("Risk says how carefully to review a change. It does not say the change is wrong.", "")
        else:
            self.add("No pull requests were collected.", "")

        self.add("## 7. Release-related observations", "")
        titles = dict((i["number"], i["title"]) for i in f["issues"])
        self.gap("releases", "unreleased_changes")
        if f["latest_releases"]:
            self.add("Latest releases: " + ", ".join(f"{self.tag(r['tag'])} ({(r['published_at'] or 'undated')[:10]}{', prerelease' if r['prerelease'] else ''})" for r in f["latest_releases"][:3]) + ".", "")
        if f["unreleased"]:
            u = f["unreleased"]
            self.add(f"`{repo['default_branch']}` is [{u['ahead_by']} commits ahead of {safe(u['base'])}]({u['url']}), touching {len(u['files'])}{'+' if len(u['files']) >= 300 else ''} files.", "")
        signals = [r for r in f["release_signals"] if r["strength"] != "change wording only"]
        if signals:
            signals.sort(key=lambda r: ("names a published release", "labelled regression", "opened shortly after a release").index(r["strength"]))
            self.table(("Issue", "Signal", "Release"), [(f"{self.ref(r['number'])} {safe(titles[r['number']])}", r["strength"], ", ".join(self.tag(t) for t in r["releases"]) or "-") for r in signals[:15]])
            self.more(len(signals), 15, "release signals")
            self.add("These are correlations in labels, wording and timing. None of them shows that a release caused a problem.", "")
        elif f["issues"]:
            self.add("No open issue combines change wording with a release.", "")
        strangers = [r for r in f["release_signals"] if r["versions_without_release"]]
        if strangers:
            self.add("Versions named next to change wording that match no collected release. They may be older than the releases collected here, or belong to another project: " + ", ".join(f"{self.ref(r['number'])} ({safe(', '.join(r['versions_without_release'][:4]))})" for r in strangers[:10]) + ".", "")

        self.add("## 8. Security-related signals", "", "This is a reading of issue text and file names. It is not a vulnerability scan, and an empty list is not evidence of security.", "")
        sec, lines = f["security"], []
        if sec["issues"]:
            lines.append("- Issues with security labels or wording: " + ", ".join(self.ref(n) for n in sec["issues"]) + ". If one describes an unfixed problem, handle it privately.")
        if sec["sensitive_paths"]:
            lines.append("- File names that often hold secrets (contents not read): " + ", ".join(self.path(p) for p in sec["sensitive_paths"][:8]))
        if sec["redactions"]:
            lines.append("- Credential-like text was removed from: " + ", ".join(sorted({f"`{r['where']}` ({r['type'].replace('_', ' ')})" for r in sec["redactions"]})[:8]) + ". If real, revoke the credential. Deleting the text is not enough.")
        if f["embedded_directions"]:
            lines.append("- Text that tries to direct an AI agent, treated as data and not followed: " + ", ".join(f"`{s}`" for s in f["embedded_directions"][:8]))
        self.add(*(lines or ["- No security label, wording, file name or credential pattern matched."]), "")

        self.add("## 9. Prioritized recommendations", "")
        recs = self.recommendations()
        for number, (title, basis, why, evidence, confidence, limits) in enumerate(recs, 1):
            self.add(f"### R{number}. {title}", "", f"- **Basis:** {basis}", f"- **Why:** {why}", f"- **Evidence:** {evidence}", f"- **Confidence:** {confidence}", f"- **Limits:** {limits}", "")
        if not recs:
            self.add("The collected evidence does not support a specific recommendation.", "")
        self.add("[AGENT: check each item against its evidence. Reorder, merge or delete items, and add one only when you can link its evidence. Then delete this line.]", "")

        self.add("## 10. Supporting evidence", "")
        self.table(("Evidence", "Status", "Note"), [(name.replace("_", " "), item["status"], safe(item["note"], 200) or "-") for name, item in f["coverage"].items()])
        if s["key_files"]:
            self.add("Files read: " + ", ".join(self.path(p) for p in s["key_files"]) + ".", "")
        for note in f["dependencies"]:
            self.add(f"- {self.path(note['path'])}: {note['note']}.")

        self.add("", "## 11. Limitations and confidence", "",
                 "- **Fact** means a GitHub record states it. **Interpretation** means a rule or a reader drew it from linked evidence. **Hypothesis** means it still needs a test. **Unknown** means the evidence is missing.",
                 "- Confidence is a judgement (High, Medium or Low), not a measured accuracy.", "- No repository code was run. Source files were listed, not reviewed line by line.",
                 "- Dependencies were not checked against a vulnerability database.")
        weak = [f"{name.replace('_', ' ')} ({item['status']})" for name, item in f["coverage"].items() if item["status"] != "complete"]
        self.add("- Incomplete evidence: " + ("; ".join(weak) if weak else "none, within the collection limits above") + ".")
        blind = [r["name"] for r in f["indicators"] if r["state"] == "unknown"]
        if blind:
            self.add("- Indicators that could not be measured: " + ", ".join(blind) + ".")
        return "\n".join(self.out).rstrip() + "\n"


def main(argv=None) -> int:
    getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")  # Windows consoles may lack a character
    parser = argparse.ArgumentParser(description="Render findings.json as a draft Markdown report. No network access.")
    parser.add_argument("findings", help="path to findings.json")
    parser.add_argument("--out", help="output path (default: report.md beside the findings)")
    parser.add_argument("--force", action="store_true", help="replace an existing report")
    args = parser.parse_args(argv)
    target = Path(args.out) if args.out else Path(args.findings).with_name("report.md")
    if target.exists() and not args.force:
        print(f"ERROR: {target} exists. Use --force to replace it, which discards edits, or --out for another file.", file=sys.stderr)
        return 2
    try:
        findings = json.loads(Path(args.findings).read_text(encoding="utf-8"))
        if findings.get("schema") != "repoguardian-findings/1":
            raise ValueError("not a repoguardian-findings/1 file")
        text = Report(findings).render()
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        print(f"ERROR: cannot use {args.findings}: {exc}", file=sys.stderr)
        return 2
    target.write_text(text, encoding="utf-8")
    print(f"Wrote {target} with {text.count('[AGENT:')} passages left for the agent to write.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
