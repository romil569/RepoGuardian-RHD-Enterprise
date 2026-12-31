"""What code from the local model is refused before anything runs. A filter, not a sandbox."""

import subprocess

import pytest

from app.services.hdr_tools import ToolError, Workspace, risky, unproven_text

REFUSED = [
    "import os as o\no.system('x')", "import os\nx = os\ny = x\ny.system('x')", "import os\ngetattr(os, 'sys' + 'tem')('x')",
    "import pathlib\npathlib.os.system('x')", "import sys\nsys.modules['os']", "import asyncio\nasyncio.create_subprocess_shell('x')",
    "import runpy\nrunpy.run_path('x')", "import builtins as b\nb.eval('1')", "from os import remove as tidy", "import os\nos._exit(0)",
    "import urllib.request", "from pathlib import Path\n(Path.home() / 'x').write_text('x')", "open('/etc/x', 'w').write('x')",
    "open('../x', mode='a')", "from pathlib import Path\nPath('C:\\\\x').write_text('x')", "import os\nos.path.expanduser('~')",
]
ALLOWED = [
    "from urllib.parse import quote\nquote('a b')", "import urllib.parse\nurllib.parse.quote('a')", "import sys\nprint(sys.executable)",
    "rows = [1]\nrows.remove(1)\n'a'.replace('a', 'b')", "def test_x(tmp_path):\n    (tmp_path / 'a').write_text('x')", "import os\nos.path.join('a', 'b')",
    "from pathlib import Path\nassert Path('/a/b').name == 'b'", "open('/etc/hosts').read()", "import sys\nsys.exit(1)",
]


@pytest.mark.parametrize("source", REFUSED)
def test_risky_code_is_named(source):
    assert risky(source)


@pytest.mark.parametrize("source", ALLOWED)
def test_ordinary_code_is_not_refused(source):
    assert risky(source) == set()


@pytest.mark.parametrize("name", ["pytest.py", "json.py", "pytest/__init__.py", "src/sitecustomize.py", "run.bat", ".gitattributes"])
def test_a_new_file_cannot_take_the_place_of_a_module(tmp_path, name):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    space = Workspace(tmp_path)
    with pytest.raises(ToolError, match="may not be"):
        space.edit(name, "", "X = 1\n")
    assert not (tmp_path / name).exists()
    space.edit("src/prices.py", "", "X = 1\n")
    assert (tmp_path / "src/prices.py").exists()


CODE = "src/loans.py\nLOAN_DAYS = 14\ndef renew(max_renewals): ...\nparser.add_argument('--dry-run')\n"


@pytest.mark.parametrize(("before", "after"), [
    ("Books are lent for 21 days.", "Books are lent for 14 days."),
    ("Use `--dry` to try.", "Use `--dry-run` to try."),
    ("Set `max_renewal`.", "Set `max_renewals`."),
    ("Text\nUse `--old` too.", "Text"),
    ("The libary is open.", "The library is open."),
    ("See [loans](loans.py).", "See [loans](src/loans.py)."),
])
def test_a_document_may_be_corrected_to_what_the_code_shows(before, after):
    assert unproven_text(before, after, CODE) is None


@pytest.mark.parametrize(("before", "after"), [
    ("- Refactored upload handling.", "- Refactored upload handling to include stricter image type validation."),
    ("This repository contains fictional issues and releases for testing.", "This repository contains a missing CI workflow file for testing."),
    ("Books are lent for 14 days.", "Books are lent for 30 days."),
    ("Text\nA true sentence.", "Text"),
    ("Hello.", "Hello. Licensed under the MIT license."),
])
def test_a_text_that_the_code_cannot_show_is_refused(before, after):
    assert unproven_text(before, after, CODE)
