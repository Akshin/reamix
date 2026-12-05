"""Setup, uninstall, doctor and opening REAPER on Windows, checked on any system by switching compat.WINDOWS.

What only a real Windows shows — junctions, Git Bash running the command script, a detached process
outliving the command, tasklist, reaper.exe's file properties — is listed as needing a live check;
test_release.py runs the launcher and the command script under the real Git Bash on Windows."""

import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from reamix import cli, client, compat, multitrack, paths, plugins

REAL_WINDOWS = sys.platform == "win32"


@pytest.fixture
def windows(monkeypatch):
    """Windows branches on. Off Windows a junction is played by a symlink, and the IPC lock takes any byte
    (on Windows they are the real thing)."""
    monkeypatch.setattr(compat, "WINDOWS", True)
    monkeypatch.setattr(client, "REPLACE_GAP", 0)  # no bridge here: no heartbeat to wait for
    made = []
    if not REAL_WINDOWS:
        monkeypatch.setitem(sys.modules, "msvcrt", types.SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0, locking=lambda fd, mode, size: None))

        def junction(link, target):
            made.append((link, target))
            link.symlink_to(target)

        monkeypatch.setattr(compat, "link_dir", junction)
    return made


@pytest.fixture
def machine(tmp_path, monkeypatch, windows):
    """A clean Windows machine as test_setup.py has it: REAPER installed and closed, ~/.local/bin on PATH."""
    paths.STARTUP.parent.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "bin"), os.environ.get("PATH", "")]))
    monkeypatch.setattr(plugins, "scan", lambda: ([], {"plugins": 0, "missing": [], "unscanned": []}))
    monkeypatch.setattr(cli, "reaper_running", lambda: False)
    monkeypatch.setattr(paths, "IS_CHECKOUT", True)
    return tmp_path


# ── The command script and links ─────────────────────────────────────────────


def test_command_script_names_its_launcher_however_the_path_is_spelled(tmp_path):
    launcher = tmp_path / "it's a \"song\" $HOME" / "bin" / "reamix"
    script = tmp_path / "reamix"
    script.write_bytes(cli.command_script(launcher).encode("utf-8"))
    text = script.read_bytes().decode("utf-8")
    assert text.startswith("#!/bin/sh\n") and "\r" not in text and launcher.as_posix().replace("'", "'\\''") in text
    assert cli.script_target(script) == Path(launcher.as_posix())
    # Anything else is not reamix's: another script, a bigger file, a folder, a missing file.
    other = tmp_path / "other"
    other.write_text("#!/bin/sh\nexec '/somewhere/bin/reamix' \"$@\"\n", encoding="utf-8")
    big = tmp_path / "big"
    big.write_bytes(script.read_bytes() + b"#" * 5000)
    assert [cli.script_target(p) for p in (other, big, tmp_path, tmp_path / "nothing")] == [None] * 4


@pytest.mark.skipif(REAL_WINDOWS, reason="/bin/sh; on Windows test_release.py runs the script under Git Bash")
def test_command_script_runs_the_launcher_with_the_arguments_as_given(tmp_path):
    launcher = tmp_path / "it's a song" / "bin" / "reamix"
    launcher.parent.mkdir(parents=True)
    launcher.write_text('#!/bin/sh\nfor a in "$@"; do printf "[%s]" "$a"; done\n', encoding="utf-8", newline="\n")
    launcher.chmod(0o755)
    script = tmp_path / "reamix"
    script.write_text(cli.command_script(launcher), encoding="utf-8", newline="\n")
    done = subprocess.run(["/bin/sh", str(script), "eval", "return '$HOME' .. \"x\"", ""], capture_output=True, text=True, encoding="utf-8")
    assert done.stdout == "[eval][return '$HOME' .. \"x\"][]", done.stderr


def test_read_link_takes_off_the_prefix_windows_gives_junctions(monkeypatch):
    targets = iter([r"\\?\C:\Users\me\code\reamix\skills\reamix", r"\\?\UNC\server\share\reamix", r"\??\D:\x", "../relative"])
    monkeypatch.setattr(os, "readlink", lambda path: next(targets))
    assert [compat.read_link("link") for _ in range(4)] == [r"C:\Users\me\code\reamix\skills\reamix", r"\\server\share\reamix", r"D:\x", "../relative"]


def test_a_junction_is_a_link_only_on_windows(monkeypatch, tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    real = os.lstat
    tag = lambda path: types.SimpleNamespace(st_mode=real(path).st_mode, st_reparse_tag=0xA0000003) if Path(path) == folder else real(path)  # noqa: E731
    monkeypatch.setattr(os, "lstat", tag)
    monkeypatch.setattr(compat, "WINDOWS", False)
    assert not compat.is_junction(folder)  # no system but Windows has junctions
    monkeypatch.setattr(compat, "WINDOWS", True)
    assert compat.is_junction(folder) and compat.is_link(folder)
    assert not compat.is_junction(tmp_path) and not compat.is_junction(tmp_path / "missing")


def test_junction_falls_back_to_mklink(monkeypatch, tmp_path):
    """Without _winapi.CreateJunction (or when it fails), cmd's mklink /J makes the junction."""
    monkeypatch.setattr(compat, "WINDOWS", True)
    monkeypatch.setitem(sys.modules, "_winapi", None)
    link, target = tmp_path / "it's a link", tmp_path / "skills" / "reamix"
    runs = []

    def mklink(command, **kwargs):
        runs.append(command)
        link.mkdir()  # mklink's junction; is_junction is told it is one
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(compat.subprocess, "run", mklink)
    monkeypatch.setattr(compat, "is_junction", lambda path: Path(path) == link)
    compat.link_dir(link, target)
    assert runs == [["cmd", "/d", "/c", "mklink", "/J", str(link), str(target)]]

    monkeypatch.setattr(compat.subprocess, "run", lambda command, **kw: subprocess.CompletedProcess(command, 1, b"", b"Access is denied."))
    with pytest.raises(OSError, match="Access is denied"):
        compat.link_dir(tmp_path / "other", target)


@pytest.mark.skipif(not REAL_WINDOWS, reason="a real junction")
def test_real_junction_is_made_seen_and_removed_without_its_target(tmp_path):
    target = tmp_path / "skills" / "reamix"
    target.mkdir(parents=True)
    (target / "SKILL.md").write_text("skill", encoding="utf-8")
    link = tmp_path / "link"
    compat.link_dir(link, target)
    assert compat.is_junction(link) and not link.is_symlink() and (link / "SKILL.md").read_text(encoding="utf-8") == "skill"
    assert Path(compat.read_link(link)) == target and cli.link_target(link) == target
    compat.remove_link(link)
    assert not os.path.lexists(link) and (target / "SKILL.md").is_file()
    compat.link_dir(link, tmp_path / "gone")  # a junction to nothing: what a deleted clone leaves
    assert compat.is_junction(link) and not link.exists()


def test_bin_folder_on_windows_path(machine, monkeypatch):
    """PATH entries match in any spelling; a folder Git Bash lists but nobody made yet is made for the command."""
    folder = machine / "bin"
    monkeypatch.setattr(paths, "BIN_DIRS", [machine / "missing", folder])
    monkeypatch.setenv("PATH", os.pathsep.join([f'"{folder}{os.sep}"', "/usr/bin"]))
    assert cli.bin_link() == folder / "reamix"
    monkeypatch.setenv("PATH", os.pathsep.join([str(machine / "missing"), str(folder)]))
    assert cli.bin_link() == machine / "missing" / "reamix"
    assert compat.writable(folder) and not compat.writable(machine / "missing")


# ── setup, doctor, uninstall ─────────────────────────────────────────────────


def test_checkout_on_windows_links_by_junctions_and_a_command_script(machine, windows, capsys):
    assert cli.main(["setup"]) == 0
    command = machine / "bin" / "reamix"
    assert cli.script_target(command) == Path(paths.LAUNCHER.as_posix()) and cli.leads_to(command, paths.LAUNCHER)
    for link, folder in cli.skill_links():
        assert cli.leads_to(link, folder) and cli.reamix_tree(link) is not None
    if not REAL_WINDOWS:
        assert windows == cli.skill_links()
    out = capsys.readouterr().out
    assert f"command on PATH: {cli.tilde(command)}" in out and "brew" not in out

    # Again: our own links stay as they are and are not made twice.
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert "removed a link" not in out and "command already present" in out and "skill already present" in out

    assert cli.main(["doctor"]) == 1  # REAPER is not running
    lines = capsys.readouterr().out.splitlines()
    assert " · Windows " in lines[1]
    assert "  ok   reamix command on PATH" in lines and sum(line.startswith("  ok   skill linked: ") for line in lines) == len(cli.skill_links()) == 3

    assert cli.main(["uninstall"]) == 0
    assert not os.path.lexists(command) and not any(os.path.lexists(link) for link, _ in cli.skill_links())
    assert (paths.SKILLS / "reamix" / "SKILL.md").is_file()  # what a junction points to stays


def test_plugin_on_windows_removes_an_old_checkout_s_links(machine, monkeypatch, capsys):
    clone = machine / "old-reamix"
    for part in ("bridge/reamix_bridge.lua", "bin/reamix", "skills/reamix/SKILL.md"):
        (clone / part).parent.mkdir(parents=True, exist_ok=True)
        (clone / part).write_text("", encoding="utf-8")
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    compat.link_dir(paths.CLAUDE_SKILLS / "reamix", clone / "skills" / "reamix")
    cli.link_command(machine / "bin" / "reamix", clone / "bin" / "reamix")
    mine = machine / "bin" / "mine"
    mine.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    monkeypatch.setattr(paths, "IS_CHECKOUT", False)
    monkeypatch.setattr(paths, "BIN_DIRS", [machine / "bin"])

    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert not os.path.lexists(paths.CLAUDE_SKILLS / "reamix") and not os.path.lexists(machine / "bin" / "reamix")
    assert out.count("removed a link of an old install") == 2 and mine.is_file()


def test_doctor_on_windows_sees_what_git_bash_runs(machine, monkeypatch, capsys):
    """Git Bash runs reamix or reamix.exe, folder by folder; a .cmd it ignores. This environment's own Scripts folder is skipped."""
    first, second, own = machine / "first", machine / "second", machine / "venv" / "Scripts"
    for folder in (first, second, own):
        folder.mkdir(parents=True)
    (first / "reamix.cmd").write_text("@echo off\n", encoding="utf-8")
    (own / "reamix.exe").write_bytes(b"MZ")
    (second / "reamix.exe").write_bytes(b"MZ")
    search = os.pathsep.join(map(str, (first, own, second)))
    assert cli.find_command("reamix", search) == str(own / "reamix.exe")
    (first / "reamix").write_bytes(cli.command_script(paths.LAUNCHER).encode())
    assert cli.find_command("reamix", search) == str(first / "reamix")

    monkeypatch.setattr(sys, "prefix", str(own.parent))
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (own, second))))
    cli.main(["doctor"])
    assert f"  FAIL another reamix comes first on PATH: {cli.tilde(second / 'reamix.exe')}" in capsys.readouterr().out
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (own, first, second))))
    cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "  ok   reamix command on PATH" in out and "another reamix" not in out


def test_doctor_on_windows_reads_reaper_exe_and_the_system(machine, monkeypatch):
    exe = machine / "REAPER (x64)" / "reaper.exe"
    monkeypatch.setattr(compat, "reaper_exe", lambda: exe)
    seen = []

    def powershell(command, **kwargs):
        seen.append((command[0], kwargs["env"]["REAMIX_REAPER_EXE"]))
        return subprocess.CompletedProcess(command, 0, "7.22\r\n", "")

    monkeypatch.setattr(cli.subprocess, "run", powershell)
    assert cli.reaper_app_version() == "7.22" and seen == [("powershell", str(exe))]
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("powershell")))
    assert cli.reaper_app_version() == "?"
    monkeypatch.setattr(compat, "reaper_exe", lambda: None)
    assert cli.reaper_app_version() is None
    monkeypatch.setattr(cli.platform, "win32_ver", lambda: ("10", "10.0.22631", "SP0", "Multiprocessor Free"))
    assert cli.os_version() == "Windows 10.0.22631"
    assert cli.ffmpeg_hint() == "winget install --id=Gyan.FFmpeg -e"


def test_reaper_exe_where_the_installer_puts_it(monkeypatch, tmp_path):
    monkeypatch.setattr(compat, "WINDOWS", True)
    monkeypatch.setitem(sys.modules, "winreg", None)  # no registry entry
    for name in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.setenv(name, str(tmp_path / name))
    assert compat.reaper_exe() is None
    exe = tmp_path / "ProgramFiles(x86)" / "REAPER" / "reaper.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    assert compat.reaper_exe() == exe
    monkeypatch.setattr(compat, "WINDOWS", False)
    assert compat.reaper_exe() is None


# ── uninstall: the environment this command runs from ────────────────────────


@pytest.fixture
def plugin_venv(machine, monkeypatch):
    """A plugin install on Windows: this command runs from ~/.reamix/venv."""
    monkeypatch.setattr(paths, "IS_CHECKOUT", False)
    assert cli.main(["setup"]) == 0
    (paths.VENV / "Scripts").mkdir(parents=True)
    (paths.VENV / "Scripts" / "python.exe").write_bytes(b"MZ")
    monkeypatch.setattr(sys, "prefix", str(paths.VENV))
    later = []
    monkeypatch.setattr(compat, "remove_after_exit", lambda folder, parent=None: later.append((folder, parent)) or True)
    return later


def test_purge_on_windows_leaves_the_running_environment_to_go_after_the_command(plugin_venv, capsys):
    capsys.readouterr()
    assert cli.main(["uninstall", "--purge"]) == 0
    out = capsys.readouterr().out
    assert not paths.BRIDGE.parent.exists() and not paths.IPC.exists() and paths.VENV.is_dir()
    assert plugin_venv == [(paths.VENV, None)]
    assert f"{cli.tilde(paths.VENV)} goes a few seconds after this command ends" in out
    assert f'if still there then: rm -rf "{paths.VENV.as_posix()}"' in out and f"removed: {cli.tilde(paths.VENV)}" not in out


def test_all_on_windows_leaves_reamix_home_to_go_with_the_environment(plugin_venv, monkeypatch, capsys):
    for junk in ("Thumbs.db", "desktop.ini"):
        (paths.USER / junk).write_text("", encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["uninstall", "--all"]) == 0
    out = capsys.readouterr().out
    assert plugin_venv == [(paths.VENV, paths.USER)] and sorted(p.name for p in paths.USER.iterdir()) == ["venv"]
    assert f"{cli.tilde(paths.VENV)} and {cli.tilde(paths.USER)} go a few seconds after" in out
    assert "not made by reamix" not in out and f'rm -rf "{paths.USER.as_posix()}"' in out

    # When the removal cannot be started, the user is told what to delete once the command ends.
    monkeypatch.setattr(compat, "remove_after_exit", lambda folder, parent=None: False)
    (paths.USER / "my notes.txt").write_text("mine", encoding="utf-8")
    assert cli.main(["uninstall", "--all"]) == 0
    out = capsys.readouterr().out
    assert "not made by reamix: my notes.txt" in out and f'once the command ends: rm -rf "{paths.VENV.as_posix()}"' in out


def test_purge_on_windows_removes_what_it_can_and_names_what_is_held(machine, monkeypatch, capsys):
    """Another program holding a file (a second reamix command, REAPER) does not stop the rest of the removal."""
    assert cli.main(["setup"]) == 0
    real = cli.remove

    def held(path):
        if path == paths.IPC:
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        real(path)

    monkeypatch.setattr(cli, "remove", held)
    capsys.readouterr()
    assert cli.main(["uninstall", "--purge"]) == 1
    out = capsys.readouterr().out
    assert f"could not remove {cli.tilde(paths.IPC)}: The process cannot access the file" in out and "close what uses it" in out
    # Not "run this again": the next reamix command would set the Python environment up again (~110 MB).
    assert f'then remove it by hand: rm -rf "{paths.IPC.as_posix()}"' in out and "run this again" not in out
    assert not paths.BRIDGE.parent.exists() and paths.IPC.exists() and "the bridge is stopped" in out


def test_all_on_windows_names_held_user_data_with_the_command_to_remove_it(machine, monkeypatch, capsys):
    """User data held by another program: named once, with the rm -rf to run once it is closed; not among
    what reamix did not make, and ~/.reamix stays without a word of its own."""
    assert cli.main(["setup"]) == 0
    paths.PREFERENCES.write_text("my edits", encoding="utf-8")
    real = cli.remove

    def held(path):
        if path == paths.PREFERENCES:
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        real(path)

    monkeypatch.setattr(cli, "remove", held)
    capsys.readouterr()
    assert cli.main(["uninstall", "--all"]) == 1
    out = capsys.readouterr().out
    assert f'could not remove {cli.tilde(paths.PREFERENCES)}: The process cannot access' in out
    assert f'rm -rf "{paths.PREFERENCES.as_posix()}"' in out
    assert "not made by reamix" not in out and f"removed: {cli.tilde(paths.USER)}\n" not in out
    assert [p.name for p in paths.USER.iterdir()] == ["preferences.md"]


def test_uninstall_all_removes_explorer_s_files_too(machine, monkeypatch):
    monkeypatch.setattr(compat, "WINDOWS", REAL_WINDOWS)
    assert cli.main(["setup"]) == 0
    for junk in (".DS_Store", "Thumbs.db", "desktop.ini"):
        (paths.USER / junk).write_text("", encoding="utf-8")
    (paths.USER / "desktop.ini").chmod(0o444)  # Windows makes it read-only
    assert cli.main(["uninstall", "--all"]) == 0
    assert not paths.USER.exists()


def test_removal_after_exit_starts_the_base_interpreter_outside_the_folder(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(compat, "detach", lambda command, **kwargs: started.append((command, kwargs)) or True)
    monkeypatch.setenv("__PYVENV_LAUNCHER__", "venv python")
    assert compat.remove_after_exit(tmp_path / "venv", tmp_path)
    [(command, kwargs)] = started
    assert command[1:5] == ["-I", "-S", "-c", compat.REMOVE_LATER] and command[5:] == [str(os.getpid()), str(tmp_path / "venv"), str(tmp_path)]
    assert Path(command[0]).is_file() and "__PYVENV_LAUNCHER__" not in kwargs["env"]
    assert not Path(kwargs["cwd"]).resolve().is_relative_to((tmp_path / "venv").resolve())
    # An interpreter inside the folder cannot remove it.
    monkeypatch.setattr(sys, "_base_executable", str(tmp_path / "venv" / "Scripts" / "python.exe"))
    assert not compat.remove_after_exit(tmp_path / "venv")


@pytest.mark.parametrize("other", [False, True])
def test_removal_script_removes_the_folder_then_the_parent_left_empty(tmp_path, other):
    home = tmp_path / ".reamix"
    venv = home / "venv"
    (venv / "Lib" / "site-packages").mkdir(parents=True)
    (venv / "Lib" / "site-packages" / "numpy.pyd").write_bytes(b"x")
    (venv / "Lib" / "site-packages" / "numpy.pyd").chmod(0o444)
    (home / "desktop.ini").write_text("", encoding="utf-8")
    if other:
        (home / "notes.txt").write_text("mine", encoding="utf-8")
    python = getattr(sys, "_base_executable", "") or sys.executable
    done = subprocess.run([python, "-I", "-S", "-c", compat.REMOVE_LATER, "0", str(venv), str(home)], capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert not venv.exists() and home.exists() == other


def test_detach_leaves_the_job_where_it_may_and_keeps_no_streams(monkeypatch):
    calls = []

    def popen(command, **kwargs):
        calls.append(kwargs)
        if kwargs["creationflags"] & compat.CREATE_BREAKAWAY_FROM_JOB:
            raise PermissionError("the job does not allow breakaway")

    monkeypatch.setattr(compat.subprocess, "Popen", popen)
    assert compat.detach(["reaper.exe"], cwd="C:/")
    assert [c["creationflags"] & compat.CREATE_BREAKAWAY_FROM_JOB for c in calls] == [compat.CREATE_BREAKAWAY_FROM_JOB, 0]
    assert all(c[s] == subprocess.DEVNULL for c in calls for s in ("stdin", "stdout", "stderr")) and calls[1]["cwd"] == "C:/"
    monkeypatch.setattr(compat.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("no")))
    assert not compat.detach(["reaper.exe"])


def test_rmtree_on_windows_retries_a_file_another_process_holds(monkeypatch, tmp_path):
    monkeypatch.setattr(compat, "WINDOWS", True)
    folder = tmp_path / "ipc"
    folder.mkdir()
    real, tries = compat.shutil.rmtree, []

    def busy(path, **kwargs):
        tries.append(kwargs)
        if len(tries) == 1:
            raise PermissionError("alive.json is in use")
        real(path, **kwargs)

    monkeypatch.setattr(compat.shutil, "rmtree", busy)
    compat.rmtree(folder)
    assert not folder.exists() and len(tries) == 2 and compat.ON_ERROR in tries[0]


# ── Is REAPER running; opening a project in it ───────────────────────────────


@pytest.mark.parametrize(
    "windows_os, result, expected",
    [
        (True, (0, b'"reaper.exe","4242","Console","1","812,004 K"\r\n'), True),
        (True, (0, b"INFO: Es werden keine Aufgaben mit den angegebenen Kriterien ausgef\x81hrt.\r\n"), False),
        (True, (1, b"ERROR: ..."), None),
        (True, FileNotFoundError("tasklist"), None),
        (False, (0, b"123\n"), True),
        (False, (1, b""), False),
        (False, FileNotFoundError("pgrep"), None),
    ],
)
def test_reaper_running_asks_the_system_and_says_when_it_cannot(monkeypatch, windows_os, result, expected):
    monkeypatch.setattr(compat, "WINDOWS", windows_os)
    asked = []

    def run(command, **kwargs):
        asked.append(command[0])
        if isinstance(result, Exception):
            raise result
        return subprocess.CompletedProcess(command, result[0], result[1], b"")

    monkeypatch.setattr(compat.subprocess, "run", run)
    assert compat.reaper_running() is expected and asked == ["tasklist" if windows_os else "pgrep"]


def test_setup_without_a_way_to_tell_whether_reaper_runs(machine, monkeypatch, capsys):
    monkeypatch.setattr(cli, "reaper_running", lambda: None)
    assert cli.main(["setup"]) == 0
    assert "Open REAPER, or restart it if it is open: the bridge starts with it." in capsys.readouterr().out


def test_launch_on_windows_runs_reaper_exe_or_the_program_rpp_files_open_with(monkeypatch, tmp_path, windows):
    project = tmp_path / "My Song" / "reaper" / "My Song.rpp"
    started, opened = [], []
    monkeypatch.setattr(compat, "detach", lambda command, **kwargs: started.append((command, kwargs["cwd"])) or True)
    monkeypatch.setattr(os, "startfile", lambda path: opened.append(path), raising=False)
    exe = tmp_path / "REAPER (x64)" / "reaper.exe"
    monkeypatch.setattr(compat, "reaper_exe", lambda: exe)
    assert multitrack.launch_reaper(project) and started == [([str(exe), str(project)], str(project.parent))]
    monkeypatch.setattr(compat, "reaper_exe", lambda: None)
    assert multitrack.launch_reaper(project) and opened == [str(project)]
    monkeypatch.setattr(os, "startfile", lambda path: (_ for _ in ()).throw(OSError("no program for .rpp")), raising=False)
    assert not multitrack.launch_reaper(project)


def test_project_opening_on_windows_speaks_of_ctrl_and_guesses_running_reaper_from_the_bridge(monkeypatch, tmp_path, windows):
    project = tmp_path / "My Song.rpp"
    launched = []
    monkeypatch.setattr(multitrack, "launch_reaper", lambda path: launched.append(path) or True)
    monkeypatch.setattr(multitrack, "LAUNCH_WAIT", 0)
    monkeypatch.setattr(multitrack, "reaper_running", lambda: None)
    monkeypatch.setattr(client, "alive", lambda: None)  # no bridge: REAPER is taken for closed
    opened, how = multitrack.open_in_reaper(project, 1)
    assert opened is None and launched == [project] and how.endswith("save the project yourself (Ctrl+S)")

    # A fresh heartbeat: REAPER is open, the project goes into its blank tab.
    calls = []
    monkeypatch.setattr(client, "alive", lambda: {"project": "", "age": 0})
    monkeypatch.setattr(client, "call", lambda code, **kw: calls.append(code.split("return imp.")[1].split("(")[0]) or {"tracks": 1})
    opened, how = multitrack.open_in_reaper(project, 1)
    assert how == "opened" and calls == ["workbench", "open"] and launched == [project]


def test_defaults_cache_is_named_after_the_plugin_file_on_windows_too(tmp_path):
    paths.DEFAULTS.mkdir(parents=True)
    (paths.DEFAULTS / "FabFilter_Pro_Q_3.dll.json").write_text('{"norms": [0.5]}', encoding="utf-8")
    args = types.SimpleNamespace(any_project=True, timeout=1)
    assert cli.fx_defaults(args, "1, 1", {"ident": r"C:\Program Files\VSTPlugins\FabFilter Pro-Q 3.dll"}) == [0.5]


def test_startup_line_with_a_windows_path_is_recognised():
    """The bridge's path is a Lua string in the line: Windows' backslashes are doubled there."""
    line = 'do local f = "C:\\\\Users\\\\me\\\\.reamix\\\\bridge\\\\reamix_bridge.lua" if reaper.file_exists(f) then dofile(f) end end'
    assert cli.reamix_line(line) == r"C:\Users\me\.reamix\bridge\reamix_bridge.lua"
    assert cli.reamix_line(cli.startup_line()) == str(paths.BRIDGE)
