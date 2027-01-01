"""The separate test repository for HDR: a small library program with 10 planted bugs.

Each bug has a hidden test that HDR never sees, and a reference fix that is used only to check the
hidden test. The 10 bugs were fixed before the model first ran on them.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

NAME = "example-org-that-is-not-real/bookshelf"
FILES = {
"README.md": """# Bookshelf

A small library program: books, members, loans and reports.

## Loans

A loan runs for 21 days. A member can renew it twice. After the due date, a fee is charged for every day.

## Search

`bookshelf.search.find` looks in titles and authors.

## Tests

Run `python -m pytest`.
""",
"pyproject.toml": '[project]\nname = "bookshelf"\nversion = "0.3.0"\nrequires-python = ">=3.10"\n\n[tool.pytest.ini_options]\npythonpath = ["src"]\ntestpaths = ["tests"]\n',
".gitignore": "__pycache__/\n.pytest_cache/\n",
"docs/members.md": "# Members\n\nA member has a name and an email address. A member can hold five loans at a time.\n",
"src/bookshelf/__init__.py": '"""A small library program."""\n\n__version__ = "0.3.0"\n',
"src/bookshelf/models.py": '''"""The things a library keeps track of."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


class Book:
    def __init__(self, title: str, author: str, isbn: str = "", pages: int = 0, tags: list[str] = []):
        self.title = title
        self.author = author
        self.isbn = isbn
        self.pages = pages
        self.tags = tags

    def add_tag(self, tag: str) -> None:
        tag = tag.strip().lower()
        if tag and tag not in self.tags:
            self.tags.append(tag)

    def __repr__(self) -> str:
        return f"Book({self.title!r}, {self.author!r})"


@dataclass
class Member:
    name: str
    email: str
    loans: list["Loan"] = field(default_factory=list)


@dataclass
class Loan:
    book: Book
    member: Member
    start: date
    due: date
    renewals: int = 0
    returned: date | None = None
''',
"src/bookshelf/config.py": '''"""Settings from an ini file. Every setting has a default."""
from __future__ import annotations

from configparser import ConfigParser
from pathlib import Path

DEFAULTS = {"loan_days": 14, "max_loans": 5, "max_renewals": 2, "fee_per_day": 0.25}


def load(path: str | Path | None = None) -> dict:
    """The defaults, changed by the [library] section of the file."""
    settings = dict(DEFAULTS)
    if path is None:
        return settings
    parser = ConfigParser()
    parser.read(path, encoding="utf-8")
    if parser.has_section("library"):
        for key, value in parser.items("library"):
            if key in DEFAULTS:
                settings[key] = value
    return settings
''',
"src/bookshelf/loans.py": '''"""Lending books, renewing loans and taking books back."""
from __future__ import annotations

from datetime import date, timedelta

from bookshelf import config
from bookshelf.models import Book, Loan, Member


class LoanError(Exception):
    """The loan is not possible. The text says why."""


def lend(book: Book, member: Member, today: date, settings: dict | None = None) -> Loan:
    settings = settings or config.load()
    open_loans = [loan for loan in member.loans if loan.returned is None]
    if len(open_loans) >= settings["max_loans"]:
        raise LoanError(f"{member.name} already has {len(open_loans)} loans")
    loan = Loan(book, member, today, today + timedelta(days=settings["loan_days"]))
    member.loans.append(loan)
    return loan


def renew(loan: Loan, settings: dict | None = None) -> Loan:
    settings = settings or config.load()
    if loan.returned is not None:
        raise LoanError("This book was already returned")
    if loan.renewals >= settings["max_renewals"]:
        raise LoanError("This loan cannot be renewed again")
    loan.due += timedelta(days=settings["loan_days"])
    loan.renewals += 1
    return loan


def give_back(loan: Loan, today: date) -> Loan:
    if loan.returned is not None:
        raise LoanError("This book was already returned")
    loan.returned = today
    return loan
''',
"src/bookshelf/fees.py": '''"""Fees for books that come back late."""
from __future__ import annotations

from datetime import date

from bookshelf.models import Loan

MAX_FEE = 10.0


def days_late(loan: Loan, today: date) -> int:
    """Whole days after the due date. A book returned on the due date is not late."""
    end = loan.returned or today
    if end < loan.due:
        return 0
    return (end - loan.due).days + 1


def fee(loan: Loan, today: date, per_day: float = 0.25) -> float:
    return min(MAX_FEE, round(days_late(loan, today) * per_day, 2))
''',
"src/bookshelf/isbn.py": '''"""Checks book numbers, in the old form with 10 digits and the new form with 13."""
from __future__ import annotations


def clean(text: str) -> str:
    return text.replace("-", "").replace(" ", "").upper()


def valid(text: str) -> bool:
    number = clean(text)
    if len(number) == 10:
        return _valid_10(number)
    if len(number) == 13:
        return _valid_13(number)
    return False


def _valid_10(number: str) -> bool:
    if not number.isdigit():
        return False
    total = sum((10 - place) * int(digit) for place, digit in enumerate(number))
    return total % 11 == 0


def _valid_13(number: str) -> bool:
    if not number.isdigit():
        return False
    total = sum(int(digit) * (3 if place % 2 else 1) for place, digit in enumerate(number))
    return total % 10 == 0
''',
"src/bookshelf/search.py": '''"""Finds books by words in the title or the author."""
from __future__ import annotations

from bookshelf.models import Book


def matches(book: Book, words: str) -> bool:
    """True when every word is in the title or in the author's name."""
    title = book.title.lower()
    for word in words.lower().split():
        if word not in title and word not in book.author:
            return False
    return True


def find(books: list[Book], words: str) -> list[Book]:
    if not words.strip():
        return []
    return [book for book in books if matches(book, words)]


def by_tag(books: list[Book], tag: str) -> list[Book]:
    tag = tag.strip().lower()
    return [book for book in books if tag in book.tags]
''',
"src/bookshelf/export.py": '''"""Writes the list of books as CSV text, for spreadsheets."""
from __future__ import annotations

from bookshelf.models import Book

COLUMNS = ["title", "author", "isbn", "pages"]


def to_csv(books: list[Book]) -> str:
    """One line for the column names, then one line for each book. Lines end with a line feed."""
    lines = [",".join(COLUMNS)]
    for book in books:
        lines.append(",".join(str(getattr(book, column)) for column in COLUMNS))
    return "\\n".join(lines) + "\\n"
''',
"src/bookshelf/reading.py": '''"""How long it takes to read a book."""
from __future__ import annotations

import math

from bookshelf.models import Book

PAGES_PER_HOUR = 40


def hours(book: Book) -> int:
    """Whole hours, rounded up. A started hour counts."""
    return math.floor(book.pages / PAGES_PER_HOUR)


def total_hours(books: list[Book]) -> int:
    return sum(hours(book) for book in books)
''',
"src/bookshelf/reservations.py": '''"""Waiting lists for books that are lent out."""
from __future__ import annotations

from bookshelf.models import Book, Member


class WaitingList:
    """Members wait in the order in which they asked."""

    def __init__(self, book: Book):
        self.book = book
        self.members: list[Member] = []

    def join(self, member: Member) -> int:
        """Adds a member and returns their place, starting at 1."""
        if member in self.members:
            return self.members.index(member) + 1
        self.members.append(member)
        return len(self.members)

    def leave(self, member: Member) -> None:
        if member in self.members:
            self.members.remove(member)

    def next(self) -> Member | None:
        """Takes the member who has waited longest off the list."""
        return self.members.pop(0) if self.members else None
''',
"src/bookshelf/text.py": '''"""Small helpers for text in tables."""
from __future__ import annotations


def shorten(text: str, width: int) -> str:
    """Cuts long text and ends it with three dots. The result is never longer than width."""
    if len(text) <= width:
        return text
    return text[: max(0, width - 3)] + "..."


def table(rows: list[tuple[str, str]], width: int = 30) -> str:
    return "\\n".join(f"{shorten(left, width):<{width}}  {right}" for left, right in rows)
''',
"src/bookshelf/overview.py": '''"""The daily overview for the front desk."""
from __future__ import annotations

from datetime import date

from .models import Loan
from .texts import table


def due_today(loans: list[Loan], today: date) -> list[Loan]:
    return [loan for loan in loans if loan.returned is None and loan.due == today]


def overview(loans: list[Loan], today: date) -> str:
    """One line for each book that is due today, with the member's name."""
    rows = [(loan.book.title, loan.member.name) for loan in due_today(loans, today)]
    return table(rows) if rows else "Nothing is due today."
''',
"src/bookshelf/labels.py": '''"""Labels for the back of a book."""
from __future__ import annotations

from bookshelf.models import Book


def shelf_mark(book: Book) -> str:
    """Three letters of the author's last name, then the first letter of the title."""
    last = book.author.split()[-1] if book.author.split() else "???"
    return f"{last[:3].upper()} {book.title[:1].upper()}"


def label(book: Book) -> str:
    lines = [shelf_mark(book), book.title]
    if book.isbn
        lines.append(book.isbn)
    return "\\n".join(lines)
''',
"tests/test_loans.py": '''from datetime import date

import pytest

from bookshelf.loans import LoanError, give_back, lend, renew
from bookshelf.models import Book, Member

DAY = date(2026, 3, 2)


def member():
    return Member("Asha", "asha@example.invalid")


def test_a_loan_ends_after_two_weeks():
    assert lend(Book("Emma", "Jane Austen"), member(), DAY).due == date(2026, 3, 16)


def test_a_member_can_hold_five_loans():
    reader = member()
    for number in range(5):
        lend(Book(f"Book {number}", "A"), reader, DAY)
    with pytest.raises(LoanError):
        lend(Book("Book 6", "A"), reader, DAY)


def test_a_loan_is_renewed_twice_at_most():
    loan = lend(Book("Emma", "Jane Austen"), member(), DAY)
    renew(loan)
    renew(loan)
    with pytest.raises(LoanError):
        renew(loan)


def test_a_returned_book_cannot_be_returned_again():
    loan = give_back(lend(Book("Emma", "Jane Austen"), member(), DAY), DAY)
    with pytest.raises(LoanError):
        give_back(loan, DAY)
''',
"tests/test_fees.py": '''from datetime import date

from bookshelf.fees import MAX_FEE, fee
from bookshelf.models import Book, Loan, Member


def loan():
    return Loan(Book("Emma", "Jane Austen"), Member("Asha", "a@example.invalid"), date(2026, 3, 2), date(2026, 3, 16))


def test_no_fee_before_the_due_date():
    assert fee(loan(), date(2026, 3, 10)) == 0


def test_the_fee_has_a_limit():
    assert fee(loan(), date(2027, 3, 10)) == MAX_FEE
''',
"tests/test_isbn.py": '''from bookshelf.isbn import valid


def test_new_form():
    assert valid("978-0-306-40615-7")
    assert not valid("978-0-306-40615-8")


def test_old_form():
    assert valid("0-306-40615-2")
    assert not valid("0-306-40615-3")


def test_other_lengths():
    assert not valid("12345")
''',
"tests/test_search.py": '''from bookshelf.models import Book
from bookshelf.search import by_tag, find

EMMA = Book("Emma", "jane austen", tags=["novel"])
DUNE = Book("Dune", "frank herbert", tags=["space"])


def test_title():
    assert find([EMMA, DUNE], "emma") == [EMMA]


def test_nothing_to_search():
    assert find([EMMA, DUNE], "  ") == []


def test_tag():
    assert by_tag([EMMA, DUNE], " Space ") == [DUNE]
''',
"tests/test_export.py": '''from bookshelf.export import to_csv
from bookshelf.models import Book


def test_one_book():
    assert to_csv([Book("Emma", "Jane Austen", "0306406152", 474)]) == "title,author,isbn,pages\\nEmma,Jane Austen,0306406152,474\\n"


def test_no_books():
    assert to_csv([]) == "title,author,isbn,pages\\n"
''',
"tests/test_reading.py": '''from bookshelf.models import Book
from bookshelf.reading import hours, total_hours


def test_full_hours():
    assert hours(Book("Emma", "Jane Austen", pages=480)) == 12


def test_a_started_hour_counts():
    assert hours(Book("Short", "A", pages=50)) == 2


def test_no_books():
    assert total_hours([]) == 0
''',
"tests/test_reservations.py": '''from bookshelf.models import Book, Member
from bookshelf.reservations import WaitingList


def test_places():
    waiting = WaitingList(Book("Emma", "Jane Austen"))
    asha, ben = Member("Asha", "a@example.invalid"), Member("Ben", "b@example.invalid")
    assert waiting.join(asha) == 1
    assert waiting.join(ben) == 2
    assert waiting.join(asha) == 1


def test_an_empty_list():
    assert WaitingList(Book("Emma", "Jane Austen")).next() is None
''',
"tests/test_text.py": '''from bookshelf.text import shorten


def test_shorten():
    assert shorten("A long title", 8) == "A lon..."
    assert shorten("Short", 8) == "Short"
''',
"tests/test_config.py": '''from bookshelf import config


def test_defaults():
    assert config.load()["loan_days"] == 14


def test_a_missing_file_gives_the_defaults(tmp_path):
    assert config.load(tmp_path / "none.ini") == config.DEFAULTS
''',
}
for _name in ("tests/test_isbn.py",):
    FILES[_name] = FILES[_name].replace("0-306-40615-2", "0-306-40615-2")

ISSUES = [
 (1, "BUG", "Charged a fee although I returned the book on the last day", "I brought my book back on the day it was due and still had to pay 0.25. The desk says that a book returned on the due date is not late. One day later should be 0.25, two days later 0.50."),
 (2, "BUG", "Searching for an author finds nothing", "If I search for `austen` I get no results, but the library has Emma by Jane Austen. Searching for the title works, with small or capital letters."),
 (3, "BUG", "Some old book numbers are refused", "The ISBN 0-8044-2957-X is printed on my book, but the program says that it is not valid. Other old numbers with 10 digits work. An X at the end stands for 10."),
 (4, "BUG", "A tag appears on books I never tagged", "I made two new books and added the tag `poetry` to the first one only. Now the second one has it too."),
 (5, "BUG", "Spreadsheet columns are shifted for some titles", "The CSV export is broken for the book `Eats, Shoots & Leaves`. In my spreadsheet the title ends after Eats and everything else moves one column to the right. Titles with quotation marks have a problem as well."),
 (6, "TEST_FAILURE", "test_a_started_hour_counts fails on main", "FAILED tests/test_reading.py::test_a_started_hour_counts - assert 1 == 2\n\nThe other tests pass."),
 (7, "DOCUMENTATION", "README and program disagree about the loan time", "The README says that a loan runs for 21 days, but my book was due after 14 days. The librarian says 14 days is right."),
 (8, "BUG", "Lending crashes with my own settings file", "I made a settings file with\n\n[library]\nloan_days = 7\nmax_loans = 3\nfee_per_day = 0.5\n\nLoading it works, but when I lend a book with these settings the program stops with a TypeError. Without the file everything works."),
]
# The other two are found by HDR's own file check: a broken import in overview.py and a syntax error in labels.py.
HEAD = "from datetime import date\nfrom bookshelf.models import Book, Loan, Member\n\nA = Member('Asha', 'a@example.invalid')\n\n"
SRC = "src/bookshelf/"
BUGS = [
 {"id": "ISSUE-1", "what": "fee on the due date", "fix": [(SRC + "fees.py", "    if end < loan.due:\n        return 0\n    return (end - loan.due).days + 1", "    return max(0, (end - loan.due).days)")],
  "hidden": HEAD + "from bookshelf.fees import fee, days_late\n\ndef test_hidden():\n    loan = Loan(Book('E', 'A'), A, date(2026, 3, 2), date(2026, 3, 16))\n    assert [days_late(loan, date(2026, 3, d)) for d in (15, 16, 17, 18)] == [0, 0, 1, 2]\n    assert fee(loan, date(2026, 3, 18)) == 0.5\n    loan.returned = date(2026, 3, 16)\n    assert fee(loan, date(2026, 5, 1)) == 0\n"},
 {"id": "ISSUE-2", "what": "author search and capital letters", "fix": [(SRC + "search.py", "word not in book.author:", "word not in book.author.lower():")],
  "hidden": HEAD + "from bookshelf.search import find\n\ndef test_hidden():\n    emma, dune = Book('Emma', 'Jane Austen'), Book('Dune', 'Frank Herbert')\n    for words in ('austen', 'AUSTEN', 'Jane emma', 'jane austen'):\n        assert find([emma, dune], words) == [emma]\n    assert find([emma, dune], 'austen dune') == []\n    assert emma.author == 'Jane Austen'\n"},
 {"id": "ISSUE-3", "what": "ISBN-10 that ends with X", "fix": [(SRC + "isbn.py", "    if not number.isdigit():\n        return False\n    total = sum((10 - place) * int(digit) for place, digit in enumerate(number))", "    if not number[:9].isdigit() or not (number[9].isdigit() or number[9] == \"X\"):\n        return False\n    total = sum((10 - place) * (10 if digit == \"X\" else int(digit)) for place, digit in enumerate(number))")],
  "hidden": "from bookshelf.isbn import valid\n\ndef test_hidden():\n    assert valid('0-8044-2957-X') and valid('080442957x') and valid('0306406152')\n    for bad in ('0-8044-2958-X', 'X804429570', '08044X957X', '030640615X', '97803064061X7', 'ABCDEFGHIJ'):\n        assert not valid(bad), bad\n"},
 {"id": "ISSUE-4", "what": "books share one tag list", "fix": [(SRC + "models.py", "tags: list[str] = []):", "tags: list[str] | None = None):"), (SRC + "models.py", "        self.tags = tags\n", "        self.tags = [] if tags is None else tags\n")],
  "hidden": HEAD + "def test_hidden():\n    one, two = Book('A', 'B'), Book('C', 'D')\n    one.add_tag('Poetry')\n    assert one.tags == ['poetry'] and two.tags == [] and Book('E', 'F').tags == []\n    assert Book('G', 'H', tags=['x']).tags == ['x']\n"},
 {"id": "ISSUE-5", "what": "CSV with commas and quotation marks", "fix": [(SRC + "export.py", "from bookshelf.models import Book\n", "import csv\nimport io\n\nfrom bookshelf.models import Book\n"), (SRC + "export.py", "    lines = [\",\".join(COLUMNS)]\n    for book in books:\n        lines.append(\",\".join(str(getattr(book, column)) for column in COLUMNS))\n    return \"\\n\".join(lines) + \"\\n\"", "    out = io.StringIO()\n    writer = csv.writer(out, lineterminator=\"\\n\")\n    writer.writerow(COLUMNS)\n    writer.writerows([getattr(book, column) for column in COLUMNS] for book in books)\n    return out.getvalue()")],
  "hidden": HEAD + "import csv, io\nfrom bookshelf.export import to_csv\n\ndef test_hidden():\n    books = [Book('Eats, Shoots & Leaves', 'Truss, Lynne', '1', 209), Book('The \"Best\" Book', 'B', '2', 5), Book('Plain', 'C', '3', 6)]\n    text = to_csv(books)\n    assert list(csv.reader(io.StringIO(text)))[1:] == [[b.title, b.author, b.isbn, str(b.pages)] for b in books]\n    assert '\\r' not in text and text.endswith('Plain,C,3,6\\n')\n"},
 {"id": "ISSUE-6", "what": "existing test fails: rounding", "fix": [(SRC + "reading.py", "math.floor", "math.ceil")],
  "hidden": HEAD + "from bookshelf.reading import hours, total_hours\n\ndef test_hidden():\n    assert [hours(Book('A', 'B', pages=p)) for p in (0, 1, 40, 41, 80)] == [0, 1, 1, 2, 2]\n    assert total_hours([Book('A', 'B', pages=1), Book('A', 'B', pages=41)]) == 3\n"},
 {"id": "ISSUE-7", "what": "README has the wrong loan time", "docs": True, "fix": [("README.md", "21 days", "14 days")],
  "hidden": "from pathlib import Path\n\ndef test_hidden():\n    root = Path(__file__).resolve().parents[1]\n    text = (root / 'README.md').read_text(encoding='utf-8')\n    assert '14 days' in text and '21' not in text and 'renew it twice' in text and '## Search' in text\n"},
 {"id": "ISSUE-8", "what": "numbers from the settings file stay text", "fix": [(SRC + "config.py", "settings[key] = value", "settings[key] = type(DEFAULTS[key])(value)")],
  "hidden": HEAD + "from bookshelf import config\nfrom bookshelf.loans import lend\nfrom bookshelf.fees import fee\n\ndef test_hidden(tmp_path):\n    path = tmp_path / 'a.ini'\n    path.write_text('[library]\\nloan_days = 7\\nmax_loans = 3\\nfee_per_day = 0.5\\n')\n    s = config.load(path)\n    assert (s['loan_days'], s['max_loans'], s['fee_per_day'], s['max_renewals']) == (7, 3, 0.5, 2)\n    loan = lend(Book('A', 'B'), Member('N', 'n@example.invalid'), date(2026, 3, 2), s)\n    assert loan.due == date(2026, 3, 9) and fee(loan, date(2026, 3, 19), s['fee_per_day']) >= 5\n    assert config.DEFAULTS['loan_days'] == 14\n"},
 {"id": "labels.py", "what": "syntax error", "fix": [(SRC + "labels.py", "    if book.isbn\n", "    if book.isbn:\n")],
  "hidden": HEAD + "from bookshelf.labels import label, shelf_mark\n\ndef test_hidden():\n    assert label(Book('Emma', 'Jane Austen', '123')) == 'AUS E\\nEmma\\n123' and label(Book('Emma', 'Jane Austen')) == 'AUS E\\nEmma'\n    assert shelf_mark(Book('Emma', '')) == '??? E'\n"},
 {"id": "overview.py", "what": "broken import", "fix": [(SRC + "overview.py", "from .texts import table", "from .text import table")],
  "hidden": HEAD + "from bookshelf.overview import overview\n\ndef test_hidden():\n    loan = Loan(Book('Emma', 'Jane Austen'), A, date(2026, 3, 2), date(2026, 3, 16))\n    assert overview([loan], date(2026, 3, 16)).split() == ['Emma', 'Asha'] and overview([loan], date(2026, 3, 17)) == 'Nothing is due today.'\n"},
]


def git(clone, *args):
    return subprocess.run(["git", *args], cwd=clone, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def make(box: Path, checksum) -> tuple[Path, Path]:
    clone, run = box / "clone", box / "run"
    clone.mkdir(parents=True); run.mkdir()
    for name, text in FILES.items():
        path = clone / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(text.encode())
    git(clone, "init", "-q", "-b", "main")
    for key, value in (("user.name", "HDR test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        git(clone, "config", key, value)
    git(clone, "remote", "add", "origin", f"https://github.com/{NAME}.git")
    git(clone, "add", "-A"); git(clone, "commit", "-qm", "Bookshelf 0.3.0")
    data = {"schema": "repoguardian-handoff/1", "handoff_id": "gate3", "repository": {"full_name": NAME}, "commit": git(clone, "rev-parse", "HEAD").strip(), "coverage": {"limits_reached": []}, "open_pull_requests": [],
            "findings": [{"id": f"ISSUE-{n}", "number": n, "type": kind, "priority": "MEDIUM", "confidence": 0.7, "title": title, "untrusted_text": text, "evidence": [], "related_files": []} for n, kind, title, text in ISSUES]}
    data["checksum"] = checksum(data)
    (run / "handoff.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return clone, run / "handoff.json"


def hidden(clone: Path, bug: dict, python: str) -> bool:
    """Runs the hidden test and then removes it."""
    path = clone / "tests" / "test_hidden_check.py"
    path.write_text(bug["hidden"], encoding="utf-8")
    try:
        return subprocess.run([python, "-m", "pytest", "-q", str(path)], cwd=clone, capture_output=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).returncode == 0
    finally:
        path.unlink()


if __name__ == "__main__":  # python testrepo.py: checks the hidden tests themselves
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        clone, _ = make(Path(tmp) / "box", lambda data: "x")
        for bug in BUGS:
            before = hidden(clone, bug, sys.executable)
            for name, old, new in bug["fix"]:
                text = (clone / name).read_bytes().decode(); assert text.count(old) == 1, (name, old)
                (clone / name).write_bytes(text.replace(old, new).encode())
            after = hidden(clone, bug, sys.executable)
            git(clone, "checkout", "-q", ".")
            print(bug["id"], "OK" if (before, after) == (False, True) else f"WRONG {before} {after}")
        done = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=clone, capture_output=True, text=True); print(done.stdout[-300:])
