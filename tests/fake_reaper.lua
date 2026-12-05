-- Fake REAPER API for testing the bridge and lib.lua outside REAPER.
-- Models exactly what bridge/*.lua uses: tracks, plugins with parameters,
-- undo history, ExtState and defer. Real API behaviour is verified only live.

local WINDOWS_HOST = package.config:sub(1, 1) == '\\'

local F = {
  rev = 100, ext = {}, undo = {}, redo = {}, renders = {}, heard = {}, audio = 1, audio_log = {}, path = '/music/song/main.rpp',
  -- What GetOS returns: the system the tests run on, so the bridge takes the paths and the file
  -- rules it really meets. Tests set "Win64" to check the Windows branches on a Mac.
  os = WINDOWS_HOST and 'Win64' or 'macOS-arm64',
  -- Project settings: GetSetProjectInfo reads and writes them; a key not here reads as 1.
  proj = { PROJECT_SRATE = 48000, PROJECT_SRATE_USE = 1 },
  -- Text project settings (GetSetProjectInfo_String): a key not here reads as ''.
  proj_str = {},
  -- Subfolders EnumerateSubdirectories lists: folder → { name, … }. The fake reads no real folders.
  dirs = {},
  -- Media items: { rate = 44100 } is an audio file at that rate, { midi = true } a MIDI item.
  items = {},
}

local function hz(norm) return string.format('%.1f Hz', 20 * 1000 ^ norm) end
local function khz(norm)
  local f = 20 * 1000 ^ norm
  if f >= 1000 then return string.format('%.2f kHz', f / 1000) end
  return string.format('%.0f Hz', f)
end
local function gain_db(norm) return string.format('%.1f dB', norm * 48 - 24) end
local function ratio(norm) return string.format('%.1f:1', 1 + norm * 19) end

local guid_seq = 0
local function guid()
  guid_seq = guid_seq + 1
  return string.format('{00000000-0000-0000-0000-%012d}', guid_seq)
end

local function fx(name, params)
  return { name = name, guid = guid(), enabled = true, offline = false, params = params }
end

local function track(name, depth, plugins)
  return {
    name = name, guid = guid(), depth = depth or 0, fx = plugins or {},
    vals = {
      D_VOL = 1, D_PAN = 0, D_WIDTH = 1, B_MUTE = 0, I_SOLO = 0, B_PHASE = 0,
      B_MAINSEND = 1, I_NCHAN = 2, I_AUTOMODE = 0, I_FOLDERDEPTH = 0, I_FXEN = 1,
      I_PLAY_OFFSET_FLAG = 1, D_PLAY_OFFSET = 0,
    },
  }
end

-- Installed plugins: name → a clean instance with default parameters.
local catalog = {
  ['VST: ReaEQ (Cockos)'] = function()
    return {
      { name = 'Freq-Band 1', norm = 0.5, fmt = hz },
      { name = 'Gain-Band 1', norm = 0.5, fmt = gain_db },
    }
  end,
  ['VST3: Pro-C 2 (FabFilter)'] = function()
    return {
      { name = 'Ratio', norm = 0.2, fmt = ratio },
      { name = 'Sidechain HP', norm = 0.1, fmt = khz },
      { name = 'Style', norm = 0, fmt = function(norm) return ({ 'Clean', 'Punch', 'Vocal' })[math.min(3, math.floor(norm * 3) + 1)] end },
    }
  end,
  ['VST: ReaDelay (Cockos)'] = function()
    return {
      { name = 'Predelay', norm = 0, fmt = function(norm) return string.format('%.1f ms', norm * 500) end },
      -- A scale where milliseconds turn into seconds.
      { name = 'Length', norm = 0, fmt = function(norm)
        local ms = 1 + norm * 1999
        if ms >= 1000 then return string.format('%.2f s', ms / 1000) end
        return string.format('%.1f ms', ms)
      end },
      -- Scales that end in words, like UA's 1176 (Attack "OFF", then 1…7) and LA-2A ("Min" … "Max").
      { name = 'Attack', norm = 0.5, fmt = function(norm)
        if norm < 0.05 then return 'OFF' end
        return string.format('%.2f', 1 + (norm - 0.05) / 0.95 * 6)
      end },
      { name = 'Peak Reduct', norm = 0.5, fmt = function(norm)
        if norm <= 0 then return 'Min' elseif norm >= 1 then return 'Max' end
        return string.format('%.0f', norm * 100)
      end },
      -- Steps, like a Pultec: the whole scale in kilohertz.
      { name = 'High Freq', norm = 0, fmt = function(norm)
        local steps = { 3, 4, 5, 8, 10, 12, 16 }
        return steps[math.min(#steps, math.floor(norm * #steps) + 1)] .. ' KCS'
      end },
    }
  end,
  -- Like Waves: shows a new value at once, but moves it into its state (what goes into the chunk
  -- and the undo point) only in the audio stream.
  ['VST3: RVox Stereo (Waves)'] = function()
    return { { name = 'Compression', norm = 1, fmt = function(norm) return string.format('%.1f dB', norm * 36 - 36) end } }
  end,
  -- The same, but the audio stream never reaches the plugin: the state never updates.
  ['VST3: NLS Channel Stereo (Waves)'] = function()
    return { { name = 'Drive', norm = 0.5, fmt = function(norm) return string.format('%.1f', norm * 10) end } }
  end,
  ['JS: utility/volume'] = function()
    return { { name = 'Adjustment (dB)', norm = 0, fmt = function(v) return string.format('%.1f', v) end } }
  end,
}

local function live_state(plugin)
  local values = {}
  for _, param in ipairs(plugin.params) do values[#values + 1] = string.format('%s %.17g', param.name, param.norm) end
  return table.concat(values, ';')
end

local function installed(name)
  local full = name:gsub('^(%w+): ?', '%1: ')
  local plugin = fx(full, catalog[full] and catalog[full]() or {})
  if full:find('Waves') then
    plugin.lazy, plugin.saved = true, live_state(plugin)
    plugin.deaf = full:find('NLS') ~= nil
  end
  return plugin
end

F.master = track('MASTER')
F.tracks = {
  track('Drums'),
  track('Kick', 1, { installed('VST:ReaEQ (Cockos)'), installed('VST3:Pro-C 2 (FabFilter)') }),
  track('Vocal Lead'),
  track('Vocal Double'),
}
F.tracks[1].vals.I_FOLDERDEPTH = 1

local function copy(v)
  if type(v) ~= 'table' then return v end
  local out = {}
  for k, x in pairs(v) do out[k] = copy(x) end
  return out
end

local function touch() F.rev = F.rev + 1 end

local R = {}

-- Tests move the clock through F.clock to check "older than N seconds" without waiting.
-- F.now is the base clock: tests give it wall time (os.clock is CPU time of all the process's
-- threads, and it runs ahead while other threads are busy).
F.clock = 0
F.now = os.clock
function R.time_precise() return F.now() + F.clock end
-- REAPER runs each deferred function once on its next cycle; a script started from a request
-- (reload) defers its own loop alongside the one that started it.
F.queue = {}
function R.defer(fn) F.queue[#F.queue + 1] = fn end
function F.deferred()
  local queue = F.queue
  F.queue = {}
  for _, fn in ipairs(queue) do fn() end
end
function R.atexit(fn) F.atexit = fn end
function R.GetExtState(section, key) return F.ext[section .. '/' .. key] or '' end
function R.SetExtState(section, key, value) F.ext[section .. '/' .. key] = value end
function R.GetOS() return F.os end
-- A real folder: the bridge writes its files into it. cmd's mkdir makes the missing parents itself.
function R.RecursiveCreateDirectory(path)
  if WINDOWS_HOST then
    os.execute('mkdir "' .. (path:gsub('/', '\\')) .. '" 2>nul')
  else
    os.execute('mkdir -p "' .. path .. '"')
  end
  return 1
end
-- Index -1 only makes REAPER read the folder anew.
function R.EnumerateSubdirectories(path, i)
  if i < 0 then return nil end
  return (F.dirs[path] or {})[i + 1]
end

-- Functions that start programs or scripts in REAPER (and SWS): the bridge keeps them out of requests.
-- Here they only note that someone reached them.
F.ran = {}
for _, name in ipairs({ 'ExecProcess', 'CF_ShellExecute', 'BR_Win32_ShellExecute', 'AddRemoveReaScript', 'XY_ExecSomething' }) do
  R[name] = function() F.ran[#F.ran + 1] = name return 0, 'ran' end
end

function R.EnumProjects() return F, F.path end
function R.GetProjectStateChangeCount() return F.rev end
function R.GetPlayState() return F.play or 0 end
function R.OnPlayButton() F.play = 1 end
function R.OnStopButton() F.play = 0 end
function R.GetProjectTimeSignature2() return 120, 4 end
function R.GetSetProjectInfo(_, key, value, set)
  if set then F.proj[key] = value end
  return F.proj[key] or 1
end
function R.GetAudioDeviceInfo() return false, '' end
function R.GetProjectLength() return 205.5 end
function R.IsProjectDirty() return 0 end
function R.Main_SaveProject() end
function R.CountTempoTimeSigMarkers() return 0 end
function R.CountProjectMarkers() return 1, 0, 1 end
-- Constant tempo: 120 BPM, 4/4, so a bar lasts 2 s.
function R.TimeMap2_timeToBeats(_, t) return (t % 2) * 2, math.floor(t / 2), 4, t * 2, 4 end
function R.TimeMap_GetMeasureInfo(_, m) return m * 2, m * 4, (m + 1) * 4, 4, 4, 120 end
function R.TimeMap2_QNToTime(_, qn) return qn / 2 end
function R.EnumProjectMarkers3() return 1, true, 30, 60, 'Chorus', 1, 0 end

-- Undo, as seen live (REAPER 7.84, docs/CURRENT.md): an undo block makes a point when what it
-- compares differs from the last point. With flags 0 it compares only what notified the undo system
-- (here: a plugin bypassed, added or deleted, a track inserted or deleted), and such a change makes a
-- point even when it was put back. Track properties, names and keys notify nothing: with flags 0 they
-- make no point at all, with -1 only when the state really changed. Outside a block, adding a plugin
-- and bypassing one make a point of their own; the other changes make none.
local function state_text()
  local out = {}
  for _, tr in ipairs({ F.master, table.unpack(F.tracks) }) do
    local keys = {}
    for k in pairs(tr.vals) do keys[#keys + 1] = k end
    for k in pairs(tr.ext or {}) do keys[#keys + 1] = k end
    table.sort(keys)
    out[#out + 1] = tr.guid .. ' ' .. tr.name
    for _, k in ipairs(keys) do out[#out + 1] = k .. '=' .. tostring(tr.vals[k] or tr.ext[k]) end
    for _, plugin in ipairs(tr.fx) do
      out[#out + 1] = plugin.guid .. ' ' .. tostring(plugin.enabled) .. ' ' .. (plugin.lazy and plugin.saved or live_state(plugin))
    end
  end
  return table.concat(out, '\n')
end

local function point(label, before)
  F.undo[#F.undo + 1] = { label = label, state = before }
  F.redo = {}  -- a new history entry clears redo, as in REAPER
end

local function snapshot() return { tracks = copy(F.tracks), master = copy(F.master) } end

F.depth = 0
function R.Undo_BeginBlock2()
  if F.depth == 0 then F.saved, F.saved_text, F.notified, F.flags = snapshot(), state_text(), false, 0 end
  F.depth = F.depth + 1
end
function R.Undo_EndBlock2(_, label, flags)
  F.flags = F.flags | ((flags or 0) ~= 0 and 1 or 0)
  F.depth = F.depth - 1
  if F.depth > 0 then return end
  if F.notified or (F.flags ~= 0 and state_text() ~= F.saved_text) then point(label, F.saved) end
  F.saved = nil
end

-- A change that notifies the undo system: inside a block it makes the block's point, outside one
-- it makes a point named label at once (or none when label is nil).
local function notify(label, before)
  if F.depth > 0 then F.notified = true elseif label then point(label, before) end
end
function R.Undo_CanUndo2() return F.undo[#F.undo] and F.undo[#F.undo].label or nil end
function R.Undo_CanRedo2() return F.redo[#F.redo] and F.redo[#F.redo].label or nil end
local function swap(from, to)
  local entry = table.remove(from)
  to[#to + 1] = { label = entry.label, state = { tracks = F.tracks, master = F.master } }
  F.tracks, F.master = entry.state.tracks, entry.state.master
  touch()
  return 1
end
function R.Undo_DoUndo2() return swap(F.undo, F.redo) end
function R.Undo_DoRedo2() return swap(F.redo, F.undo) end
function R.PreventUIRefresh() end
function R.UpdateArrange() end
function R.TrackList_AdjustWindows() end

function R.GetMasterTrack() return F.master end
function R.CountTracks() return #F.tracks end
function R.GetTrack(_, i) return F.tracks[i + 1] end
function R.GetTrackGUID(tr) return tr.guid end
function R.GetTrackDepth(tr) return tr.depth end
function R.GetSetMediaTrackInfo_String(tr, key, value, set)
  if key:sub(1, 6) == 'P_EXT:' then
    tr.ext = tr.ext or {}
    if set then tr.ext[key] = value touch() end
    return true, tr.ext[key] or ''
  end
  if set then tr.name = value touch() end
  return true, tr.name
end
function R.GetMediaTrackInfo_Value(tr, key)
  if key == 'IP_TRACKNUMBER' then
    if tr == F.master then return -1 end
    for i, t in ipairs(F.tracks) do if t == tr then return i end end
  end
  return tr.vals[key]
end
function R.SetMediaTrackInfo_Value(tr, key, value) tr.vals[key] = value touch() return true end

-- Render: the fake writes no files, it only remembers who was soloed at that moment.
function R.GetSetProjectInfo_String(_, key, value, set)
  if set then F.proj_str[key] = value end
  return true, F.proj_str[key] or ''
end
function R.CountSelectedTracks() return 0 end
function R.SetTrackSelected() end
function R.SetOnlyTrackSelected() end
function R.CountMediaItems() return #F.items end
function R.GetMediaItem(_, i) return F.items[i + 1] end
function R.GetActiveTake(item) return item end
function R.GetMediaItemTake_Source(take) return take end
function R.GetMediaSourceType(src) return src.midi and 'MIDI' or 'WAVE' end
function R.GetMediaSourceSampleRate(src) return src.midi and 0 or src.rate end
function R.GetMediaSourceLength() return 10 end
function R.GetMediaSourceFileName() return '' end
-- Each render notes who was soloed (renders) and what each track sounded like (heard): its active
-- plugins, none while the track's FX are bypassed, and the render's sample rate.
function R.Main_OnCommand(id)
  if id ~= 42230 then return end
  local solo, heard = {}, { srate = F.proj.RENDER_SRATE }
  for _, t in ipairs(F.tracks) do
    if t.vals.I_SOLO ~= 0 then solo[#solo + 1] = t.name end
    local on = {}
    for _, plugin in ipairs(t.fx) do
      if t.vals.I_FXEN ~= 0 and plugin.enabled then on[#on + 1] = plugin.name end
    end
    heard[t.name] = table.concat(on, ', ')
  end
  F.renders[#F.renders + 1] = table.concat(solo, ',')
  F.heard[#F.heard + 1] = heard
end

function R.GetTrackNumSends() return 0 end
-- Plugin parameter envelopes: tr.envs = { { fx = 0, p = 1, name = '…' }, … }.
function R.CountTrackEnvelopes(tr) return tr.envs and #tr.envs or 0 end
function R.GetTrackEnvelope(tr, i) tr.envs[i + 1].tr = tr return tr.envs[i + 1] end
function R.GetEnvelopeName(env) return true, env.name end
function R.GetSetEnvelopeInfo_String(env, key) return true, key == 'ACTIVE' and (env.active == false and '0' or '1') or '' end
function R.CountEnvelopePoints() return 2 end
function R.CountAutomationItems() return 0 end
function R.Envelope_GetParentTrack(env) return env.tr, env.fx, env.p end
function R.CountTrackMediaItems(tr) return tr.items and #tr.items or 0 end
function R.GetTrackMediaItem(tr, i) return tr.items[i + 1] end
function R.GetMediaItemInfo_Value(item, key) return item[key] end
function R.TrackFX_GetRecCount() return 0 end
function R.Audio_IsRunning() return F.audio end
function R.Audio_Init() F.audio = 1 F.audio_log[#F.audio_log + 1] = 'init' end
function R.Audio_Quit() F.audio = 0 F.audio_log[#F.audio_log + 1] = 'quit' end

function R.TrackFX_GetCount(tr) return #tr.fx end
-- A plugin the user renamed shows the new name in the chain; fx_name keeps its own (renamed_name).
function R.TrackFX_GetFXName(tr, i)
  local plugin = tr.fx[i + 1]
  return true, plugin.renamed or plugin.name
end
function R.TrackFX_GetPreset() return false, '' end
function R.TrackFX_GetFXGUID(tr, i) return tr.fx[i + 1].guid end
function R.TrackFX_GetEnabled(tr, i) return tr.fx[i + 1].enabled end
function R.TrackFX_GetOffline(tr, i) return tr.fx[i + 1].offline end
function R.TrackFX_SetEnabled(tr, i, on)
  local before = snapshot()
  tr.fx[i + 1].enabled = on
  touch()
  notify('FX bypass toggle: ' .. tr.name, before)
end
function R.TrackFX_GetNumParams(tr, i) return #tr.fx[i + 1].params end
function R.TrackFX_GetParamName(tr, i, p) return true, tr.fx[i + 1].params[p + 1].name end
function R.TrackFX_GetParam(tr, i, p) return tr.fx[i + 1].params[p + 1].norm, 0, 1 end
function R.TrackFX_GetParamNormalized(tr, i, p) return tr.fx[i + 1].params[p + 1].norm end
function R.TrackFX_GetFormattedParamValue(tr, i, p)
  local param = tr.fx[i + 1].params[p + 1]
  return true, param.fmt(param.norm)
end
function R.TrackFX_FormatParamValueNormalized(tr, i, p, v)
  return true, tr.fx[i + 1].params[p + 1].fmt(v)
end
-- The project changes when the plugin state changes: for a "lazy" plugin, not at the moment of writing.
local function set_param(tr, i, p, v)
  local plugin = tr.fx[i + 1]
  plugin.params[p + 1].norm = v
  if not plugin.lazy then touch() end
  return true
end
function R.TrackFX_SetParamNormalized(tr, i, p, v) return set_param(tr, i, p, v) end
function R.TrackFX_SetParam(tr, i, p, v) return set_param(tr, i, p, v) end
-- instantiate: -1 is the end of the chain, -1000 - i is position i (from zero).
function R.TrackFX_AddByName(tr, name, _, instantiate)
  if name:find('Missing') then return -1 end
  local at = instantiate and instantiate <= -1000 and math.min(-1000 - instantiate, #tr.fx) or #tr.fx
  local before = snapshot()
  table.insert(tr.fx, at + 1, installed(name))
  touch()
  notify('Add FX: ' .. tr.name, before)
  return at
end
function R.TrackFX_SetNamedConfigParm(tr, i, key, value)
  if key ~= 'renamed_name' then return false end
  tr.fx[i + 1].renamed = value ~= '' and value or nil
  touch()
  return true
end
function R.TrackFX_GetNamedConfigParm(tr, i, key)
  local plugin = tr.fx[i + 1]
  if key == 'fx_name' then return true, plugin.name end
  -- A JS ident is its path under Effects/; on Windows it is taken to come with \ (to verify live).
  if key == 'fx_ident' and plugin.name:find('^JS: ') then
    local ident = plugin.name:gsub('^JS: ', '')
    return true, F.os:find('^Win') and (ident:gsub('/', '\\')) or ident
  end
  if key == 'fx_ident' then return true, '/Plug-Ins/' .. plugin.name:gsub('^%w+: ', '') .. '.vst<1' end
  if key == 'vst_chunk' and plugin.lazy then
    -- While audio runs, each block of it moves the parameters into the state.
    if F.audio == 1 and not plugin.deaf and plugin.saved ~= live_state(plugin) then
      plugin.saved = live_state(plugin)
      touch()
    end
    return true, plugin.saved
  end
  return false, ''
end
function R.InsertTrackAtIndex(i) table.insert(F.tracks, i + 1, track('')) touch() notify() end
function R.GetParentTrack(tr)
  local open = {}
  for _, t in ipairs(F.tracks) do
    if t == tr then return open[#open] end
    local depth = t.vals.I_FOLDERDEPTH
    if depth == 1 then open[#open + 1] = t end
    for _ = 1, -math.min(depth, 0) do open[#open] = nil end
  end
end
function R.GetTrackColor(tr) return tr.color or 0 end
function R.SetTrackColor(tr, c) tr.color = c touch() end
function R.DeleteTrack(tr)
  for i, t in ipairs(F.tracks) do if t == tr then table.remove(F.tracks, i) end end
  touch()
  notify()
end
function R.TrackFX_Delete(tr, i) table.remove(tr.fx, i + 1) touch() notify() return true end

function R.GetTrackStateChunk(tr)
  local lines = { '<TRACK ' .. tr.guid, 'NAME ' .. tr.name }
  for _, key in ipairs({ 'D_VOL', 'D_PAN', 'B_MUTE' }) do lines[#lines + 1] = key .. ' ' .. tr.vals[key] end
  for _, plugin in ipairs(tr.fx) do
    lines[#lines + 1] = 'FX ' .. plugin.name .. ' ' .. tostring(plugin.enabled)
    if plugin.lazy then
      lines[#lines + 1] = '  ' .. plugin.saved
    else
      for _, param in ipairs(plugin.params) do lines[#lines + 1] = string.format('  %s %.17g', param.name, param.norm) end
    end
  end
  lines[#lines + 1] = '>'
  return true, table.concat(lines, '\n')
end
-- Takes back what GetTrackStateChunk writes of the track itself: name, volume, pan, mute. Plugins stay as they are.
function R.SetTrackStateChunk(tr, chunk)
  tr.name = chunk:match('\nNAME ([^\n]*)') or tr.name
  for _, key in ipairs({ 'D_VOL', 'D_PAN', 'B_MUTE' }) do
    local value = tonumber(chunk:match('\n' .. key .. ' ([^\n]*)') or '')
    if value then tr.vals[key] = value end
  end
  touch()
  return true
end

R._fake = F
return R
