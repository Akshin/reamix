"""Install and uninstall touch only their own things and lose nothing of anyone else's."""

import pytest

from reamix import cli, paths, plugins


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A clean machine: its own REAPER folder, its own PATH, its own user data."""
    reaper = tmp_path / "REAPER"
    (reaper / "Scripts").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    for name, value in {
        "REAPER": reaper,
        "STARTUP": reaper / "Scripts" / "__startup.lua",
        "SKILL_LINK": tmp_path / ".claude" / "skills" / "reamix",
        "SKILL_ABLETON_LINK": tmp_path / ".claude" / "skills" / "ableton-to-reaper",
        "BIN_DIRS": [tmp_path / "bin"],
        "USER": tmp_path / ".reamix",
        "CATALOG": tmp_path / ".reamix" / "plugins.tsv",
        "PREFERENCES": tmp_path / ".reamix" / "preferences.md",
    }.items():
        monkeypatch.setattr(paths, name, value)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    monkeypatch.setattr(plugins, "scan", lambda: ([], {"plugins": 0, "missing": [], "unscanned": []}))
    return tmp_path


def test_install_then_uninstall_restores_the_machine(machine, capsys):
    own_script = 'print("my script")\n'
    paths.STARTUP.write_text(own_script)

    assert cli.main(["install"]) == 0
    startup = paths.STARTUP.read_text()
    assert startup.startswith(own_script) and str(paths.BRIDGE) in startup
    assert paths.SKILL_LINK.resolve() == paths.SKILL.resolve()
    assert paths.SKILL_ABLETON_LINK.resolve() == paths.SKILL_ABLETON.resolve()
    assert (paths.SKILL_ABLETON_LINK / "SKILL.md").read_text().startswith("---\nname: ableton-to-reaper\n")
    assert (machine / "bin" / "reamix").resolve() == paths.LAUNCHER.resolve()
    assert paths.PREFERENCES.read_text().startswith("# My preferences")
    assert paths.CATALOG.is_file()

    # Installing again duplicates nothing and keeps the preferences.
    paths.PREFERENCES.write_text("my edits")
    assert cli.main(["install"]) == 0
    assert paths.STARTUP.read_text() == startup
    assert paths.PREFERENCES.read_text() == "my edits"

    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text() == own_script
    assert not paths.SKILL_LINK.is_symlink() and not paths.SKILL_ABLETON_LINK.is_symlink()
    assert not (machine / "bin" / "reamix").is_symlink()
    assert paths.PREFERENCES.read_text() == "my edits"


def test_uninstall_removes_startup_file_it_created_and_keeps_foreign_links(machine):
    foreign = machine / "elsewhere"
    foreign.write_text("")
    (machine / "bin" / "reamix").symlink_to(foreign)  # someone else's command with the same name

    assert cli.main(["install"]) == 0
    assert cli.main(["uninstall"]) == 0
    assert not paths.STARTUP.exists()
    assert (machine / "bin" / "reamix").resolve() == foreign.resolve()


def test_install_stops_without_reaper(machine, capsys):
    paths.STARTUP.parent.rmdir()
    paths.REAPER.rmdir()
    assert cli.main(["install"]) == 1
    assert "REAPER folder not found" in capsys.readouterr().out
    assert not paths.SKILL_LINK.is_symlink()


def test_install_repairs_skill_links_left_by_the_old_layout(machine):
    """Skills moved from skill/ to skills/reamix/: the old link is dangling, and install repairs it."""
    paths.SKILL_LINK.parent.mkdir(parents=True)
    paths.SKILL_LINK.symlink_to(paths.ROOT / "skill")
    foreign = machine / ".claude" / "skills" / "ableton-to-reaper"
    foreign.symlink_to(machine / "gone")  # someone else's dangling link stays as it is

    assert cli.main(["install"]) == 0
    assert paths.SKILL_LINK.resolve() == paths.SKILL.resolve()
    assert foreign.is_symlink() and not foreign.exists()


def test_uninstall_removes_the_startup_comment_written_by_older_versions(machine):
    """Older versions wrote a Russian comment above the startup line: uninstall removes it too."""
    own_script = 'print("my script")\n'
    legacy = "-- reamix: мост для сведения с Claude"
    paths.STARTUP.write_text(own_script + legacy + "\n" + cli.startup_line() + "\n")

    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text() == own_script

    # A fresh install writes the English comment, and uninstall removes it the same way.
    assert cli.main(["install"]) == 0
    assert cli.STARTUP_COMMENT in paths.STARTUP.read_text() and legacy not in paths.STARTUP.read_text()
    assert cli.main(["uninstall"]) == 0
    assert paths.STARTUP.read_text() == own_script
