"""What HDR's local model may touch: read, search and edit inside one clone. Standard library only.

The model never gets a shell, the network or git. Every path is checked here, in code, so text
inside an issue or a file cannot widen what the model can do.
"""

from __future__ import annotations

import ast
import builtins
import difflib
import importlib.util
import re
import subprocess
import symtable
import sys
from pathlib import Path
from types import ModuleType

SCRIPTS = Path(__file__).resolve().parents[3] / "hdr-skill" / "scripts"
MAX_FILE_BYTES = 400_000
CONFIG = re.compile(r"(?:^|/)(?:pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml|package\.json|\.coveragerc|noxfile\.py)$|(?:^|/)\.github/|(?:^|/)\.gitlab-ci", re.I)
RISKY_MODULES = {"subprocess", "socket", "ctypes", "urllib", "http", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "multiprocessing", "winreg", "webbrowser", "importlib", "pty", "shutil", "pickle", "marshal", "runpy", "code", "codeop", "signal", "xmlrpc", "imaplib", "poplib", "nntplib", "socketserver", "cffi", "posix", "nt", "_winapi", "_posixsubprocess"}
RISKY_CALLS = {"eval", "exec", "compile", "__import__", "system", "popen", "remove", "unlink", "rmdir", "removedirs", "rmtree", "startfile", "kill", "environ", "getenv", "breakpoint", "input", "globals", "__builtins__", "__subclasses__"}
RISKY_PREFIX = ("execl", "execv", "spawn", "fork", "posix_spawn")
RISKY_OS = {"_exit", "abort", "killpg", "rename", "renames", "replace", "truncate", "chmod", "chown", "symlink", "link", "putenv", "unsetenv", "modules"}  # only on os and sys
RISKY_ANYWHERE = {"system", "popen", "startfile", "_exit", "removedirs", "unlink", "rmdir", "rmtree", "create_subprocess_exec", "create_subprocess_shell", "subprocess_exec", "subprocess_shell", "urlopen", "urlretrieve", "load_module", "exec_module", "expanduser", "__subclasses__", "__globals__", "__builtins__"}
SYSTEM_MODULES = {"os", "sys", "builtins"}
OUTSIDE = re.compile(r"^(?:[/\\~]|[A-Za-z]:[/\\])|(?:^|[/\\])\.\.(?:[/\\]|$)")
# A new file with such a name would be imported instead of the real module, pytest included.
TAKEN = sys.stdlib_module_names | {"pytest", "_pytest", "pluggy", "iniconfig", "packaging", "sitecustomize", "usercustomize"}


class ToolError(Exception):
    """A refusal or a mistake, in words the model can act on."""


def script(name: str) -> ModuleType:
    """HDR's own rules stay in one place: hdr-skill/scripts."""
    spec = importlib.util.spec_from_file_location(f"repoguardian_{name}", SCRIPTS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ToolError(f"HDR's file {name}.py is missing.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HDR, GUARD = script("hdr"), script("guard")


def is_test(name: str) -> bool:
    return bool(HDR.TEST.search(name))


def is_doc(name: str) -> bool:
    return bool(HDR.DOC.search(name)) and not HDR.NOT_DOC.search(name)


def risky(source: str) -> set[str]:
    """Names that reach other programs, the network or delete files. A filter, not a sandbox."""
    tree = ast.parse(source)
    nodes = list(ast.walk(tree))
    system = set(SYSTEM_MODULES)  # the names under which os, sys and builtins are known here
    for node in nodes:
        if isinstance(node, ast.Import):
            system |= {item.asname for item in node.names if item.asname and item.name in SYSTEM_MODULES}

    def is_system(value: ast.expr) -> bool:
        return (isinstance(value, ast.Name) and value.id in system) or (isinstance(value, ast.Attribute) and value.attr in SYSTEM_MODULES)

    for _ in range(3):  # x = os, y = x
        system |= {target.id for node in nodes if isinstance(node, ast.Assign) and is_system(node.value) for target in node.targets if isinstance(target, ast.Name)}

    found: set[str] = set()
    writes, outside = False, False
    for node in nodes:
        if isinstance(node, ast.Import):
            found |= {item.name.split(".")[0] for item in node.names if item.name != "urllib.parse"} & RISKY_MODULES
        elif isinstance(node, ast.ImportFrom):
            found |= ({(node.module or "").split(".")[0]} if node.module != "urllib.parse" else set()) & RISKY_MODULES
            found |= {item.name for item in node.names if item.name in RISKY_CALLS | RISKY_ANYWHERE or (node.module in SYSTEM_MODULES and (item.name in RISKY_OS or item.name.startswith(RISKY_PREFIX)))}
        elif isinstance(node, ast.Name) and node.id in RISKY_CALLS:
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in RISKY_ANYWHERE or (is_system(node.value) and (node.attr in RISKY_CALLS | RISKY_OS or node.attr.startswith(RISKY_PREFIX))):
                found.add(node.attr)
            if node.attr == "home" and isinstance(node.value, ast.Name | ast.Attribute):
                outside = outside or (node.value.id if isinstance(node.value, ast.Name) else node.value.attr) in {"Path", "PosixPath", "WindowsPath"}
        elif isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if called in {"getattr", "setattr", "vars"} and node.args and is_system(node.args[0]):
                found.add(called)  # reaches a function of os without naming it
            texts = [item.value for item in [*node.args, *(word.value for word in node.keywords)] if isinstance(item, ast.Constant) and isinstance(item.value, str)]
            writes = writes or called in {"write_text", "write_bytes", "touch", "mkdir", "makedirs", "symlink_to", "hardlink_to"} or (called == "open" and any(re.fullmatch(r"[rwaxbt+]*[wax+][rwaxbt+]*", text) for text in texts))
            outside = outside or (called in {"open", "Path", "join", "joinpath", "makedirs", "mkdir"} and any(OUTSIDE.search(text) for text in texts))
    if writes and outside:
        found.add("files outside the project")
    return found


def undefined(source: str) -> set[str]:
    """Names that are used but defined nowhere in reach. They would only fail once that line runs."""
    if re.search(r"^\s*from\s+\S+\s+import\s+\*", source, re.M):
        return set()
    top = symtable.symtable(source, "file", "exec")
    tables = [top]
    for table in tables:
        tables += table.get_children()
    known = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__", "__package__", "__spec__", "__class__", "__module__", "__qualname__", "__annotations__"}
    known |= {item.get_name() for item in top.get_symbols() if item.is_assigned() or item.is_imported() or item.is_namespace()}
    known |= {item.get_name() for table in tables for item in table.get_symbols() if item.is_declared_global() and item.is_assigned()}
    return {item.get_name() for table in tables for item in table.get_symbols() if item.is_referenced() and (table is top or item.is_global()) and item.get_name() not in known}


def weak_test(source: str, said: str, code: str) -> str | None:
    """Why a new test cannot show the reported bug, as far as rules can tell. `said` is the finding, `code` is what it is about."""
    tree = ast.parse(source)
    tests = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test")]
    checks = [part for node in tests for part in ast.walk(node) if isinstance(part, ast.Assert) or (isinstance(part, ast.Attribute) and part.attr == "raises")]
    if not checks:
        return "It needs a function whose name starts with test_, with an assert inside."
    invented = {name for name in re.findall(r"\braises\(\s*(\w+)", source) if name not in said and name not in code}
    if invented:
        return f"It expects {', '.join(sorted(invented))}, but the finding and the code never mention that error."
    # A finding often gives the right result: "it should be 1620". Then the test has to use that example.
    wanted: set[str] = set()
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", said):
        for part in re.findall(r"\b(?:should|must|expect(?:ed|s)?|correct(?:ly)?)\b(.*)", sentence, re.I):
            part = re.split(r"\b(?:but|instead|not|rather|when|if|because|since|after|before)\b|,\s", part, maxsplit=1)[0]  # what follows is the wrong result or a condition
            wanted |= set(re.findall(r"(?<![\w.#-])\d+(?:\.\d+)?(?![\w-]|\.\d)", part))
    have = {str(node.value) for node in ast.walk(tree) if isinstance(node, ast.Constant)}
    if wanted and not any(number in value or (value.replace(".", "", 1).isdigit() and float(value) == float(number)) for number in wanted for value in have):
        return f"The finding names the right result: {', '.join(sorted(wanted))}. Use the finding's own example, with that result."
    # A test about something else can pass its fix, while the reported bug stays.
    quoted = {text for pair in re.findall(r"\"([^\"\n]{2,60})\"|(?<!\w)'([^'\n]{2,60})'(?!\w)|“([^”\n]{2,60})”|`([\w][^`\n._()=<>{}\[\]/-]{1,60})`", said) for text in pair if text}
    numbers = set(re.findall(r"(?<![\w.#-])\d{2,}(?![\w-]|\.\d)", said))
    if any(text not in code for text in quoted) and not numbers & have and not any(text.lower() in value.lower() for text in quoted for value in have):
        return f"It uses nothing from the finding's own example: {', '.join(sorted(quoted)[:4])}. Test exactly what the finding reports."
    return None


def loosened(before: str, after: str) -> str | None:
    """A check that a change takes away. Every test can still pass then, so tests alone do not show it."""
    def functions(source: str) -> dict[str, ast.AST]:
        found: dict[str, ast.AST] = {}

        def visit(node: ast.AST, inside: str) -> None:
            for child in ast.iter_child_nodes(node):
                name = inside
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                    name = f"{inside}.{child.name}".strip(".")
                    if not isinstance(child, ast.ClassDef):
                        found[name] = child
                visit(child, name)
        visit(ast.parse(source), "")
        return found

    def count(node: ast.AST, kind: type | tuple[type, ...]) -> int:
        return sum(isinstance(part, kind) for part in ast.walk(node))

    def decides(node: ast.AST) -> list[ast.expr]:
        return [part.value for part in ast.walk(node) if isinstance(part, ast.Return) and part.value is not None]

    def always(value: ast.expr) -> bool:
        return isinstance(value, ast.Constant) and isinstance(value.value, bool)

    now = functions(after)
    for name, old in functions(before).items():
        new = now.get(name)
        if new is None or ast.dump(old) == ast.dump(new):
            continue
        if count(new, ast.Raise) < count(old, ast.Raise):
            return f"{name}() no longer raises an error that it raised before"
        if any(not always(value) for value in decides(old)) and decides(new) and all(always(value) for value in decides(new)) and len({value.value for value in decides(new) if isinstance(value, ast.Constant)}) == 1:
            return f"{name}() would always give the same answer"
        if count(new, ast.Assert) < count(old, ast.Assert):
            return f"{name}() loses an assertion"
        yes_no = lambda node: any(isinstance(value, ast.Compare | ast.BoolOp) or always(value) or (isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not)) for value in decides(node))  # noqa: E731
        conditions = (ast.Compare, ast.Call)
        if yes_no(old) and count(new, conditions) < count(old, conditions) and count(new, ast.If) <= count(old, ast.If):
            return f"{name}() decides with fewer conditions than before"
    return None


def without_numbers(text: str) -> str:
    """Small models sometimes copy the line numbers that were only shown to them."""
    rows = text.split("\n")
    return "\n".join(re.sub(r"^\s*\d+: ?", "", row) for row in rows) if all(re.match(r"\s*\d+:(?: |$)", row) for row in rows if row.strip()) else text


def unproven_text(before: str, after: str, code: str) -> str | None:
    """Why a change in a document cannot be checked against the code. No test covers a text, so only facts that the code shows are changed."""
    old, new = before.splitlines(), after.splitlines()
    moves = [row for row in difflib.ndiff(old, new) if row[:2] in {"- ", "+ "}]

    def words(sign: str) -> list[str]:
        return [word for row in moves if row[0] == sign for word in (re.sub(r"^[^\w\-./]+|\W+$", "", part) for part in re.split(r"\s+|(?<=\])(?=\()", row[2:])) if word]

    def fact(word: str) -> bool:  # a number, a name in the code, an option or a path
        return bool(re.search(r"\d|_|\w[./]\w|^--?\w|[a-z][A-Z]", word))

    def known(word: str) -> bool:
        return re.search(rf"(?<![\w.]){re.escape(re.sub(r'^(?:[.]{{1,2}}/)+', '', word))}(?![\w]|\.\d)", code) is not None

    gone, fresh = words("-"), words("+")
    for word in list(fresh):
        if word in gone:
            gone.remove(word)
            fresh.remove(word)
    facts = [word for word in fresh if fact(word)]
    if wrong := [word for word in facts if not known(word)]:
        return f"{', '.join(wrong[:4])} is not written like that in the code"
    if facts and len(fresh) - len(facts) <= 12:
        return None
    if not fresh and any(fact(word) and not known(word) for word in gone):
        return None  # it only removes something that the code does not have
    if fresh and len(fresh) == len(gone) <= 4 and all(difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.7 for a, b in zip(gone, fresh, strict=True)):
        return None  # spelling
    return "the new words state nothing that the code can show, such as a value, a name or an option"


class Workspace:
    def __init__(self, clone: Path) -> None:
        self.clone = clone.resolve()
        done = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files"], cwd=self.clone, capture_output=True, text=True, encoding="utf-8", check=True)
        self.names = [name for name in done.stdout.splitlines() if not GUARD.SECRET_FILE.search(name)]
        self.before: dict[str, bytes | None] = {}

    def path(self, name: str) -> tuple[Path, str]:
        name = str(name or "").strip().replace("\\", "/").removeprefix("./")
        target = (self.clone / name).resolve()
        if not name or not GUARD.inside(target, self.clone):
            raise ToolError("Only files inside the repository may be used.")
        relative = target.relative_to(self.clone).as_posix()
        if ".git" in [part.lower() for part in relative.split("/")] or ":" in relative or GUARD.SECRET_FILE.search(relative):
            raise ToolError(f"{name} may not be opened.")
        return target, relative

    def text(self, name: str) -> str:
        target, relative = self.path(name)
        if not target.is_file() or (relative not in self.names and relative not in self.before):
            close = [item for item in self.names if Path(item).name == Path(relative).name][:3]
            raise ToolError(f"There is no file {relative}." + (f" Did you mean {', '.join(close)}?" if close else ""))
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ToolError(f"{relative} is too large to read.")
        return target.read_text(encoding="utf-8", errors="replace")

    def read(self, name: str, start: int = 1, lines: int = 400) -> str:
        rows = self.text(name).splitlines()
        start = max(1, start)
        shown = rows[start - 1 : start - 1 + lines]
        more = f"\n... {len(rows) - start + 1 - len(shown)} more lines" if start - 1 + len(shown) < len(rows) else ""
        return HDR.clean("\n".join(f"{number}: {row}" for number, row in enumerate(shown, start)), 40_000) + more

    def search(self, words: str) -> str:
        words = str(words or "").strip()
        if len(words) < 2:
            raise ToolError("Search for at least two characters.")
        found = []
        for name in self.names:
            try:
                rows = self.text(name).splitlines()
            except ToolError:
                continue
            found += [f"{name}:{number}: {row.strip()[:160]}" for number, row in enumerate(rows, 1) if words.lower() in row.lower()]
            if len(found) >= 40:
                break
        return HDR.clean("\n".join(found[:40]), 6000) or "Nothing found."

    def write(self, name: str, content: str) -> None:
        target, relative = self.path(name)
        if relative not in self.before:
            self.before[relative] = target.read_bytes() if target.is_file() else None
        old = self.before[relative]
        if relative.endswith(".py"):
            try:
                new = risky(content)
            except (SyntaxError, ValueError) as exc:
                raise ToolError(f"{relative} would not be valid Python: {exc}") from None
            before = (old or b"").decode("utf-8", "replace")
            try:
                known, lost = risky(before), undefined(before)
            except (SyntaxError, ValueError):
                known, lost = set(), set()
            if new - known:
                hint = " Do not delete files. pytest's tmp_path fixture gives a folder that is cleaned up by itself." if is_test(relative) else ""
                raise ToolError(f"This code may not use {', '.join(sorted(new - known))}.{hint}")
            if old and not is_test(relative):
                try:
                    gone = loosened(before, content)
                except (SyntaxError, ValueError):
                    gone = None
                if gone:
                    raise ToolError(f"This change removes or loosens a check: {gone}. That is not a fix. Find the cause and keep every check. If only a person can decide that the check is wrong, say so.")
            if missing := undefined(content) - lost:
                raise ToolError(f"{relative} uses {', '.join(sorted(missing))}, but nothing defines it there. Import or define it in the same scope.")
        newline = "\r\n" if old and b"\r\n" in old else "\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.replace("\r\n", "\n").replace("\n", newline).encode("utf-8"))

    def add_test(self, name: str, content: str) -> None:
        target, relative = self.path(name)
        if not is_test(relative) or relative in self.names:
            raise ToolError("A new test goes into a new test file.")
        if HDR.SKIP.search("".join(f"+{row}\n" for row in content.splitlines())):
            raise ToolError("The test may not be skipped or marked as an expected failure.")
        self.write(relative, content)

    def edit(self, name: str, old: str, new: str, docs: bool = False) -> None:
        """Replaces one exact piece of text. An empty `old` makes a new file."""
        target, relative = self.path(name)
        if is_test(relative) or CONFIG.search(relative):
            raise ToolError(f"{relative} is a test or its configuration. The fix may not change it.")
        if docs != is_doc(relative):
            raise ToolError(f"{relative} may not be changed for this finding. Change only {'documentation' if docs else 'code'}.")
        if not old.strip():
            if target.exists():
                raise ToolError(f"{relative} exists. Give the exact text to replace in `old`.")
            if not docs and (not relative.endswith(".py") or TAKEN & {relative.split("/")[0].removesuffix(".py"), Path(relative).stem}):
                raise ToolError(f"{relative} may not be created. A new file needs the ending .py and a name that no Python module has.")
            return self.write(relative, new)
        text = self.text(relative).replace("\r\n", "\n")
        old, new = without_numbers(old.replace("\r\n", "\n")), without_numbers(new.replace("\r\n", "\n"))
        if text.count(old) != 1:
            # Small models lose the indentation of the first line. Accept it only when one place fits.
            rows, wanted = text.split("\n"), old.strip("\n").split("\n")
            places = [i for i in range(len(rows) - len(wanted) + 1) if [row.strip() for row in rows[i : i + len(wanted)]] == [row.strip() for row in wanted]]
            if text.count(old) > 1 or len(places) != 1:
                raise ToolError(f"`old` was found {max(text.count(old), len(places))} times in {relative}. It must match exactly one place. Copy whole lines, without line numbers.")
            at, fresh = places[0], new.strip("\n").split("\n")
            lead = lambda row: row[: len(row) - len(row.lstrip())]  # noqa: E731
            missing = lead(rows[at])[: max(0, len(lead(rows[at])) - len(lead(wanted[0])))]
            whole = all(lead(a) == missing + lead(b) for a, b in zip(rows[at : at + len(wanted)], wanted, strict=True) if b.strip())
            fresh = [(missing if whole or i == 0 else "") + row if row.strip() else row for i, row in enumerate(fresh)]
            extra = len(lead(wanted[0])) - len(lead(rows[at]))
            if extra > 0 and all(len(lead(a)) == len(lead(b)) - extra for a, b in zip(rows[at : at + len(wanted)], wanted, strict=True) if b.strip()):
                fresh = [row[min(extra, len(lead(row))) :] for row in fresh]  # the whole block was moved to the right
            result = "\n".join([*rows[:at], *fresh, *rows[at + len(wanted) :]])
        else:
            result = text.replace(old, new)
        if result == text:
            raise ToolError("The edit changes nothing.")
        self.write(relative, result)

    def check_docs(self) -> None:
        code = "\n".join([*self.names, *(self.text(name) for name in self.names[:2000] if not is_doc(name) and (self.clone / name).is_file() and (self.clone / name).stat().st_size <= MAX_FILE_BYTES)])
        for name, old in self.before.items():
            if is_doc(name) and (why := unproven_text((old or b"").decode("utf-8", "replace"), self.text(name), code)):
                raise ToolError(f"This text cannot be checked: {why}. Correct only what contradicts the code, and use the value from the code.")

    def diff(self) -> str:
        """What this object changed so far, without the new test."""
        parts = []
        for name, old in self.before.items():
            if not is_test(name) and (self.clone / name).is_file():
                before, after = ((old or b"").decode("utf-8", "replace").splitlines(), self.text(name).splitlines())
                parts.append("\n".join(difflib.unified_diff(before, after, f"a/{name}", f"b/{name}", lineterm="")))
        return HDR.clean("\n".join(parts), 20_000)

    def undo(self, tests: bool = False) -> None:
        """Puts back what this object changed. With tests=False the new test stays."""
        for name, content in list(self.before.items()):
            if is_test(name) != tests:
                continue
            target = self.clone / name
            if content is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(content)
            del self.before[name]
