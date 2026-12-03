"""What a release ships: one version everywhere, a plugin Claude Code accepts, a launcher that explains itself."""

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from reamix import cli, client, runtime

REPO = Path(__file__).resolve().parents[1]


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    assert text.startswith("---\n"), f"{path.name}: no frontmatter"
    head = text[4 : text.index("\n---\n", 4)]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def test_version_is_the_same_everywhere():
    version = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    assert plugin["version"] == version and runtime.version() == version
    assert [p.get("version") for p in market["plugins"]] == [version]
    lock = (REPO / "uv.lock").read_text()
    assert re.search(r'name = "reamix"\nversion = "([^"]+)"', lock).group(1) == version


def test_plugin_and_marketplace_manifests():
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
    assert plugin["name"] == "reamix" and plugin["license"] == "MIT"
    assert plugin["author"]["name"] and plugin["description"] and plugin["repository"].startswith("https://github.com/")
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    assert market["name"] == "reamix" and market["owner"]["name"] and market["description"]
    assert [(p["name"], p["source"]) for p in market["plugins"]] == [("reamix", "./")]


def test_skill_names_match_their_folders():
    skills = sorted((REPO / "skills").glob("*/SKILL.md"))
    assert [s.parent.name for s in skills] == ["ableton-to-reaper", "reamix"]
    for skill in skills:
        meta = frontmatter(skill)
        assert meta["name"] == skill.parent.name and meta.get("description")


def test_commands_have_frontmatter():
    """Each command pre-approves what it runs, except what changes the user's settings or deletes their data:
    Claude Code asks for those once more (permissions --apply in setup, uninstall --all and permissions --remove)."""
    commands = sorted((REPO / "commands").glob("*.md"))
    assert [c.stem for c in commands] == ["doctor", "setup", "uninstall"]
    runs = {"doctor": "Bash(reamix doctor:*)", "setup": "Bash(reamix setup:*)", "uninstall": "Bash(reamix uninstall --purge)"}
    for command in commands:
        meta = frontmatter(command)
        tools = meta.get("allowed-tools", "").split(", ")
        assert meta.get("description") and runs[command.stem] in tools
        broad = [rule for rule in tools if rule.startswith(("Bash(reamix uninstall:", "Bash(reamix permissions:"))]
        flagged = [rule for rule in tools if "--" in rule and rule != "Bash(reamix uninstall --purge)"]
        assert not broad and not flagged
    uninstall = (REPO / "commands" / "uninstall.md").read_text()
    for run in ("reamix uninstall --purge", "reamix permissions --remove", "reamix uninstall --all", "reamix uninstall --all --keep-permissions"):
        assert f"`{run}`" in uninstall


def test_bridge_version_matches_the_client():
    text = (REPO / "bridge" / "reamix_bridge.lua").read_text()
    assert int(re.search(r"^local VERSION = (\d+)$", text, re.M).group(1)) == client.BRIDGE_VERSION


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as done:
        cli.main(["--version"])
    assert done.value.code == 0 and capsys.readouterr().out.strip() == f"reamix {runtime.version()}"


# ── bin/reamix ───────────────────────────────────────────────────────────────


@pytest.fixture
def launcher(tmp_path):
    """bin/reamix in a plugin-like folder (no .git), with the system folders where it looks for uv replaced by empty ones."""
    plugin = tmp_path / "plugin"
    (plugin / "bin").mkdir(parents=True)
    text = (REPO / "bin" / "reamix").read_text()
    system = "/opt/homebrew/bin /usr/local/bin"
    assert text.count(system) == 1
    script = plugin / "bin" / "reamix"
    script.write_text(text.replace(system, f"{tmp_path}/none-1 {tmp_path}/none-2"))
    script.chmod(0o755)
    return script


def run(script: Path, home: Path, *args: str, link: Path | None = None) -> subprocess.CompletedProcess:
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    return subprocess.run([str(link or script), *args], env=env, capture_output=True, text=True)


def test_launcher_without_uv_explains_and_exits_127(launcher, tmp_path):
    assert os.access(REPO / "bin" / "reamix", os.X_OK)
    done = run(launcher, tmp_path)
    assert done.returncode == 127
    assert "reamix needs uv" in done.stderr and "brew install uv" in done.stderr and "astral.sh/uv/install.sh" in done.stderr


def test_launcher_finds_uv_outside_path_and_uses_the_shared_environment(launcher, tmp_path):
    """A plugin version runs in ~/.reamix/venv without dev tools; uv is found in ~/.local/bin, through links."""
    fake_uv = tmp_path / ".local" / "bin" / "uv"
    fake_uv.parent.mkdir(parents=True)
    fake_uv.write_text('#!/bin/sh\necho "env=$UV_PROJECT_ENVIRONMENT uv=$REAMIX_UV args=$*"\n')
    fake_uv.chmod(0o755)
    # Linked twice, the second time by a relative link: the launcher still finds its own folder.
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "first").symlink_to(launcher)
    (tmp_path / "links" / "reamix").symlink_to("first")

    done = run(launcher, tmp_path, "status", link=tmp_path / "links" / "reamix")
    assert done.returncode == 0, done.stderr
    root = launcher.parent.parent.resolve()
    assert done.stdout.strip() == f"env={tmp_path}/.reamix/venv uv={fake_uv} args=run --quiet --no-dev --project {root} reamix status"
    assert done.stderr.strip() == "first run: downloading Python and libraries (~110 MB)"

    (tmp_path / ".reamix" / "venv").mkdir(parents=True)
    assert run(launcher, tmp_path, "status").stderr == ""


def test_launcher_in_a_checkout_keeps_its_own_environment(launcher, tmp_path):
    fake_uv = tmp_path / ".local" / "bin" / "uv"
    fake_uv.parent.mkdir(parents=True)
    fake_uv.write_text('#!/bin/sh\necho "env=$UV_PROJECT_ENVIRONMENT args=$*"\n')
    fake_uv.chmod(0o755)
    (launcher.parent.parent / ".git").mkdir()
    done = run(launcher, tmp_path, "doctor")
    assert done.stdout.strip() == f"env= args=run --quiet --project {launcher.parent.parent.resolve()} reamix doctor"



def test_read_only_commands_are_the_skill_s_and_setup_s():
    """One list: the skill pre-approves it, reamix permissions writes it, /reamix:setup explains it."""
    skill = frontmatter(REPO / "skills" / "reamix" / "SKILL.md")
    assert skill["allowed-tools"].split(", ") == cli.permission_rules()
    setup = (REPO / "commands" / "setup.md").read_text()
    assert all(f"`{name}`" in setup or f"`reamix {name}`" in setup for name in cli.READ_ONLY)
    edits = {"do", "eval", "undo", "ab", "ride", "trim", "multitrack", "import-als", "init", "setup", "uninstall", "clean", "reload", "permissions"}
    assert not edits & set(cli.READ_ONLY)
    for name in cli.READ_ONLY[:-1]:  # each one is a real command; the last is --version
        with pytest.raises(SystemExit) as done:
            cli.main([name, "--help"])
        assert done.value.code == 0
