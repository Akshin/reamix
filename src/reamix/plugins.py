"""Catalog of installed plugins.

The source is the lists REAPER builds itself when scanning plugin folders
(reaper-vstplugins, reaper-auplugins, reaper-clap, reaper-jsfx), checked against
the files on disk. Categories come from reaper-fxtags.ini.
On Windows there is no AU; VST2 and REAPER's own plugins are .dll files.
"""

import configparser
import csv
import ntpath
import os
import re
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from . import compat, paths

# Format preference order when a plugin is installed in several.
FORMATS = ["VST3", "VST", "CLAP", "AU", "JS"]
COLUMNS = ["category", "name", "vendor", "kind", "formats", "add", "recent"]

_CHANNELS = re.compile(r" \((\d+ out|\d+ch|\d+->\d+ch)\)$")
# A full path written on Windows: a drive letter or a network share.
_WINDOWS_PATH = re.compile(r"[A-Za-z]:[\\/]|\\\\")
# reaper.ini keys with plugin folders (Preferences → Plug-ins): vstpath64, vstpath and the like.
_FOLDER_KEY = re.compile(r"(?:vst|clap)_?path\w*", re.I)


@dataclass
class Plugin:
    name: str
    vendor: str
    fmt: str
    add: str
    instrument: bool = False
    key: str = ""  # key in REAPER's files: the file name or "Vendor: Name"
    category: str = ""
    recent: int | None = None
    formats: list[str] = field(default_factory=list)


def cache_key(filename: str) -> str:
    """Plugin file name in the form REAPER stores it in its lists."""
    return re.sub(r"[^A-Za-z0-9.]", "_", filename)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# A channel layout at the end of a plugin's name (Waves: "C6 Stereo", "Doubler2 Mono/Stereo", "C6 (m->s)").
_LAYOUT = re.compile(r"(?: (?:Mono/Stereo|Mono|Stereo)| \((?:m|s|m->s|\d+->\d+|Mono|Stereo)\))$")


def card_id(add: str) -> str:
    """The plugin card's key from the name the plugin is added by: the same for every format of one
    plugin and on every system. "VST3:Pro-C 2 (FabFilter)", "VST:FabFilter Pro-C 2 (FabFilter)" and
    "AU:FabFilter: Pro-C 2" give "fabfilter.pro-c-2"; "JS:sstillwell/1175" gives "js.sstillwell-1175".
    Also takes the name REAPER shows on a track ("VST: ReaComp (Cockos)", "AUi: Vendor: Name")."""
    fmt, _, rest = add.partition(":")
    fmt = fmt.strip().upper()
    if fmt == "JS":
        return "js." + _slug(rest)
    if fmt.startswith("AU"):  # AU and AUi (instruments): "Vendor: Name"
        vendor, _, name = rest.partition(": ")
        if not name:
            name, vendor = vendor, ""
    else:
        name, vendor = _split_name(rest.strip())
    # One card for every channel layout of a plugin: "C6 Stereo", "C6 Mono", "C6 (s)" are one plugin.
    name = _LAYOUT.sub("", name)
    # The name may start with the vendor or with its line in parentheses: "UADx 1176 FET Compressor"
    # by "Universal Audio (UADx)".
    for prefix in [vendor, *re.findall(r"\(([^()]+)\)", vendor)]:
        if prefix and name.lower().startswith(prefix.lower() + " "):
            name = name[len(prefix) + 1 :]
            break
    return f"{_slug(vendor) or 'unknown'}.{_slug(name)}"


def file_name(path: str) -> str:
    """The last part of a full path, whether it was written on macOS or on Windows."""
    return PureWindowsPath(path).name if _WINDOWS_PATH.match(path) else Path(path).name


def builtin(file: str, vendor: str) -> bool:
    """REAPER's own plugins (ReaEQ, ReaComp…) live inside REAPER, outside the plugin folders. macOS:
    reaeq.vst.dylib. Windows: reaeq.dll, a .dll like any VST2 — told apart by the vendor."""
    return file.endswith(".dylib") or (file.lower().endswith(".dll") and vendor == "Cockos")


def _first(pattern: str, skip: str = "") -> Path | None:
    """The newest matching list: a machine can have lists from different REAPER builds."""
    found = [p for p in paths.REAPER.glob(pattern) if not skip or skip not in p.name]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def _ini(path: Path) -> configparser.ConfigParser:
    ini = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",), comment_prefixes=())
    ini.optionxform = str
    ini.read_string(path.read_text(encoding="utf-8", errors="replace"))
    return ini


def _split_name(text: str) -> tuple[str, str]:
    """Splits "Pro-C 2 (FabFilter) (8ch)" into ("Pro-C 2", "FabFilter")."""
    while _CHANNELS.search(text):
        text = _CHANNELS.sub("", text)
    if not text.endswith(")"):
        return text, ""
    # The vendor is the last parenthesised group; it may contain parentheses of its own.
    depth = 0
    for i in range(len(text) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(text[i], 0)
        if depth == 0:
            return (text[:i].rstrip(), text[i + 1 : -1]) if i > 0 else (text, "")
    return text, ""


def _vst() -> list[Plugin]:
    path = _first("reaper-vstplugins*.ini")
    if not path:
        return []
    out = []
    for key, value in _ini(path)["vstcache"].items():
        parts = value.split(",", 2)
        if len(parts) < 3 or parts[2] == "<SHELL>":
            continue
        display = parts[2]
        instrument = display.endswith("!!!VSTi")
        display = display.removesuffix("!!!VSTi")
        name, vendor = _split_name(display)
        fmt = "VST3" if key.split("<")[0].lower().endswith(".vst3") else "VST"
        pinned = f"{name} ({vendor})" if vendor else name
        out.append(Plugin(name, vendor, fmt, f"{fmt}:{pinned}", instrument, key))
    return out


def _au() -> list[Plugin]:
    path = _first("reaper-auplugins*.ini", skip="-bc")
    if not path:
        return []
    out = []
    for key, value in _ini(path)["auplugins"].items():
        vendor, _, name = key.partition(": ")
        if not name:
            name, vendor = vendor, ""
        out.append(Plugin(name, vendor, "AU", f"AU:{key}", value == "<inst>", key))
    return out


def _clap() -> list[Plugin]:
    path = _first("reaper-clap-*.ini")
    if not path:
        return []
    out = []
    ini = _ini(path)
    for section in ini.sections():
        for key, value in ini[section].items():
            if key == "_" or "|" not in value:
                continue
            flag, display = value.split("|", 1)
            name, vendor = _split_name(display)
            out.append(Plugin(name, vendor, "CLAP", f"CLAP:{name}", flag == "1", section))
    return out


def _jsfx() -> list[Plugin]:
    path = paths.REAPER / "reaper-jsfx.ini"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r'NAME (?:"([^"]+)"|(\S+)) "(?:JS: )?(.*)"$', line)
        if not m:
            continue
        file = m.group(1) or m.group(2)
        name, vendor = _split_name(m.group(3))
        out.append(Plugin(name, vendor, "JS", f"JS:{file}", False, file, category=re.split(r"[\\/]", file)[0]))
    return out


def _common_folders() -> tuple[Path, Path]:
    """Windows: Common Files and the user's own counterpart — VST3 and CLAP have a folder in each."""
    common = os.environ.get("COMMONPROGRAMFILES") or ntpath.join(os.environ.get("PROGRAMFILES") or r"C:\Program Files", "Common Files")
    local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(common), Path(local) / "Programs" / "Common"


def _reaper_folders() -> list[Path]:
    """Windows: plugin folders set in REAPER's preferences — reaper.ini's vstpath64, vstpath and the like,
    in the [REAPER] section, separated by semicolons."""
    path = paths.REAPER / "reaper.ini"
    if not path.is_file():
        return []
    out, section = [], ""
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if line.startswith("["):
            section = line.strip().lower()
            continue
        key, eq, value = line.partition("=")
        if eq and section == "[reaper]" and _FOLDER_KEY.fullmatch(key.strip()):
            out += [Path(ntpath.expandvars(p.strip())) for p in value.split(";") if p.strip()]
    return out


def _windows_vst_folders() -> list[Path]:
    """Windows: where VST and VST3 plugins are installed — the standard VST3 folders (Common Files and the
    user's own), the usual VST2 folders, and the folders set in REAPER's preferences (VST3 may be there too)."""
    common, user = _common_folders()
    program_files = Path(os.environ.get("PROGRAMFILES") or r"C:\Program Files")
    usual = [program_files / "VSTPlugins", program_files / "Steinberg" / "VSTPlugins", common / "VST2", common / "Steinberg" / "VST2"]
    return [common / "VST3", user / "VST3", *usual, *_reaper_folders()]


def vst3_folders() -> list[Path]:
    """Where VST3 plugins are installed."""
    if not compat.WINDOWS:
        return [base / "Audio/Plug-Ins/VST3" for base in (Path("/Library"), Path.home() / "Library")]
    return list(dict.fromkeys(_windows_vst_folders()))


def plugin_folders() -> list[Path]:
    """Where VST, VST3 and CLAP plugins are installed. macOS: Audio/Plug-Ins in /Library and ~/Library.
    Windows: the VST folders (_windows_vst_folders), the standard CLAP folders and CLAP_PATH, REAPER's own
    plugins (Plugins\\FX of the install — a portable install is its own resource folder — and UserPlugins\\FX
    of the resource folder)."""
    if not compat.WINDOWS:
        return [base / "Audio/Plug-Ins" / kind for base in (Path("/Library"), Path.home() / "Library") for kind in ("VST", "VST3", "CLAP")]
    common, user = _common_folders()
    folders = [*_windows_vst_folders(), common / "CLAP", user / "CLAP"]
    folders += [Path(p.strip()) for p in os.environ.get("CLAP_PATH", "").split(";") if p.strip()]
    program_files = {os.environ.get(name) for name in ("PROGRAMFILES", "PROGRAMW6432", "PROGRAMFILES(X86)")} - {None, ""}
    installs = [paths.REAPER, *sorted(d for base in program_files for d in Path(base).glob("REAPER*"))]
    folders += [d / "Plugins" / "FX" for d in installs] + [paths.REAPER / "UserPlugins" / "FX"]
    return list(dict.fromkeys(folders))


def _on_disk() -> set[str]:
    """Keys of VST and CLAP plugins whose files actually exist in the plugin folders."""
    windows = compat.WINDOWS
    suffixes = (".dll", ".vst3", ".clap") if windows else (".vst", ".vst3", ".clap")
    found = set()

    def walk(folder: Path):
        try:
            entries = list(folder.iterdir())
        except OSError:
            return
        for entry in entries:
            # A bundle (.vst3, .vst) is a folder: it counts as one plugin, its insides are not looked into.
            if (entry.suffix.lower() if windows else entry.suffix) in suffixes:
                found.add(cache_key(entry.name))
            elif entry.is_dir():
                walk(entry)

    for root in plugin_folders():
        walk(root)
    return found


def _vst_files() -> set[str]:
    """Every file REAPER's VST list mentions, plugin or not. On Windows a VST folder also holds
    the plugins' helper .dll files: REAPER has looked at them, they are not "unscanned"."""
    path = _first("reaper-vstplugins*.ini")
    ini = _ini(path) if path else None
    return {cache_key(key.split("<")[0]) for key in ini["vstcache"]} if ini and ini.has_section("vstcache") else set()


def _recent() -> dict[str, int]:
    """Recently used plugins: key → position in the list (0 is the most recent)."""
    path = paths.REAPER / "reaper-recentfx.ini"
    if not path.is_file():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"Name(\d+)=(.*)", line)
        if not m:
            continue
        value = m.group(2)
        if value.startswith("/") or _WINDOWS_PATH.match(value):
            value = cache_key(file_name(value.split("<")[0]))
        out.setdefault(value, int(m.group(1)))
    return out


def scan() -> tuple[list[Plugin], dict]:
    """Builds the catalog. Returns the plugins (one per plugin, not per format) and a summary."""
    found = _vst() + _au() + _clap() + _jsfx()
    tags = _ini(paths.REAPER / "reaper-fxtags.ini") if (paths.REAPER / "reaper-fxtags.ini").is_file() else None
    categories = dict(tags["category"]) if tags and tags.has_section("category") else {}
    disk, recent = _on_disk(), _recent()

    present, missing = [], []
    for p in found:
        file = p.key.split("<")[0]
        if p.fmt in ("VST3", "VST", "CLAP") and not builtin(file, p.vendor) and cache_key(file) not in disk:
            missing.append(p)
            continue
        p.category = p.category or categories.get(p.key.split("<")[0], "")
        p.recent = recent.get(p.key.split("<")[0])
        present.append(p)

    # The same plugin in different formats is one entry. In VST2 and AU the name often
    # starts with the vendor ("FabFilter Pro-C 2"), in VST3 it does not.
    groups: dict[tuple, list[Plugin]] = {}
    for p in present:
        base = p.name
        if p.vendor and base.lower().startswith(p.vendor.lower() + " "):
            base = base[len(p.vendor) + 1 :]
        groups.setdefault((base.lower(), p.vendor.lower()), []).append(p)

    plugins = []
    for members in groups.values():
        members.sort(key=lambda p: FORMATS.index(p.fmt))
        best = members[0]
        best.formats = [p.fmt for p in members]
        best.category = next((p.category for p in members if p.category), "")
        ranks = [p.recent for p in members if p.recent is not None]
        best.recent = min(ranks) if ranks else None
        plugins.append(best)
    plugins.sort(key=lambda p: (p.category.lower() or "~", p.vendor.lower(), p.name.lower()))

    known = {cache_key(p.key.split("<")[0]) for p in found}
    if compat.WINDOWS:
        known |= _vst_files()
    summary = {
        "plugins": len(plugins),
        "missing": sorted({p.key.split("<")[0] for p in missing}),
        "unscanned": sorted(disk - known),
    }
    return plugins, summary


def save(plugins: list[Plugin], path: Path | None = None) -> None:
    path = path or paths.CATALOG
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(COLUMNS)
        for p in plugins:
            w.writerow([
                p.category, p.name, p.vendor, "inst" if p.instrument else "fx",
                ",".join(p.formats), p.add, "" if p.recent is None else p.recent,
            ])


def load(path: Path | None = None) -> list[dict]:
    with open(path or paths.CATALOG, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def find(rows: list[dict], terms: list[str], instruments: bool = False) -> list[dict]:
    """Catalog rows where every query word appears in the name, vendor or category, or in the plugin's
    card: roles, type, color, tone, emulated hardware ("comp.vocal clean")."""
    from . import cards

    out = []
    for row in rows:
        if row["kind"] == "inst" and not instruments:
            continue
        card = cards.load(card_id(row["add"]))
        text = f"{row['name']} {row['vendor']} {row['category']} {cards.tags(card)}".lower()
        if all(t.lower() in text for t in terms):
            out.append((row, card is not None))
    # Recently used first: that is what the user actually mixes with; then a plugin with a card.
    out.sort(key=lambda found: (int(found[0]["recent"]) if found[0]["recent"] != "" else 10**6, not found[1]))
    return collapse([row for row, _ in out])


_LAYOUT_NAMES = {"(m)": "Mono", "(s)": "Stereo", "(m->s)": "Mono/Stereo", "(Mono)": "Mono", "(Stereo)": "Stereo"}
_LAYOUT_RANK = {"Stereo": 0, "": 0, "Mono/Stereo": 1, "Mono": 2}


def layout(name: str) -> str:
    """The channel layout a plugin's name ends with ("C6 Stereo", "C6 (m)"), or ""."""
    m = _LAYOUT.search(name)
    return _LAYOUT_NAMES.get(m.group(0).strip(), m.group(0).strip()) if m else ""


def collapse(rows: list[dict]) -> list[dict]:
    """One row per plugin: the catalog lists each channel layout and format of a Waves plugin apart
    (VST3 "C6 Stereo", "C6 Mono", AU "C6 (s)"…). The row kept is the VST3 Stereo one; the others' layouts
    go into its "layouts". Order and the most recent use are kept."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(card_id(row["add"]), []).append(row)
    out = []
    for members in groups.values():
        def rank(row):
            fmt = row["add"].split(":")[0].upper()
            return (FORMATS.index(fmt) if fmt in FORMATS else len(FORMATS), _LAYOUT_RANK.get(layout(row["name"]), 3))
        best = dict(min(members, key=rank))
        recent = [int(r["recent"]) for r in members if r["recent"] != ""]
        best["recent"] = str(min(recent)) if recent else ""
        names = {layout(r["name"]) for r in members}
        # A bare name beside a layout is the stereo one: "FabFilter Micro" and "FabFilter Micro (Mono)".
        if "" in names and len(names) > 1:
            names = names - {""} | {"Stereo"}
        layouts = sorted(names - {""}, key=lambda name: _LAYOUT_RANK.get(name, 3))
        if len(layouts) > 1:
            best["layouts"] = layouts
        out.append(best)
    return out


def line(row: dict, card: dict | None = None) -> str:
    mark = "*" if row["recent"] != "" else " "
    vendor = f" ({row['vendor']})" if row["vendor"] else ""
    text = f"{mark} {row['category'] or '-'} | {row['name']}{vendor} | {row['formats']} | {row['add']}"
    if row.get("layouts"):
        own = layout(row["name"]) or "Stereo"
        text += " (also " + ", ".join(name for name in row["layouts"] if name != own) + ")"
    if card:
        from . import cards

        text += " | " + cards.short(card)
    return text
