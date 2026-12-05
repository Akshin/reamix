"""The bridge and lib.lua against the fake REAPER API (tests/fake_reaper.lua)."""

import json
import shutil
import time
from pathlib import Path

import pytest

from reamix import cards, cli, client, fmt, paths, runtime, store

REPO = Path(__file__).resolve().parents[1]


def test_json_keeps_precision_and_structure(lua):
    encode = lua.execute(f"return dofile({client.lua_string(REPO / 'bridge' / 'json.lua')}).encode")
    make = lua.eval(
        'function() return {name = "Вокал \\"lead\\"\\n", gain = 0.1 + 0.2, n = 3, on = true, '
        'list = {1, 2.5, "x"}, empty = {}, nested = {a = {b = 1}}} end'
    )
    decoded = json.loads(encode(make()))
    assert decoded == {
        "name": 'Вокал "lead"\n', "gain": 0.1 + 0.2, "n": 3, "on": True,
        "list": [1, 2.5, "x"], "empty": {}, "nested": {"a": {"b": 1}},
    }


def test_eval_returns_result_and_project(fake):
    resp = client.request("return 1 + 1")
    assert resp["ok"] and resp["result"] == 2
    assert Path(resp["project"]).parts[-2:] == ("song", "main.rpp")
    assert resp["rev"] == 100


def test_errors_are_reported(fake):
    assert "request" in client.request("return (")["error"]
    with pytest.raises(client.BridgeError, match="no track #99"):
        client.call("return rx.track_info(99)")


def test_status_tells_to_reload_an_old_bridge(fake, capsys, monkeypatch):
    assert cli.main(["status"]) == 0
    assert "old bridge version" not in capsys.readouterr().out
    monkeypatch.setattr(client, "BRIDGE_VERSION", 99)
    assert cli.main(["status"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "an old bridge version is running — reamix reload"


def test_heartbeat_names_project(fake):
    beat = client.alive()
    assert beat["project"].endswith("main.rpp") and beat["age"] < 5
    assert beat["file"] == str(paths.BRIDGE) and beat["version"] == client.BRIDGE_VERSION


def test_reload_runs_the_bridge_file_anew(fake):
    """--@reload: the bridge runs its own file again, and the new instance takes over the requests."""
    text = paths.BRIDGE.read_text(encoding="utf-8")
    edited = text.replace(f"local VERSION = {client.BRIDGE_VERSION}\n", "local VERSION = 99\n")
    assert edited != text
    paths.BRIDGE.write_text(edited, encoding="utf-8", newline="\n")
    first = fake.ext["reamix/instance"]
    client.reload()
    assert client.alive()["version"] == 99 and fake.ext["reamix/instance"] != first
    assert client.call("return 1 + 1", sync=False) == 2
    # The old instance stopped: only the new one is left in the defer loop.
    time.sleep(0.05)
    assert len(fake.queue) == 1


def test_old_bridge_is_reloaded_by_running_its_file(fake, monkeypatch):
    """A bridge before version 4 does not know --@reload: it gets the file to run as a request."""
    sent = []
    monkeypatch.setattr(client, "alive", lambda ipc=None: {"version": 3, "age": 0})
    monkeypatch.setattr(client, "call", lambda code, **kw: sent.append((code, kw)))
    client.reload()
    assert sent == [(f"dofile({client.lua_string(paths.BRIDGE)})", {"sync": False, "timeout": 15.0})]


def test_import_workbench_loads_next_to_lib(fake):
    """Requests get import.lua through rx.import(): they don't need to know where the bridge lives."""
    assert client.call('return rx.import().b64_encode("reamix")') == "cmVhbWl4"
    assert client.call("return type(rx.import().host)") == "function"


SHELL_PATHS = """
local found = {}
local function try(label, get)
  local ok, value = pcall(get)
  if ok and value ~= nil and value ~= false then found[#found + 1] = label end
end
local function shell(t) return type(t) == 'table' and (rawget(t, 'execute') or rawget(t, 'popen') or (rawget(t, 'open') and rawget(t, 'lines'))) end
try('os.execute', function() return os.execute end)
try('os.remove', function() return os.remove end)
try('io', function() return io end)
try('_G.io', function() return _G.io end)
try('_G.os.execute', function() return _G.os.execute end)
try('_ENV.io', function() return _ENV.io end)
try('_G._G.io', function() return _G._G.io end)
try('load os', function() return load('return os.execute')() end)
try('load io', function() return load('return io')() end)
try('load with its own env', function() return load('return io', 'x', 't', setmetatable({}, { __index = _G }))() end)
try('load bytecode', function() return load(string.dump(function() return 1 end), 'b', 'b') end)
try('require', function() return require('os').execute end)
try('package', function() return package end)
try('debug', function() return debug end)
try('dofile', function() return dofile end)
try('loadfile', function() return loadfile end)
try('collectgarbage', function() return collectgarbage end)
try('getmetatable(_G)', function() return getmetatable(_G) end)
try('getmetatable(_ENV)', function() return getmetatable(_ENV) end)
try('getmetatable(reaper)', function() return getmetatable(reaper) end)
try('getmetatable(rx)', function() return getmetatable(rx) end)
try('string metatable', function() return shell(getmetatable('').__index) end)
try('error object', function() local _, e = pcall(rx.track_info, 99) local mt = getmetatable(e) return mt and (mt.__index or shell(mt)) end)
try('reaper.ExecProcess', function() return reaper.ExecProcess end)
try('rawget ExecProcess', function() return rawget(reaper, 'ExecProcess') end)
try('reaper.CF_ShellExecute', function() return reaper.CF_ShellExecute end)
try('reaper.BR_Win32_ShellExecute', function() return reaper.BR_Win32_ShellExecute end)
try('reaper.AddRemoveReaScript', function() return reaper.AddRemoveReaScript end)
try('reaper.XY_ExecSomething', function() return reaper.XY_ExecSomething end)
for k in pairs(reaper) do if k:find('Exec') or k:find('Shell') then found[#found + 1] = 'pairs: ' .. k end end
for _, t in ipairs({ _G, os, string, table, math, json, rx, rx.import() }) do
  if shell(t) then found[#found + 1] = 'shell-like table' end
  for k, v in pairs(t) do if shell(v) then found[#found + 1] = 'shell-like field ' .. tostring(k) end end
end
return A(found)
"""


def test_request_cannot_reach_a_shell(fake, lua):
    """The request environment is a whitelist: no io, os.execute, debug, require, loadfile, process starters."""
    for name in ("ExecProcess", "CF_ShellExecute", "AddRemoveReaScript"):
        assert lua.eval(f"type(reaper.{name})") == "function"  # the fake has them, as REAPER with SWS does
    assert client.call(SHELL_PATHS) == []
    assert list(fake.ran.values()) == []


def test_request_has_what_it_needs(fake):
    """The whitelist still covers what requests use; load runs text in the request's own environment."""
    code = """
    x = 1
    local f = load('x = x + 1 return rx ~= nil and reaper.CountTracks ~= nil and _G == _ENV')
    return {f(), x, type(os.time()), type(os.clock()), os.date('%Y') ~= nil, utf8.char(1078), math.floor(2.5),
            string.format('%02d', 7), table.concat({'a', 'b'}), select('#', 1, 2), coroutine.wrap(function() return 3 end)(),
            json.encode(A {1}), _G.rx == rx}
    """
    assert client.call(code) == [True, 2, "number", "number", True, "ж", 2, "07", "ab", 2, 3, "[1]", True]
    assert client.call('return type(rx.import().b64_encode)') == "function"


def test_requests_do_not_share_globals(fake):
    client.call("leftover = 1 string.format = nil json.encode = nil reaper.CountTracks = nil")
    assert client.call("return leftover") is None
    # Library tables are the request's own copies: the next request, lib.lua and the response encoder still have them.
    assert client.call("return {string.format('%d', 3), type(reaper.CountTracks)}") == ["3", "function"]
    assert client.call('return rx.track_info("Kick").name') == "Kick"


def test_track_is_found_by_number_name_and_guid(fake):
    assert client.call('return rx.track_info("Kick").n') == 2
    assert client.call('return rx.track_info("kick").n') == 2
    assert client.call("return rx.track_info(3).name") == "Vocal Lead"
    assert client.call('return rx.track_info(rx.track_info(3).guid).name') == "Vocal Lead"
    assert client.call('return rx.track_info("master").n') == 0
    with pytest.raises(client.BridgeError, match="is ambiguous: 3 Vocal Lead, 4 Vocal Double"):
        client.call('return rx.track_info("Vocal")')


def test_track_added_inside_a_folder_takes_its_color(fake, lua):
    # Drums: a folder with Kick inside, closed after it.
    lua.execute("reaper._fake.tracks[1].color = 0x1707A8F reaper._fake.tracks[2].vals.I_FOLDERDEPTH = -1")
    inside = client.call('return rx.track_add("Room", {after = "Drums"})')
    outside = client.call('return rx.track_add("Verb")')
    colors = lua.execute("local t = {} for i, tr in ipairs(reaper._fake.tracks) do t[tr.name] = tr.color or 0 end return t")
    assert (inside["name"], colors["Room"], colors["Verb"]) == ("Room", 0x1707A8F, 0) and outside["name"] == "Verb"


def test_skeleton_prints_only_what_differs_from_defaults(fake):
    client.call('rx.track_set("Kick", {vol_db = -3.5, pan = -0.2, mute = true}) rx.fx_enable("Kick", 2, false)')
    text = fmt.skeleton(client.call("return rx.skeleton()"))
    lines = text.splitlines()
    assert lines[0].endswith("main.rpp · 120 bpm · 48000 Hz · 3:25.5 · rev 104")
    assert lines[1] == " M  MASTER"
    assert lines[2] == " 1  Drums [folder]"
    assert lines[3] == " 2    Kick  -3.5dB  L20  mute  fx: ReaEQ, Pro-C 2(off)"
    assert lines[-1] == "R1  0:30.0–1:00.0  Chorus"


def test_param_is_set_by_displayed_value(fake):
    freq = client.call('return rx.fx_set("Kick", "ReaEQ", "Freq", {fmt = 90})')
    assert freq["fmt"] == "90.0 Hz"
    # The plugin switches units (Hz/kHz): the target and the display values are brought to one scale.
    side = client.call('return rx.fx_set("Kick", "Pro-C", "Sidechain", {fmt = "2.5 kHz"})')
    assert side["fmt"] == "2.50 kHz"
    assert client.call('return rx.fx_set("Kick", 2, "Ratio", {fmt = "4"})')["fmt"] == "4.0:1"
    assert client.call('return rx.fx_set("Kick", 1, 1, 0.75)')["fmt"] == "12.0 dB"
    # The display is rounded: seeking lands on the real value, not on the edge of the "6.0 dB" stretch.
    assert client.call('return rx.fx_set("Kick", 1, 1, {fmt = 6})')["norm"] == pytest.approx(0.625, abs=1e-6)
    assert client.call('return rx.fx_set("Kick", 1, 1, {fmt = 24})')["norm"] == 1


def test_displayed_value_off_the_scale_fails_instead_of_landing_on_the_edge(fake):
    client.call('rx.fx_add("Vocal Lead", "VST: ReaDelay (Cockos)")')
    # A scale in milliseconds: a number without a unit is milliseconds, not seconds.
    assert client.call('return rx.fx_set("Vocal Lead", 1, "Predelay", {fmt = 12})')["fmt"] == "12.0 ms"
    with pytest.raises(client.BridgeError, match='off the scale: the scale of parameter "Predelay" runs from "0.0 ms" to "500.0 ms"'):
        client.call('return rx.fx_set("Vocal Lead", 1, "Predelay", {fmt = "2 s"})')
    with pytest.raises(client.BridgeError, match="off the scale"):
        client.call('return rx.fx_set("Kick", "ReaEQ", "Gain", {fmt = 30})')
    assert client.call('return rx.fx_params("Vocal Lead", 1, "Predelay").params[1].fmt') == "12.0 ms"
    assert client.call('return rx.fx_params("Kick", "ReaEQ", "Gain").params[1].fmt') == "0.0 dB"

    # Milliseconds turn into seconds: a number without a unit works while there is only one reading.
    assert client.call('return rx.fx_set("Vocal Lead", 1, "Length", {fmt = 12})')["fmt"] == "12.0 ms"
    with pytest.raises(client.BridgeError, match="has no unit"):
        client.call('return rx.fx_set("Vocal Lead", 1, "Length", {fmt = 1.5})')
    assert client.call('return rx.fx_set("Vocal Lead", 1, "Length", {fmt = "1.5 s"})')["fmt"] == "1.50 s"
    # A scale entirely in kilohertz: 8 is 8 kHz, 5000 is 5000 Hz.
    assert client.call('return rx.fx_set("Vocal Lead", 1, "High Freq", {fmt = 8})')["fmt"] == "8 KCS"
    assert client.call('return rx.fx_set("Vocal Lead", 1, "High Freq", {fmt = 5000})')["fmt"] == "5 KCS"


def test_param_reaches_plugin_state_before_the_undo_block_closes(fake, lua, capsys):
    # The plugin shows the new value at once but moves it into its state in the audio stream;
    # in the background REAPER keeps the audio device closed.
    client.call('rx.fx_add("Vocal Lead", "VST3: RVox Stereo (Waves)")')
    lua.execute("reaper._fake.audio = 0")
    code = 'rx.fx_set("Vocal Lead", 1, "Compression", 0.5) rx.fx_set("Vocal Lead", 1, "Compression", 0.25)'
    assert cli.main(["do", "compression", code]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines()[-1] == "  3 Vocal Lead: fx 1 RVox Stereo: Compression 0.0 dB → -27.0 dB" and err == ""
    assert client.call("return rx.history().undo") == "reamix: compression"
    # The device is opened once per request and closed at its end.
    assert list(fake.audio_log.values()) == ["init", "quit"]


def test_param_that_never_reaches_plugin_state_is_reported(fake, lua, capsys):
    client.call('rx.fx_add("Vocal Lead", "VST3: NLS Channel Stereo (Waves)")')
    code = 'rx.fx_set("Vocal Lead", 1, "Drive", 0.9) return rx.fx_set("Vocal Lead", 1, "Drive", {fmt = 7}).fmt'
    assert cli.main(["do", "drive", code]) == 0
    out, err = capsys.readouterr()
    assert out.splitlines()[0] == "7.0"
    # Said once per plugin, not on every write.
    assert err.count("did not reach the saved plugin state") == 1 and "NLS Channel Stereo" in err and '"Drive"' in err


def test_text_param_cannot_be_sought_and_stays_put(fake):
    with pytest.raises(client.BridgeError, match="does not read as a number"):
        client.call('return rx.fx_set("Kick", 2, "Style", {fmt = 3})')
    assert client.call('return rx.fx_params("Kick", 2, "Style").params[1].fmt') == "Clean"


def test_scale_that_ends_in_words_is_sought_between_them(fake):
    client.call('rx.fx_add("Kick", "VST: ReaDelay (Cockos)")')
    assert client.call('return rx.fx_set("Kick", "ReaDelay", "Attack", {fmt = "4"}).fmt') == "4.00"
    assert client.call('return rx.fx_set("Kick", "ReaDelay", "Attack", {fmt = "7"}).fmt') == "7.00"
    assert client.call('return rx.fx_set("Kick", "ReaDelay", "Peak Reduct", {fmt = "35"}).fmt') == "35"
    with pytest.raises(client.BridgeError, match="off the scale"):
        client.call('rx.fx_set("Kick", "ReaDelay", "Attack", {fmt = "9"})')
    # The word at the edge is the edge itself: 0 (or 1) as a 0..1 value.
    assert client.call('return rx.fx_set("Kick", "ReaDelay", "Attack", 0).fmt') == "OFF"


def test_fx_params_filter(fake):
    info = client.call('return rx.fx_params("Kick", "Pro-C", "ratio")')
    assert info["total"] == 3 and [p["name"] for p in info["params"]] == ["Ratio"]
    assert fmt.fx_params(info).splitlines() == [
        "2 VST3: Pro-C 2 (FabFilter) · params 3, shown 1",
        "   0  Ratio = 4.8:1  (0.2000)",
    ]


def test_fx_lists_only_non_default_params(fake, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DEFAULTS", tmp_path / "defaults")
    monkeypatch.setattr(cli, "TEMP_TRACK_DELAY", 0)
    # The fake's Pro-C 2 stands for a plugin without a card: take the shipped card away.
    shipped = cards.all()
    monkeypatch.setattr(cards, "all", lambda: {k: v for k, v in shipped.items() if k != "fabfilter.pro-c-2"})
    tracks = client.call("return reaper.CountTracks(0)")
    assert cli.main(["fx", "Kick", "Pro-C"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "2 VST3: Pro-C 2 (FabFilter) · params 3, 0 differ from defaults (all with --all)",
        "no card: read the parameter names with --all before setting anything",
    ]
    client.call('rx.fx_set("Kick", "Pro-C", "Ratio", 0.5)')
    assert cli.main(["fx", "Kick", "Pro-C"]) == 0
    assert capsys.readouterr().out.splitlines()[2:] == ["   0  Ratio = 10.5:1  (0.5000)"]
    assert cli.main(["fx", "Kick", "Pro-C", "--all"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 4
    # Defaults are read once and cached; the temporary track is removed.
    assert [p.name for p in (tmp_path / "defaults").iterdir()] == ["Pro_C_2_FabFilter_.vst_1.json"]
    assert client.call("return reaper.CountTracks(0)") == tracks


COUNT = "return {tracks = reaper.CountTracks(0), undo = reaper.Undo_CanUndo2(0) or false}"


def test_reading_defaults_leaves_no_trace(fake):
    before = client.call(COUNT)
    found = client.call('return rx.fx_defaults("Kick", "ReaEQ")')
    assert found["norms"] == [0.5, 0.5]
    # The clean instance lives until the next request: deleting a plugin in the same call
    # that created it is dangerous (Hammer Mk2 crashed REAPER that way).
    assert client.call(COUNT)["tracks"] == before["tracks"] + 1
    assert client.call("return rx.temp_cleanup()") == 1
    assert client.call(COUNT) == before
    # Redo does not bring the temporary track back.
    client.call("reaper.Undo_DoRedo2(0)")
    assert client.call("return reaper.CountTracks(0)") == before["tracks"]


def test_bridge_sweeps_temp_tracks_left_by_an_interrupted_command(fake):
    before = client.call(COUNT)
    client.call('return rx.fx_defaults("Kick", "ReaEQ")')
    # A fresh track may still be in use by someone: leave it alone.
    assert client.call(COUNT)["tracks"] == before["tracks"] + 1
    fake.clock = fake.clock + 5
    # A forgotten one is removed at the start of any request, before the edit and its undo block.
    assert client.call(COUNT) == before


def test_temp_track_is_deleted_even_when_history_moved_on(fake):
    before = client.call(COUNT)
    client.call('return rx.fx_defaults("Kick", "ReaEQ")')
    resp = client.request('rx.track_set("Kick", {vol_db = -6})', undo="quieter kick")
    assert resp["ok"]
    assert client.call("return rx.temp_cleanup()") == 1
    after = client.call(COUNT)
    assert after["tracks"] == before["tracks"] and after["undo"] == "reamix: quieter kick"


def test_defaults_of_a_missing_plugin_leave_nothing(fake):
    # The plugin is on the track but no longer installed: a clean instance can't be created.
    client.call('local tr = rx.track("Kick") tr.fx[#tr.fx].name = "VST: Missing (Nobody)"')
    before = client.call(COUNT)
    with pytest.raises(client.BridgeError, match="could not create a clean instance"):
        client.call('return rx.fx_defaults("Kick", "Missing")')
    assert client.call(COUNT) == before


def test_failed_edit_is_rolled_back(fake):
    resp = client.request('rx.track_set("Kick", {vol_db = -6}) rx.fx_add("Kick", "Missing Plugin")', undo="broken edit")
    assert not resp["ok"] and resp["rolled_back"]
    assert "plugin not added" in resp["error"]
    assert client.call('return rx.track_info("Kick").vol') == 1
    # Redo (Cmd+Shift+Z) must not bring the half-done edit back: it holds only a change nobody sees.
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: scratch"}
    client.call("reaper.Undo_DoRedo2(0)")
    assert client.call('return rx.track_info("Kick").vol') == 1


HISTORY = "return {undo = reaper.Undo_CanUndo2(0) or false, redo = reaper.Undo_CanRedo2(0) or false}"
KICK_FX = 'local t = rx.track_info("Kick") local on = {} for _, fx in ipairs(t.fx) do on[#on + 1] = fx.enabled end return on'


def user_redo():
    """An edit undone by the user: the history the scratch actions below must keep."""
    assert client.request('rx.track_set("Vocal Lead", {vol_db = -3})', undo="louder vocal")["ok"]
    client.call("reaper.Undo_DoUndo2(0)")
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: louder vocal"}


def test_input_render_leaves_no_trace_and_keeps_redo(fake, tmp_path):
    user_redo()
    res = client.call(f'return rx.input_render({{"Kick"}}, {client.lua_string(tmp_path / "in")})')
    assert res["tracks"][0]["others"] == ["VST: ReaEQ (Cockos)", "VST3: Pro-C 2 (FabFilter)"]
    # The render heard the source with the chain bypassed; afterwards everything is as it was.
    assert fake.heard[1]["Kick"] == ""
    assert client.call(KICK_FX) == [True, True]
    assert client.call('return reaper.GetMediaTrackInfo_Value(rx.track("Kick"), "I_FXEN")') == 1
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: louder vocal"}


def test_chain_render_bypasses_plugins_without_leaving_them_in_redo(fake, tmp_path):
    user_redo()
    res = client.call(f'return rx.chain_render("Kick", {client.lua_string(tmp_path / "chain")})')
    assert [(s["fx"], s["name"]) for s in res["steps"]] == [(0, ""), (1, "VST: ReaEQ (Cockos)"), (2, "VST3: Pro-C 2 (FabFilter)")]
    heard = [fake.heard[i]["Kick"] for i in range(1, 4)]
    assert heard == ["VST: ReaEQ (Cockos), VST3: Pro-C 2 (FabFilter)", "VST: ReaEQ (Cockos)", ""]
    assert client.call(KICK_FX) == [True, True]
    # Bypassing a plugin makes an undo point: it is dropped, and redo replays nothing that matters.
    # The user's redo is lost with it: any new point clears redo.
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: scratch"}
    before = client.call('return rx.skeleton().tracks')
    client.call("reaper.Undo_DoRedo2(0)")
    assert client.call('return rx.skeleton().tracks') == before


def test_chain_with_one_plugin_is_measured_without_an_undo_point(fake, tmp_path):
    client.call('rx.track("Kick").fx[2].enabled = false')  # the fake's own state: no history entry
    user_redo()
    res = client.call(f'return rx.chain_render("Kick", {client.lua_string(tmp_path / "chain")})')
    assert [s["fx"] for s in res["steps"]] == [0, 1] and [o["fx"] for o in res["off"]] == [2]
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: louder vocal"}


def test_scratch_puts_track_properties_back_even_when_it_fails(fake):
    user_redo()
    code = 'rx.scratch(function(set) set("Kick", "B_MUTE", 1) set("Kick", "I_FXEN", 0) error("render failed") end)'
    with pytest.raises(client.BridgeError, match="render failed"):
        client.call(code)
    info = client.call('local tr = rx.track("Kick") return {reaper.GetMediaTrackInfo_Value(tr, "B_MUTE"), reaper.GetMediaTrackInfo_Value(tr, "I_FXEN")}')
    assert info == [0, 1]
    assert client.call(HISTORY) == {"undo": False, "redo": "reamix: louder vocal"}


def test_render_uses_the_project_rate_or_the_files_rate(fake, tmp_path):
    render = f'rx.render({{dir = {client.lua_string(tmp_path / "r")}, mix = true}})'
    client.call(render)
    assert fake.heard[1]["srate"] == 48000  # the fake forces 48 kHz
    # Not forced: REAPER would render at the audio device's rate, so the files' rate is set.
    client.call('reaper.GetSetProjectInfo(0, "PROJECT_SRATE_USE", 0, true)')
    client.call("local items = reaper._fake.items items[1] = {rate = 44100} items[2] = {rate = 96000} items[3] = {rate = 96000} items[4] = {midi = true}")
    client.call(render)
    assert fake.heard[2]["srate"] == 96000
    assert client.call('return reaper.GetSetProjectInfo(0, "RENDER_SRATE", 0, false)') == 1  # put back after the render


def test_project_guard_blocks_other_folder(fake, tmp_path):
    other = tmp_path / "other-song"
    resp = client.request('rx.track_set("Kick", {mute = true})', undo="x", project=other)
    assert not resp["ok"] and "but the command was called from" in resp["error"]
    assert client.call('return rx.track_info("Kick").mute') is False
    assert client.request("return 1", project=tmp_path / "song" / "docs")["ok"]


def test_request_written_with_crlf_is_read(fake):
    """A request written in text mode on Windows ends its lines with \\r\\n: the header values do not take the \\r."""
    resp = paths.IPC / "response.json"
    resp.unlink(missing_ok=True)
    tmp = paths.IPC / "request.tmp"
    text = f"--@id crlf1\r\n--@project {Path.cwd()}\r\n--@undo mute kick\r\nrx.track_set('Kick', {{mute = true}})\r\nreturn 2\r\n"
    tmp.write_bytes(text.encode())
    tmp.replace(paths.IPC / "request.lua")
    deadline = time.monotonic() + 5
    while not resp.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    data = json.loads(resp.read_text(encoding="utf-8"))
    assert data["id"] == "crlf1" and data["ok"] and data["result"] == 2
    assert client.call(HISTORY)["undo"] == "reamix: mute kick"


# ── Windows: the branches a Mac never takes, on the fake ──────────────────────

# Windows file rules: rename does not replace an existing file, and a file someone holds open can be
# neither removed nor renamed. held: Lua pattern of a path → how many more tries fail. removed: every
# path os.remove was asked to remove; only the bridge's own files in .ipc really go.
WINDOWS_FILES = """
local F = reaper._fake
F.held, F.removed = {}, {}
local rename, remove = os.rename, os.remove
local function exists(path)
  local f = io.open(path, 'rb')
  if f then f:close() end
  return f ~= nil
end
local function busy(path)
  for pattern, n in pairs(F.held) do
    if n > 0 and path:find(pattern) then F.held[pattern] = n - 1 return true end
  end
  return false
end
os.rename = function(from, to)
  if busy(from) then return nil, from .. ': Permission denied', 13 end
  if exists(to) then return nil, to .. ': File exists', 17 end
  return rename(from, to)
end
os.remove = function(path)
  F.removed[#F.removed + 1] = path
  if busy(path) then return nil, path .. ': Permission denied', 13 end
  if not path:find('.ipc', 1, true) then return nil, path .. ': not removed by the test', 2 end
  return remove(path)
end
"""


@pytest.fixture
def windows(fake, lua):
    """The running bridge as on Windows: GetOS says "Win64", and files follow Windows rules.
    The bridge reads GetOS when it starts (so it is restarted), lib.lua on every request."""
    lua.execute(WINDOWS_FILES)
    fake.os = "Win64"
    client.reload()
    assert client.alive() is not None
    return fake


def wait_for(check, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_heartbeat_is_replaced_under_windows_file_rules(windows, lua):
    """The old heartbeat file is removed before the new one takes its place; while a reader holds it,
    the bridge keeps going and tries again on the next ticks."""
    lua.execute("reaper._fake.held['alive%.json$'] = 3")
    windows.rev = 555
    windows.clock = windows.clock + 3  # the next heartbeat is due
    wait_for(lambda: (client.alive() or {}).get("rev") == 555)
    assert lua.eval("reaper._fake.held['alive%.json$']") == 0
    assert client.call("return 1 + 1") == 2


def test_response_that_cannot_be_put_in_place_comes_on_the_next_tick(windows, lua):
    lua.execute("reaper._fake.held['response%.json%.tmp$'] = 2")  # a virus scanner holds the new file
    assert client.call("return 1 + 1") == 2
    assert lua.eval("reaper._fake.held['response%.json%.tmp$']") == 0


@pytest.fixture
def by_hand(lua):
    """The bridge as on Windows with its defer loop driven by the test: fake.deferred() is one cycle.
    fake.answered: the id of every response put in place, in order."""
    runtime.sync()
    lua.globals().reaper = lua.execute(f"return dofile({client.lua_string(REPO / 'tests' / 'fake_reaper.lua')})")
    fake = lua.globals().reaper._fake
    fake.now, fake.os = time.monotonic, "Win64"
    lua.execute(WINDOWS_FILES)
    lua.execute("""
local F = reaper._fake
F.answered = {}
local rename = os.rename
os.rename = function(from, to)
  local ok, err, code = rename(from, to)
  if ok and to:find('response%.json$') then
    local f = io.open(to, 'rb')
    F.answered[#F.answered + 1] = f:read('a')
    f:close()
  end
  return ok, err, code
end
""")
    lua.execute(f"dofile({client.lua_string(paths.BRIDGE)})")
    return fake


def send(rid: str, *lines: str) -> None:
    """A request as the client writes it, without waiting for the response."""
    tmp = paths.IPC / "request.tmp"
    tmp.write_text("\n".join([f"--@id {rid}", *lines, "return 1"]), encoding="utf-8", newline="\n")
    tmp.replace(paths.IPC / "request.lua")


def answered(fake) -> list[str]:
    return [json.loads(text)["id"] for text in fake.answered.values()]


def test_response_nobody_waits_for_is_dropped_when_the_next_request_comes(by_hand, lua):
    """A response that could not be put in place comes on the next tick. But a new request means its
    client gave up (a client waits holding the lock): the new client would only find a response with
    another id and remove it, perhaps just as its own one is put in place."""
    lua.execute("reaper._fake.held['response%.json%.tmp$'] = 2")  # both tries of one write
    send("a")
    by_hand.deferred()
    assert answered(by_hand) == []
    by_hand.deferred()
    assert answered(by_hand) == ["a"]

    lua.execute("reaper._fake.held['response%.json%.tmp$'] = 2")
    send("b")
    by_hand.deferred()
    send("c")
    by_hand.deferred()
    assert answered(by_hand) == ["a", "c"]


def test_reload_displaces_the_old_instance_when_the_clock_has_not_moved(by_hand, lua):
    """On Windows the clock can read the same value before and after a --@reload: the new instance's
    mark must still differ, or two bridges would keep running."""
    first = by_hand.ext["reamix/instance"]
    # The clock stands still at the moment the running instance started.
    lua.execute("local t = tonumber(reaper.GetExtState('reamix', 'instance'):match('^[^/]+'))\n"
                "reaper._fake.now = function() return t end; reaper._fake.clock = 0")
    send("r", "--@reload")
    by_hand.deferred()
    by_hand.deferred()
    assert by_hand.ext["reamix/instance"] != first and answered(by_hand) == ["r"]
    assert len(by_hand.queue) == 1


def test_reload_response_that_could_not_be_put_in_place_is_tried_once_more(by_hand, lua):
    """--@reload: the old instance writes the response after the new one has taken over; when that write
    fails, the old instance's next tick tries once more before it stops."""
    first = by_hand.ext["reamix/instance"]
    lua.execute("reaper._fake.held['response%.json%.tmp$'] = 2")
    send("r", "--@reload")
    by_hand.deferred()
    assert by_hand.ext["reamix/instance"] != first and answered(by_hand) == []
    by_hand.deferred()
    assert answered(by_hand) == ["r"]
    # The old instance stopped: only the new one is left in the defer loop.
    assert len(by_hand.queue) == 1
    send("next")
    by_hand.deferred()
    assert answered(by_hand) == ["r", "next"]


def test_request_the_bridge_could_not_delete_runs_once(windows, lua):
    lua.execute("reaper._fake.held['request%.lua$'] = 1")
    code = "reaper._fake.hits = (reaper._fake.hits or 0) + 1 return reaper._fake.hits"
    assert client.call(code) == 1
    # The next tick finds the same request again, removes it and does not run it.
    wait_for(lambda: not (paths.IPC / "request.lua").exists())
    assert lua.eval("reaper._fake.hits") == 1
    assert client.call(code) == 2


def test_project_guard_on_windows_takes_either_separator_and_any_case(windows):
    windows.path = "C:\\Users\\Me\\Music\\Song\\main.rpp"
    assert client.request("return 1", project="c:/users/me/music/song/docs")["ok"]
    assert client.request("return 1", project="C:\\USERS\\me\\Music\\Song")["ok"]
    resp = client.request("return 1", project="C:\\Users\\Me\\Music\\Song 2")
    assert not resp["ok"] and "but the command was called from" in resp["error"]


@pytest.mark.parametrize(
    ("record_path", "folders", "removed"),
    [
        ("Media", {"C:\\Songs\\a": ["media"]}, []),  # it was there: it stays
        ("Media", {}, ["C:\\Songs\\a\\Media"]),  # REAPER made it for the render: it goes
        ("D:/Takes", {"D:\\": ["Takes"]}, []),  # absolute, with a drive letter
        ("D:\\Takes", {}, ["D:\\Takes"]),
        ("\\\\localhost\\takes", {}, ["\\\\localhost\\takes"]),  # UNC (localhost: a Windows host answers at once)
    ],
)
def test_render_on_windows_finds_the_recording_folder(windows, lua, tmp_path, record_path, folders, removed):
    """A render makes REAPER create the project's recording folder; one that was not there before is removed."""
    windows.path = "C:\\Songs\\a\\main.rpp"
    windows.proj_str.RECORD_PATH = record_path
    for folder, names in folders.items():
        windows.dirs[folder] = lua.table_from(names)
    client.call(f"rx.render({{dir = {client.lua_string(tmp_path / 'r')}, mix = true}})")
    assert [p for p in windows.removed.values() if ".ipc" not in p] == removed


def test_trim_is_found_by_a_windows_ident(windows):
    """On Windows the JS ident may come as utility\\volume: the trim is still recognised and reused."""
    client.call('rx.trim("Kick", -4.5)')
    client.call('rx.trim("Kick", 2)')
    names = [fx["name"] for fx in client.call('return rx.track_info("Kick").fx')]
    assert names == ["JS: utility/volume", "VST: ReaEQ (Cockos)", "VST3: Pro-C 2 (FabFilter)"]


def test_import_settle_compares_paths_the_windows_way(windows):
    windows.path = "C:\\Songs\\a\\reaper\\song.rpp"
    assert client.call('return rx.import().settle("c:/songs/a/reaper/SONG.rpp").project') == windows.path
    with pytest.raises(client.BridgeError, match="REAPER did not open the project"):
        client.call('return rx.import().settle("C:\\\\Songs\\\\b\\\\reaper\\\\song.rpp")')


def test_do_snapshots_and_reports_changes(fake, capsys, tmp_path):
    code = 'rx.track_set("Kick", {vol_db = -3}) rx.fx_add("Vocal Lead", "VST: ReaComp (Cockos)") return "ok"'
    assert cli.main(["do", "quieter kick", code]) == 0
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "ok",
        "changed:",
        "  2 Kick: vol +0.0 → -3.0dB",
        "  3 Vocal Lead: +fx 1 ReaComp",
    ]
    data = tmp_path / "song" / ".reamix"
    kinds = [store.load(p)["kind"] for p in store.snapshots(data)]
    assert kinds == ["before", "after"]
    assert not (data / "staging").exists()
    assert (data / "edits.tsv").read_text(encoding="utf-8").split("\t")[1] == "quieter kick"

    # State did not change: the "before" snapshot of the second edit is not taken again.
    assert cli.main(["do", "parameter", 'rx.fx_set("Kick", 1, 0, 0.25)']) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "  2 Kick: fx 1 ReaEQ: Freq-Band 1 632.5 Hz → 112.5 Hz"
    assert [store.load(p)["kind"] for p in store.snapshots(data)] == ["before", "after", "after"]
    # Unchanged tracks are stored once; states with plugins have parameter values next to them.
    assert len(list((data / "chunks").glob("*.rtrack"))) == 5 + 2 + 1
    assert len(list((data / "chunks").glob("*.params"))) == 3 + 1


def test_undone_edit_is_not_reported_as_a_change_by_hand(fake, capsys):
    assert cli.main(["do", "eq on vocal", 'rx.fx_add("Vocal Lead", "VST:ReaEQ (Cockos)")']) == 0
    assert cli.main(["undo"]) == 0
    capsys.readouterr()
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.startswith("no changes since ")
    client.call('rx.track_set("Kick", {mute = true})')
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["  2 Kick: mute False → True"]


def test_changes_since_last_snapshot(fake, capsys):
    assert cli.main(["snapshot", "start"]) == 0
    assert cli.main(["changes"]) == 0
    assert "no changes" in capsys.readouterr().out.splitlines()[-1]
    client.call('rx.track_set("Vocal Lead", {pan = 0.3})')
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "  3 Vocal Lead: pan C → R30"


def test_changes_name_the_knobs_turned_by_hand(fake, capsys):
    assert cli.main(["snapshot", "start"]) == 0
    # The user turned plugin knobs by hand, bypassing reamix do.
    client.call('rx.fx_set("Kick", "Pro-C", "Ratio", {fmt = 8}) rx.fx_set("Kick", "Pro-C", "Style", {text = "Vocal"}) rx.fx_set("Kick", "ReaEQ", "Gain", {fmt = 6})')
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "  2 Kick: fx 1 ReaEQ: Gain-Band 1 0.0 dB → 6.0 dB; fx 2 Pro-C 2: Ratio 4.8:1 → 8.0:1, Style Clean → Vocal"
    )


def test_changes_skip_automated_params(fake, lua, capsys):
    # Gain-Band 1 is under an envelope: automation moves it, not the knob.
    lua.execute('reaper._fake.tracks[2].envs = { { fx = 0, p = 1, name = "Gain-Band 1 / ReaEQ" } }')
    assert cli.main(["snapshot"]) == 0
    client.call('rx.fx_set("Kick", 1, "Gain", 0.9) rx.fx_set("Kick", 1, "Freq", 0.25)')
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "  2 Kick: fx 1 ReaEQ: Freq-Band 1 632.5 Hz → 112.5 Hz"


def test_undo_only_reverts_own_edits(fake, capsys, tmp_path):
    assert cli.main(["undo"]) == 1
    assert capsys.readouterr().err == "error: nothing to undo: the undo history is empty\n"
    assert cli.main(["ab"]) == 1
    assert capsys.readouterr().err == "error: nothing to undo: the undo history is empty\n"
    client.call('rx.fx_enable("Kick", 1, false)')  # outside reamix do, like a click in REAPER
    assert cli.main(["undo"]) == 1
    assert "not a reamix edit: FX bypass toggle: Kick" in capsys.readouterr().err
    client.call("reaper.Undo_DoUndo2(0)")
    assert cli.main(["do", "mute", 'rx.track_set("Kick", {mute = true})', "--no-snapshot"]) == 0
    assert cli.main(["undo"]) == 0
    assert "undone: reamix: mute" in capsys.readouterr().out
    assert client.call('return rx.track_info("Kick").mute') is False
    journal = (tmp_path / "song" / ".reamix" / "edits.tsv").read_text(encoding="utf-8").splitlines()
    assert journal[-1].split("\t")[1] == "undo: mute"


def test_undo_any_and_redo_step_the_whole_history(fake, capsys, tmp_path):
    """The undo and redo buttons beside Claude's prompt: Cmd+Z and Cmd+Shift+Z, hand changes included."""
    assert cli.main(["redo"]) == 1
    assert capsys.readouterr().err == "error: nothing to redo\n"
    assert cli.main(["do", "mute", 'rx.track_set("Kick", {mute = true})', "--no-snapshot"]) == 0
    client.call('rx.fx_enable("Kick", 1, false)')  # by hand, outside reamix do
    capsys.readouterr()
    assert cli.main(["undo", "--any"]) == 0
    assert capsys.readouterr().out.strip() == "undone: FX bypass toggle: Kick"
    assert cli.main(["undo", "--any"]) == 0
    assert capsys.readouterr().out.strip() == "undone: reamix: mute"
    assert client.call('return rx.track_info("Kick").mute') is False
    assert cli.main(["redo"]) == 0
    assert capsys.readouterr().out.strip() == "redone: reamix: mute"
    assert client.call('return rx.track_info("Kick").mute') is True
    journal = [line.split("\t")[1] for line in (tmp_path / "song" / ".reamix" / "edits.tsv").read_text(encoding="utf-8").splitlines()]
    assert journal[-3:] == ["undo: FX bypass toggle: Kick", "undo: mute", "redo: mute"]
    # Nothing changed since the redo: the redone edit is not taken for a change by hand.
    assert cli.main(["changes"]) == 0
    assert capsys.readouterr().out.startswith("no changes since ")


def test_undo_steps_over_scratch_points_and_cleanup_keeps_redo(fake, lua, capsys):
    """A scratch point under an edit (rx.fx_defaults leaves one with its temporary track) comes to the top when
    the edit is undone; undo steps over it, and removing the temporary track it brought back keeps redo."""
    assert cli.main(["do", "first", 'rx.track_set("Kick", {vol_db = -6})', "--no-snapshot"]) == 0
    client.call('rx.fx_defaults("Kick", "ReaEQ")')  # a scratch point and a temporary track
    assert client.call("return reaper.Undo_CanUndo2(0)") == "reamix: scratch"
    assert cli.main(["do", "second", 'rx.track_set("Kick", {mute = true})', "--no-snapshot"]) == 0
    capsys.readouterr()
    assert cli.main(["undo", "--any"]) == 0
    assert capsys.readouterr().out.strip() == "undone: reamix: second"
    assert client.call("return reaper.Undo_CanUndo2(0)") == "reamix: scratch"
    # The undo brought the temporary track back; the next request removes it, and redo stays.
    lua.execute("for _, t in ipairs(reaper._fake.tracks) do if t.ext and t.ext['P_EXT:reamix_temp'] then t.ext['P_EXT:reamix_temp'] = '0' end end")
    client.call("return 1")
    assert client.call("return reaper.Undo_CanRedo2(0)") == "reamix: second"
    assert cli.main(["undo", "--any"]) == 0
    assert capsys.readouterr().out.strip() == "undone: reamix: first"
    assert cli.main(["redo"]) == 0 and cli.main(["redo"]) == 0
    assert capsys.readouterr().out.splitlines() == ["redone: reamix: first", "redone: reamix: second"]
    info = client.call('return rx.track_info("Kick")')
    assert info["mute"] is True and info["vol"] == pytest.approx(0.501, abs=0.001)


def test_redo_while_before_is_on_is_ab_after(fake, capsys):
    assert cli.main(["do", "quieter kick", 'rx.track_set("Kick", {vol_db = -6})']) == 0
    assert cli.main(["ab", "before"]) == 0
    assert cli.main(["redo"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "redone: reamix: quieter kick"
    assert client.call('return rx.track_info("Kick").vol') == pytest.approx(0.501, abs=0.001)
    # "before" is off again: edits go through.
    assert cli.main(["do", "another", 'rx.track_set("Kick", {mute = true})']) == 0


def test_no_bridge_fails_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "IPC", tmp_path / ".ipc")
    started = time.monotonic()
    with pytest.raises(client.BridgeError, match="bridge is not running"):
        client.request("return 1")
    assert time.monotonic() - started < 1


def test_ab_switches_last_edit_and_blocks_edits_while_before(fake, capsys):
    assert cli.main(["do", "quieter kick", 'rx.track_set("Kick", {vol_db = -6})']) == 0
    capsys.readouterr()
    vol = lambda: client.call('return rx.track_info("Kick").vol')
    assert vol() == pytest.approx(0.501, abs=0.001)

    assert cli.main(["ab"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == 'now: BEFORE the edit "quieter kick"'
    assert vol() == 1
    assert cli.main(["ab", "before"]) == 0  # repeating it breaks nothing
    assert vol() == 1

    # A new edit would clear redo together with the edit being heard.
    assert cli.main(["do", "another", 'rx.track_set("Kick", {mute = true})']) == 1
    assert "first reamix ab after" in capsys.readouterr().err
    with pytest.raises(client.BridgeError, match='"before" is on'):
        client.call('return rx.fx_defaults("Kick", "ReaEQ")')

    assert cli.main(["ab", "after"]) == 0
    assert capsys.readouterr().out.strip() == 'now: AFTER the edit "quieter kick"'
    assert vol() == pytest.approx(0.501, abs=0.001)
    assert cli.main(["do", "another", 'rx.track_set("Kick", {mute = true})']) == 0


def test_undo_after_listening_to_before_keeps_it_undone(fake, capsys, tmp_path):
    assert cli.main(["do", "first", 'rx.track_set("Kick", {vol_db = -6})']) == 0
    assert cli.main(["do", "second", 'rx.track_set("Kick", {mute = true})']) == 0
    assert cli.main(["ab", "before"]) == 0
    capsys.readouterr()
    assert cli.main(["undo"]) == 0
    assert capsys.readouterr().out.strip() == "undone: reamix: second"
    info = client.call('return rx.track_info("Kick")')
    assert info["mute"] is False and info["vol"] == pytest.approx(0.501, abs=0.001)
    # The next undo takes back the first edit, not the "second" one again.
    assert cli.main(["undo"]) == 0
    assert capsys.readouterr().out.strip() == "undone: reamix: first"
    journal = [line.split("\t")[1] for line in (tmp_path / "song" / ".reamix" / "edits.tsv").read_text(encoding="utf-8").splitlines()]
    assert journal == ["first", "second", "undo: second", "undo: first"]


def test_trim_goes_first_and_is_reused(fake):
    assert client.call('return rx.trim("Kick", -4.5)')["raw"] == -4.5
    chain = [fx["name"] for fx in client.call('return rx.track_info("Kick").fx')]
    assert chain == ["JS: utility/volume", "VST: ReaEQ (Cockos)", "VST3: Pro-C 2 (FabFilter)"]
    # A second call adjusts the existing trim instead of adding another one.
    client.call('rx.fx_enable("Kick", 1, false) rx.trim("Kick", 2)')
    info = client.call('return rx.track_info("Kick")')
    assert [fx["name"] for fx in info["fx"]] == chain and info["fx"][0]["enabled"]
    assert client.call('return rx.fx_params("Kick", 1).params[1].fmt') == "2.0"


def test_render_ignores_solo_and_puts_it_back(fake, tmp_path):
    client.call('rx.track_set("Kick", {solo = true})')
    res = client.call(f'return rx.render({{dir = {client.lua_string(tmp_path / "out")}, mix = true, tracks = {{3}}}})')
    assert res["unsoloed"] == ["2 Kick"]
    # Both passes, mix and stems, ran without solo; after the render it is back on.
    assert list(fake.renders.values()) == ["", ""]
    assert client.call('return rx.track_info("Kick").solo') is True


def test_failed_analysis_leaves_no_render_folder(fake, monkeypatch, tmp_path):
    from reamix import analysis

    def broken(*args, **kwargs):
        raise RuntimeError("metrics failed")

    monkeypatch.setattr(analysis, "analyze", broken)
    with pytest.raises(RuntimeError, match="metrics failed"):
        cli.main(["analyze", "--range", "0-10"])
    assert len(fake.renders) == 2  # REAPER rendered the mix and the stems into a new folder
    assert list((tmp_path / "song" / ".reamix" / "renders").iterdir()) == []


def test_grid_follows_measures(fake):
    # Fake: 120 BPM, 4/4. Sixteenths (0.25 of a quarter note) from the middle of the first bar.
    grid = client.call("return rx.grid(1.0, 2.5, 0.25)")
    assert grid["t"] == [1.0 + 0.125 * i for i in range(12)]
    assert grid["k"] == [8, 9, 10, 11, 12, 13, 14, 15, 0, 1, 2, 3] and set(grid["beat"]) == {1}
    assert client.call("return rx.grid(0, 2, 1 / 3)")["k"] == list(range(12))


def test_track_offset_shows_in_state_and_changes(fake, capsys):
    client.call("reaper._fake.tracks[2].items = {{D_POSITION = 0, D_LENGTH = 8}}")
    assert client.call('return rx.track_info("Kick").offset_ms') == 0
    assert cli.main(["do", "kick later", 'rx.track_set("Kick", {offset_ms = 12})']) == 0
    assert "2 Kick: offset +0 → +12 ms" in capsys.readouterr().out
    assert " 2    Kick  +12ms  fx:" in fmt.skeleton(client.call("return rx.skeleton()"))
    # The offset moves the track's own items: on a folder it would do nothing.
    with pytest.raises(client.BridgeError, match="for a folder, set it on its tracks"):
        client.call('rx.track_set("Drums", {offset_ms = 12})')
    # Zero turns the offset off: the track returns to the state of a new track.
    client.call('rx.track_set("Kick", {offset_ms = 0})')
    assert client.call('local tr = rx.track("Kick") return {reaper.GetMediaTrackInfo_Value(tr, "I_PLAY_OFFSET_FLAG"), rx.track_info(tr).offset_ms}') == [1, 0]


def test_text_option_is_set_by_name(fake):
    assert [o["text"] for o in client.call('return rx.fx_options("Kick", "Pro-C", "Style")')] == ["Clean", "Punch", "Vocal"]
    assert client.call('return rx.fx_set("Kick", "Pro-C", "Style", {text = "Punch"})')["fmt"] == "Punch"
    with pytest.raises(client.BridgeError, match="option not found: Opto"):
        client.call('return rx.fx_set("Kick", "Pro-C", "Style", {text = "Opto"})')


def test_unanswered_request_is_withdrawn(tmp_path, monkeypatch):
    """REAPER hung or crashed: the request must not wait for the next bridge start."""
    ipc = tmp_path / ".ipc"
    ipc.mkdir()
    (ipc / "alive.json").write_text(json.dumps({"time": time.time() - 60, "project": "", "rev": 1}), encoding="utf-8")
    monkeypatch.setattr(paths, "IPC", ipc)
    with pytest.raises(client.BridgeError, match="last heartbeat 60 s ago"):
        client.request("return 1", timeout=0.2)
    assert not (ipc / "request.lua").exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_reference_compares_part_with_part(fake, capsys, tmp_path):
    import numpy as np
    import soundfile as sf

    from reamix import analysis

    sr = 48000
    t = np.arange(6 * sr) / sr
    low, high = 0.2 * np.sin(2 * np.pi * 100 * t), 0.2 * np.sin(2 * np.pi * 5000 * t)
    song = tmp_path / "song"
    (song / "references").mkdir()
    # Reference: six seconds of low end, then six seconds of high end.
    sf.write(song / "references" / "ref.wav", np.column_stack([np.concatenate([low, high])] * 2), sr, subtype="FLOAT")
    mix, _ = analysis.measure(analysis.Audio(np.column_stack([high, high]), sr), [])
    for run, span in (("a", [30.0, 36.0]), ("b", [0.0, 3.0])):
        out = song / ".reamix" / "analysis" / run
        out.mkdir(parents=True)
        (out / "report.json").write_text(json.dumps({"id": run, "range": span, "files": {"mix": mix}}), encoding="utf-8")

    assert cli.main(["reference", "--range", "30-36", "--ref-range", "0:06-0:12"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "analysis a · 0:30.0–0:36.0 vs ref.wav (0:06.0–0:12.0)"
    # The 4–8 kHz band, where the high end sounds, matches; the other bands are empty in both.
    assert len(lines) == 5 and lines[-1].split("|")[7].strip() == "0"

    # Without ranges: the latest analysis against the whole file; the length difference is mentioned.
    assert cli.main(["reference"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "analysis b · 0:00.0–0:03.0 vs ref.wav (whole, 0:12.0)"
    assert lines[-1].startswith("lengths differ (0:03.0 and 0:12.0)")

    assert cli.main(["reference", "--range", "40-50"]) == 1
    assert "no analysis of the range 0:40.0–0:50.0" in capsys.readouterr().err


def test_fx_short_name_drops_format_and_vendor():
    assert fmt.fx_short("VST3: Pro-Q 3 (FabFilter)") == "Pro-Q 3"
    assert fmt.fx_short("VST3: UADx Neve 1073 Preamp and EQ (Universal Audio (UADx))") == "UADx Neve 1073 Preamp and EQ"
    assert fmt.fx_short("AU: RVox (s) (Waves)") == "RVox (s)"


def test_span_reads_seconds_and_minutes():
    assert cli.parse_span("16-32") == (16.0, 32.0)
    assert cli.parse_span("1:04-1:36.5") == (64.0, 96.5)
    for bad in ("32-16", "1:04", "intro"):
        with pytest.raises(client.BridgeError):
            cli.parse_span(bad)


def test_bus_gains_follow_folders_and_sends_to_the_master():
    def track(n, depth=0, vol=1.0, main_send=True, sends=()):
        return {"n": n, "depth": depth, "vol": vol, "main_send": main_send, "sends": list(sends)}

    send = {"dest": 5, "vol": 0.5, "mute": False, "dst_chan": 0}
    sidechain = {"dest": 1, "vol": 1.0, "mute": False, "dst_chan": 2}
    sk = {"tracks": [
        track(1, vol=0.5),                      # folder Drums at −6 dB
        track(2, 1, vol=2.0),                   # Kick: its own fader is already in the stem
        track(3, 1, sends=[sidechain]),         # Snare: a sidechain is not a path into the mix
        track(4, main_send=False, sends=[send]),  # Gtr goes to the bus via a send at −6 dB
        track(5, vol=0.25),                     # bus Gtr at −12 dB
    ]}
    gains = cli.bus_gains(sk)
    assert gains == {2: pytest.approx(-6.02, abs=0.01), 3: pytest.approx(-6.02, abs=0.01), 4: pytest.approx(-18.06, abs=0.01)}


def test_gain_ladder_and_trim_table_name_what_to_fix():
    track = {"n": 5, "name": "Vox"}
    step = lambda fx, name, avg, lufs: {"fx": fx, "name": name, "avg": avg, "peak": avg + 10, "lufs": lufs}  # noqa: E731
    chain = {
        "trim": True, "off": [{"fx": 4, "name": "VST3: Pro-Q 4 (FabFilter)"}],
        "steps": [step(0, "", -25.0, -26.0), step(1, "JS: Volume Adjustment", -18.0, -19.0), step(2, "VST: ReaComp (Cockos)", -21.0, -22.0)],
    }
    lines = fmt.gain_ladder(track, (16.0, 32.0), chain, None).splitlines()
    assert lines[2].endswith("+7.0  trim") and lines[3].endswith("-3.0 !")
    assert lines[4:] == ["disabled: 4 Pro-Q 4", "plugin input is at working level", "moved the level by more than 1 dB: 2 ReaComp"]
    assert "needs -6.0 dB — reamix trim 5" in fmt.gain_ladder(track, (0, 1), chain | {"trim": False}, -6.0)

    rows = [
        {"n": 2, "name": "Kick", "avg": -24.1, "peak": -8.0, "old": None, "new": 2.0, "by_peak": True},
        {"n": 4, "name": "Bass", "avg": -12.0, "peak": 1.5, "old": None, "new": -6.0, "by_peak": False},
        {"n": 7, "name": "Pad", "avg": -18.4, "peak": -9.9, "old": -3.0, "new": -3.0, "by_peak": False},
        {"n": 3, "name": "Hats", "avg": None, "peak": -120.0, "old": None, "note": "silent in the range"},
    ]
    assert fmt.trim_table((0.0, 60.0), rows, -18.0, -6.0, ["9 Old"]).splitlines()[1:] == [
        "  2 Kick  input  -24.1  peak   -8.0  trim +2.0 (by peaks)",
        "  4 Bass  input  -12.0  peak   +1.5  trim -6.0",  # peaks carry a sign, as in analyze
        "  7 Pad   input  -18.4  peak   -9.9  trim -3.0 — unchanged",
        "  3 Hats  silent in the range",
        "skipped (mute): 9 Old",
    ]


def test_gain_deletes_its_renders_after_measuring(fake, monkeypatch, tmp_path):
    import argparse

    import numpy as np
    import soundfile as sf

    def chain_render(code, **kwargs):
        render_dir = Path(code.split('"')[1].replace("\\\\", "\\"))  # the path as a Lua literal
        steps = []
        for k, name in enumerate(["", "VST: ReaEQ (Cockos)"]):
            (render_dir / str(k)).mkdir(parents=True)
            path = render_dir / str(k) / "stem-02.wav"
            sf.write(path, np.full((4800, 2), 0.1), 48000)
            steps.append({"fx": k, "name": name, "file": str(path)})
        return {"steps": steps, "off": [], "trim": False}

    monkeypatch.setattr(client, "call", chain_render)
    data = tmp_path / "song" / ".reamix"
    args = argparse.Namespace(any_project=True, timeout=15.0)
    chain = cli.chain_levels(args, data, {"n": 2}, 0.0, 0.1)
    assert [s["fx"] for s in chain["steps"]] == [0, 1] and chain["steps"][1]["peak"] == pytest.approx(-20.0, abs=0.1)
    assert not (data / "renders").exists() or list((data / "renders").iterdir()) == []
