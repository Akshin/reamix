"""What differs between macOS and Windows under the commands: file locks, replacing a file another
process holds open, the console's encoding, full paths the way REAPER writes them, relative paths with /
on both, path arguments in Git Bash's form, folder links (junctions on Windows), whether REAPER runs and
where its program is, removing a folder in use."""

import codecs
import errno
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

WINDOWS = sys.platform == "win32"

# Windows: a file another process holds open cannot be replaced for that moment (the bridge reading a
# request, REAPER loading lib.lua, an antivirus scan). os.replace is retried for this long.
BUSY_WAIT = 1.0  # s
LOCK_POLL = 0.05  # s between attempts to take a lock another process holds (Windows)


@contextmanager
def locked(path: Path):
    """An exclusive lock on the file for the duration of the block; other processes wait for it.
    macOS: flock. Windows: a byte-range lock (msvcrt), polled while another process holds it."""
    with open(path, "ab") as f:
        if not WINDOWS:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX)
            yield
            return
        import msvcrt

        busy = {errno.EACCES, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)}
        f.seek(0)
        while True:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as e:
                if e.errno not in busy:
                    raise
                time.sleep(LOCK_POLL)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def replace(src: Path, dst: Path) -> None:
    """os.replace; on Windows retried for a moment while another process holds dst open."""
    deadline = time.monotonic() + BUSY_WAIT
    while True:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if not WINDOWS or time.monotonic() >= deadline:
                raise
            time.sleep(0.02)


def discard(path: Path) -> None:
    """Removes the file if it is there. Windows: a file another process holds open is retried for a
    moment, then left in place (the IPC files carry ids, a stale one is not taken for an answer)."""
    deadline = time.monotonic() + BUSY_WAIT
    while True:
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if not WINDOWS:
                raise
            if time.monotonic() >= deadline:
                return
            time.sleep(0.02)


def utf8_console() -> None:
    """Standard streams in UTF-8. On Windows a pipe gets the ANSI code page, which has no → or −,
    and code piped into reamix eval - would be decoded wrongly. Streams already in UTF-8 are left alone."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            if codecs.lookup(stream.encoding).name != "utf-8":
                stream.reconfigure(encoding="utf-8", errors=stream.errors)
        except (AttributeError, LookupError, TypeError, ValueError, io.UnsupportedOperation):
            pass


def absolute(path) -> Path:
    """A full path the way REAPER writes it. macOS: links resolved, as before. Windows: the drive letter
    kept — resolve() turns a mapped or subst drive into its UNC or real path, which REAPER never reports."""
    return Path(os.path.abspath(path)) if WINDOWS else Path(path).resolve()


def relative(path, start=os.curdir) -> str:
    r"""A relative path the way reamix writes and prints one: / between folders on every system. A layout,
    a scan, a listing reads the same on both, and a .rpp built on Windows opens on a Mac (REAPER on Windows
    reads ../a.wav; REAPER on macOS takes ..\a.wav for a file name). Full paths stay as the system writes them."""
    return os.path.relpath(path, start).replace(os.sep, "/")


MSYS_DRIVE = re.compile(r"/([A-Za-z])(?:/(.*))?", re.S)


def native_path(text: str) -> str:
    r"""A path argument as Windows reads it; on macOS the text as it is. bin/reamix turns Git Bash's own
    argument conversion off (Lua code starting with / must reach REAPER as written), so paths come in
    Git Bash's form: /c/Users/… (what ~ and $PWD expand to) would read as C:\c\Users\…. A drive's form
    becomes C:\Users\…; any other path starting with one / (/tmp, /usr) is asked of cygpath, which knows
    Git Bash's mounts, and stays as it is without it. C:\…, C:/…, relative paths and //server stay."""
    if not WINDOWS or not text.startswith("/") or text.startswith("//"):
        return text
    drive = MSYS_DRIVE.fullmatch(text)
    if drive:
        return drive.group(1).upper() + ":\\" + (drive.group(2) or "").replace("/", "\\")
    try:
        done = subprocess.run(["cygpath", "-w", text], capture_output=True, timeout=10)
        converted = done.stdout.decode("utf-8").rstrip("\r\n")  # MSYS programs write UTF-8
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return text
    return converted if done.returncode == 0 and converted else text


def shortcut(key: str) -> str:
    """A REAPER shortcut as the user presses it: Cmd on macOS, Ctrl on Windows."""
    return ("Ctrl+" if WINDOWS else "Cmd+") + key


# ── Links ────────────────────────────────────────────────────────────────────
# A checkout links its skills into ~/.claude/skills. macOS: symlinks. Windows: a symlink needs Developer
# Mode or admin rights, a directory junction does not; pathlib sees no junction as a link (is_symlink()
# is False, Path.is_junction() only came in 3.12), so reamix asks these functions.


IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003  # a junction's reparse tag (stat has it on Windows only)


def is_junction(path) -> bool:
    """A Windows directory junction; False on any other system. What os.path.isjunction (3.12) does."""
    if not WINDOWS:
        return False
    try:
        return getattr(os.lstat(path), "st_reparse_tag", 0) == IO_REPARSE_TAG_MOUNT_POINT
    except (OSError, ValueError):
        return False


def is_link(path) -> bool:
    """A symlink, or a junction on Windows."""
    return os.path.islink(path) or is_junction(path)


def read_link(path) -> str:
    r"""Where a symlink or a junction points. Windows reports a junction's target with the \\?\ prefix: it goes."""
    target = os.readlink(path)
    if target.startswith("\\\\?\\UNC\\"):
        return "\\\\" + target[8:]
    if target.startswith(("\\\\?\\", "\\??\\")):
        return target[4:]
    return target


def link_dir(link: Path, target: Path) -> None:
    """A link to a folder: a symlink; on Windows a directory junction (no Developer Mode or admin rights)."""
    if not WINDOWS:
        link.symlink_to(target)
        return
    try:
        import _winapi  # CPython's own: what its tests make junctions with

        _winapi.CreateJunction(str(target), str(link))
        return
    except (ImportError, AttributeError, OSError):
        pass  # e.g. a target that is not there: mklink makes such a junction too
    try:
        if link.is_dir() and not is_link(link):
            link.rmdir()  # the empty folder a failed attempt may leave
    except OSError:
        pass
    done = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
    if done.returncode != 0 or not is_junction(link):
        said = (done.stderr or done.stdout).decode(errors="replace").strip()
        raise OSError(f"could not link {link} to {target}: {said or 'mklink /J failed'}")


def remove_link(path: Path) -> None:
    """Removes a symlink, a junction or a file, never what a link points to."""
    try:
        path.unlink()
    except (IsADirectoryError, PermissionError):
        if not is_junction(path):
            raise
        os.rmdir(path)


# ── Folders ──────────────────────────────────────────────────────────────────


def writable(folder: Path) -> bool:
    """Whether a file can be made in the folder. Windows: os.access reads only the read-only flag, which a
    folder hardly ever has, so a file is actually tried there."""
    if not WINDOWS:
        return os.access(folder, os.W_OK)
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


# shutil.rmtree's error handler: onexc from 3.12, onerror (deprecated there) before.
ON_ERROR = "onexc" if sys.version_info >= (3, 12) else "onerror"


def rmtree(folder: Path) -> None:
    """shutil.rmtree. Windows: read-only files go too, and a file another process holds for a moment
    (REAPER writing the bridge's heartbeat as it stops) is retried."""
    if not WINDOWS:
        shutil.rmtree(folder)
        return

    def again(func, path, _):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    deadline = time.monotonic() + BUSY_WAIT
    while True:
        try:
            shutil.rmtree(folder, **{ON_ERROR: again})
            return
        except OSError:
            if not os.path.lexists(folder):
                return
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


# ── Processes ────────────────────────────────────────────────────────────────


def reaper_running() -> bool | None:
    """Whether REAPER is running; None when the system cannot say (no pgrep or tasklist to ask)."""
    command = ["tasklist", "/FI", "IMAGENAME eq reaper.exe", "/FO", "CSV", "/NH"] if WINDOWS else ["pgrep", "-x", "REAPER"]
    try:
        done = subprocess.run(command, capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if not WINDOWS:
        return done.returncode == 0
    if done.returncode != 0:
        return None
    # A match is a CSV row that starts with the program's name; no match is a note in the system's language.
    return b'"reaper.exe"' in done.stdout.lower()


def reaper_exe() -> Path | None:
    """REAPER's program on Windows: where its installer's registry entry points, or the default install folders."""
    if not WINDOWS:
        return None
    folders = []
    try:
        import winreg
    except ImportError:
        winreg = None
    for hive in ("HKEY_LOCAL_MACHINE", "HKEY_CURRENT_USER") if winreg else ():
        try:
            with winreg.OpenKey(getattr(winreg, hive), r"SOFTWARE\REAPER") as key:
                value = winreg.QueryValueEx(key, "")[0]
        except OSError:
            continue
        if isinstance(value, str) and value:
            folders.append(Path(value))
    for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(name):
            folders += [Path(os.environ[name]) / "REAPER (x64)", Path(os.environ[name]) / "REAPER"]
    return next((folder / "reaper.exe" for folder in folders if (folder / "reaper.exe").is_file()), None)


# Windows process creation flags: no console, its own process group, out of the caller's job object.
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def detach(command: list[str], **kwargs) -> bool:
    """Starts a program that outlives this command (Windows). It keeps none of this command's streams:
    Claude Code waits until every holder of them is gone. Out of the job object where the job allows it."""
    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    for creationflags in (flags | CREATE_BREAKAWAY_FROM_JOB, flags):
        try:
            subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, creationflags=creationflags, **kwargs,
            )
            return True
        except OSError:
            continue
    return False


# The part of a removal that waits for this process to end (remove_after_exit). The base interpreter runs
# it with neither site nor the environment's packages (-I -S). Arguments: the process to wait for (0: none),
# the folder, and its parent folder to remove too if nothing else is left in it ("": keep it).
REMOVE_LATER = r"""
import os, shutil, stat, sys, time
pid, folder, parent = int(sys.argv[1]), sys.argv[2], sys.argv[3]
if os.name == "nt" and pid:
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.OpenProcess(0x00100000, 0, pid)
    if handle:
        kernel.WaitForSingleObject(handle, 120000)
        kernel.CloseHandle(handle)

def again(func, path, _):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass

for attempt in range(60):
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})
    if not os.path.lexists(folder):
        break
    time.sleep(1)
if parent and not os.path.lexists(folder):
    for name in (".DS_Store", "Thumbs.db", "desktop.ini"):
        again(os.remove, os.path.join(parent, name), None)
    try:
        os.rmdir(parent)
    except OSError:
        pass
"""


def remove_after_exit(folder: Path, parent: Path | None = None) -> bool:
    """Windows will not delete the folder a running program comes from: this command's own Python
    environment. A detached base interpreter waits for this process to end and removes the folder, then
    the parent folder if nothing else is left in it. Returns whether that process started."""
    python = Path(getattr(sys, "_base_executable", "") or sys.executable)
    inside = os.path.normcase(os.path.abspath(python)).startswith(os.path.normcase(os.path.abspath(folder)) + os.sep)
    if inside or not python.is_file():
        return False
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("__PYVENV_LAUNCHER__", "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    command = [str(python), "-I", "-S", "-c", REMOVE_LATER, str(os.getpid()), str(folder), str(parent or "")]
    return detach(command, cwd=tempfile.gettempdir(), env=env)
