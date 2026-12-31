"""Fast mode: what rules decide without a model, and that a wrong change does not get through."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services import hdr_fast
from app.services.hdr_engine import FIX
from app.services.hdr_fast import FastEngine, related
from app.services.hdr_tools import HDR, Workspace, loosened, weak_test
from test_hdr_engine import GOOD_EDIT, GOOD_TEST, box, git, untouched  # noqa: F401


class Quick:
    """Answers from lists. The last answer repeats."""

    cause = "It divides by three."

    def __init__(self, tests=(GOOD_TEST,), edits=(GOOD_EDIT,), reviews=("none",), right=None) -> None:
        self.tests, self.edits, self.reviews, self.asked = list(tests), list(edits), list(reviews), []
        self.right = right or {"right": "2", "expects": "2"}  # says no, but both results agree

    def take(self, rows):
        return rows.pop(0) if len(rows) > 1 else rows[0]

    def ask(self, messages, schema, alive):
        alive()
        self.asked.append(schema)
        if schema is hdr_fast.SORT:
            return {"example": "", "cause": self.cause, "category": "FIXABLE", "file": "src/calc.py", "line": 2, "change": "divide by two"}
        if schema is hdr_fast.REVIEW:
            return {"asked": "", "why": "wrong for other inputs", "problem": self.take(self.reviews)}
        if schema is hdr_fast.RIGHT:
            return {"rule": "Half of the value.", "steps": "Four divided by two.", "same": False} | self.right
        assert schema in (FIX, hdr_fast.BOTH)
        answer = {"cause": "It divided by three.", "edits": [self.take(self.edits)], "commit_message": "Fix half", "risk": "None known."}
        return answer | ({"example": "", "test_code": self.take(self.tests)} if schema is hdr_fast.BOTH else {})


def start(box, model, change=None) -> FastEngine:  # noqa: F811
    clone, handoff = box
    if change:
        change(clone, handoff)
    engine = FastEngine(handoff, clone, model)
    engine.begin()
    engine.plan()
    return engine


def rewrite(handoff: Path, clone: Path, findings: list[dict]) -> None:
    data = json.loads(handoff.read_text(encoding="utf-8"))
    data.pop("checksum")
    data |= {"findings": findings, "commit": git(clone, "rev-parse", "HEAD").strip()}
    handoff.write_text(json.dumps(data | {"checksum": HDR.checksum(data)}), encoding="utf-8")


def fix(engine: FastEngine, name: str = "ISSUE-1") -> dict:
    engine.approve([name], run_tests=True)
    return engine.fix(name)


def test_one_question_for_the_plan_two_for_the_fix(box) -> None:  # noqa: F811
    model = Quick()
    engine = start(box, model)
    assert fix(engine)["status"] == "WAITING"
    assert model.asked == [hdr_fast.SORT, hdr_fast.BOTH, hdr_fast.RIGHT, hdr_fast.REVIEW]


@pytest.mark.parametrize("model", [
    Quick(tests=[GOOD_TEST.replace("== 2", "== 4 / 3")]),  # passes on the wrong code
    Quick(tests=["from calc import nothing\n\n\ndef test_x():\n    assert nothing(4) == 2\n"]),  # fails, but only because the test is wrong
    Quick(tests=[GOOD_TEST.replace("half(4)", "half(4, 5)")]),
    Quick(edits=[{"path": "src/calc.py", "old": "    return value / 3", "new": "    return value"}]),  # does not fix it
    Quick(edits=[{"path": "src/calc.py", "old": "    return value / 3", "new": "    return 2"}]),  # breaks another test
    Quick(edits=[{"path": "tests/test_calc.py", "old": "    assert half(0) == 0", "new": "    pass"}]),
    Quick(reviews=["fix"], edits=[GOOD_EDIT, {**GOOD_EDIT, "new": "    return value * 0.5"}]),  # two different changes, both doubted
    Quick(reviews=["test"]),
    Quick(right={"right": "3", "expects": "2"}),  # the test expects a wrong result
    Quick(tests=[GOOD_TEST.replace("half(4)", "half([4])")]),  # crashes, although the finding reports a wrong result
])
def test_two_failed_tries_end_without_a_change(box, model) -> None:  # noqa: F811
    result = fix(start(box, model))
    assert result["status"] == "STOPPED" and untouched(box[0])


def test_a_second_try_can_work(box) -> None:  # noqa: F811
    model = Quick(edits=[{"path": "src/calc.py", "old": "    return value / 3", "new": "    return value"}, GOOD_EDIT])
    assert fix(start(box, model))["status"] == "WAITING"
    assert model.asked.count(hdr_fast.BOTH) == 1  # the proven test stays


def test_rules_sort_what_needs_no_model(box) -> None:  # noqa: F811
    def change(clone, handoff):
        base = {"title": "x", "untrusted_text": "y"}
        rewrite(handoff, clone, [
            {"id": "ISSUE-1", "number": 1, "type": "BUG", **base, "title": "half is wrong"},
            {"id": "ISSUE-2", "number": 2, "type": "FEATURE_REQUEST", **base},
            {"id": "ISSUE-3", "number": 3, "type": "QUESTION", **base},
            {"id": "ISSUE-4", "number": 4, "type": "BUG", **base, "possible_duplicates": [1]},
            {"id": "ISSUE-5", "number": 5, "type": "BUG", "title": "zzz", "untrusted_text": "qqq"},
        ])
    model = Quick()
    engine = start(box, model, change)
    rows = {row["id"]: row["category"] for row in HDR.read(engine.folder / "plan.json", "x")["findings"]}
    assert rows == {"ISSUE-1": "FIXABLE", "ISSUE-2": "NEEDS_DECISION", "ISSUE-3": "NEEDS_INFO", "ISSUE-4": "DUPLICATE", "ISSUE-5": "NEEDS_INFO"}
    assert model.asked == [hdr_fast.SORT]


def broken(files: dict[str, str]):
    def change(clone, handoff):
        for name, text in files.items():
            (clone / name).parent.mkdir(parents=True, exist_ok=True)
            (clone / name).write_text(text, encoding="utf-8", newline="\n")
        git(clone, "add", "-A", "-f")
        git(clone, "commit", "-qm", "y")
        rewrite(handoff, clone, [])
    return change


PACKAGE = {"src/shop/__init__.py": "", "src/shop/address.py": "def line():\n    return 1\n", "src/shop/page.py": "from .adress import line\n\n\ndef page():\n    return line()\n"}


def test_a_misspelled_import_is_corrected_without_a_model(box) -> None:  # noqa: F811
    model = Quick()
    engine = start(box, model, broken(PACKAGE | {"tests/conftest.py": "import sys\nsys.path.insert(0, 'src')\n"}))
    result = fix(engine, "HDR-1")
    assert result["status"] == "WAITING" and "+from .address import line" in result["diff"] and not model.asked


@pytest.mark.parametrize("files", [PACKAGE | {"src/shop/adresss.py": "def line():\n    return 2\n"}, PACKAGE | {"src/shop/address.py": "def other():\n    return 1\n"}])
def test_an_unclear_import_is_not_guessed(box, files) -> None:  # noqa: F811
    engine = start(box, Quick(), broken(files))
    assert engine._import_by_rule({"file": "src/shop/page.py", "line": 1}) is None


def test_a_moved_document_is_linked_again_without_a_model(box) -> None:  # noqa: F811
    model = Quick()
    engine = start(box, model, broken({"docs/guide/setup.md": "# Setup\n", "docs/index.md": "See [the setup](setup.md).\n"}))
    result = fix(engine, "HDR-1")
    assert result["status"] == "WAITING" and "+See [the setup](guide/setup.md)." in result["diff"] and not model.asked


def test_only_related_code_is_sent(tmp_path) -> None:
    git(tmp_path, "init", "-q")
    body = "\n\n".join(f"def filler_{n}():\n    return {n}\n" for n in range(400))
    (tmp_path / "big.py").write_text(f"RATE = 3\n\n\n{body}\n\ndef late_fee(days):\n    return days * RATE\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    text = related(Workspace(tmp_path), "The late fee is wrong", [], set(), 6000)
    assert "def late_fee" in text and "RATE = 3" in text and len(text) < 6500 and "filler_7()" not in text


def test_a_plan_stops_starting_new_work_when_the_time_is_over(box) -> None:  # noqa: F811
    def change(clone, handoff):
        rewrite(handoff, clone, [{"id": f"ISSUE-{n}", "number": n, "type": "BUG", "title": "half is wrong", "untrusted_text": "x"} for n in range(1, 6)])
    change(*box)
    engine = FastEngine(box[1], box[0], Quick())
    engine.begin()
    rows = [row["category"] for row in engine.plan(8, seconds=0)["findings"]]
    assert "NOT_READ" in rows and "FIXABLE" in rows




CHECK = "def valid(email):\n    if not email:\n        raise ValueError('empty')\n    return '@' in email and email.endswith('.com')\n"


@pytest.mark.parametrize("new", [
    CHECK.replace("return '@' in email and email.endswith('.com')", "return True"),
    CHECK.replace("    if not email:\n        raise ValueError('empty')\n", ""),
    CHECK.replace(" and email.endswith('.com')", ""),
])
def test_a_change_that_takes_a_check_away_is_refused(new) -> None:
    assert loosened(CHECK, new)


@pytest.mark.parametrize("new", [
    CHECK.replace("'.com')", "('.com', '.in'))"),
    CHECK.replace("email.endswith", "email.lower().endswith"),
    CHECK.replace("if not email:", "if not email or email.isspace():"),
])
def test_a_corrected_check_is_allowed(new) -> None:
    assert loosened(CHECK, new) is None


def test_a_check_that_goes_away_never_reaches_the_person(box) -> None:  # noqa: F811
    change = broken({"src/calc.py": "def half(value):\n    return value / 2\n\n\ndef allowed(mail):\n    return mail.endswith('.com')\n"})
    def both(clone, handoff):
        change(clone, handoff)
        rewrite(handoff, clone, [{"id": "ISSUE-1", "number": 1, "type": "BUG", "title": "half allowed mail", "untrusted_text": "allowed fails"}])
    model = Quick(tests=["import sys\nsys.path.insert(0, 'src')\nfrom calc import allowed\n\n\ndef test_a():\n    assert allowed('a@demo')\n"], edits=[{"path": "src/calc.py", "old": "    return mail.endswith('.com')", "new": "    return True"}])
    result = fix(start(box, model, both))
    assert result["status"] == "STOPPED" and "loosens a check" in result["reason"] and untouched_tree(box[0])


def untouched_tree(clone) -> bool:
    return not git(clone, "status", "--porcelain")


WEIGHT = "I ordered 3 parcels of 500 grams. The app says 620 grams. With the box it should be 1620."


@pytest.mark.parametrize(("source", "said", "why"), [
    ("def test_a():\n    assert total([500]) == 1860\n", WEIGHT, "1620"),
    ("def test_a():\n    assert total([500]) == 1620\n", WEIGHT, None),
    ("def test_a():\n    assert text() == '1620 grams'\n", WEIGHT, None),
    ("assert total([500]) == 1620\n", WEIGHT, "test_"),
    ("def test_a():\n    # nothing yet\n    pass\n", "It fails", "test_"),
    ("import pytest\n\ndef test_a():\n    with pytest.raises(ValueError):\n        day()\n", "Wrong day", "ValueError"),
    ("import pytest\n\ndef test_a():\n    with pytest.raises(ValueError):\n        day()\n", "It should raise ValueError", None),
    ("def test_a():\n    assert day() == 5\n", "Since version 2.0 the day is wrong. It should work as before.", None),
    ("def test_a():\n    assert place() == (1, 2)\n", "Expected the marker on the city, but it is about 300 km to the south.", None),
    ("def test_a():\n    assert pages(60) == 2\n", "I expected 3 pages.", "3"),
])
def test_a_test_that_misses_the_report_is_refused(source, said, why) -> None:
    found = weak_test(source, said, "def total(rows): ...")
    assert found is None if why is None else why in found


@pytest.mark.parametrize(("old", "new"), [
    ("2:     return value / 3", "2:     return value / 2"),
    ("    def half(value):\n        return value / 3", "    def half(value):\n        return value / 2"),
])
def test_small_slips_in_an_edit_are_put_right(box, old, new) -> None:  # noqa: F811
    space = Workspace(box[0])
    space.edit("src/calc.py", old, new)
    assert space.text("src/calc.py") == "def half(value):\n    return value / 2\n"


def test_the_same_edit_is_not_tried_twice(box) -> None:  # noqa: F811
    model = Quick(edits=[{"path": "src/calc.py", "old": "    return value / 3", "new": "    return value"}])
    engine = start(box, model)
    seen: list[str] = []
    engine.emit = lambda kind, data: seen.append(kind)
    assert fix(engine)["status"] == "STOPPED" and seen.count("changed") == 1


def test_a_model_that_repeats_itself_is_stopped() -> None:
    from app.services.hdr_engine import loops
    assert loops('{"example": "' + "The result is wrong because the box is counted once. " * 20)
    assert not loops("\n".join(f"    assert price({n}) == {n * 2}  # row {n}" for n in range(60)))


def test_a_doubted_change_that_the_model_keeps_is_shown_with_the_doubt(box) -> None:  # noqa: F811
    engine = start(box, Quick(reviews=["fix"]))
    result = fix(engine)
    assert result["status"] == "WAITING"
    assert result["risk"].startswith("Look closely: a second check by the model doubted this change. It said: wrong for other inputs")


@pytest.mark.parametrize(("cause", "category"), [
    ("The functions `half` and other_name are not defined in this file.", "NEEDS_INFO"),  # half is right there
    ("double is not defined in this file, so the call fails.", "FIXABLE"),
    ("half() divides by three. A default value is not defined.", "FIXABLE"),
    ("one, two, and half() were never defined.", "NEEDS_INFO"),
    ("The check in " + "a" * 400 + " reads the wrong value.", "FIXABLE"),  # a pattern for the whole list never came back from this
    ("a, and and and, " * 30 + "x are not defined.", "FIXABLE"),
])
def test_a_cause_that_the_file_contradicts_is_not_offered_as_a_fix(box, cause, category) -> None:  # noqa: F811
    model = Quick()
    model.cause = cause
    engine = start(box, model)
    row = next(item for item in HDR.read(engine.folder / "plan.json", "x")["findings"] if item["id"] == "ISSUE-1")
    assert row["category"] == category
