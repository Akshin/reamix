"""Text files are UTF-8 on every system. Without encoding= Python uses the locale's code page, which on
Windows is cp1252: → and − cannot be written, UTF-8 that REAPER and the bridge write is read wrongly.

Two guards. This test reads the code and finds text I/O without encoding= (always, on any system).
pyproject.toml turns EncodingWarning into an error: run with PYTHONWARNDEFAULTENCODING=1 uv run pytest,
Python warns about every such file it opens, and the test that opened it fails."""

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# Being changed for Windows in parallel: back into the check once that change is in.
PENDING: set[str] = set()

TEXT_METHODS = {"read_text", "write_text"}
SUBPROCESS = {"run", "check_output", "Popen", "call", "check_call"}
# Modules whose open() is not a text file: low-level descriptors, compressed and binary formats.
NOT_TEXT_OPEN = {"os", "gzip", "bz2", "lzma", "zipfile", "tarfile", "mmap", "webbrowser", "wave", "soundfile", "sf"}


def keywords(call: ast.Call) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in call.keywords if k.arg}


def text_mode(mode: ast.expr | None) -> bool:
    """True unless the mode is a literal with "b" in it; no mode means "r"."""
    return not (isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value)


def problem(call: ast.Call) -> str | None:
    kw = keywords(call)
    if "encoding" in kw:
        return None
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in TEXT_METHODS:
        return f".{func.attr}() without encoding="
    if isinstance(func, ast.Name) and func.id == "open":
        mode = call.args[1] if len(call.args) > 1 else kw.get("mode")
        return "open() in text mode without encoding=" if text_mode(mode) else None
    if isinstance(func, ast.Attribute) and func.attr == "open":
        owner = func.value.id if isinstance(func.value, ast.Name) else None
        if owner in NOT_TEXT_OPEN:
            return None
        # io.open/codecs.open take the mode second, Path.open first.
        mode = (call.args[1] if len(call.args) > 1 else None) if owner in ("io", "codecs") else (call.args[0] if call.args else None)
        mode = mode or kw.get("mode")
        return ".open() in text mode without encoding=" if text_mode(mode) else None
    if isinstance(func, ast.Attribute) and func.attr in SUBPROCESS and isinstance(func.value, ast.Name) and func.value.id == "subprocess":
        flags = [kw.get("text"), kw.get("universal_newlines")]
        if any(isinstance(f, ast.Constant) and f.value for f in flags):
            return f"subprocess.{func.attr}(text=True) without encoding="
    if isinstance(func, ast.Attribute) and func.attr == "TextIOWrapper":
        return "TextIOWrapper without encoding="
    return None


def test_text_io_names_its_encoding():
    found = []
    for path in sorted([*(REPO / "src" / "reamix").glob("*.py"), *(REPO / "tests").glob("*.py")]):
        name = path.relative_to(REPO).as_posix()
        if name in PENDING:
            continue
        calls = [n for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"), name)) if isinstance(n, ast.Call)]
        found += [f"{name}:{call.lineno}: {what}" for call in sorted(calls, key=lambda c: c.lineno) if (what := problem(call))]
    assert not found, "text I/O must say encoding=\"utf-8\":\n" + "\n".join(found)


def test_the_check_sees_what_it_should():
    def check(code: str) -> str | None:
        return problem(ast.parse(code).body[0].value)

    for bad in (
        'p.read_text()', 'p.write_text("x", errors="replace")', 'open(p)', 'open(p, "w", newline="")',
        'p.open("a")', 'p.open()', 'io.open(p, "r")', 'subprocess.run(["git"], text=True)', 'io.TextIOWrapper(b)',
    ):
        assert check(bad), bad
    for good in (
        'p.read_text(encoding="utf-8")', 'p.read_bytes()', 'open(p, "rb")', 'open(p, mode="ab")', 'p.open("rb")',
        'gzip.open(p)', 'os.open(p, flags)', 'subprocess.run(["git"], capture_output=True)',
        'subprocess.run(["git"], text=True, encoding="utf-8")', 'open(p, "w", encoding="utf-8", newline="\\n")',
    ):
        assert check(good) is None, good
