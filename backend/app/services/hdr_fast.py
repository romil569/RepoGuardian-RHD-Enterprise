"""HDR's Fast mode: rules where rules are enough, and few, short questions to a small local model.

What does not change: the new test must fail first, all tests run after the change, and the person
approves the plan and every commit. A second look at the change replaces the longer search that
Careful does before it. After two failed tries Fast stops, and only the person can choose Careful.
"""

from __future__ import annotations

import ast
import difflib
import json
import re
from pathlib import Path
from posixpath import relpath
from typing import Any

from app.services.hdr_engine import CATEGORIES, FIX, SYSTEM, Engine, EngineError, Lost, Model, OllamaModel, Stopped, module_of, one_line, schema, text
from app.services.hdr_tools import ToolError, Workspace, is_doc, is_test

PLAN_CODE, FIX_CODE = 6000, 9000  # characters of code in one question
SLIPS = 2  # unusable answers for each finding, such as an edit that does not fit the file, before they count as a failed try
CODE = re.compile(r"\.(?:py|[cm]?[jt]sx?|go|rs|java|rb|md|rst)$")
SORT = schema(example=text(300), cause=text(400), category={"type": "string", "enum": [name for name in CATEGORIES if name != "DUPLICATE"]}, file="string", line="integer", change=text(400))
EDITS = FIX["properties"]["edits"]
BOTH = schema(example=text(300), cause=text(400), test_code=text(3000), edits=EDITS, commit_message=text(150), risk=text(300))
RIGHT = schema(rule=text(300, 10), steps=text(700, 10), right=text(120, 1), expects=text(120, 1), same="boolean")
REVIEW = schema(asked=text(300), why=text(300), problem={"type": "string", "enum": ["none", "test", "fix"]})
# How a test fails when the test itself is wrong. A report that names the same error is about the code.
BROKEN_TEST = {
    "ImportError": r"\b(?:ImportError|ModuleNotFoundError)\b", "NameError": r"\bNameError\b", "fixture": r"fixture '[^']+' not found",
    "TypeError": r"TypeError: .*(?:unexpected keyword argument|required positional argument|takes \d+ positional|required keyword-only)",
}

CRASH = re.compile(r"^E\s+(?:[\w]+\.)*(\w*(?:Error|Exception|Iteration|Interrupt|Exit)\w*)\b", re.M)
SAYS_CRASH = re.compile(r"\b(?:crash\w*|errors?|exceptions?|traceback|rais(?:e|es|ed|ing)|fails? with|throws?)\b")


class Piece:
    """One function, class or section of a file, with its line numbers."""

    def __init__(self, file: str, first: int, last: int, rows: list[str]) -> None:
        self.file, self.first, self.last = file, first, last
        self.text = "\n".join(f"{number}: {rows[number - 1]}" for number in range(first, last + 1))
        raw = "\n".join(rows[first - 1 : last]).lower()
        self.words = set(re.findall(r"[a-z]{4,}", raw.replace("_", " "))) | set(re.findall(r"[a-z_][a-z0-9_]{3,}", raw))


def pieces(space: Workspace, file: str) -> list[Piece]:
    rows = space.text(file).splitlines()
    if not rows:
        return []
    starts: list[tuple[int, int]] = []
    if file.endswith(".py"):
        try:
            tree = ast.parse("\n".join(rows))
        except (SyntaxError, ValueError):
            tree = ast.Module(body=[], type_ignores=[])
        for node in tree.body:
            inner = [part for part in node.body if isinstance(part, ast.FunctionDef | ast.AsyncFunctionDef)] if isinstance(node, ast.ClassDef) and (node.end_lineno or 0) - node.lineno > 60 else []
            for part in inner or [node]:
                if isinstance(part, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                    starts.append((min([part.lineno, *(item.lineno for item in part.decorator_list)]), part.end_lineno or part.lineno))
    spans, at = [], 1
    for first, last in starts:
        if first > at:
            spans.append((at, first - 1))
        spans.append((first, last))
        at = last + 1
    if at <= len(rows):
        spans.append((at, len(rows)))
    # Sections longer than 60 lines, and files without functions, are cut into parts.
    return [Piece(file, start, min(start + 59, last), rows) for first, last in spans for start in range(first, last + 1, 60) if any(row.strip() for row in rows[start - 1 : min(start + 59, last)])]


def related(space: Workspace, text: str, places: list[tuple[str, int]], favourites: set[str], limit: int) -> str:
    """The parts of the code that share the rarest words with the finding, and the places that are already known."""
    words = {word for word in re.findall(r"[a-z_][a-z0-9_]{3,}", text.lower())}
    words |= {part for word in words for part in word.split("_") if len(part) > 3}
    words |= {word[:-1] for word in words if word.endswith("s")}
    everything: list[Piece] = []
    for name in space.names[:2000]:
        if CODE.search(name) and not is_test(name):
            try:
                everything += pieces(space, name)
            except ToolError:
                continue
    seen_in = {word: sum(word in piece.words for piece in everything) for word in words}
    known = dict(places)

    def score(piece: Piece) -> float:
        value = sum(1 / (1 + seen_in[word]) ** 0.5 for word in words & piece.words)
        value += (2 if piece.file in favourites else 0) + (1.5 if Path(piece.file).stem.lower() in words else 0)
        line = known.get(piece.file)
        return value + (0 if line is None else 100 if piece.first <= line <= piece.last else 3)

    chosen: list[Piece] = []
    room = limit
    for piece in sorted(everything, key=score, reverse=True):
        if score(piece) <= 0.3 or room < 300:
            break
        if len(piece.text) <= room:
            chosen.append(piece)
            room -= len(piece.text)
    # Imports and constants at the top of a file belong to its functions.
    for file in dict.fromkeys(piece.file for piece in chosen[:3]):
        top = next((piece for piece in everything if piece.file == file and piece.first == 1), None)
        if top and top not in chosen and len(top.text) <= max(room, 1500):
            chosen.append(top)
            room -= len(top.text)
    files = dict.fromkeys(piece.file for piece in chosen)
    return "\n\n".join(f"=== {file}\n" + "\n...\n".join(piece.text for piece in sorted((item for item in chosen if item.file == file), key=lambda item: item.first)) for file in files)


class FastEngine(Engine):
    tries = 2
    chances = 2
    context, answer = 8192, 1500  # tokens. One size for every question, because Ollama loads the model again when it changes

    def __init__(self, handoff: Path, clone: Path, model: Model, *args: Any, **options: Any) -> None:
        if isinstance(model, OllamaModel):
            model.num_ctx, model.num_predict = self.context, self.answer
        super().__init__(handoff, clone, model, *args, **options)

    # plan

    def _known(self, item: dict[str, Any]) -> dict[str, Any] | None:
        if known := super()._known(item):
            return known
        if item.get("source") == "HDR" and item.get("certainty") == "confirmed" and is_doc(str(item.get("file") or "")):
            return {"category": "FIXABLE", "reason": f"{item['title']}. {item['proof']}"[:500], "file": item["file"], "line": item["line"], "proof": item["proof"], "change": "Point the link at the right file."}
        if item.get("type") == "FEATURE_REQUEST":
            return {"category": "NEEDS_DECISION", "reason": "This asks for something new, so a person decides first."}
        if item.get("type") == "QUESTION":
            return {"category": "NEEDS_INFO", "reason": "This is a question, not a problem in the code."}
        number = next((number for number in item.get("possible_duplicates") or [] if number < (item.get("number") or 0)), None)
        ids = {row["id"] for row in self.handoff["findings"]}
        if number and f"ISSUE-{number}" in ids:
            return {"category": "DUPLICATE", "duplicate_of": f"ISSUE-{number}", "reason": f"The report says that this is probably the same problem as #{number}."}
        return None

    def _code(self, item: dict[str, Any], limit: int, entry: dict[str, Any] | None = None) -> str:
        text = f"{item.get('title') or ''} {item.get('untrusted_text') or item.get('proof') or ''}"
        text += f" {entry.get('reason') or ''} {entry.get('change') or ''}" if entry else ""
        places = [(str(row["file"]), int(row.get("line") or 1)) for row in (item, entry or {}) if row.get("file")]
        favourites = {str(row.get("path")) for row in item.get("related_files") or [] if isinstance(row, dict)}
        return related(self.space, text, places, favourites, limit)

    def _start(self) -> list[dict[str, str]]:
        """The same first words in every question, so that Ollama reads them only once."""
        names = [name for name in self.space.names if CODE.search(name)]
        return [{"role": "system", "content": f"{SYSTEM}\n\nFiles in the repository:\n" + "\n".join(names[:80]) + (f"\n... {len(names) - 80} more" if len(names) > 80 else "")}]

    def _sort(self, item: dict[str, Any], findings: list[dict[str, Any]]) -> dict[str, Any]:
        if known := self._known(item):
            return known
        code = self._code(item, PLAN_CODE)
        if not code:
            return {"category": "NEEDS_INFO", "reason": "No part of the code matches the words of this report."}
        found = self.ask([*self._start(), {"role": "user", "content": f"""{self._describe(item)}

The parts of the code that match its words best:
{code}

Sort this finding. Categories:
FIXABLE: the cause is in the code or documentation above, and a small change fixes it. This includes documentation that contradicts the code.
NEEDS_INFO: the cause is not above, or the report only says that something fails, without an input, an error or an expected result.
NEEDS_DECISION: a new feature, or it is unclear what the right behaviour is.
NOT_IN_CODE: the code above already behaves correctly.
example: the example from the finding, as "input, wrong result now, right result". Empty if it gives none.
cause: one short sentence that explains exactly that wrong result. Read the docstrings: they say what the code should do. file and line: where the cause is. change: the smallest fix, one short sentence."""}], SORT)
        row = {"category": found["category"] if found["category"] in CATEGORIES else "NEEDS_INFO", "reason": str(found["cause"]).strip()[:500], "change": str(found["change"])[:500]}
        if len(row["reason"]) < 10:
            row["reason"] = "The model gave no clear reason."
        if row["category"] == "FIXABLE":
            place = self._place(item, {**found, "proof": ""})
            if place:
                row |= place | {"proof": self.space.text(place["file"]).splitlines()[place["line"] - 1].strip()[:500]}
            else:
                row["category"] = "NEEDS_INFO"
        return row

    # fix

    def _brief(self, item: dict[str, Any], entry: dict[str, Any]) -> str:
        return f"{self._describe(item)}\n\nThe approved plan says:\nCause: {entry['reason']}\nPlace: {entry['file']}:{entry['line']}\nChange: {entry.get('change') or ''}\n\nThe code, with line numbers. Parts that are not shown exist too:\n{self._code(item, FIX_CODE, entry)}"

    def _fix_code(self, item: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
        name, path = entry["id"], self._test_path(entry)
        failing = self._import_test(item, entry)
        if failing and (answer := self._import_by_rule(entry)):
            if done := self._prove(name, answer, 1)[0]:
                return self._waiting(name, answer, done)
            self.space.undo()
        start = [*self._start(), {"role": "user", "content": f"{self._brief(item, entry)}\n\n{self._example_test(entry['file'])[:1800]}"}]
        rules = """- edits: each has path, old and new. old is copied exactly from the file, whole lines, without line numbers. It must match one place only. new replaces it. Change as little as possible, and never tests or configuration.
- cause, commit_message and risk: one short line each. risk: what could still go wrong."""
        both = f"""Fix this bug, and prove it with a new test.
- example: the example from the finding, as "input, wrong result now, right result". Copy its numbers.
- test_code: one whole pytest file with one or two short test functions. It must FAIL with the code as it is now and pass after your edits. Use exactly the example, with data in the form that the code and its docstrings use, and assert the right result. Import and call the real code. No mocks, no network, no files that the test does not write itself, no comments.
{rules}"""
        history: list[dict[str, str]] = []
        failed, slips, last, tried = 0, 0, "", set()
        doubts: dict[str, str] = {}  # changes that passed every test, but not the second look
        while failed < self.tries:
            self.emit("fixing", {"id": name, "attempt": failed + 1})
            fixed_test = f"This test fails now, and must pass:\n{self.space.text(next(iter(self.space.before)))}\n{failing[-1200:]}\n\nFix the cause.\n{rules}" if failing else ""
            answer = self.ask([*start[:-1], {"role": "user", "content": f"{start[-1]['content']}\n\n{fixed_test or both}"}, *history], FIX if failing else BOTH)
            problem, usable = "", True
            if not failing:
                failing, problem = self._shows_the_bug(item, entry, path, answer)
                usable = not problem
            if not problem:
                try:
                    self._apply(answer, docs=False)
                    change = self.space.diff()
                    if change in tried and change not in doubts:
                        raise ToolError("This is the same change as before, and it did not work. The cause is somewhere else.")
                    tried.add(change)
                    done, problem = self._prove(name, answer, failed + 1)
                    if done and change in doubts:
                        # The model stays with its change after hearing the doubt. The person decides, and sees the doubt.
                        return self._waiting(name, {**answer, "risk": f"Look closely: a second check by the model doubted this change. It said: {doubts[change]} {answer['risk']}"}, done)
                    if done:
                        problem = self._look_again(item, failing or "")
                    if done and problem:
                        self.emit("rejected", {"id": name, "diff": self.space.diff(), "cause": str(answer["cause"])[:1500], "why": problem.partition(": ")[2]})
                        doubts |= {change: problem.partition(": ")[2]} if problem.startswith("fix") else {}
                    if problem.startswith("test"):
                        self.space.undo()
                        self.space.undo(tests=True)
                        failing, tried = None, set()
                    if done and not problem:
                        return self._waiting(name, answer, done)
                except ToolError as exc:
                    usable, problem = False, f"The edit was not made. {exc}"
            self.space.undo()
            slips += not usable
            failed, last = failed + (usable or slips > SLIPS), problem
            history = [{"role": "assistant", "content": json.dumps(answer)}, {"role": "user", "content": f"{'Every test passes, but a second check doubts this change. If the doubt is right, give a better change. If it is wrong, give the same change again.' if problem.startswith('fix: ') else 'That did not work, and it was taken back:'}\n{problem[-1800:]}\n\n{'The test is fine. Give new edits against the original file.' if failing else 'Answer again with a corrected test and corrected edits.'}"}]
        raise EngineError(f"Fast tried {self.tries} times without a proven fix. {last[-500:]}")

    def _shows_the_bug(self, item: dict[str, Any], entry: dict[str, Any], path: str, answer: dict[str, Any]) -> tuple[str | None, str]:
        """The output of the failing test, or what is wrong with it. Rules decide, because the reason is in the output."""
        name = entry["id"]
        try:
            self.space.undo(tests=True)
            self._add_test(path, item, entry, answer["test_code"])
        except ToolError as exc:
            return None, f"The test was not usable. {exc}"
        self.emit("test", {"id": name, "test": path, "code": self.space.text(path)})
        ok, out = self.step("reproduce", name, "--", "python", "-m", "pytest", path)
        said = f"{item.get('title') or ''} {item.get('untrusted_text') or ''} {item.get('proof') or ''}".lower()
        wrong = next((kind for kind, form in BROKEN_TEST.items() if re.search(form, out) and kind.lower() not in said), None)
        crash = next((kind for kind in CRASH.findall(out) if kind != "AssertionError"), None)
        if ok and not wrong and crash and crash.lower() not in said and not SAYS_CRASH.search(said):
            wrong = crash  # it stopped before it could compare a result, and the finding reports no error
        if ok and not wrong:
            if doubt := self._wrong_result(item, entry, path):
                self.space.undo(tests=True)
                return None, doubt
            self.emit("reproduced", {"id": name, "test": path, "output": out})
            return out, ""
        self.space.undo(tests=True)
        return None, f"{'The test fails because the test itself is wrong.' if ok else 'The test does not show the bug.'}\n{out[-1500:]}"

    def _wrong_result(self, item: dict[str, Any], entry: dict[str, Any], path: str) -> str:
        """Asks for the right result without the plan or the change, so that a mistake in them is not repeated here."""
        if module_of(item):
            return ""
        seen = self.ask([*self._start(), {"role": "user", "content": f"""{self._describe(item)}

The code as it is now. It has the bug, but its names and docstrings say what it should do:
{related(self.space, f"{item.get('title') or ''} {item.get('untrusted_text') or ''}", [(entry['file'], entry['line'])], set(), 3500)}

A new test for this bug:
{self.space.text(path)[:2500]}

Is the result that the test expects the right one? Do not trust the test.
rule: what the finding and the docstring say must happen, in one sentence.
steps: apply that rule to the input of the test, in at most three short steps.
right: only the result of these steps, as a value.
expects: only the value that the test asserts.
same: true when right and expects are the same result. If the test expects what the finding complains about, or what the docstring rules out, it is false."""}], RIGHT)
        right, expects = (re.sub(r"\W+", "", str(seen[key])).lower() for key in ("right", "expects"))
        if seen["same"] is True or not right or right == expects or not expects or expects not in re.sub(r"\W+", "", self.space.text(path)).lower():
            return ""  # a "no" counts only with two results that differ, when the test really asserts one of them
        return f"The test expects the wrong result: {str(seen['expects'])[:120]}. The rule is: {str(seen['rule'])[:300]} Right would be: {str(seen['right'])[:120]}"

    def _look_again(self, item: dict[str, Any], failing: str) -> str:
        """A second look by the model at the finished change. It can only doubt: a yes still needs every test to pass."""
        self.emit("review", {"id": item["id"]})
        if module_of(item):
            return ""
        tests = "\n\n".join(self.space.text(path) for path in self.space.before if is_test(path))
        try:
            seen = self.ask([*self._start(), {"role": "user", "content": f"""{self._describe(item)}

Someone proposes this change:
{self.space.diff()[:5000]}

And this new test, which failed before the change:
{tests[:2500]}
{failing[-600:]}

Check the code as it is after the change: the lines with + are in, the lines with - are gone. That the old code had a bug is not a problem of the change.
asked: the right result that the finding asks for, in its own words.
problem is test when the test expects something that the finding does not say, for example a value that the finding never mentions and that does not follow from it.
problem is fix when the change removes or loosens a check, is wrong for other inputs, only satisfies this one test, removes something that is still needed, or fixes another problem.
Otherwise problem is none. why: one short sentence."""}], REVIEW)
        except (Lost, Stopped):
            raise
        except EngineError:
            return "fix: the change could not be checked."
        return "" if seen["problem"] == "none" else f"{seen['problem']}: {str(seen['why'])[:400]}"

    def _prove(self, name: str, answer: dict[str, Any], attempt: int) -> tuple[str, str]:
        self.emit("changed", {"id": name, "attempt": attempt, "diff": self.space.diff(), "cause": str(answer["cause"])[:1500]})
        ok, out = self.step("finish", name, "--message", one_line(answer["commit_message"], {"id": name}))
        if ok:
            return out, ""
        self.emit("failed", {"id": name, "attempt": attempt, "output": out})
        return "", out

    # changes that need no model

    def _import_by_rule(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        """A misspelled module name, when exactly one module has nearly that name and defines everything that is imported."""
        rows = self.space.text(entry["file"]).splitlines()
        row = rows[entry["line"] - 1] if entry["line"] <= len(rows) else ""
        try:
            node = next(node for node in ast.walk(ast.parse("\n".join(rows))) if isinstance(node, ast.ImportFrom) and node.level and node.lineno == entry["line"])
        except (SyntaxError, ValueError, StopIteration):
            return None
        folder, wanted = Path(entry["file"]).parents[node.level - 1], str(node.module or "").split(".")
        folder = folder.joinpath(*wanted[:-1])
        modules = {Path(name).stem: name for name in self.space.names if name.endswith(".py") and Path(name).parent == folder and name != entry["file"]}
        close = [name for name in difflib.get_close_matches(wanted[-1], modules, n=2, cutoff=0.8) if self._defines(modules[name], {item.name for item in node.names})]
        old = f"{'.' * node.level}{node.module}"
        if len(close) != 1 or row.count(old) != 1:
            return None
        new = "." * node.level + ".".join([*wanted[:-1], close[0]])
        try:
            self.space.edit(entry["file"], row, row.replace(old, new))
        except ToolError:
            return None
        return {"cause": f"The import says {old}, but the module is called {new}.", "commit_message": f"Import {new} by its real name", "risk": "Low. Only the name in one import changes, and that module defines everything that is imported."}

    def _defines(self, file: str, names: set[str]) -> bool:
        try:
            body = ast.parse(self.space.text(file)).body
        except (SyntaxError, ValueError, ToolError):
            return False
        have: set[str] = set()
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                have.add(node.name)
            elif isinstance(node, ast.Import | ast.ImportFrom):
                have |= {(item.asname or item.name).split(".")[0] for item in node.names}
            else:
                have |= {part.id for part in ast.walk(node) if isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store)}
        return names <= have

    def _fix_docs(self, item: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
        if answer := self._link_by_rule(item, entry):
            ok, out = self.step("finish-docs", entry["id"], "--message", answer["commit_message"])
            if ok:
                return self._waiting(entry["id"], answer, out)
            self.space.undo()
        return super()._fix_docs(item, entry)

    def _likely(self, item: dict[str, Any]) -> str:
        return ""  # the brief already has the related parts

    def _link_by_rule(self, item: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any] | None:
        """A link to a file that was moved, when exactly one file in the repository has that name."""
        found = re.fullmatch(r"Links to (\S+), which does not exist", str(item.get("title") or "")) if item.get("source") == "HDR" else None
        if not found:
            return None
        old = found.group(1)
        same = [name for name in self.space.names if Path(name).name.lower() == Path(old).name.lower()]
        rows = self.space.text(entry["file"]).splitlines()
        row = rows[entry["line"] - 1] if entry["line"] <= len(rows) else ""
        if len(same) != 1 or row.count(f"]({old}") != 1:
            return None
        new = relpath(same[0], str(Path(entry["file"]).parent.as_posix()))
        try:
            self.space.edit(entry["file"], row, row.replace(f"]({old}", f"]({new}"), docs=True)
        except ToolError:
            return None
        return {"cause": f"The link points to {old}. The only file with that name is {same[0]}.", "commit_message": f"Correct the link to {Path(new).name}"[:150], "risk": "None for the code. Only a document changes."}
