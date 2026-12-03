"""Setup and uninstall touch only their own things, lose nothing of anyone else's, and move an older
install (a git clone with its own startup line and links) over to the runtime home."""

import json
import threading
import time
from pathlib import Path

import pytest
from lupa import LuaRuntime

from reamix import cli, client, paths, plugins, runtime

REPO = Path(__file__).resolve().parents[1]
LEGACY_COMMENT = "-- reamix: мост для сведения с Claude"


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A clean Mac (conftest moved every folder under tmp_path): REAPER installed, closed, a writable bin folder on PATH."""
    paths.STARTUP.parent.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    monkeypatch.setattr(plugins, "scan", lambda: ([], {"plugins": 0, "missing": [], "unscanned": []}))
    monkeypatch.setattr(cli, "reaper_running", lambda: False)
    return tmp_path


@pytest.fixture(params=[True, False], ids=["checkout", "plugin"])
def mode(request, monkeypatch):
    monkeypatch.setattr(paths, "IS_CHECKOUT", request.param)
    return request.param


@pytest.fixture
def old_clone(machine):
    """reamix installed the old way: a git clone, its startup line under the Russian comment, links to its skills and command."""
    root = machine / "old-reamix"
    for part in ("bridge/reamix_bridge.lua", "bin/reamix", "skills/reamix/SKILL.md", "skills/ableton-to-reaper/SKILL.md"):
        (root / part).parent.mkdir(parents=True, exist_ok=True)
        (root / part).write_text("")
    old_line = f'do local ok, err = pcall(dofile, "{root}/bridge/reamix_bridge.lua") if not ok then reaper.ShowConsoleMsg("reamix: " .. tostring(err) .. "\\n") end end'
    paths.STARTUP.write_text(f'print("mine")\n{LEGACY_COMMENT}\n{old_line}\n')
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    for name in ("reamix", "ableton-to-reaper"):
        (paths.CLAUDE_SKILLS / name).symlink_to(root / "skills" / name)
    (machine / "bin" / "reamix").symlink_to(root / "bin" / "reamix")
    return root


def bridges_in_startup() -> list[Path]:
    return cli.read_startup()[1]


def test_setup_then_uninstall_restores_the_machine(machine, mode, capsys):
    own_script = 'print("my script")\n'
    paths.STARTUP.write_text(own_script)

    assert cli.main(["setup"]) == 0
    startup = paths.STARTUP.read_text()
    assert startup.startswith(own_script) and bridges_in_startup() == [paths.BRIDGE]
    assert "reaper.file_exists" in startup and cli.STARTUP_COMMENT in startup
    assert paths.BRIDGE.is_file() and (paths.BRIDGE.parent / "lib.lua").is_file()
    assert paths.PREFERENCES.read_text().startswith("# My preferences")
    assert paths.CATALOG.is_file()
    skill = paths.CLAUDE_SKILLS / "reamix"
    command = machine / "bin" / "reamix"
    if mode:  # a checkout links its skills and command, as before the plugin
        assert skill.resolve() == (paths.SKILLS / "reamix").resolve()
        assert (paths.CLAUDE_SKILLS / "ableton-to-reaper" / "SKILL.md").read_text().startswith("---\nname: ableton-to-reaper\n")
        assert command.resolve() == paths.LAUNCHER.resolve()
    else:  # the plugin brings its own
        assert not skill.is_symlink() and not command.is_symlink()
    assert capsys.readouterr().out.rstrip().endswith("Open REAPER: the bridge starts with it.\nCheck with: reamix doctor")

    # Setting up again duplicates nothing and keeps the preferences.
    paths.PREFERENCES.write_text("my edits")
    assert cli.main(["setup"]) == 0
    assert paths.STARTUP.read_text() == startup
    assert paths.PREFERENCES.read_text() == "my edits"
    assert "autostart already set up" in capsys.readouterr().out

    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text() == own_script
    assert not skill.is_symlink() and not command.is_symlink()
    assert paths.PREFERENCES.read_text() == "my edits" and paths.BRIDGE.is_file()

    assert cli.main(["uninstall", "--purge"]) == 0
    assert not paths.BRIDGE.parent.exists() and not paths.IPC.exists()
    assert paths.PREFERENCES.read_text() == "my edits" and paths.CATALOG.is_file()


def test_install_is_an_alias_of_setup(machine):
    assert cli.main(["install"]) == 0
    assert bridges_in_startup() == [paths.BRIDGE]


def test_uninstall_removes_startup_file_it_created_and_keeps_foreign_links(machine, mode):
    foreign = machine / "elsewhere"
    foreign.write_text("")
    (machine / "bin" / "reamix").symlink_to(foreign)  # someone else's command with the same name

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
    assert not (paths.CLAUDE_SKILLS / "reamix").is_symlink() and not paths.BRIDGE.exists()


def test_setup_moves_an_old_clone_over(machine, old_clone, mode, capsys):
    """The clone's startup line goes (Russian comment included); its links go too: with the plugin they
    would show each skill twice and shadow its command. A checkout links itself instead."""
    foreign_skill = paths.CLAUDE_SKILLS / "mine"
    foreign_skill.symlink_to(machine / "my-skill")
    lookalike = machine / "bin" / "other"
    lookalike.symlink_to(machine / "somewhere" / "bin" / "reamix-not")

    assert cli.main(["setup"]) == 0
    out = capsys.readouterr().out
    text = paths.STARTUP.read_text()
    assert text.startswith('print("mine")\n') and LEGACY_COMMENT not in text and str(old_clone) not in text
    assert bridges_in_startup() == [paths.BRIDGE]
    assert f"removed the autostart line of an old install: {old_clone}/bridge/reamix_bridge.lua" in out
    for name in ("reamix", "ableton-to-reaper"):
        link = paths.CLAUDE_SKILLS / name
        if mode:
            assert link.resolve() == (paths.SKILLS / name).resolve()
        else:
            assert not link.is_symlink()
    command = machine / "bin" / "reamix"
    assert command.resolve() == paths.LAUNCHER.resolve() if mode else not command.is_symlink()
    assert foreign_skill.is_symlink() and lookalike.is_symlink()
    assert (old_clone / "bridge" / "reamix_bridge.lua").exists()  # the clone itself is not touched


def test_setup_removes_links_of_a_deleted_clone(machine, mode):
    """Dangling links into a clone that is gone, or into skill/ of the layout before skills/, are reamix's own."""
    paths.CLAUDE_SKILLS.mkdir(parents=True)
    (paths.CLAUDE_SKILLS / "reamix").symlink_to(paths.ROOT / "skill")
    (paths.CLAUDE_SKILLS / "ableton-to-reaper").symlink_to(machine / "gone" / "skills" / "ableton-to-reaper")
    (machine / "bin" / "reamix").symlink_to(machine / "gone" / "bin" / "reamix")
    foreign = paths.CLAUDE_SKILLS / "dangling"
    foreign.symlink_to(machine / "nothing")  # someone else's dangling link stays as it is

    assert cli.main(["setup"]) == 0
    for link, folder in cli.skill_links():
        assert link.resolve() == folder.resolve() if mode else not link.is_symlink()
    assert (machine / "bin" / "reamix").resolve() == paths.LAUNCHER.resolve() if mode else not (machine / "bin" / "reamix").is_symlink()
    assert foreign.is_symlink() and not foreign.exists()


def test_uninstall_removes_lines_of_every_install(machine, old_clone):
    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text() == 'print("mine")\n'


def test_startup_state_names_what_is_wrong(machine, old_clone):
    ok, text = cli.startup_state()
    assert not ok and "old install's bridge" in text and str(old_clone) in text
    paths.STARTUP.write_text("")
    assert cli.startup_state() == (False, "no bridge autostart in REAPER: reamix setup")
    paths.STARTUP.write_text(f"{cli.startup_line()}\n{cli.startup_line()}\n")
    assert not cli.startup_state()[0]
    paths.STARTUP.write_text(f"{cli.STARTUP_COMMENT}\n{cli.startup_line()}\n")
    assert cli.startup_state()[0]


OLD_ENV = "local env = setmetatable({ rx = rx, json = json, A = json.array }, { __index = _G })"


def start_old_bridge(old_clone: Path, lua_reaper, version: int) -> None:
    """The old clone's bridge: before version 5 a request saw all of the bridge's globals, dofile included."""
    for name in ("json.lua", "lib.lua", "import.lua"):
        (old_clone / "bridge" / name).write_bytes((REPO / "bridge" / name).read_bytes())
    text = (REPO / "bridge" / "reamix_bridge.lua").read_text()
    assert text.count("local env = request_env(rx)") == 1 and text.count(f"local VERSION = {client.BRIDGE_VERSION}\n") == 1
    if version < 5:
        text = text.replace("local env = request_env(rx)", OLD_ENV)
    (old_clone / "bridge" / "reamix_bridge.lua").write_text(text.replace(f"local VERSION = {client.BRIDGE_VERSION}\n", f"local VERSION = {version}\n"))
    lua_reaper.execute(f'dofile("{old_clone}/bridge/reamix_bridge.lua")')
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
    lua.globals().reaper = lua.execute(f'return dofile("{REPO}/tests/fake_reaper.lua")')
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
    lua_reaper.execute(f'dofile("{paths.BRIDGE}")')
    assert client.call("return 1") == 1
    assert cli.main(["uninstall", "--purge"]) == 0
    assert not paths.BRIDGE.parent.exists() and not paths.IPC.exists()
    # A bridge still running would now fail writing its next heartbeat into the removed folder.
    lua_reaper.execute("reaper._fake.clock = reaper._fake.clock + 10")
    time.sleep(0.1)
    assert lua_reaper.eval("reaper._fake.ext['reamix/instance']") == "stopped"


def test_doctor_report_has_versions_and_no_home_paths(machine, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(machine))  # every test folder is now under "home"
    assert cli.main(["setup"]) == 0
    capsys.readouterr()
    assert cli.main(["doctor"]) == 1  # REAPER is not running
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith(f"reamix {runtime.version()} · checkout ") and lines[0].endswith("bridge not running")
    assert lines[1].startswith("REAPER ") and " · macOS " in lines[1] and " · uv " in lines[1]
    assert "  ok   bridge autostart is set up: ~/REAPER/Scripts/__startup.lua" in lines
    assert "  ok   bridge files are up to date: ~/reamix-home/bridge" in lines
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
    assert json.loads(paths.CLAUDE_SETTINGS.read_text()) == {"permissions": {"allow": cli.permission_rules()}}
    # There was nothing to back up; a second run changes nothing.
    assert not paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup").exists()
    written = paths.CLAUDE_SETTINGS.read_text()
    assert cli.main(["permissions", "--apply"]) == 0
    assert paths.CLAUDE_SETTINGS.read_text() == written and "nothing changed" in capsys.readouterr().out
    assert cli.main(["permissions"]) == 0
    assert "all of them are allowed" in capsys.readouterr().out


def test_permissions_apply_keeps_the_rest_of_settings_and_backs_up_once():
    original = (
        '{\n    "model": "opus",\n    "permissions": {\n        "deny": ["Bash(rm:*)"],\n'
        '        "allow": ["Bash(git status:*)", "Bash(reamix state:*)"]\n    },\n    "env": {"A": "ж"}\n}\n'
    )
    paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
    paths.CLAUDE_SETTINGS.write_text(original)
    assert cli.main(["permissions", "--apply"]) == 0
    text = paths.CLAUDE_SETTINGS.read_text()
    settings = json.loads(text)
    assert list(settings) == ["model", "permissions", "env"] and list(settings["permissions"]) == ["deny", "allow"]
    assert settings["model"] == "opus" and settings["env"] == {"A": "ж"} and settings["permissions"]["deny"] == ["Bash(rm:*)"]
    allow = settings["permissions"]["allow"]
    assert allow[:2] == ["Bash(git status:*)", "Bash(reamix state:*)"] and sorted(allow[2:] + allow[1:2]) == sorted(cli.permission_rules())
    assert text.startswith('{\n    "model"')  # the file's own indentation
    backup = paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup")
    assert backup.read_text() == original

    # The backup is made once: it keeps the file as it was before reamix first touched it.
    settings["permissions"]["allow"] = ["Bash(git status:*)"]
    paths.CLAUDE_SETTINGS.write_text(json.dumps(settings))
    assert cli.main(["permissions", "--apply"]) == 0
    assert backup.read_text() == original
    assert json.loads(paths.CLAUDE_SETTINGS.read_text())["permissions"]["allow"] == ["Bash(git status:*)"] + cli.permission_rules()


@pytest.mark.parametrize("text", ['{"permissions": {"allow": [}', "[]", '{"permissions": {"allow": "Bash(ls)"}}'])
def test_permissions_refuse_settings_they_cannot_read(text, capsys):
    paths.CLAUDE_SETTINGS.parent.mkdir(parents=True)
    paths.CLAUDE_SETTINGS.write_text(text)
    assert cli.main(["permissions", "--apply"]) == 1
    assert "Nothing was changed" in capsys.readouterr().err
    assert paths.CLAUDE_SETTINGS.read_text() == text
    assert not paths.CLAUDE_SETTINGS.with_name("settings.json.reamix-backup").exists()
