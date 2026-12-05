"""What a release ships: one version everywhere, a plugin Claude Code accepts, a launcher that explains itself."""

import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from reamix import cli, client, compat, paths, runtime

REPO = Path(__file__).resolve().parents[1]


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name}: no frontmatter"
    head = text[4 : text.index("\n---\n", 4)]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def test_version_is_the_same_everywhere():
    version = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert plugin["version"] == version and runtime.version() == version
    # The marketplace serves the latest release, a tag, not whatever is on master; the version in the
    # checkout may already be ahead of it while the next release is being made.
    [entry] = market["plugins"]
    assert entry["source"] == {"source": "github", "repo": "Akshin/reamix", "ref": "v" + entry["version"]}
    released = tuple(int(n) for n in entry["version"].split("."))
    assert tuple(int(n) for n in version.split(".")) >= released
    tagged = subprocess.run(["git", "show", f"v{entry['version']}:pyproject.toml"], cwd=REPO,
                            capture_output=True, text=True, encoding="utf-8")
    if tagged.returncode == 0:  # the tag is here (a full clone; CI's shallow checkout has none)
        assert tomllib.loads(tagged.stdout)["project"]["version"] == entry["version"]
    controls = json.loads((REPO / "controls" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert controls["version"] == version
    lock = (REPO / "uv.lock").read_text(encoding="utf-8")
    assert re.search(r'name = "reamix"\nversion = "([^"]+)"', lock).group(1) == version


def test_plugin_and_checkout_load_one_controls_module():
    """The REAPER controls above Claude's prompt: the plugin loads them through its own hooks/hooks.json,
    a checkout through controls/ linked into ~/.claude/skills. Both name the one module."""
    module = REPO / "controls" / "hooks" / "controls.tsx"
    for hooks in (REPO / "hooks" / "hooks.json", REPO / "controls" / "hooks" / "hooks.json"):
        [path] = json.loads(hooks.read_text(encoding="utf-8"))["modules"]
        assert (hooks.parent / path).resolve() == module.resolve()


def test_plugin_and_marketplace_manifests():
    plugin = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert plugin["name"] == "reamix" and plugin["license"] == "MIT"
    assert plugin["author"]["name"] and plugin["description"] and plugin["repository"].startswith("https://github.com/")
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert market["name"] == "reamix" and market["owner"]["name"] and market["description"]
    # The plugin is this repository at a release tag (the source's ref, checked against the version below).
    assert [(p["name"], p["source"]["source"], p["source"]["repo"]) for p in market["plugins"]] == [("reamix", "github", "Akshin/reamix")]
    assert plugin["repository"] == "https://github.com/" + market["plugins"][0]["source"]["repo"]


def test_skill_names_match_their_folders():
    skills = sorted((REPO / "skills").glob("*/SKILL.md"))
    assert [s.parent.name for s in skills] == ["ableton-to-reaper", "reamix"]
    for skill in skills:
        meta = frontmatter(skill)
        assert meta["name"] == skill.parent.name and meta.get("description")


def test_choosing_guides_are_short_linked_and_name_real_tools():
    """Plugin-selection guides (skills/reamix/choosing/): Claude reads one before choosing a processor, so
    each stays short, SKILL.md points to it, and the commands and rx functions it names exist."""
    guides = sorted((REPO / "skills" / "reamix" / "choosing").glob("*.md"))
    assert guides
    skill = (REPO / "skills" / "reamix" / "SKILL.md").read_text(encoding="utf-8")
    commands = set()
    for guide in guides:
        text = guide.read_text(encoding="utf-8")
        assert len(text.splitlines()) <= 175, f"{guide.name}: over 175 lines"
        assert f"choosing/{guide.name}" in skill, f"SKILL.md does not point to {guide.name}"
        for fn in set(re.findall(r"\brx\.(\w+)\(", text)):
            assert f"rx.{fn}(" in skill, f"{guide.name}: rx.{fn} is not in SKILL.md"
        commands |= set(re.findall(r"`reamix ([a-z][\w-]*)", text))
    for name in sorted(commands):
        with pytest.raises(SystemExit) as done:
            cli.main([name, "--help"])
        assert done.value.code == 0, f"reamix {name} is not a command"


def test_commands_have_frontmatter():
    """Each command pre-approves what it runs, except what changes the user's settings or deletes their data:
    Claude Code asks for those once more (permissions --apply in setup, uninstall --all and permissions --remove)."""
    commands = sorted((REPO / "commands").glob("*.md"))
    assert [c.stem for c in commands] == ["doctor", "mix", "setup", "uninstall"]
    runs = {"doctor": "Bash(reamix doctor:*)", "mix": "Bash(reamix state:*)", "setup": "Bash(reamix setup:*)", "uninstall": "Bash(reamix uninstall --purge)"}
    for command in commands:
        meta = frontmatter(command)
        tools = meta.get("allowed-tools", "").split(", ")
        assert meta.get("description") and runs[command.stem] in tools
        broad = [rule for rule in tools if rule.startswith(("Bash(reamix uninstall:", "Bash(reamix permissions:"))]
        flagged = [rule for rule in tools if "--" in rule and rule not in ("Bash(reamix uninstall --purge)", "Bash(reamix --version:*)")]
        assert not broad and not flagged
    uninstall = (REPO / "commands" / "uninstall.md").read_text(encoding="utf-8")
    for run in ("reamix uninstall --purge", "reamix permissions --remove", "reamix uninstall --all", "reamix uninstall --all --keep-permissions"):
        assert f"`{run}`" in uninstall


def test_bridge_version_matches_the_client():
    text = (REPO / "bridge" / "reamix_bridge.lua").read_text(encoding="utf-8")
    assert int(re.search(r"^local VERSION = (\d+)$", text, re.M).group(1)) == client.BRIDGE_VERSION


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as done:
        cli.main(["--version"])
    assert done.value.code == 0 and capsys.readouterr().out.strip() == f"reamix {runtime.version()}"


# ── bin/reamix ───────────────────────────────────────────────────────────────

# These run bin/reamix directly — /bin/sh, chmod, POSIX symlinks — so not on Windows. Its Windows branch is
# checked here under a fake Git Bash; on Windows, test_launcher_and_command_script_run_under_git_bash runs it for real.
posix = pytest.mark.skipif(compat.WINDOWS, reason="runs bin/reamix with /bin/sh, POSIX links and file modes")


@pytest.fixture
def launcher(tmp_path):
    """bin/reamix in a plugin-like folder (no .git), with the system folders where it looks for uv replaced by empty ones."""
    plugin = tmp_path / "plugin"
    (plugin / "bin").mkdir(parents=True)
    text = (REPO / "bin" / "reamix").read_text(encoding="utf-8")
    system = "/opt/homebrew/bin /usr/local/bin"
    assert text.count(system) == 1
    script = plugin / "bin" / "reamix"
    script.write_text(text.replace(system, f"{tmp_path}/none-1 {tmp_path}/none-2"), encoding="utf-8", newline="\n")
    script.chmod(0o755)
    return script


def run(script: Path, home: Path, *args: str, link: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"} | (env or {})
    return subprocess.run([str(link or script), *args], env=env, capture_output=True, text=True, encoding="utf-8")


def executable(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(0o755)
    return path


@posix
def test_launcher_without_uv_explains_and_exits_127(launcher, tmp_path):
    assert os.access(REPO / "bin" / "reamix", os.X_OK)
    done = run(launcher, tmp_path)
    assert done.returncode == 127
    assert "reamix needs uv" in done.stderr and "brew install uv" in done.stderr and "astral.sh/uv/install.sh" in done.stderr


@posix
def test_launcher_finds_uv_outside_path_and_uses_the_shared_environment(launcher, tmp_path):
    """A plugin version runs in ~/.reamix/venv without dev tools; uv is found in ~/.local/bin, through links."""
    fake_uv = executable(tmp_path / ".local" / "bin" / "uv", '#!/bin/sh\necho "env=$UV_PROJECT_ENVIRONMENT uv=$REAMIX_UV args=$*"\n')
    # Linked twice, the second time by a relative link: the launcher still finds its own folder.
    (tmp_path / "links").mkdir()
    (tmp_path / "links" / "first").symlink_to(launcher)
    (tmp_path / "links" / "reamix").symlink_to("first")

    done = run(launcher, tmp_path, "status", link=tmp_path / "links" / "reamix")
    assert done.returncode == 0, done.stderr
    root = launcher.parent.parent.resolve()
    assert done.stdout.strip() == f"env={tmp_path}/.reamix/venv uv={fake_uv} args=run --quiet --frozen --no-dev --project {root} reamix status"
    assert done.stderr.strip() == "first run: downloading Python and libraries (~110 MB)"

    (tmp_path / ".reamix" / "venv").mkdir(parents=True)
    assert run(launcher, tmp_path, "status").stderr == ""


@posix
def test_launcher_in_a_checkout_keeps_its_own_environment(launcher, tmp_path):
    executable(tmp_path / ".local" / "bin" / "uv", '#!/bin/sh\necho "env=$UV_PROJECT_ENVIRONMENT args=$*"\n')
    (launcher.parent.parent / ".git").mkdir()
    done = run(launcher, tmp_path, "doctor")
    assert done.stdout.strip() == f"env= args=run --quiet --project {launcher.parent.parent.resolve()} reamix doctor"


# Git Bash on Windows, as far as the launcher can tell: OSTYPE, the user profile, and a cygpath that
# leaves Git Bash paths as they are and marks the ones converted for Windows with W:.
CYGPATH = """#!/bin/sh
case $1 in
  -u) printf '%s\\n' "$2" ;;
  -w) printf 'W:%s\\n' "$2" ;;
esac
"""


@pytest.fixture
def git_bash(tmp_path):
    profile = tmp_path / "profile"
    executable(tmp_path / "msys" / "cygpath", CYGPATH)
    return profile, {
        "OSTYPE": "msys", "PATH": f"{tmp_path / 'msys'}:/usr/bin:/bin",
        "USERPROFILE": str(profile), "LOCALAPPDATA": str(profile / "AppData" / "Local"),
    }


@posix
@pytest.mark.parametrize("folder", [".local/bin", ".cargo/bin", "scoop/shims", "AppData/Local/Microsoft/WinGet/Links"])
def test_launcher_on_windows_finds_uv_exe_and_hands_over_windows_paths(launcher, tmp_path, git_bash, folder):
    """uv.exe where its installers put it; the environment lives in the user profile even when Git Bash's HOME
    is elsewhere; paths go to uv.exe in Windows form, and Git Bash is told to convert nothing itself."""
    profile, env = git_bash
    fake_uv = executable(
        profile / folder / "uv.exe",
        '#!/bin/sh\necho "env=$UV_PROJECT_ENVIRONMENT uv=$REAMIX_UV excl=$MSYS2_ARG_CONV_EXCL utf8=$PYTHONUTF8 args=$*"\n',
    )
    done = run(launcher, tmp_path / "msys-home", "eval", "return 1", env=env)
    assert done.returncode == 0, done.stderr
    root = launcher.parent.parent.resolve()
    assert done.stdout.strip() == (
        f"env=W:{profile}/.reamix/venv uv=W:{fake_uv} excl=* utf8=1 args=run --quiet --frozen --no-dev --project W:{root} reamix eval return 1"
    )


@posix
def test_launcher_on_windows_without_uv_explains_winget(launcher, tmp_path, git_bash):
    _, env = git_bash
    done = run(launcher, tmp_path, env=env)
    assert done.returncode == 127
    assert "winget install --id=astral-sh.uv" in done.stderr and "astral.sh/uv/install.ps1" in done.stderr
    assert "brew" not in done.stderr


def real_git_bash() -> str | None:
    """Git for Windows' bash.exe, the shell Claude Code runs commands in (not WSL's bash in System32)."""
    git = shutil.which("git")
    for candidate in [Path(git).parents[1] / "bin" / "bash.exe", Path(git).parents[1] / "usr" / "bin" / "bash.exe"] if git else []:
        if candidate.is_file():
            return str(candidate)
    return None


@pytest.mark.skipif(not compat.WINDOWS, reason="Git Bash on a real Windows")
def test_launcher_and_command_script_run_under_git_bash(tmp_path):
    """On Windows, for real: Git Bash runs the extensionless launcher, which finds uv.exe and hands it Windows
    paths; the command script a checkout puts on PATH runs the launcher the same way."""
    bash = real_git_bash()
    if bash is None:
        pytest.skip("no Git for Windows")
    version = f"reamix {runtime.version()}"

    def run_bash(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([bash, *args], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)

    done = run_bash(paths.LAUNCHER.as_posix(), "--version")
    assert (done.returncode, done.stdout.strip()) == (0, version), done.stderr
    (tmp_path / "bin").mkdir()
    cli.link_command(tmp_path / "bin" / "reamix", paths.LAUNCHER)
    done = run_bash("-c", "reamix --version", env=os.environ | {"PATH": os.pathsep.join([str(tmp_path / "bin"), os.environ["PATH"]])})
    assert (done.returncode, done.stdout.strip()) == (0, version), done.stderr


def test_read_only_commands_are_the_skill_s_and_setup_s():
    """One list: the skill pre-approves it, reamix permissions writes it, /reamix:setup explains it."""
    skill = frontmatter(REPO / "skills" / "reamix" / "SKILL.md")
    assert skill["allowed-tools"].split(", ") == cli.permission_rules()
    assert frontmatter(REPO / "commands" / "mix.md")["allowed-tools"].split(", ") == cli.permission_rules()
    setup = (REPO / "commands" / "setup.md").read_text(encoding="utf-8")
    assert all(f"`{name}`" in setup or f"`reamix {name}`" in setup for name in cli.READ_ONLY)
    edits = {"do", "eval", "undo", "ab", "ride", "trim", "multitrack", "import-als", "init", "setup", "uninstall", "clean", "reload", "permissions"}
    assert not edits & set(cli.READ_ONLY)
    for name in cli.READ_ONLY[:-1]:  # each one is a real command; the last is --version
        with pytest.raises(SystemExit) as done:
            cli.main([name, "--help"])
        assert done.value.code == 0
