"""Setup and uninstall touch only their own things, lose nothing of anyone else's, and move an older
install (a git clone with its own startup line and links) over to the runtime home. reamix permissions
adds and removes its own rules in Claude Code's settings and nothing else."""

import json
import os
import threading
import time
from pathlib import Path

import pytest
from lupa import LuaRuntime

from reamix import cli, client, compat, paths, plugins, runtime

REPO = Path(__file__).resolve().parents[1]
LEGACY_COMMENT = "-- reamix: мост для сведения с Claude"
# What else is on PATH: the system's folders (Windows: all of PATH, where git and uv are).
SYSTEM_PATH = [os.environ.get("PATH", "")] if compat.WINDOWS else ["/usr/bin", "/bin"]


def linked(path: Path) -> bool:
    """A link reamix could have made: a symlink, a junction (Windows) or the command script (Windows)."""
    return cli.link_target(path) is not None


def symlink(link: Path, target: Path) -> None:
    """Someone else's symlink. Windows lets only Developer Mode or an admin make one: elsewhere the test is skipped."""
    try:
        link.symlink_to(target)
    except OSError as e:
        if not compat.WINDOWS:
            raise
        pytest.skip(f"no symlinks on this Windows: {e}")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A clean machine (conftest moved every folder under tmp_path): REAPER installed, closed, a writable bin folder on PATH."""
    paths.STARTUP.parent.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "bin"), *SYSTEM_PATH]))
    monkeypatch.setattr(plugins, "scan", lambda: ([], {"plugins": 0, "missing": [], "unscanned": []}))
    monkeypatch.setattr(cli, "reaper_running", lambda: False)
    return tmp_path


@pytest.fixture(params=[True, False], ids=["checkout", "plugin"])
def mode(request, monkeypatch):
    monkeypatch.setattr(paths, "IS_CHECKOUT", request.param)
    return request.param


@pytest.fixture
def old_clone(machine):
    """reamix installed the old way: a git clone, its startup line under the Russian comment, links to its
    skills and command — of the kind reamix makes on this system (Windows: junctions and the command script)."""
    root = machine / "old-reamix"
    for part in ("bridge/reamix_bridge.lua", "bin/reamix", "skills/reamix/SKILL.md", "skills/ableton-to-reaper/SKILL.md"):
        (root / part).parent.mkdir(parents=True, exist_ok=True)
        (root / part).write_text("", encoding="utf-8")
    bridge = client.lua_string(root / "bridge" / "reamix_bridge.lua")
    old_line = f'do local ok, err = pcall(dofile, {bridge}) if not ok then reaper.ShowConsoleMsg("reamix: " .. tostring(err) .. "\\n") end end'
    paths.STARTUP.write_text(f'print("mine")\n{LEGACY_COMMENT}\n{old_line}\n', encoding="utf-8")
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    for name in ("reamix", "ableton-to-reaper"):
        compat.link_dir(paths.CLAUDE_SKILLS / name, root / "skills" / name)
    cli.link_command(machine / "bin" / "reamix", root / "bin" / "reamix")
    return root


def bridges_in_startup() -> list[Path]:
    return cli.read_startup()[1]


def test_setup_then_uninstall_restores_the_machine(machine, mode, capsys):
    own_script = 'print("my script")\n'
    paths.STARTUP.write_text(own_script, encoding="utf-8")

    assert cli.main(["setup"]) == 0
    startup = paths.STARTUP.read_text(encoding="utf-8")
    assert startup.startswith(own_script) and bridges_in_startup() == [paths.BRIDGE]
    assert "reaper.file_exists" in startup and cli.STARTUP_COMMENT in startup
    assert paths.BRIDGE.is_file() and (paths.BRIDGE.parent / "lib.lua").is_file()
    assert paths.PREFERENCES.read_text(encoding="utf-8").startswith("# My preferences")
    assert paths.CATALOG.is_file()
    skill = paths.CLAUDE_SKILLS / "reamix"
    command = machine / "bin" / "reamix"
    if mode:  # a checkout links its skills and command, as before the plugin
        assert skill.resolve() == (paths.SKILLS / "reamix").resolve()
        assert (paths.CLAUDE_SKILLS / "ableton-to-reaper" / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: ableton-to-reaper\n")
        assert cli.leads_to(command, paths.LAUNCHER)
    else:  # the plugin brings its own
        assert not linked(skill) and not linked(command)
    assert capsys.readouterr().out.rstrip().endswith("Open REAPER: the bridge starts with it.\nCheck with: reamix doctor")

    # Setting up again duplicates nothing and keeps the preferences.
    paths.PREFERENCES.write_text("my edits", encoding="utf-8")
    assert cli.main(["setup"]) == 0
    assert paths.STARTUP.read_text(encoding="utf-8") == startup
    assert paths.PREFERENCES.read_text(encoding="utf-8") == "my edits"
    assert "autostart already set up" in capsys.readouterr().out

    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text(encoding="utf-8") == own_script
    assert not linked(skill) and not linked(command)
    assert paths.PREFERENCES.read_text(encoding="utf-8") == "my edits" and paths.BRIDGE.is_file()

    assert cli.main(["uninstall", "--purge"]) == 0
    assert not paths.BRIDGE.parent.exists() and not paths.IPC.exists()
    assert paths.PREFERENCES.read_text(encoding="utf-8") == "my edits" and paths.CATALOG.is_file()


def test_install_is_an_alias_of_setup(machine):
    assert cli.main(["install"]) == 0
    assert bridges_in_startup() == [paths.BRIDGE]


def test_uninstall_removes_startup_file_it_created_and_keeps_foreign_links(machine, mode):
    foreign = machine / "elsewhere"
    foreign.write_text("", encoding="utf-8")
    symlink(machine / "bin" / "reamix", foreign)  # someone else's command with the same name

    assert cli.main(["setup"]) == 0
    assert (machine / "bin" / "reamix").resolve() == foreign.resolve()
    assert cli.main(["uninstall"]) == 0
    assert not paths.STARTUP.exists()
    assert (machine / "bin" / "reamix").resolve() == foreign.resolve()


def test_setup_stops_without_reaper(machine, capsys):
    paths.STARTUP.parent.rmdir()
    paths.REAPER.rmdir()
    assert cli.main(["setup"]) == 1
    assert "REAPER folder not found" in capsys.readouterr().out
    assert not linked(paths.CLAUDE_SKILLS / "reamix") and not paths.BRIDGE.exists()


def test_setup_moves_an_old_clone_over(machine, old_clone, mode, capsys):
    """The clone's startup line goes (Russian comment included); its links go too: with the plugin they
    would show each skill twice and shadow its command. A checkout links itself instead."""
    foreign_skill = paths.CLAUDE_SKILLS / "mine"
    symlink(foreign_skill, machine / "my-skill")
    lookalike = machine / "bin" / "other"
    symlink(lookalike, machine / "somewhere" / "bin" / "reamix-not")

    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    text = paths.STARTUP.read_text(encoding="utf-8")
    assert text.startswith('print("mine")\n') and LEGACY_COMMENT not in text and old_clone.name not in text
    assert bridges_in_startup() == [paths.BRIDGE]
    assert f"removed the autostart line of an old install: {cli.tilde(old_clone / 'bridge' / 'reamix_bridge.lua')}" in out
    for name in ("reamix", "ableton-to-reaper"):
        link = paths.CLAUDE_SKILLS / name
        if mode:
            assert link.resolve() == (paths.SKILLS / name).resolve()
        else:
            assert not linked(link)
    command = machine / "bin" / "reamix"
    assert cli.leads_to(command, paths.LAUNCHER) if mode else not linked(command)
    assert foreign_skill.is_symlink() and lookalike.is_symlink()
    assert (old_clone / "bridge" / "reamix_bridge.lua").exists()  # the clone itself is not touched


def test_setup_removes_links_of_a_deleted_clone(machine, mode):
    """Dangling links into a clone that is gone, or into skill/ of the layout before skills/, are reamix's own."""
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    compat.link_dir(paths.CLAUDE_SKILLS / "reamix", paths.ROOT / "skill")
    compat.link_dir(paths.CLAUDE_SKILLS / "ableton-to-reaper", machine / "gone" / "skills" / "ableton-to-reaper")
    cli.link_command(machine / "bin" / "reamix", machine / "gone" / "bin" / "reamix")
    foreign = paths.CLAUDE_SKILLS / "dangling"
    symlink(foreign, machine / "nothing")  # someone else's dangling link stays as it is

    assert cli.main(["setup"]) == 0
    for link, folder in cli.skill_links():
        assert link.resolve() == folder.resolve() if mode else not linked(link)
    assert cli.leads_to(machine / "bin" / "reamix", paths.LAUNCHER) if mode else not linked(machine / "bin" / "reamix")
    assert foreign.is_symlink() and not foreign.exists()


def test_uninstall_removes_lines_of_every_install(machine, old_clone):
    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text(encoding="utf-8") == 'print("mine")\n'


def test_startup_state_names_what_is_wrong(machine, old_clone):
    ok, text = cli.startup_state()
    assert not ok and "old install's bridge" in text and str(old_clone) in text
    paths.STARTUP.write_text("", encoding="utf-8")
    assert cli.startup_state() == (False, "no bridge autostart in REAPER: reamix setup")
    paths.STARTUP.write_text(f"{cli.startup_line()}\n{cli.startup_line()}\n", encoding="utf-8")
    assert not cli.startup_state()[0]
    paths.STARTUP.write_text(f"{cli.STARTUP_COMMENT}\n{cli.startup_line()}\n", encoding="utf-8")
    assert cli.startup_state()[0]


def test_silent_bridge_says_whether_reamix_was_set_up(machine, monkeypatch, capsys):
    monkeypatch.setattr(paths, "IS_CHECKOUT", False)
    assert cli.main(["status"]) == 1
    assert capsys.readouterr().out == "reamix is not set up: no bridge autostart in REAPER: /reamix:setup\n"
    assert cli.main(["state", "--any-project"]) == 1
    assert "error: reamix is not set up: no bridge autostart in REAPER: /reamix:setup" in capsys.readouterr().err
    assert cli.main(["setup"]) == 0
    capsys.readouterr()
    assert cli.main(["status"]) == 1
    assert capsys.readouterr().out == "bridge is not running: open REAPER (the bridge starts by itself)\n"


OLD_ENV = "local env = setmetatable({ rx = rx, json = json, A = json.array }, { __index = _G })"


def start_old_bridge(old_clone: Path, lua_reaper, version: int) -> None:
    """The old clone's bridge: before version 5 a request saw all of the bridge's globals, dofile included."""
    for name in ("json.lua", "lib.lua", "import.lua"):
        (old_clone / "bridge" / name).write_bytes((REPO / "bridge" / name).read_bytes())
    text = (REPO / "bridge" / "reamix_bridge.lua").read_text(encoding="utf-8")
    assert text.count("local env = request_env(rx)") == 1 and text.count(f"local VERSION = {client.BRIDGE_VERSION}\n") == 1
    if version < 5:
        text = text.replace("local env = request_env(rx)", OLD_ENV)
    (old_clone / "bridge" / "reamix_bridge.lua").write_text(text.replace(f"local VERSION = {client.BRIDGE_VERSION}\n", f"local VERSION = {version}\n"), encoding="utf-8")
    lua_reaper.execute(f"dofile({client.lua_string(old_clone / 'bridge' / 'reamix_bridge.lua')})")
    deadline = time.monotonic() + 2
    while client.alive(old_clone / ".ipc") is None and time.monotonic() < deadline:
        time.sleep(0.01)


@pytest.fixture
def reaper_with_old_bridge(old_clone, lua_reaper):
    """REAPER is open and runs the old clone's bridge (version 4), which exchanges through <clone>/.ipc."""
    start_old_bridge(old_clone, lua_reaper, 4)
    return old_clone


@pytest.fixture
def lua_reaper():
    """A fake REAPER with its defer loop running; a script error in the loop fails the test."""
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().reaper = lua.execute(f"return dofile({client.lua_string(REPO / 'tests' / 'fake_reaper.lua')})")
    state = lua.globals().reaper._fake
    state.now = time.monotonic
    stop, errors = threading.Event(), []

    def pump():
        while not stop.is_set():
            try:
                state.deferred()
            except Exception as e:  # noqa: BLE001 — REAPER would show it in a dialog
                errors.append(e)
                return
            time.sleep(0.002)

    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    yield lua
    stop.set()
    thread.join()
    assert not errors


def test_old_bridge_hands_over_without_restarting_reaper(machine, reaper_with_old_bridge, monkeypatch, capsys):
    monkeypatch.setattr(cli, "reaper_running", lambda: True)
    assert client.alive() is None
    assert cli.main(["setup"]) == 0
    assert "the bridge moved to" in capsys.readouterr().out
    beat = client.alive()
    assert beat["file"] == str(paths.BRIDGE) and beat["version"] == client.BRIDGE_VERSION
    assert client.call("return 1 + 1") == 2  # the new bridge answers in ~/.reamix/.ipc


def test_a_running_bridge_of_version_5_is_not_asked_to_run_a_file(machine, old_clone, lua_reaper, monkeypatch, capsys):
    """Requests can't run files since version 5: such an old bridge goes with a REAPER restart."""
    start_old_bridge(old_clone, lua_reaper, 5)
    monkeypatch.setattr(cli, "reaper_running", lambda: True)
    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    assert "Restart REAPER: the bridge starts with it." in out and "did not hand over" not in out
    assert client.alive() is None


def test_setup_asks_to_restart_reaper_when_no_bridge_answers(machine, old_clone, monkeypatch, capsys):
    monkeypatch.setattr(cli, "reaper_running", lambda: True)
    assert cli.main(["setup"]) == 0
    assert "Restart REAPER: the bridge starts with it." in capsys.readouterr().out


def test_purge_stops_a_running_bridge_before_removing_its_files(machine, lua_reaper):
    assert cli.main(["setup"]) == 0
    lua_reaper.execute(f"dofile({client.lua_string(paths.BRIDGE)})")
    assert client.call("return 1") == 1
    assert cli.main(["uninstall", "--purge"]) == 0
    assert not paths.BRIDGE.parent.exists() and not paths.IPC.exists()
    # A bridge still running would now fail writing its next heartbeat into the removed folder.
    lua_reaper.execute("reaper._fake.clock = reaper._fake.clock + 10")
    time.sleep(0.1)
    assert lua_reaper.eval("reaper._fake.ext['reamix/instance']") == "stopped"


def test_uninstall_all_leaves_nothing_of_reamix(machine, mode, lua_reaper, capsys):
    """--all: the bridge is stopped before its files go, then ~/.reamix goes whole, the startup line,
    reamix's links and its permission rules with it. Other scripts' lines, links and settings stay."""
    own_script = 'print("my script")\n'
    paths.STARTUP.write_text(own_script, encoding="utf-8")
    foreign = machine / "elsewhere"
    foreign.write_text("", encoding="utf-8")
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    symlink(paths.CLAUDE_SKILLS / "mine", foreign)
    paths.CLAUDE_SETTINGS.write_text(SETTINGS, encoding="utf-8")
    assert cli.main(["setup"]) == 0
    assert cli.main(["permissions", "--apply"]) == 0
    paths.PREFERENCES.write_text("my edits", encoding="utf-8")
    (paths.DEFAULTS / "ReaEQ.json").parent.mkdir(parents=True, exist_ok=True)
    (paths.DEFAULTS / "ReaEQ.json").write_text("{}", encoding="utf-8")
    (paths.USER / ".DS_Store").write_text("", encoding="utf-8")
    lua_reaper.execute(f"dofile({client.lua_string(paths.BRIDGE)})")
    assert client.call("return 1") == 1
    capsys.readouterr()

    assert cli.main(["uninstall", "--all"]) == 0
    out = capsys.readouterr().out
    assert not paths.USER.exists()
    assert paths.STARTUP.read_text(encoding="utf-8") == own_script and bridges_in_startup() == []
    assert not any(linked(link) for link, _ in cli.own_links())
    assert (paths.CLAUDE_SKILLS / "mine").resolve() == foreign.resolve()
    assert json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")) == json.loads(SETTINGS)
    assert paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup").read_text(encoding="utf-8") == SETTINGS
    lua_reaper.execute("reaper._fake.clock = reaper._fake.clock + 10")
    time.sleep(0.1)
    assert lua_reaper.eval("reaper._fake.ext['reamix/instance']") == "stopped"
    assert "the bridge is stopped" in out and "songs keep their .reamix folders" in out
    assert "your data stays" not in out and "stay in" not in out

    # Nothing left to remove: a second run changes nothing and does not fail.
    assert cli.main(["uninstall", "--all"]) == 0
    assert not paths.USER.exists() and json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")) == json.loads(SETTINGS)


def test_uninstall_all_can_keep_the_permission_rules(machine, capsys):
    assert cli.main(["setup"]) == 0
    assert cli.main(["permissions", "--apply"]) == 0
    assert cli.main(["uninstall", "--keep-permissions"]) == 1
    assert "--keep-permissions goes with --all" in capsys.readouterr().err
    assert paths.BRIDGE.is_file()
    assert cli.main(["uninstall", "--all", "--keep-permissions"]) == 0
    assert not paths.USER.exists()
    assert json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8"))["permissions"]["allow"] == cli.permission_rules()
    assert "reamix permissions --remove takes them out" in capsys.readouterr().out


def test_uninstall_all_keeps_files_reamix_did_not_make(machine, capsys):
    assert cli.main(["setup"]) == 0
    (paths.USER / "my notes.txt").write_text("mine", encoding="utf-8")
    assert cli.main(["uninstall", "--all"]) == 0
    assert [p.name for p in paths.USER.iterdir()] == ["my notes.txt"]
    assert "not made by reamix: my notes.txt" in capsys.readouterr().out


def test_uninstall_names_a_folder_it_could_not_remove_only_as_that(machine, monkeypatch, capsys):
    """A runtime folder another program holds: named once, with the command that removes it by hand (the
    next reamix command would set ~/.reamix up again), never among the files reamix did not make."""
    assert cli.main(["setup"]) == 0
    (paths.USER / "my notes.txt").write_text("mine", encoding="utf-8")
    real = cli.remove

    def held(path):
        if path == paths.BRIDGE.parent:
            raise PermissionError(13, "Permission denied")
        real(path)

    monkeypatch.setattr(cli, "remove", held)
    capsys.readouterr()
    assert cli.main(["uninstall", "--all"]) == 1
    out = capsys.readouterr().out
    assert f"could not remove {cli.tilde(paths.BRIDGE.parent)}: Permission denied" in out
    assert f'remove it by hand: rm -rf "{paths.BRIDGE.parent.as_posix()}"' in out and "run this again" not in out
    assert "not made by reamix: my notes.txt\n" in out
    assert sorted(p.name for p in paths.USER.iterdir()) == ["bridge", "my notes.txt"]

    (paths.USER / "my notes.txt").unlink()
    assert cli.main(["uninstall", "--all"]) == 1
    out = capsys.readouterr().out
    assert "not made by reamix" not in out and f"removed: {cli.tilde(paths.USER)}\n" not in out
    assert [p.name for p in paths.USER.iterdir()] == ["bridge"]


def test_uninstall_on_macos_gives_rm_only_for_runtime_files(monkeypatch):
    """User data reamix could not remove on a Mac: no command (running reamix again is no harm there);
    a runtime file: the rm -rf, as running reamix would set it up again."""
    monkeypatch.setattr(compat, "WINDOWS", False)
    assert cli.not_removed_hint(paths.PREFERENCES, False) == ""
    assert cli.not_removed_hint(paths.VENV, True) == f' — remove it by hand: rm -rf "{paths.VENV.as_posix()}"'


def test_uninstall_says_the_permission_rules_stay(machine, capsys):
    assert cli.main(["setup"]) == 0
    assert cli.main(["uninstall", "--purge"]) == 0
    assert "reamix permissions --remove" not in capsys.readouterr().out
    assert cli.main(["permissions", "--apply"]) == 0
    assert cli.main(["uninstall", "--purge"]) == 0
    out = capsys.readouterr().out
    assert "the rules for reamix's read-only commands stay in" in out and "reamix uninstall --all removes" in out
    assert paths.PREFERENCES.is_file() and paths.CATALOG.is_file()


def test_doctor_report_has_versions_and_no_home_paths(machine, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(machine))  # every test folder is now under "home"
    monkeypatch.setenv("USERPROFILE", str(machine))  # Windows' home
    assert cli.main(["setup"]) == 0
    capsys.readouterr()
    assert cli.main(["doctor"]) == 1  # REAPER is not running
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith(f"reamix {runtime.version()} · checkout ") and lines[0].endswith("bridge not running")
    assert lines[1].startswith("REAPER ") and (" · Windows " if compat.WINDOWS else " · macOS ") in lines[1] and " · uv " in lines[1]
    assert f"  ok   bridge autostart is set up: {Path('~/REAPER/Scripts/__startup.lua')}" in lines
    assert f"  ok   bridge files are up to date: {Path('~/reamix-home/bridge')}" in lines
    assert lines[-1] == "  FAIL bridge is not running: open REAPER (or restart it after setup)"
    assert str(machine) not in out


# ── reamix permissions ───────────────────────────────────────────────────────


def test_permissions_only_print_without_apply(capsys):
    assert cli.main(["permissions"]) == 0
    out = capsys.readouterr().out
    assert all(f"  {rule}\n" in out for rule in cli.permission_rules())
    assert "16 of 16 — reamix permissions --apply adds them" in out
    assert not paths.CLAUDE_SETTINGS.exists()


def test_permissions_apply_creates_settings_once(capsys):
    assert cli.main(["permissions", "--apply"]) == 0
    assert json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")) == {"permissions": {"allow": cli.permission_rules()}}
    # There was nothing to back up; a second run changes nothing.
    assert not paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup").exists()
    written = paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")
    assert cli.main(["permissions", "--apply"]) == 0
    assert paths.CLAUDE_SETTINGS.read_text(encoding="utf-8") == written and "nothing changed" in capsys.readouterr().out
    assert cli.main(["permissions"]) == 0
    assert "all of them are allowed" in capsys.readouterr().out


def test_permissions_apply_keeps_the_rest_of_settings_and_backs_up_once():
    original = (
        '{\n    "model": "opus",\n    "permissions": {\n        "deny": ["Bash(rm:*)"],\n'
        '        "allow": ["Bash(git status:*)", "Bash(reamix state:*)"]\n    },\n    "env": {"A": "ж"}\n}\n'
    )
    paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
    paths.CLAUDE_SETTINGS.write_text(original, encoding="utf-8")
    assert cli.main(["permissions", "--apply"]) == 0
    text = paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")
    settings = json.loads(text)
    assert list(settings) == ["model", "permissions", "env"] and list(settings["permissions"]) == ["deny", "allow"]
    assert settings["model"] == "opus" and settings["env"] == {"A": "ж"} and settings["permissions"]["deny"] == ["Bash(rm:*)"]
    allow = settings["permissions"]["allow"]
    assert allow[:2] == ["Bash(git status:*)", "Bash(reamix state:*)"] and sorted(allow[2:] + allow[1:2]) == sorted(cli.permission_rules())
    assert text.startswith('{\n    "model"')  # the file's own indentation
    backup = paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup")
    assert backup.read_text(encoding="utf-8") == original

    # The backup is made once: it keeps the file as it was before reamix first touched it.
    settings["permissions"]["allow"] = ["Bash(git status:*)"]
    paths.CLAUDE_SETTINGS.write_text(json.dumps(settings), encoding="utf-8")
    assert cli.main(["permissions", "--apply"]) == 0
    assert backup.read_text(encoding="utf-8") == original
    assert json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8"))["permissions"]["allow"] == ["Bash(git status:*)"] + cli.permission_rules()


@pytest.mark.parametrize("flag", ["--apply", "--remove"])
@pytest.mark.parametrize("text", ['{"permissions": {"allow": [}', "[]", '{"permissions": {"allow": "Bash(ls)"}}', '{"permissions": []}'])
def test_permissions_refuse_settings_they_cannot_read(text, flag, capsys):
    paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
    paths.CLAUDE_SETTINGS.write_text(text, encoding="utf-8")
    assert cli.main(["permissions", flag]) == 1
    assert "Nothing was changed" in capsys.readouterr().err
    assert paths.CLAUDE_SETTINGS.read_text(encoding="utf-8") == text
    assert not paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup").exists()


SETTINGS = (
    '{\n    "model": "opus",\n    "permissions": {\n        "deny": ["Bash(rm:*)"],\n'
    '        "allow": ["Bash(git status:*)", "Bash(reamix:*)"]\n    },\n    "env": {"A": "ж"}\n}\n'
)


def test_permissions_remove_takes_out_only_reamix_rules(capsys):
    """Only the rules reamix adds: a rule the user wrote for reamix by hand stays, so do the order, the
    other keys and the file's indentation."""
    paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
    paths.CLAUDE_SETTINGS.write_text(SETTINGS, encoding="utf-8")
    assert cli.main(["permissions", "--apply"]) == 0
    settings = json.loads(paths.CLAUDE_SETTINGS.read_text(encoding="utf-8"))
    settings["permissions"]["allow"].insert(3, "Bash(ls:*)")  # the user added one in between
    paths.CLAUDE_SETTINGS.write_text(json.dumps(settings, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    capsys.readouterr()

    assert cli.main(["permissions", "--remove"]) == 0
    text = paths.CLAUDE_SETTINGS.read_text(encoding="utf-8")
    settings = json.loads(text)
    assert list(settings) == ["model", "permissions", "env"] and list(settings["permissions"]) == ["deny", "allow"]
    assert settings["permissions"]["allow"] == ["Bash(git status:*)", "Bash(reamix:*)", "Bash(ls:*)"]
    assert settings["model"] == "opus" and settings["env"] == {"A": "ж"} and settings["permissions"]["deny"] == ["Bash(rm:*)"]
    assert text.startswith('{\n    "model"')
    out = capsys.readouterr().out
    assert "16 reamix rules" in out and "settings.json.reamix-backup" in out

    assert cli.main(["permissions", "--remove"]) == 0
    assert paths.CLAUDE_SETTINGS.read_text(encoding="utf-8") == text and "nothing changed" in capsys.readouterr().out
    assert cli.main(["permissions"]) == 0
    assert "16 of 16" in capsys.readouterr().out


@pytest.mark.parametrize("text", [None, "", '{"model": "opus"}', '{"permissions": {"deny": []}}', '{"permissions": {"allow": ["Bash(ls:*)"]}}'])
def test_permissions_remove_without_reamix_rules_writes_nothing(text, capsys):
    if text is not None:
        paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
        paths.CLAUDE_SETTINGS.write_text(text, encoding="utf-8")
    assert cli.main(["permissions", "--remove"]) == 0
    assert "no reamix rules" in capsys.readouterr().out
    assert (paths.CLAUDE_SETTINGS.read_text(encoding="utf-8") if paths.CLAUDE_SETTINGS.exists() else None) == text


def test_permissions_apply_and_remove_are_one_or_the_other():
    with pytest.raises(SystemExit):
        cli.main(["permissions", "--apply", "--remove"])
    assert not paths.CLAUDE_SETTINGS.exists()


def test_permissions_song_allows_edits_in_this_song_folder_only(tmp_path, monkeypatch, capsys):
    """The automatic mix runs without a prompt per edit: the rules go into the song folder's local
    settings, never into ~/.claude/settings.json, and eval stays out."""
    song = tmp_path / "song"
    (song / "reaper").mkdir(parents=True)
    (song / "reaper" / "song.rpp").write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    monkeypatch.chdir(song)
    assert cli.main(["permissions", "--song"]) == 0
    local = song / ".claude" / "settings.local.json"
    allow = json.loads(local.read_text(encoding="utf-8"))["permissions"]["allow"]
    assert {"Bash(reamix do:*)", "Bash(reamix trim:*)", "Bash(reamix state:*)", "Edit(/CLAUDE.md)", "Edit(/docs/**)"} <= set(allow)
    assert not any("eval" in rule or "multitrack" in rule or "clean" in rule for rule in allow)
    assert not paths.CLAUDE_SETTINGS.exists()
    assert cli.main(["permissions", "--song"]) == 0
    assert "nothing changed" in capsys.readouterr().out
    assert cli.main(["permissions", "--song", "--remove"]) == 0
    assert json.loads(local.read_text(encoding="utf-8"))["permissions"]["allow"] == []


def test_reference_add_copies_into_the_song_references(tmp_path, monkeypatch, capsys):
    song, elsewhere = tmp_path / "song", tmp_path / "Downloads"
    (song / "reaper").mkdir(parents=True)
    (song / "reaper" / "song.rpp").write_text("<REAPER_PROJECT\n>\n", encoding="utf-8")
    elsewhere.mkdir()
    (elsewhere / "Ref Song.mp3").write_bytes(b"one")
    monkeypatch.chdir(song)
    assert cli.main(["reference", "--add", str(elsewhere / "Ref Song.mp3")]) == 0
    assert (song / "references" / "Ref Song.mp3").read_bytes() == b"one"
    assert cli.main(["reference", "--add", str(elsewhere / "Ref Song.mp3")]) == 0
    assert "already in references/" in capsys.readouterr().out
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "Ref Song.mp3").write_bytes(b"another one")
    assert cli.main(["reference", "--add", str(tmp_path / "other" / "Ref Song.mp3")]) == 0
    assert (song / "references" / "Ref Song (other).mp3").read_bytes() == b"another one"
    assert cli.main(["reference", "--add", str(tmp_path / "missing.wav")]) == 1
