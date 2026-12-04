"""Plugin cards (docs/features/plugin-cards.md): what a plugin is and how to work it.

Cards ship in the repository's cards/; the user's own lie in ~/.reamix/cards/, and a user file with the
same id replaces the shipped one. Here: finding a card and the compact views of it.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

from . import paths, plugins

VOCABULARY = "vocabulary.json"
# A JSFX file may carry an extension the catalog's name does not have.
_JS_EXTENSION = re.compile(r"\.jsfx$", re.I)

_cache: dict[tuple[Path, Path], dict[str, dict]] = {}


def _read(folder: Path) -> dict[str, dict]:
    out = {}
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.json")):
        if path.name == VOCABULARY:
            continue
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"warning: card {path} not read: {e}", file=sys.stderr)
            continue
        if isinstance(card, dict):
            card["id"] = path.stem  # the file name is the key
            out[path.stem] = card
    return out


def all() -> dict[str, dict]:  # noqa: A001 — cards.all() reads as "all cards"
    """Every card by id: the shipped ones, with the user's on top. Read once per process."""
    key = (paths.CARDS, paths.USER_CARDS)
    if key not in _cache:
        _cache[key] = {**_read(paths.CARDS), **_read(paths.USER_CARDS)}
    return _cache[key]


def load(card_id: str) -> dict | None:
    """The card with this id, or the one that lists it among its aliases; else the one card with the same
    plugin name from a vendor written differently ("iZotope" or "iZotope, Inc."): a card written without
    the plugin at hand can only guess how REAPER will name the vendor."""
    found = all()
    if card_id in found:
        return found[card_id]
    alias = next((card for card in found.values() if card_id in card.get("aliases", [])), None)
    if alias or "." not in card_id:
        return alias
    vendor, name = card_id.split(".", 1)
    same = [c for i, c in found.items() if "." in i and i.split(".", 1)[1] == name and i.split(".", 1)[0] != "js"
            and (i.split(".", 1)[0].startswith(vendor) or vendor.startswith(i.split(".", 1)[0]))]
    return same[0] if len(same) == 1 else None


def fingerprint(names: list[str]) -> str:
    """First 12 hex digits of the SHA-1 of the parameter names, in order, joined with a newline."""
    return hashlib.sha1("\n".join(names).encode("utf-8")).hexdigest()[:12]


def for_fx(fx_name: str, ident: str) -> str:
    """The card id of a plugin on a track. fx_name is its original name ("VST: ReaComp (Cockos)"),
    ident its fx_ident. A JS plugin's name is its description ("JS: Volume Adjustment"): the id comes
    from the ident, the file's path under Effects/ ("utility/volume", with backslashes on Windows)."""
    if re.match(r"JS\s*:", fx_name, re.I):
        path = ident.replace("\\", "/")
        full, bare = plugins.card_id("JS:" + path), plugins.card_id("JS:" + _JS_EXTENSION.sub("", path))
        # The catalog names a JS plugin by its file as REAPER lists it, extension and all.
        return bare if load(full) is None and load(bare) is not None else full
    return plugins.card_id(fx_name)


def tags(card: dict | None) -> str:
    """The card's searchable words: roles, type, color, tone, emulated hardware."""
    if not card:
        return ""
    return " ".join([*card.get("roles", []), *card.get("type", []), card.get("color") or "", *card.get("tone", []), *card.get("emulates", [])])


def short(card: dict) -> str:
    """roles · color · tone — for a catalog line."""
    return " · ".join(filter(None, [", ".join(card.get("roles", [])), card.get("color") or "", ", ".join(card.get("tone", []))]))


# ── Views ────────────────────────────────────────────────────────────────────


def ref_label(card: dict, ref, names: list[str] | None = None) -> str:
    """A parameter reference as text: a name as is, an index with its name, "Wet (#11)"."""
    if isinstance(ref, str) and ref.isdigit():
        ref = int(ref)
    if not isinstance(ref, int):
        return str(ref)
    if names and 0 <= ref < len(names):
        name = names[ref]
    else:
        name = next((p["name"] for p in card.get("params", []) if p.get("p") == ref), "")
    return f"{name} (#{ref})" if name else f"#{ref}"


def header(card: dict) -> str:
    parts = [", ".join(card.get("roles", [])), ", ".join(card.get("type", [])), card.get("color") or "", ", ".join(card.get("tone", []))]
    return " · ".join([f"card {card['id']}", *filter(None, parts)])


def _trap(card: dict, trap: dict, names: list[str] | None) -> str:
    where = f"{ref_label(card, trap['param'], names)}: " if "param" in trap else ""
    return f"! {where}{trap['text']}"


def _start(card: dict, start: dict, names: list[str] | None) -> str:
    values = ", ".join(f"{ref_label(card, k, names)}={v}" for k, v in start["set"].items())
    return f"start {start['for']}: {values} — {start['aim']}"


def _jobs(card: dict, names: list[str] | None) -> str:
    """sidechain, output, auto gain, meters — what of them the card has, on one line."""
    parts = []
    if card.get("sidechain"):
        parts.append(f"sidechain: {ref_label(card, card['sidechain']['param'], names)} = {card['sidechain']['value']}")
    if card.get("output"):
        parts.append(f"output: {ref_label(card, card['output']['param'], names)}")
        if card["output"].get("auto_gain") is not None:
            parts.append(f"auto gain: {ref_label(card, card['output']['auto_gain'], names)}")
    if card.get("meters"):
        parts.append("meters: " + ", ".join(ref_label(card, m, names) for m in card["meters"]))
    return " · ".join(parts)


def referenced(card: dict) -> list[str]:
    """Every parameter the card names (references by index left out), in order, each once."""
    refs = [p["name"] for p in card.get("params", []) if "p" not in p]
    refs += [m for m in card.get("meters", []) if isinstance(m, str)]
    refs += [t["param"] for t in card.get("traps", []) if isinstance(t.get("param"), str)]
    refs += [k for s in card.get("start", []) for k in s.get("set", {}) if not k.isdigit()]
    for job in (card.get("sidechain"), card.get("output")):
        if job:
            refs += [v for k, v in job.items() if k in ("param", "auto_gain") and isinstance(v, str)]
    return list(dict.fromkeys(refs))


def brief(card: dict, names: list[str] | None = None) -> list[str]:
    """The card above a plugin's parameters (reamix fx): header, every trap, the starting points,
    the parameters for sidechain, output and meters. names — the live plugin's parameter names: when
    given, they are checked against the card's fingerprint."""
    lines = [header(card)]
    checked = card.get("checked")
    if names is not None:
        missing = [n for n in referenced(card) if n not in names]
        if not checked:
            lines.append("card written without this plugin at hand: its parameter names are not checked"
                         + (f"; not on this plugin: {', '.join(missing)}" if missing else "; all of them are on this plugin"))
        elif fingerprint(names) != checked.get("fingerprint"):
            lines.append(
                f"card checked against another version (card {checked.get('params', '?')} params, plugin {len(names)}): "
                + (f"not on this plugin: {', '.join(missing)}" if missing else "names may differ") + " — check with --all"
            )
    lines += [_trap(card, t, names) for t in card.get("traps", [])]
    lines += [_start(card, s, names) for s in card.get("start", [])]
    jobs = _jobs(card, names)
    return lines + ([jobs] if jobs else [])


NO_CARD = "no card: read the parameter names with --all before setting anything"


def full(card: dict) -> str:
    """One card whole (reamix plugins card)."""
    lines = [f"{card['id']} · {card.get('plugin', '')}" + (f" · aliases {', '.join(card['aliases'])}" if card.get("aliases") else "")]
    axes = [
        ("roles", ", ".join(card.get("roles", []))),
        ("type", ", ".join(card.get("type", []))),
        ("color", card.get("color") or ""),
        ("tone", ", ".join(card.get("tone", []))),
        ("era", card.get("era") or ""),
        ("speed", card.get("speed") or ""),
        ("emulates", ", ".join(card.get("emulates", []))),
        ("practical", ", ".join(card.get("practical", []))),
    ]
    lines.append(" · ".join(f"{k} {v}" for k, v in axes if v))
    lines.append(f"sound: {card.get('sound', '')}")
    lines.append("params:")
    for p in card.get("params", []):
        name = ref_label(card, p["p"]) if "p" in p else p["name"]
        options = f" [{' | '.join(p['options'])}]" if p.get("options") else ""
        lines.append(f"  {name}{options} — {p['does']}")
    jobs = _jobs(card, None)
    if jobs:
        lines.append(jobs)
    lines += [_start(card, s, None) for s in card.get("start", [])]
    lines += [_trap(card, t, None) + (f" ({t['source']})" if t.get("source") else "") for t in card.get("traps", [])]
    checked = card.get("checked")
    lines.append(
        f"source: {card.get('source', '?')} · "
        + (f"checked {checked.get('format', '?')}, {checked.get('params', '?')} params, "
           f"{checked.get('fingerprint', '?')}, {checked.get('date', '?')}" if checked else "names not checked against the plugin")
    )
    return "\n".join(lines)


def search(terms: list[str]) -> list[dict]:
    """Cards whose id, plugin name or tags contain every word: for when the catalog has no match."""
    out = []
    for card in all().values():
        text = f"{card['id']} {card.get('plugin', '')} {tags(card)}".lower()
        if terms and not [t for t in terms if t.lower() not in text]:
            out.append(card)
    return sorted(out, key=lambda c: c["id"])
