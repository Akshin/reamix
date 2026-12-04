"""Compact text views of the project state: what Claude reads.

Full data is in the snapshots; here only differences from defaults are printed.
"""

import math
import re

_FX_PREFIX = re.compile(r"^(VST3?i?|AUi?|JS|CLAPi?|LV2i?|DX): ")
_FX_VENDOR = re.compile(r" \((?:[^()]|\([^()]*\))*\)$")  # also "(Universal Audio (UADx))"


def signed(value: float, digits: int = 1, width: int = 0) -> str:
    """A number with its sign, never a negative zero: "-0" would read as a cut. A whole zero
    is "0", a zero with decimals "+0.0"."""
    value = round(value, digits) or 0.0
    if digits == 0 and value == 0:
        return f"{'0':>{width}}"
    return f"{value:+{width}.{digits}f}"


def db(gain: float) -> str:
    if gain <= 0:
        return "-inf"
    return signed(20 * math.log10(gain))


def pan(value: float) -> str:
    if abs(value) < 0.005:
        return "C"
    return f"{'L' if value < 0 else 'R'}{abs(value) * 100:.0f}"


def clock(seconds: float) -> str:
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes)}:{rest:04.1f}"


def size(n: int) -> str:
    """Bytes in decimal units, as Finder shows them."""
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    for unit, scale in (("MB", 1e6), ("KB", 1e3)):
        if n >= scale:
            return f"{n / scale:.0f} {unit}"
    return f"{n} B"


def fx_short(name: str) -> str:
    """'VST3: Pro-Q 3 (FabFilter)' → 'Pro-Q 3'."""
    return _FX_VENDOR.sub("", _FX_PREFIX.sub("", name))


def fx_label(fx: dict) -> str:
    label = fx_short(fx["name"])
    if fx["offline"]:
        return label + "(offline)"
    return label if fx["enabled"] else label + "(off)"


def track_line(t: dict, master: bool = False) -> str:
    head = " M  MASTER" if master else f"{t['n']:>2}  {'  ' * t['depth']}{t['name'] or '(unnamed)'}"
    parts = [head + (" [folder]" if t["folder"] else "")]
    if abs(t["vol"] - 1) > 1e-4:
        parts.append(db(t["vol"]) + "dB")
    if abs(t["pan"]) >= 0.005:
        parts.append(pan(t["pan"]))
    for flag in ("mute", "solo", "phase"):
        if t[flag]:
            parts.append(flag)
    if abs(t.get("offset_ms", 0)) >= 0.05:
        parts.append(f"{t['offset_ms']:+g}ms")
    if not master and not t["main_send"]:
        parts.append("no-master")
    if t["channels"] != 2:
        parts.append(f"{t['channels']}ch")
    if t["fx"]:
        parts.append("fx: " + ", ".join(fx_label(fx) for fx in t["fx"]))
    for s in t["sends"]:
        dest = f"{s['dest']} {s['dest_name']}" if "dest" in s else s["dest_name"]
        # A send to channels 3/4 and up is a sidechain, not sound going into the receiver's mix.
        kind = " sidechain" if s.get("dst_chan", 0) >= 2 else ""
        parts.append(f"-> {dest} {db(s['vol'])}{kind}" + (" mute" if s["mute"] else ""))
    envs = [f"{e['name']}({e['points']})" for e in t["envelopes"] if e["active"]]
    if envs:
        parts.append("env: " + ", ".join(envs))
    if t["items"]:
        parts.append(f"items {t['items']}")
    return "  ".join(parts)


def skeleton(sk: dict) -> str:
    p = sk["project"]
    head = [
        p["path"] or "(project not saved)",
        f"{p['bpm']:g} bpm",
        f"{p['srate']:g} Hz",
        clock(p["length"]),
        f"rev {p['rev']}",
    ]
    if p["dirty"]:
        head.append("unsaved changes")
    lines = [" · ".join(head), track_line(sk["master"], master=True)]
    lines += [track_line(t) for t in sk["tracks"]]
    for m in sk["markers"]:
        span = f"{clock(m['pos'])}–{clock(m['end'])}" if m["region"] else clock(m["pos"])
        lines.append(f"{'R' if m['region'] else 'M'}{m['n']}  {span}  {m['name']}")
    return "\n".join(lines)


def fx_params(info: dict, note: str = "", above: list[str] = ()) -> str:
    """A plugin's parameters; above — lines between the header and the parameters (its card)."""
    shown = info["params"]
    note = note or (f", shown {len(shown)}" if len(shown) != info["total"] else "")
    lines = [f"{info['fx']} {info['name']} · params {info['total']}{note}", *above]
    for p in shown:
        lines.append(f"{p['p']:>4}  {p['name']} = {p['fmt']}  ({p['norm']:.4f})")
    return "\n".join(lines)


def _level(value) -> str:
    return "silent" if value is None else f"{value:6.1f}"


def gain_ladder(track: dict, span: tuple[float, float], chain: dict, need: float | None) -> str:
    """Track level at each stage of the FX chain. need — the correction the plugin input lacks."""
    steps = chain["steps"]
    names = ["input"] + [f"{s['fx']} {fx_short(s['name'])}" for s in steps[1:]]
    width = max(len(n) for n in names)
    lines = [
        f"levels along the chain · {track['n']} {track['name']} · {clock(span[0])}–{clock(span[1])} · "
        "pre-fader, dBFS: average / peak / LUFS and its change at the plugin"
    ]
    moved = []
    for i, (name, s) in enumerate(zip(names, steps)):
        line = f"  {name:<{width}}  {_level(s['avg'])}  peak {s['peak']:+6.1f}"
        if s["lufs"] is not None:
            line += f"  {s['lufs']:6.1f} LUFS"
        is_trim = chain["trim"] and s["fx"] == 1
        if i and s["lufs"] is not None and steps[i - 1]["lufs"] is not None:
            delta = s["lufs"] - steps[i - 1]["lufs"]
            line += f"  {signed(delta, 1, 5)}"
            if abs(delta) >= 1 and not is_trim:
                line += " !"
                moved.append(name)
        lines.append(line + ("  trim" if is_trim else ""))
    if chain["off"]:
        lines.append("disabled: " + ", ".join(f"{fx['fx']} {fx_short(fx['name'])}" for fx in chain["off"]))
    entry = steps[1] if chain["trim"] and len(steps) > 1 else steps[0]
    if entry["avg"] is None:
        lines.append("input is silent in the range")
    elif need:
        lines.append(f"plugin input is not at working level: needs {need:+.1f} dB — reamix trim {track['n']}")
    else:
        lines.append("plugin input is at working level" + ("" if chain["trim"] else " (no trim)"))
    if moved:
        lines.append("moved the level by more than 1 dB: " + ", ".join(moved))
    return "\n".join(lines)


def trim_table(span: tuple[float, float], rows: list[dict], target: float, ceiling: float, muted: list[str]) -> str:
    names = [f"{r['n']} {r['name']}" for r in rows]
    width = max(len(n) for n in names)
    lines = [f"trim · {clock(span[0])}–{clock(span[1])} · average level to {target:g} dBFS, peaks no higher than {ceiling:g}"]
    for name, r in zip(names, rows):
        if r["avg"] is None:
            lines.append(f"  {name:<{width}}  {r['note']}")
            continue
        line = f"  {name:<{width}}  input {r['avg']:6.1f}  peak {r['peak']:+6.1f}  trim {r['new']:+.1f}"
        if r["old"] is not None:
            line += " — unchanged" if r["new"] == r["old"] else f", was {r['old']:+.1f}"
        if r["by_peak"]:
            line += " (by peaks)"
        lines.append(line + (f" · {r['note']}" if r.get("note") else ""))
    if muted:
        lines.append("skipped (mute): " + ", ".join(muted))
    return "\n".join(lines)
