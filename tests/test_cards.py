"""Plugin cards (cards/*.json): the format, the vocabulary, the limits, and for stock plugins the
parameter names against the live lists in tests/data/live_params.json (read from REAPER 7.84)."""

import json
import re
from pathlib import Path

import pytest

from reamix import cards, cli, client, paths, plugins
from reamix.plugins import card_id

ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "cards"
VOCAB = json.loads((CARDS / "vocabulary.json").read_text(encoding="utf-8"))
LIVE = json.loads((ROOT / "tests" / "data" / "live_params.json").read_text(encoding="utf-8"))
# The fixture keeps the names by index without VST3's thousands of "MIDI CC" parameters; here every
# plugin gets its full list back, with a stand-in for each of those.
for _live in LIVE.values():
    _live["params"] = [_live["names"].get(str(i), f"(MIDI CC #{i})") for i in range(_live["count"])]
FILES = sorted(p for p in CARDS.glob("*.json") if p.name != "vocabulary.json")
FIELDS = {
    "schema", "id", "plugin", "aliases", "checked", "roles", "type", "color", "tone", "era", "speed",
    "emulates", "practical", "sound", "params", "meters", "sidechain", "output", "start", "traps", "source",
}


@pytest.mark.parametrize(
    "add, expected",
    [
        ("VST3:Pro-C 2 (FabFilter)", "fabfilter.pro-c-2"),
        ("VST:FabFilter Pro-C 2 (FabFilter)", "fabfilter.pro-c-2"),
        ("AU:FabFilter: Pro-C 2", "fabfilter.pro-c-2"),
        ("CLAP:Pro-C 2 (FabFilter)", "fabfilter.pro-c-2"),
        ("VST:ReaEQ (Cockos)", "cockos.reaeq"),
        ("JS:sstillwell/1175", "js.sstillwell-1175"),
        ("VST3:Some Plugin", "unknown.some-plugin"),
        # Instruments, and names as REAPER shows them on a track ("VST: …", a space after the colon).
        ("AUi:Native Instruments: Kontakt 8", "native-instruments.kontakt-8"),
        ("AUi: Native Instruments: Kontakt 8", "native-instruments.kontakt-8"),
        ("VSTi:Kontakt 8 (Native Instruments) (64 out)", "native-instruments.kontakt-8"),
        ("VST3i: Kontakt 8 (Native Instruments) (64 out)", "native-instruments.kontakt-8"),
        ("CLAPi:Surge XT (Surge Synth Team)", "surge-synth-team.surge-xt"),
        ("VST: ReaComp (Cockos)", "cockos.reacomp"),
        ("VST3:UADx 1176 FET Compressor (Universal Audio (UADx))", "universal-audio-uadx.1176-fet-compressor"),
        # Channel layouts of one plugin share its card.
        ("VST3:C6 Stereo (Waves)", "waves.c6"),
        ("VST3:C6 Mono (Waves)", "waves.c6"),
        ("VST3:Doubler2 Mono/Stereo (Waves)", "waves.doubler2"),
        ("AU:Waves: C6 Stereo", "waves.c6"),
        ("VST:C6 (m->s) (Waves)", "waves.c6"),
        ("AU:Universal Audio (UADx): UADx 1176 FET Compressor", "universal-audio-uadx.1176-fet-compressor"),
        ("VST:FabFilter Micro (Mono) (FabFilter)", "fabfilter.micro"),
        ("VST:FabFilter Micro (FabFilter)", "fabfilter.micro"),
    ],
)
def test_card_id(add, expected):
    assert card_id(add) == expected


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def references(card: dict) -> list:
    """Every parameter the card refers to: a name, or an index when the name is not unique."""
    refs = [p["p"] if "p" in p else p["name"] for p in card["params"]]
    refs += card["meters"]
    refs += [t["param"] for t in card["traps"] if "param" in t]
    for start in card["start"]:
        refs += [int(k) if k.isdigit() else k for k in start["set"]]
    if card["sidechain"]:
        refs.append(card["sidechain"]["param"])
    if card["output"]:
        refs.append(card["output"]["param"])
        if card["output"]["auto_gain"] is not None:
            refs.append(card["output"]["auto_gain"])
    return refs


def test_there_are_cards():
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_card_format(path):
    card = load(path)
    assert set(card) == FIELDS
    assert card["schema"] == 1
    assert card["id"] == path.stem == card_id(card["plugin"])
    # null: written without the plugin at hand, its names not checked against it
    assert card["checked"] is None or set(card["checked"]) == {"format", "params", "fingerprint", "date"}
    assert (card["checked"] is None) == ("live" not in card["source"])
    for axis in ("roles", "type", "tone", "practical"):
        assert set(card[axis]) <= set(VOCAB[axis]), axis
    assert card["roles"]
    assert card["color"] in VOCAB["color"]
    assert len(card["tone"]) <= 4
    assert card["era"] is None or card["era"] in VOCAB["era"]
    assert card["speed"] is None or card["speed"] in VOCAB["speed"]
    limits = VOCAB["limits"]
    assert 0 < len(card["sound"]) <= limits["sound_chars"]
    assert 0 < len(card["params"]) <= limits["params"]
    assert len(card["traps"]) <= limits["traps"]
    assert len(card["start"]) <= limits["start"]
    for p in card["params"]:
        assert set(p) <= {"name", "p", "does", "options"} and p["name"] and p["does"]
    for start in card["start"]:
        assert set(start) == {"for", "set", "aim"} and start["for"] in VOCAB["roles"] and start["set"]
        assert all(isinstance(v, str) for v in start["set"].values())
    for trap in card["traps"]:
        assert set(trap) <= {"param", "text", "source"} and trap["text"]
        assert trap["source"] in VOCAB["trap_source"]
    if card["sidechain"]:
        assert set(card["sidechain"]) == {"param", "value"}
    if card["output"]:
        assert set(card["output"]) == {"param", "auto_gain"}


CHECKED = [p for p in FILES if p.stem in LIVE]


@pytest.mark.parametrize("path", CHECKED, ids=lambda p: p.stem)
def test_card_matches_the_live_plugin(path):
    card, live = load(path), LIVE[path.stem]
    names = live["params"]
    assert card["plugin"] == live["plugin"]
    assert card["checked"]["format"] == live["format"]
    assert card["checked"]["params"] == len(names)
    assert card["checked"]["fingerprint"] == live["fingerprint"]
    for p in card["params"]:
        if "p" in p:
            assert names[p["p"]] == p["name"], p
    for ref in references(card):
        if isinstance(ref, int):
            assert 0 <= ref < len(names), ref
        else:
            assert names.count(ref) == 1, f"{ref!r}: {'missing' if ref not in names else 'not unique, use its index'}"
            # A name that is not valid UTF-8 in the plugin arrives with U+FFFD and cannot be matched back.
            assert "\ufffd" not in ref, f"{ref!r}: the name is not valid UTF-8 in the plugin, use its index"

    # Switches: the texts the plugin shows (sampled over the whole range of the live instance).
    options = live["options"]

    def switch(ref) -> list | None:
        index = ref if isinstance(ref, int) else names.index(ref)
        return options.get(str(index))

    for p in card["params"]:
        if "options" in p:
            live_options = switch(p.get("p", p["name"]))
            assert live_options, f"{p['name']!r} is not a switch"
            assert set(p["options"]) <= set(live_options), (p["name"], live_options)
    values = [(int(k) if k.isdigit() else k, v) for start in card["start"] for k, v in start["set"].items()]
    if card["sidechain"]:
        values.append((card["sidechain"]["param"], card["sidechain"]["value"]))
    for ref, value in values:
        live_options = switch(ref)
        if live_options:
            # A stepped number may be written without its unit, as rx.fx_set takes it ("-1" for "-1 oct").
            numbers = {number(o) for o in live_options} - {None}
            assert value in live_options or number(value) in numbers, (ref, value, live_options)


def number(text: str) -> float | None:
    m = re.match(r"\s*([-+]?\d+(?:\.\d+)?)", text)
    return float(m.group(1)) if m else None


# ── Reading cards ────────────────────────────────────────────────────────────


def test_fingerprints_of_the_live_lists():
    for card_id_, live in LIVE.items():
        if len(live["names"]) == live["count"]:  # the whole list is in the fixture
            assert cards.fingerprint(live["params"]) == live["fingerprint"], card_id_


def test_all_cards_are_read_and_vocabulary_is_not_a_card():
    found = cards.all()
    assert set(found) == {p.stem for p in FILES}
    assert cards.load("vocabulary") is None
    assert cards.load("cockos.reacomp")["plugin"] == "VST:ReaComp (Cockos)"
    assert cards.load("nobody.nothing") is None


@pytest.mark.parametrize(
    "fx_name, ident, expected",
    [
        ("JS: Volume Adjustment (deprecated legacy version, not sample accurate)", "utility/volume", "js.utility-volume"),
        ("JS: Volume Adjustment (deprecated legacy version, not sample accurate)", "utility\\volume", "js.utility-volume"),
        # The catalog's name has no extension: a card under the bare path is found.
        ("JS: LOSER's Master Limiter", "loser\\masterLimiter.jsfx", "js.loser-masterlimiter"),
        ("JS: Something", "someone/thing.jsfx", "js.someone-thing-jsfx"),
        ("VST: ReaComp (Cockos)", "/Applications/REAPER.app/Contents/Plugins/FX/reacomp.vst.dylib<1919247213", "cockos.reacomp"),
        ("VST3: Pro-C 2 (FabFilter)", r"C:\Program Files\Common Files\VST3\FabFilter Pro-C 2.vst3", "fabfilter.pro-c-2"),
        ("VST: FabFilter Pro-C 2 (FabFilter)", "FabFilter Pro-C 2.vst", "fabfilter.pro-c-2"),
        ("AU: FabFilter: Pro-C 2", "FabFilter: Pro-C 2", "fabfilter.pro-c-2"),
        ("AUi: Native Instruments: Kontakt 8", "Native Instruments: Kontakt 8", "native-instruments.kontakt-8"),
    ],
)
def test_card_of_a_plugin_on_a_track(fx_name, ident, expected):
    assert cards.for_fx(fx_name, ident) == expected


def write_card(folder: Path, card_id_: str, **fields) -> dict:
    card = {**load(CARDS / "cockos.reacomp.json"), "id": card_id_, **fields}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{card_id_}.json").write_text(json.dumps(card), encoding="utf-8")
    return card


def test_user_card_overrides_the_shipped_one():
    write_card(paths.USER_CARDS, "cockos.reacomp", color="heavy")
    write_card(paths.USER_CARDS, "someone.own-comp", aliases=["someone.own-comp-mono"])
    assert cards.load("cockos.reacomp")["color"] == "heavy"
    assert cards.load("cockos.reaeq")["plugin"] == "VST:ReaEQ (Cockos)"
    # Through another card's aliases.
    assert cards.load("someone.own-comp-mono")["id"] == "someone.own-comp"


def test_card_above_the_parameters():
    names = LIVE["cockos.reacomp"]["params"]
    lines = cards.brief(cards.load("cockos.reacomp"), names)
    assert lines[0] == "card cockos.reacomp · comp.vocal, comp.drums, comp.bass, comp.glue, comp.parallel · digital · clean · transparent"
    traps = [line for line in lines if line.startswith("! ")]
    assert len(traps) == 5
    # A parameter referred to by its index is shown with its live name.
    assert traps[0].startswith("! Wet (#22): Two parameters are named Wet")
    assert "start comp.vocal: Ratio=3.00, Attack=5.0, Release=80, Knee=6.0 — " in "\n".join(lines)
    assert lines[-1] == "sidechain: SignIn = 2 · output: Wet (#11) · auto gain: Auto Make Up Gain"
    assert not any("another version" in line for line in lines)


def test_card_checked_against_another_version():
    names = LIVE["cockos.reacomp"]["params"] + ["New Knob"]
    lines = cards.brief(cards.load("cockos.reacomp"), names)
    assert lines[1] == "card checked against another version (card 24 params, plugin 25): names may differ — check with --all"


def row(name, vendor, add, recent=""):
    return {"category": "", "name": name, "vendor": vendor, "kind": "fx", "formats": add.split(":")[0], "add": add, "recent": recent}


def test_find_by_card_tags():
    rows = [
        row("Some Comp", "Vendor", "VST3:Some Comp (Vendor)"),
        row("ReaEQ", "Cockos", "VST:ReaEQ (Cockos)"),
        row("ReaComp", "Cockos", "VST:ReaComp (Cockos)"),
        row("1175 Compressor", "", "JS:sstillwell/1175", recent="3"),
    ]
    assert [r["name"] for r in plugins.find(rows, ["comp.vocal"])] == ["1175 Compressor", "ReaComp"]
    assert [r["name"] for r in plugins.find(rows, ["comp.glue", "clean"])] == ["ReaComp"]
    # Recent first; within equal recency a plugin with a card before one without.
    assert [r["name"] for r in plugins.find(rows, ["comp"])] == ["1175 Compressor", "ReaComp", "Some Comp"]
    reacomp = rows[2]
    assert plugins.line(reacomp, cards.load(card_id(reacomp["add"]))).endswith(
        " | VST:ReaComp (Cockos) | comp.vocal, comp.drums, comp.bass, comp.glue, comp.parallel · clean · transparent"
    )
    assert plugins.line(rows[0]).endswith(" | VST3:Some Comp (Vendor)")


def reacomp_info(names: list[str]) -> dict:
    params = [{"p": i, "name": n, "fmt": "0", "norm": 0.0} for i, n in enumerate(names)]
    return {
        "fx": 1, "name": "My Comp", "fx_name": "VST: ReaComp (Cockos)", "total": len(params), "params": params,
        "ident": "/Applications/REAPER.app/Contents/Plugins/FX/reacomp.vst.dylib<1919247213",
    }


def test_fx_prints_the_card_of_a_renamed_plugin(monkeypatch, capsys):
    names = LIVE["cockos.reacomp"]["params"]
    monkeypatch.setattr(client, "call", lambda code, **kw: reacomp_info(names))
    assert cli.main(["fx", "1", "1", "--all", "--any-project"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "1 My Comp · params 24"
    assert out[1].startswith("card cockos.reacomp · ")
    assert out[2].startswith("! Wet (#22): ")
    assert out[-24] == "   0  Threshold = 0  (0.0000)"
    # --match shows only the parameters.
    assert cli.main(["fx", "1", "1", "--match", "Ratio", "--any-project"]) == 0
    assert not any(line.startswith("card ") for line in capsys.readouterr().out.splitlines())


def test_fx_through_the_bridge(fake, capsys, monkeypatch):
    monkeypatch.setattr(cli, "TEMP_TRACK_DELAY", 0)
    # The fake's ReaEQ has 2 parameters of the real one's 16: the card was checked against another version.
    client.call('reaper.TrackFX_SetNamedConfigParm(rx.track("Kick"), 0, "renamed_name", "Low Cut")')
    assert cli.main(["fx", "Kick", "1", "--all"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "1 Low Cut · params 2"
    assert out[1].startswith("card cockos.reaeq · ")
    assert out[2].startswith("card checked against another version (card ")
    # Default view: the card, then the parameters that differ from the defaults.
    assert cli.main(["fx", "Kick", "1"]) == 0
    assert capsys.readouterr().out.splitlines()[1].startswith("card cockos.reaeq · ")
    # A JS plugin: the card comes from its ident.
    client.call('rx.fx_add("Vocal Lead", "JS:utility/volume")')
    assert cli.main(["fx", "Vocal Lead", "1", "--all"]) == 0
    assert capsys.readouterr().out.splitlines()[1].startswith("card js.utility-volume · trim · utility · clean")
    # Without a card: one line in the default view, nothing with --all. Pro-C 2 has a card: take it away.
    shipped = cards.all()
    monkeypatch.setattr(cards, "all", lambda: {k: v for k, v in shipped.items() if k != "fabfilter.pro-c-2"})
    assert cli.main(["fx", "Kick", "Pro-C", "--all"]) == 0
    assert cards.NO_CARD not in capsys.readouterr().out
    assert cli.main(["fx", "Kick", "Pro-C"]) == 0
    assert capsys.readouterr().out.splitlines()[1] == cards.NO_CARD


def test_plugins_card(capsys):
    # No catalog: the words are looked up in the cards themselves.
    assert cli.main(["plugins", "card", "reacomp"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "cockos.reacomp · VST:ReaComp (Cockos)"
    assert "  Wet (#11) — output gain of the compressed signal, dB" in out
    assert "  Auto Make Up Gain [0 | 1] — adds back the level the compression took" in out
    assert out[-1] == "source: knowledge + live parameter list · checked VST, 24 params, e62bec082180, 2026-12-04"
    assert cli.main(["plugins", "card", "js.utility-volume"]) == 0
    assert capsys.readouterr().out.startswith("js.utility-volume · JS:utility/volume\n")
    assert cli.main(["plugins", "card", "nothing", "here"]) == 1
    assert capsys.readouterr().out.strip() == "no card matches: nothing here"


def test_plugins_card_takes_the_first_catalog_match_with_a_card(capsys):
    rows = [row("Cardless Compressor", "Vendor", "VST3:Cardless Compressor (Vendor)", recent="0"),
            row("1175 Compressor", "", "JS:sstillwell/1175", recent="5")]
    paths.CATALOG.parent.mkdir(parents=True, exist_ok=True)
    with open(paths.CATALOG, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(plugins.COLUMNS) + "\n")
        f.writelines("\t".join(r[c] for c in plugins.COLUMNS) + "\n" for r in rows)
    assert cli.main(["plugins", "card", "compressor"]) == 0
    assert capsys.readouterr().out.startswith("js.sstillwell-1175 · JS:sstillwell/1175\n")
    assert cli.main(["plugins", "card", "cardless"]) == 1
    assert capsys.readouterr().out.strip() == "no card for Cardless Compressor"


def test_find_shows_one_row_per_plugin_layouts_aside():
    rows = [
        {"category": "", "name": n, "vendor": "Waves", "kind": "fx", "formats": f, "add": a, "recent": r}
        for n, f, a, r in [
            ("C6 (m)", "AU", "AU:Waves: C6 (m)", ""),
            ("C6 Mono", "VST3", "VST3:C6 Mono (Waves)", "3"),
            ("C6 Stereo", "VST3", "VST3:C6 Stereo (Waves)", ""),
            ("C6 (s)", "AU", "AU:Waves: C6 (s)", ""),
            ("DeEsser Stereo", "VST3", "VST3:DeEsser Stereo (Waves)", ""),
        ]
    ]
    found = plugins.find(rows, ["c6"])
    assert len(found) == 1
    assert found[0]["add"] == "VST3:C6 Stereo (Waves)" and found[0]["recent"] == "3"
    assert plugins.line(found[0]).endswith("| VST3:C6 Stereo (Waves) (also Mono)")
    # A bare name beside a layout in parentheses is the stereo one.
    rows = [
        {"category": "", "name": n, "vendor": "FabFilter", "kind": "fx", "formats": "VST", "add": a, "recent": ""}
        for n, a in [
            ("FabFilter Micro (Mono)", "VST:FabFilter Micro (Mono) (FabFilter)"),
            ("FabFilter Micro", "VST:FabFilter Micro (FabFilter)"),
        ]
    ]
    found = plugins.find(rows, ["micro"])
    assert len(found) == 1
    assert plugins.line(found[0]).endswith("| VST:FabFilter Micro (FabFilter) (also Mono)")


def test_unchecked_card_names_are_checked_against_the_live_plugin():
    card = dict(cards.load("cockos.reacomp"), checked=None)
    names = LIVE["cockos.reacomp"]["params"]
    assert cards.brief(card, names)[1] == "card written without this plugin at hand: its parameter names are not checked; all of them are on this plugin"
    renamed = [("Attack Time" if n == "Attack" else n) for n in names]
    assert cards.brief(card, renamed)[1].endswith("not on this plugin: Attack")
    assert "names not checked against the plugin" in cards.full(card)


def test_a_card_is_found_when_the_vendor_is_written_longer_or_shorter():
    assert cards.load("cockos-inc.reacomp")["id"] == "cockos.reacomp"
    assert cards.load("cock.reacomp")["id"] == "cockos.reacomp"
    assert cards.load("fabfilter.reacomp") is None  # another vendor is another plugin

