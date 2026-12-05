-- reamix: functions over the REAPER project, available to requests as the rx table.
-- Numbering: tracks and plugins from 1 (as in the UI), 0 or 'master' is the master;
-- plugin parameters from 0 (as in the REAPER API).

local json, root, host = ...
local r = reaper
local A = json.array
-- The folder lib.lua was loaded from: import.lua lies next to it.
local dir = debug.getinfo(1, 'S').source:gsub('^@', ''):match('^(.*)[/\\]') or '.'
-- REAPER on Windows: GetOS() is "Win64" or "Win32" there ("macOS-arm64" or "OSX64" on a Mac). Paths take \
-- as well as / and may start with a drive letter.
local WINDOWS = r.GetOS():find('^[Ww]in') ~= nil

-- A name added to a path with the separator the path already uses: \ for a Windows path written with \
-- only, / otherwise (always on macOS, where every absolute path has a /).
local function join(base, name)
  local sep = base:find('\\', 1, true) and not base:find('/', 1, true) and '\\' or '/'
  return base .. sep .. name
end

local rx = {}

-- Whether two paths name the same file: letter case does not matter (the default on macOS and Windows),
-- and on Windows \ and / are the same separator.
function rx.same_path(a, b)
  a, b = a:lower(), b:lower()
  if WINDOWS then a, b = (a:gsub('\\', '/')), (b:gsub('\\', '/')) end
  return a == b
end

-- What a request has to tell the caller besides the result: the bridge puts it in the response.
rx.warnings = A {}
local function warn(msg) rx.warnings[#rx.warnings + 1] = msg end

-- An expected error (track not found, plugin not added): the bridge shows it without a traceback.
local Failure = { __tostring = function(e) return e.reamix end }
local function fail(msg) error(setmetatable({ reamix = msg }, Failure), 0) end

local function db_to_gain(db) return 10 ^ (db / 20) end

local function contains(haystack, needle)
  return haystack:lower():find(needle:lower(), 1, true) ~= nil
end

local function trim(s) return (s:gsub('^%s+', ''):gsub('%s+$', '')) end

-- One candidate from a list by a string reference: exact name first, then substring. Spaces at the
-- edges do not count: Waves writes its switch texts with a trailing one ("Off ").
local function pick(items, ref, what)
  local exact, partial = {}, {}
  for _, it in ipairs(items) do
    if it.name == ref or trim(it.name) == trim(ref) then exact[#exact + 1] = it
    elseif contains(it.name, ref) then partial[#partial + 1] = it end
  end
  local found = #exact > 0 and exact or partial
  if #found == 1 then return found[1] end
  if #found == 0 then
    -- A short list is easier to show than to make the caller ask for it separately.
    local have = {}
    for i = 1, math.min(#items, 12) do have[i] = items[i].name end
    local hint = (#items > 0 and #items <= 12) and (' (available: ' .. table.concat(have, ', ') .. ')') or ''
    fail(what .. ' not found: ' .. ref .. hint)
  end
  -- Plugins can have hundreds of similar parameters: the whole list is useless in an error.
  local names, limit = {}, 8
  for i = 1, math.min(#found, limit) do names[i] = found[i].label end
  local rest = #found > limit and (' and ' .. (#found - limit) .. ' more') or ''
  fail(what .. ' "' .. ref .. '" is ambiguous: ' .. table.concat(names, ', ') .. rest)
end

-- ── Project ───────────────────────────────────────────────────────────────

local function project_srate()
  local srate = r.GetSetProjectInfo(0, 'PROJECT_SRATE', 0, false)
  if r.GetSetProjectInfo(0, 'PROJECT_SRATE_USE', 0, false) == 0 then
    local ok, device = r.GetAudioDeviceInfo('SRATE')
    if ok then srate = tonumber(device) or srate end
  end
  return srate
end

function rx.project()
  local _, path = r.EnumProjects(-1)
  local bpm, beats = r.GetProjectTimeSignature2(0)
  return {
    path = path or '',
    bpm = bpm,
    beats = beats,
    srate = project_srate(),
    length = r.GetProjectLength(0),
    dirty = r.IsProjectDirty(0) == 1,
    rev = r.GetProjectStateChangeCount(0),
    tempo_markers = r.CountTempoTimeSigMarkers(0),
  }
end

function rx.markers()
  local out = A {}
  local _, n_markers, n_regions = r.CountProjectMarkers(0)
  for i = 0, n_markers + n_regions - 1 do
    local _, is_region, pos, rgn_end, name, number = r.EnumProjectMarkers3(0, i)
    out[#out + 1] = {
      n = number, region = is_region, pos = pos,
      ['end'] = is_region and rgn_end or nil, name = name,
    }
  end
  return out
end

-- Project grid lines in the range t0..t1. step is the step in quarter notes; the grid starts
-- at each bar, like REAPER's ruler. For each line: time, step number from the bar start,
-- and beat length in quarter notes (4 / time signature denominator).
function rx.grid(t0, t1, step)
  local t, k, beat = A {}, A {}, A {}
  local _, measure = r.TimeMap2_timeToBeats(0, t0)
  while true do
    local start, qn0, qn1, _, denom = r.TimeMap_GetMeasureInfo(0, measure)
    if start >= t1 or qn1 <= qn0 then break end
    local i = 0
    while qn0 + i * step < qn1 - 1e-9 do
      local at = r.TimeMap2_QNToTime(0, qn0 + i * step)
      if at >= t0 - 1e-9 and at < t1 then
        t[#t + 1], k[#k + 1], beat[#beat + 1] = at, i, 4 / denom
      end
      i = i + 1
    end
    measure = measure + 1
  end
  return { t = t, k = k, beat = beat }
end

-- ── Tracks ────────────────────────────────────────────────────────────────

local function track_name(tr)
  local _, name = r.GetSetMediaTrackInfo_String(tr, 'P_NAME', '', false)
  return name
end

local function track_number(tr)
  local n = r.GetMediaTrackInfo_Value(tr, 'IP_TRACKNUMBER')
  return n == -1 and 0 or math.floor(n)
end

function rx.track(ref)
  if type(ref) ~= 'number' and type(ref) ~= 'string' then return ref end
  if ref == 0 or ref == 'master' then return r.GetMasterTrack(0) end
  if type(ref) == 'number' then
    return r.GetTrack(0, ref - 1) or fail('no track #' .. ref)
  end
  local items = {}
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    if r.GetTrackGUID(tr) == ref then return tr end
    local name = track_name(tr)
    items[#items + 1] = { name = name, label = (i + 1) .. ' ' .. name, tr = tr }
  end
  return pick(items, ref, 'track').tr
end

local function fx_list(tr)
  local out = A {}
  for i = 0, r.TrackFX_GetCount(tr) - 1 do
    local _, name = r.TrackFX_GetFXName(tr, i, '')
    local _, preset = r.TrackFX_GetPreset(tr, i, '')
    out[#out + 1] = {
      i = i + 1,
      name = name,
      guid = r.TrackFX_GetFXGUID(tr, i),
      enabled = r.TrackFX_GetEnabled(tr, i),
      offline = r.TrackFX_GetOffline(tr, i),
      params = r.TrackFX_GetNumParams(tr, i),
      preset = preset ~= '' and preset or nil,
    }
  end
  return out
end

local function send_list(tr)
  local out = A {}
  for i = 0, r.GetTrackNumSends(tr, 0) - 1 do
    local function get(key) return r.GetTrackSendInfo_Value(tr, 0, i, key) end
    local send = {
      i = i + 1, vol = get('D_VOL'), pan = get('D_PAN'),
      mute = get('B_MUTE') == 1, mode = math.floor(get('I_SENDMODE')),
      dst_chan = math.floor(get('I_DSTCHAN')),
    }
    -- The pointer to the receiving track is not available in every build; the fallback is the name.
    local ok, dest = pcall(function()
      local ptr = r.GetTrackSendInfo_Value(tr, 0, i, 'P_DESTTRACK')
      if r.ValidatePtr2(0, ptr, 'MediaTrack*') then return { track_number(ptr), r.GetTrackGUID(ptr) } end
    end)
    if ok and dest then send.dest, send.dest_guid = dest[1], dest[2] end
    local _, name = r.GetTrackSendName(tr, i, '')
    send.dest_name = name
    out[#out + 1] = send
  end
  return out
end

local function envelope_list(tr)
  local out = A {}
  for i = 0, r.CountTrackEnvelopes(tr) - 1 do
    local env = r.GetTrackEnvelope(tr, i)
    local _, name = r.GetEnvelopeName(env, '')
    local _, active = r.GetSetEnvelopeInfo_String(env, 'ACTIVE', '', false)
    out[#out + 1] = {
      name = name,
      points = r.CountEnvelopePoints(env),
      auto_items = r.CountAutomationItems(env),
      active = active == '1',
    }
  end
  return out
end

-- Track playback offset in ms: plus means it sounds later. This is "Media playback offset"
-- in the track's routing window; items stay in place.
local function play_offset(tr)
  local flag = math.floor(r.GetMediaTrackInfo_Value(tr, 'I_PLAY_OFFSET_FLAG'))
  if flag & 1 == 1 then return 0 end
  local value = r.GetMediaTrackInfo_Value(tr, 'D_PLAY_OFFSET')
  return flag & 2 == 2 and value / project_srate() * 1000 or value * 1000
end

local function track_info(tr)
  local function get(key) return r.GetMediaTrackInfo_Value(tr, key) end
  local n_items = r.CountTrackMediaItems(tr)
  local first, last
  for i = 0, n_items - 1 do
    local item = r.GetTrackMediaItem(tr, i)
    local pos = r.GetMediaItemInfo_Value(item, 'D_POSITION')
    local stop = pos + r.GetMediaItemInfo_Value(item, 'D_LENGTH')
    if not first or pos < first then first = pos end
    if not last or stop > last then last = stop end
  end
  return {
    n = track_number(tr),
    guid = r.GetTrackGUID(tr),
    name = track_name(tr),
    depth = r.GetTrackDepth(tr),
    folder = get('I_FOLDERDEPTH') == 1,
    vol = get('D_VOL'),
    pan = get('D_PAN'),
    width = get('D_WIDTH'),
    mute = get('B_MUTE') == 1,
    solo = get('I_SOLO') ~= 0,
    phase = get('B_PHASE') == 1,
    offset_ms = play_offset(tr),
    main_send = get('B_MAINSEND') == 1,
    channels = math.floor(get('I_NCHAN')),
    automode = math.floor(get('I_AUTOMODE')),
    fx = fx_list(tr),
    input_fx = r.TrackFX_GetRecCount(tr),
    sends = send_list(tr),
    receives = r.GetTrackNumSends(tr, -1),
    hw_outs = r.GetTrackNumSends(tr, 1),
    envelopes = envelope_list(tr),
    items = n_items,
    items_start = first,
    items_end = last,
  }
end

function rx.track_info(ref) return track_info(rx.track(ref)) end

-- A temporary track is marked with this key; the value is its creation time (time_precise).
local TEMP = 'P_EXT:reamix_temp'

-- A temporary track (rx.fx_defaults; an undo can bring one back) is nobody's: the skeleton and
-- the snapshots leave it out, so it never shows as a change.
local function is_temp(tr)
  local _, born = r.GetSetMediaTrackInfo_String(tr, TEMP, '', false)
  return born ~= ''
end

-- Project skeleton: everything needed to understand how the mix is built.
function rx.skeleton()
  local tracks = A {}
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    if not is_temp(tr) then tracks[#tracks + 1] = track_info(tr) end
  end
  return {
    project = rx.project(),
    master = track_info(r.GetMasterTrack(0)),
    tracks = tracks,
    markers = rx.markers(),
  }
end

function rx.track_set(ref, props)
  local tr = rx.track(ref)
  local function set(key, v) r.SetMediaTrackInfo_Value(tr, key, v) end
  for k, v in pairs(props) do
    if k == 'vol_db' then set('D_VOL', db_to_gain(v))
    elseif k == 'vol' then set('D_VOL', v)
    elseif k == 'pan' then set('D_PAN', v)
    elseif k == 'width' then set('D_WIDTH', v)
    elseif k == 'mute' then set('B_MUTE', v and 1 or 0)
    elseif k == 'solo' then set('I_SOLO', v and 1 or 0)
    elseif k == 'phase' then set('B_PHASE', v and 1 or 0)
    elseif k == 'offset_ms' then
      if v ~= 0 and r.CountTrackMediaItems(tr) == 0 then
        fail('the offset moves the items of the track itself, and "' .. track_name(tr) .. '" has none: for a folder, set it on its tracks')
      end
      -- Zero turns the offset off, as on a new track.
      set('I_PLAY_OFFSET_FLAG', v == 0 and 1 or 0)
      set('D_PLAY_OFFSET', v / 1000)
    elseif k == 'name' then r.GetSetMediaTrackInfo_String(tr, 'P_NAME', v, true)
    else fail('unknown track property: ' .. tostring(k)) end
  end
  return track_info(tr)
end

-- ── Plugins ───────────────────────────────────────────────────────────────

-- Plugin index in the REAPER API (from 0) by number (from 1) or part of the name.
function rx.fx(track, ref)
  local tr = rx.track(track)
  if type(ref) == 'number' then
    if ref < 1 or ref > r.TrackFX_GetCount(tr) then fail('no plugin #' .. ref) end
    return tr, ref - 1
  end
  local items = {}
  for _, fx in ipairs(fx_list(tr)) do
    items[#items + 1] = { name = fx.name, label = fx.i .. ' ' .. fx.name, i = fx.i - 1 }
  end
  return tr, pick(items, ref, 'plugin').i
end

local function param_name(tr, fx, p)
  local _, name = r.TrackFX_GetParamName(tr, fx, p, '')
  return name
end

local function param_fmt(tr, fx, p)
  local _, text = r.TrackFX_GetFormattedParamValue(tr, fx, p, '')
  return text
end

local function param_info(tr, fx, p)
  local raw, min, max = r.TrackFX_GetParam(tr, fx, p)
  return {
    p = p, name = param_name(tr, fx, p), fmt = param_fmt(tr, fx, p),
    norm = r.TrackFX_GetParamNormalized(tr, fx, p), raw = raw, min = min, max = max,
  }
end

function rx.param(tr, fx, ref)
  local count = r.TrackFX_GetNumParams(tr, fx)
  if type(ref) == 'number' then
    if ref < 0 or ref >= count then fail('no parameter #' .. ref) end
    return ref
  end
  local items = {}
  for p = 0, count - 1 do
    local name = param_name(tr, fx, p)
    items[#items + 1] = { name = name, label = p .. ' ' .. name, p = p }
  end
  return pick(items, ref, 'parameter').p
end

-- Plugin parameters; match keeps only those whose name contains the substring.
function rx.fx_params(track, fxref, match)
  local tr, fx = rx.fx(track, fxref)
  local _, name = r.TrackFX_GetFXName(tr, fx, '')
  local params = A {}
  for p = 0, r.TrackFX_GetNumParams(tr, fx) - 1 do
    if not match or contains(param_name(tr, fx, p), match) then
      params[#params + 1] = param_info(tr, fx, p)
    end
  end
  local _, ident = r.TrackFX_GetNamedConfigParm(tr, fx, 'fx_ident')
  -- name is what the chain shows, a user's rename included; fx_name is the plugin's own name (its card).
  local _, fx_name = r.TrackFX_GetNamedConfigParm(tr, fx, 'fx_name')
  return { fx = fx + 1, name = name, fx_name = fx_name, ident = ident, total = r.TrackFX_GetNumParams(tr, fx), params = params }
end

local SCRATCH = 'reamix: scratch'
-- Label written by older versions: an undo point with it is a scratch action too.
local LEGACY_SCRATCH = 'reamix: служебное действие'

local function is_scratch(label)
  return label == SCRATCH or label == LEGACY_SCRATCH
end

local function is_edit(label)
  return label ~= nil and label:find('^reamix: ') ~= nil and not is_scratch(label)
end

-- The edit currently heard in the "before" state (reamix ab): it sits in redo.
-- Any new history entry would destroy it, so edits are blocked meanwhile.
function rx.preview()
  local label = r.GetExtState('reamix', 'preview')
  if label == '' then return nil end
  if r.Undo_CanRedo2(0) ~= label then
    r.SetExtState('reamix', 'preview', '', false)
    return nil
  end
  return label
end

function rx.ensure_no_preview()
  local label = rx.preview()
  if label then
    fail('"before" is on for "' .. label .. '": first reamix ab after (keep the edit) or reamix undo (undo it)')
  end
end

-- A key on the master track that nothing reads: changing it is a change nobody sees (rx.drop_last).
local MARK = 'P_EXT:reamix_mark'

-- Takes the undo point on top of the history away, so that neither undo nor redo can bring back
-- the state it holds. REAPER cannot delete a history entry: undoing moves it to redo, where
-- Cmd+Shift+Z would replay it, and only a new undo point clears redo. So a point is made from a
-- change nobody sees, the key on the master track, and undone in turn: redo then holds only that
-- key. Whatever the user had in redo is gone either way: the point being dropped already cleared it.
function rx.drop_last()
  r.Undo_DoUndo2(0)
  r.Undo_BeginBlock2(0)
  r.GetSetMediaTrackInfo_String(r.GetMasterTrack(0), MARK, string.format('%.6f', r.time_precise()), true)
  r.Undo_EndBlock2(0, SCRATCH, -1)
  if r.Undo_CanUndo2(0) == SCRATCH then r.Undo_DoUndo2(0) end
end

-- Runs fn(set) and leaves no trace of it, in the project or in the undo history, the user's redo
-- included: for scratch actions, which must not get between edits (reamix undo would undo the wrong
-- thing) or into redo (Cmd+Shift+Z would bring the scratch state back).
-- set(track, key, value) changes a track property (SetMediaTrackInfo_Value: mute, I_FXEN, ...) until
-- fn returns; rx.scratch puts the old values back, even when fn fails. Anything else fn changes it
-- puts back itself before it returns.
-- The block is closed with flags 0: then REAPER makes an undo point only from changes that notify the
-- undo system, and track properties, render settings and track selection do not (live, REAPER 7.84).
-- A plugin bypassed, a parameter written, a plugin or track added or deleted do, even when put back:
-- such a point is dropped (rx.drop_last), and the user's redo is lost with it.
function rx.scratch(fn)
  rx.ensure_no_preview()
  local undo, redo, rev = r.Undo_CanUndo2(0), r.Undo_CanRedo2(0), r.GetProjectStateChangeCount(0)
  local saved = {}
  local function set(track, key, value)
    local tr = rx.track(track)
    saved[#saved + 1] = { tr, key, r.GetMediaTrackInfo_Value(tr, key) }
    r.SetMediaTrackInfo_Value(tr, key, value)
  end
  r.Undo_BeginBlock2(0)
  r.PreventUIRefresh(1)
  local ok, res = pcall(fn, set)
  for i = #saved, 1, -1 do r.SetMediaTrackInfo_Value(table.unpack(saved[i])) end
  r.PreventUIRefresh(-1)
  r.Undo_EndBlock2(0, SCRATCH, 0)
  -- A point made here has this label, clears redo, and comes from a change that moved the change counter
  -- (silent changes do not move it). An older scratch entry on top is dropped too: it is no edit.
  local top = r.Undo_CanUndo2(0)
  if top == SCRATCH and (undo ~= SCRATCH or r.Undo_CanRedo2(0) ~= redo or r.GetProjectStateChangeCount(0) ~= rev) then
    rx.drop_last()
  end
  if not ok then error(res, 0) end
  return res
end


-- Plugin parameter defaults: the API does not expose them, so a clean instance of the same
-- plugin is created on a temporary track. The next request removes the track
-- (rx.temp_cleanup): a plugin deleted in the same call that created it can crash REAPER —
-- Hammer Mk2 ran its deferred handler after the instance was already gone.
-- Adding a plugin always makes an undo point (live, REAPER 7.84), so the block has a label of its
-- own, and the cleanup drops it (rx.drop_last). An instance made from a plugin block without state
-- (SetTrackStateChunk makes no point) is not the same: ReaEQ comes up with no bands, and the
-- user's default preset, which TrackFX_AddByName applies, is skipped.
function rx.fx_defaults(track, fxref)
  local tr, fx = rx.fx(track, fxref)
  local _, name = r.TrackFX_GetNamedConfigParm(tr, fx, 'fx_name')
  local _, ident = r.TrackFX_GetNamedConfigParm(tr, fx, 'fx_ident')
  local add = name:gsub('^(%w-)i?: ', '%1:')
  rx.ensure_no_preview()
  r.Undo_BeginBlock2(0)
  r.PreventUIRefresh(1)
  local created = false
  local ok, res = pcall(function()
    local n = r.CountTracks(0)
    r.InsertTrackAtIndex(n, false)
    local tmp = r.GetTrack(0, n)
    r.GetSetMediaTrackInfo_String(tmp, 'P_NAME', 'reamix temp', true)
    r.GetSetMediaTrackInfo_String(tmp, TEMP, tostring(r.time_precise()), true)
    local i = r.TrackFX_AddByName(tmp, add, false, -1)
    if i < 0 then fail('could not create a clean instance: ' .. add) end
    created = true
    local out = A {}
    for p = 0, r.TrackFX_GetNumParams(tmp, i) - 1 do out[#out + 1] = r.TrackFX_GetParamNormalized(tmp, i, p) end
    return out
  end)
  r.PreventUIRefresh(-1)
  r.Undo_EndBlock2(0, SCRATCH, 0)
  -- The instance was not created: the empty track can be removed right away.
  if not created then rx.temp_cleanup() end
  if not ok then error(res, 0) end
  return { ident = ident, name = name, norms = res }
end

-- Removes temporary tracks older than min_age seconds (all by default). If their undo block
-- is still at the top of the history, it is dropped (rx.drop_last) and no trace stays in the
-- history; otherwise the track is deleted directly: outside an undo block, DeleteTrack makes no
-- undo point (live, REAPER 7.84). Returns how many tracks were removed.
function rx.temp_cleanup(min_age)
  local now, found = r.time_precise(), {}
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    local _, born = r.GetSetMediaTrackInfo_String(tr, TEMP, '', false)
    if born ~= '' and now - (tonumber(born) or 0) >= (min_age or 0) then found[#found + 1] = tr end
  end
  if #found == 0 then return 0 end
  -- An undo can bring a temporary track back: REAPER restores the whole project as the scratch point
  -- under the undone edit saved it. Dropping that point would clear redo, and the edit could not be
  -- brought back (the redo button, Cmd+Shift+Z): while redo holds something, the track is deleted directly.
  local redo = r.Undo_CanRedo2(0)
  if is_scratch(r.Undo_CanUndo2(0)) and (redo == nil or is_scratch(redo)) then rx.drop_last() end
  -- After the undo the track pointers are invalid: look up what is left again.
  for i = r.CountTracks(0) - 1, 0, -1 do
    local tr = r.GetTrack(0, i)
    local _, born = r.GetSetMediaTrackInfo_String(tr, TEMP, '', false)
    if born ~= '' and now - (tonumber(born) or 0) >= (min_age or 0) then r.DeleteTrack(tr) end
  end
  return #found
end

-- How many times a display unit is larger than the base unit: "ms" is 1/1000, "kHz" and "KCS" 1000.
local function unit_factor(unit)
  if unit == 'ms' then return 1 / 1000 end
  if unit:sub(1, 1) == 'k' then return 1000 end
  return 1
end

-- Number from the text a plugin displays: "1.2 kHz" → 1200,
-- "30 ms" → 0.03, "-inf dB" → -inf. Not a number ("Off") → nil. Second value is the unit.
local function parse_number(text)
  if type(text) == 'number' then return text, '' end
  local s = text:lower()
  if s:match('^%s*%-%s*inf') then return -math.huge, '' end
  if s:match('^%s*%+?%s*inf') then return math.huge, '' end
  local num, unit = s:match('^%s*([%-+]?%d*%.?%d+)%s*([%a%%]*)')
  local n = tonumber(num)
  if not n then return nil end
  return n * unit_factor(unit), unit
end

-- How the plugin would display x (0..1). Asks without touching the parameter; if the plugin
-- can't do that, sets it and reads it back (then the caller puts the parameter back).
local function text_at(tr, fx, p, x)
  local ok, text = r.TrackFX_FormatParamValueNormalized(tr, fx, p, x, '')
  if ok and text ~= '' then return text end
  r.TrackFX_SetParamNormalized(tr, fx, p, x)
  return param_fmt(tr, fx, p)
end

-- Plugins apply written values in the audio stream, and in the background REAPER keeps the
-- audio device closed: then it is opened. A new bridge closes it at the end of the request
-- (rx.release), an old one right after the write.
local audio_opened = false

local function open_audio()
  if r.Audio_IsRunning() ~= 0 then return false end
  r.Audio_Init()
  audio_opened = true
  return true
end

function rx.release()
  if audio_opened then r.Audio_Quit() end
  audio_opened = false
end

-- Plugin state as the project and the undo point will save it. AU does not expose it
-- separately, so the whole track chunk is taken. nil means there is nothing to wait for: for JS
-- the state is the parameter values.
local function fx_state(tr, fx)
  for _, key in ipairs({ 'vst_chunk', 'clap_chunk' }) do
    local ok, chunk = r.TrackFX_GetNamedConfigParm(tr, fx, key)
    if ok and chunk ~= '' then return chunk end
  end
  local _, kind = r.TrackFX_GetNamedConfigParm(tr, fx, 'fx_type')
  if kind:find('^AU') then
    local _, chunk = r.GetTrackStateChunk(tr, '', false)
    return chunk
  end
end

local SETTLE = 0.25  -- s: an audio block is up to 85 ms with a 4096 buffer
local stuck = {}     -- plugins whose state did not follow a parameter: don't wait for them twice

-- Waits until a written parameter reaches the plugin state; state is that state before the write.
-- Waves (VST3) shows the new value at once but moves it into its state with the next audio
-- block. Without waiting, the undo block closes with the old state: there is no undo point,
-- the "after" snapshot is empty, and the change sticks to the next edit.
local function settle(tr, fx, p, state)
  if state == nil or fx_state(tr, fx) ~= state then return end
  local guid = r.TrackFX_GetFXGUID(tr, fx)
  if stuck[guid] then return end
  open_audio()
  local deadline = r.time_precise() + SETTLE
  repeat until fx_state(tr, fx) ~= state or r.time_precise() > deadline
  if fx_state(tr, fx) == state then
    stuck[guid] = true
    local _, name = r.TrackFX_GetFXName(tr, fx, '')
    warn('"' .. name .. '": parameter "' .. param_name(tr, fx, p) .. '" was written but did not reach the saved plugin state '
      .. '(shared between instances or not saved?) — undo, snapshots and the saved project '
      .. 'may not see it; check with a render whether it affected the sound')
  end
end

-- Sets the value and makes sure the plugin accepted it and carried it into its state.
-- CLAP plugins apply changes in the audio stream: with a delay, and with the audio
-- device closed, never.
local function set_norm(tr, fx, p, x)
  local before = r.TrackFX_GetParamNormalized(tr, fx, p)
  local state = fx_state(tr, fx)
  r.TrackFX_SetParamNormalized(tr, fx, p, x)
  local function applied()
    if r.TrackFX_GetParamNormalized(tr, fx, p) ~= before then return true end
    -- The value did not move: that is fine only if there was nothing to change.
    local ok_a, a = r.TrackFX_FormatParamValueNormalized(tr, fx, p, x, '')
    local ok_b, b = r.TrackFX_FormatParamValueNormalized(tr, fx, p, before, '')
    return not ok_a or not ok_b or a == b
  end
  if not applied() then
    open_audio()
    local deadline = r.time_precise() + 0.5
    repeat r.TrackFX_SetParamNormalized(tr, fx, p, x) until applied() or r.time_precise() > deadline
  end
  if r.TrackFX_GetParamNormalized(tr, fx, p) ~= before then settle(tr, fx, p, state) end
  if not (host and host.releases) then rx.release() end
  if not applied() then fail('the plugin did not accept the value of parameter "' .. param_name(tr, fx, p) .. '"') end
end

-- Finds the normalized value at which the plugin displays target.
-- The general way for third-party plugins: only the plugin itself knows the parameter's scale.
local function seek(tr, fx, p, target)
  local before = r.TrackFX_GetParamNormalized(tr, fx, p)
  local function at(x) return (parse_number(text_at(tr, fx, p, x))) end
  local function give_up(msg)
    r.TrackFX_SetParamNormalized(tr, fx, p, before)
    fail(msg)
  end
  local want, unit = parse_number(target)
  if not want then fail('target is not a number: ' .. tostring(target)) end
  local x_lo, x_hi = 0, 1
  local t_lo, t_hi = text_at(tr, fx, p, 0), text_at(tr, fx, p, 1)
  local v_lo, u_lo = parse_number(t_lo)
  local v_hi, u_hi = parse_number(t_hi)
  -- A scale may end in words ("Off" before 1…7, "Min" and "Max" around 1…99): the numbers lie
  -- between them, and the search runs there.
  if not v_lo then
    for i = 1, 399 do
      local text = text_at(tr, fx, p, i / 400)
      local v, u = parse_number(text)
      if v then x_lo, t_lo, v_lo, u_lo = i / 400, text, v, u break end
    end
  end
  if v_lo and not v_hi then
    for i = 399, 1, -1 do
      local text = text_at(tr, fx, p, i / 400)
      local v, u = parse_number(text)
      if v then x_hi, t_hi, v_hi, u_hi = i / 400, text, v, u break end
    end
  end
  local name = param_name(tr, fx, p)
  if not v_lo or not v_hi or x_lo >= x_hi then
    give_up('the value of parameter "' .. name .. '" does not read as a number — set it with text')
  end
  local scale = 'the scale of parameter "' .. name .. '" runs from "' .. t_lo .. '" to "' .. t_hi .. '"'
  -- A target beyond the edge of the scale is almost always the wrong unit. Silently landing on
  -- the edge is not an option: that is how a reverb gets 500 ms of predelay instead of 12.
  local low, high = math.min(v_lo, v_hi), math.max(v_lo, v_hi)
  local span = high - low
  local slack = (span == math.huge or span ~= span) and 0 or span * 0.01
  local function on_scale(v) return v >= low - slack and v <= high + slack end
  if unit ~= '' then
    if not on_scale(want) then give_up('target ' .. tostring(target) .. ' is off the scale: ' .. scale .. ' — check the unit') end
  else
    -- A target without a unit is a number either in the scale's units (12 on a scale in ms is
    -- 12 ms, 8 on a "3 KCS … 16 KCS" scale is 8 kHz) or in base units (5000 on a kHz scale is
    -- 5000 Hz). The reading that lies on the scale is taken; if both do, the caller names the unit.
    local readings = {}
    for _, factor in ipairs({ 1, unit_factor(u_lo), unit_factor(u_hi) }) do
      local v = want * factor
      if on_scale(v) and v ~= readings[1] and v ~= readings[2] then readings[#readings + 1] = v end
    end
    if #readings == 0 then
      give_up('target ' .. tostring(target) .. ' is off the scale: ' .. scale .. ' — check the unit')
    elseif #readings == 1 then
      want = readings[1]
    elseif u_lo == u_hi then
      want = want * unit_factor(u_lo)
    else
      give_up('target ' .. tostring(target) .. ' has no unit, and ' .. scale .. ': give it as the plugin writes it — {fmt = "12 ms"}, {fmt = "1.5 s"}')
    end
  end
  if v_lo == want or v_hi == want then
    set_norm(tr, fx, p, v_lo == want and x_lo or x_hi)
    return
  end
  local rising = v_hi >= v_lo
  -- The point on the scale where the display stops being "before the target": left of it before_target(v) is true.
  local function flip(before_target)
    local lo, hi = x_lo, x_hi
    for _ = 1, 40 do
      local mid = (lo + hi) / 2
      local v = at(mid)
      if not v then break end
      if before_target(v) then lo = mid else hi = mid end
    end
    return lo, hi
  end
  local lo, first = flip(function(v) if rising then return v < want end return v > want end)
  if at(first) == want then
    -- The display is rounded: a whole stretch of the scale shows the target. Its middle is the value
    -- the plugin both displays and applies; the stretch's edge would be off by half a rounding step.
    local last = flip(function(v) if rising then return v <= want end return v >= want end)
    set_norm(tr, fx, p, (first + math.max(first, last)) / 2)
    return
  end
  -- No display value exactly like that (stepped parameter): the nearer of the neighbours.
  local e_lo = math.abs((at(lo) or math.huge) - want)
  local e_hi = math.abs((at(first) or math.huge) - want)
  set_norm(tr, fx, p, e_lo <= e_hi and lo or first)
end

-- Options of a switch parameter: walks the whole range and collects the distinct display values.
local function scan_options(tr, fx, p)
  local before = r.TrackFX_GetParamNormalized(tr, fx, p)
  local options, by_text = A {}, {}
  for i = 0, 400 do
    local x = i / 400
    local text = text_at(tr, fx, p, x)
    local opt = by_text[text]
    if not opt then
      opt = { name = text, label = text, first = x }
      by_text[text] = opt
      options[#options + 1] = opt
    end
    opt.last = x
  end
  r.TrackFX_SetParamNormalized(tr, fx, p, before)
  for _, opt in ipairs(options) do opt.norm = (opt.first + opt.last) / 2 end
  return options
end

-- List of options of a text parameter ("Bell", "Low Cut", …) with their 0..1 values.
function rx.fx_options(track, fxref, pref)
  local tr, fx = rx.fx(track, fxref)
  local p = rx.param(tr, fx, pref)
  local options = rx.scratch(function() return scan_options(tr, fx, p) end)
  local out = A {}
  for _, opt in ipairs(options) do out[#out + 1] = { text = opt.name, norm = opt.norm } end
  return out
end

-- value: a number is normalized 0..1; {fmt = '90'} is a number as the plugin displays it;
-- {text = 'Low Cut'} is a switch option by name; {raw = x} is in native units.
function rx.fx_set(track, fxref, pref, value)
  local tr, fx = rx.fx(track, fxref)
  local p = rx.param(tr, fx, pref)
  if type(value) == 'number' then set_norm(tr, fx, p, value)
  elseif value.raw then
    local before, state = r.TrackFX_GetParam(tr, fx, p), fx_state(tr, fx)
    r.TrackFX_SetParam(tr, fx, p, value.raw)
    if r.TrackFX_GetParam(tr, fx, p) ~= before then settle(tr, fx, p, state) end
    if not (host and host.releases) then rx.release() end
  elseif value.fmt then seek(tr, fx, p, value.fmt)
  elseif value.text then
    local options = scan_options(tr, fx, p)
    if #options > 60 then fail('parameter "' .. param_name(tr, fx, p) .. '" is not a switch — set it with fmt') end
    set_norm(tr, fx, p, pick(options, value.text, 'option').norm)
  else fail('value: a number 0..1, {fmt = ...}, {text = ...} or {raw = ...}') end
  local info = param_info(tr, fx, p)
  -- Some formats (CLAP) update the display value with a delay: read it by value.
  info.fmt = text_at(tr, fx, p, info.norm)
  return info
end

-- name as in the plugin catalog (the add column); pos is the place in the chain (from 1), the end by default.
function rx.fx_add(track, name, pos)
  local tr = rx.track(track)
  local fx = r.TrackFX_AddByName(tr, name, false, pos and (-1000 - (pos - 1)) or -1)
  if fx < 0 then fail('plugin not added: ' .. name) end
  local _, actual = r.TrackFX_GetFXName(tr, fx, '')
  return { fx = fx + 1, name = actual, params = r.TrackFX_GetNumParams(tr, fx) }
end

function rx.fx_remove(track, fxref)
  local tr, fx = rx.fx(track, fxref)
  r.TrackFX_Delete(tr, fx)
  return fx_list(tr)
end

function rx.fx_enable(track, fxref, on)
  local tr, fx = rx.fx(track, fxref)
  r.TrackFX_SetEnabled(tr, fx, on)
  return fx_list(tr)
end

-- ── Sends ─────────────────────────────────────────────────────────────────

-- props: vol_db, pan, mute, mode (0 post-fader, 1 pre-FX, 3 pre-fader).
function rx.send_add(src, dst, props)
  local tr = rx.track(src)
  local i = r.CreateTrackSend(tr, rx.track(dst))
  if i < 0 then fail('send not created') end
  for k, v in pairs(props or {}) do
    if k == 'vol_db' then r.SetTrackSendInfo_Value(tr, 0, i, 'D_VOL', db_to_gain(v))
    elseif k == 'pan' then r.SetTrackSendInfo_Value(tr, 0, i, 'D_PAN', v)
    elseif k == 'mute' then r.SetTrackSendInfo_Value(tr, 0, i, 'B_MUTE', v and 1 or 0)
    elseif k == 'mode' then r.SetTrackSendInfo_Value(tr, 0, i, 'I_SENDMODE', v)
    else fail('unknown send property: ' .. tostring(k)) end
  end
  return send_list(tr)
end

-- Remembers the track selection, runs fn and restores the selection.
local function keeping_selection(fn)
  local selected = {}
  for i = 0, r.CountSelectedTracks(0) - 1 do selected[#selected + 1] = r.GetSelectedTrack(0, i) end
  local ok, res = pcall(fn)
  for i = 0, r.CountTracks(0) - 1 do r.SetTrackSelected(r.GetTrack(0, i), false) end
  for _, tr in ipairs(selected) do
    if r.ValidatePtr2(0, tr, 'MediaTrack*') then r.SetTrackSelected(tr, true) end
  end
  if not ok then error(res, 0) end
  return res
end

-- Tracks from a list of references, in project order.
local function track_list(refs)
  local list = {}
  for _, ref in ipairs(refs) do list[#list + 1] = rx.track(ref) end
  table.sort(list, function(a, b) return track_number(a) < track_number(b) end)
  if #list == 0 then fail('track list is empty') end
  return list
end

-- A new track. opts.after is the track to insert it after (at the end by default).
-- After a folder track the new track becomes its first child.
function rx.track_add(name, opts)
  local idx = opts and opts.after and track_number(rx.track(opts.after)) or r.CountTracks(0)
  r.InsertTrackAtIndex(idx, true)
  local tr = r.GetTrack(0, idx)
  r.GetSetMediaTrackInfo_String(tr, 'P_NAME', name, true)
  -- A track added inside a folder takes its color: a new return in SENDS stays slate like the others.
  local parent = r.GetParentTrack(tr)
  if parent and r.GetTrackColor(parent) ~= 0 then r.SetTrackColor(tr, r.GetTrackColor(parent)) end
  return track_info(tr)
end

-- Folder: a new parent track; the listed tracks move under it and play through it.
function rx.folder(name, refs)
  local list = track_list(refs)
  local first = track_number(list[1])
  r.InsertTrackAtIndex(first - 1, true)
  local parent = r.GetTrack(0, first - 1)
  r.GetSetMediaTrackInfo_String(parent, 'P_NAME', name, true)
  keeping_selection(function()
    for i, tr in ipairs(list) do
      if i == 1 then r.SetOnlyTrackSelected(tr) else r.SetTrackSelected(tr, true) end
    end
    r.ReorderSelectedTracks(first, 1)
  end)
  return track_info(parent)
end

-- Bus via sends: a new track after the listed ones; they send to it and stop going to the master.
function rx.bus(name, refs)
  local list = track_list(refs)
  local bus = rx.track(rx.track_add(name, { after = list[#list] }).guid)
  for _, tr in ipairs(list) do
    r.SetMediaTrackInfo_Value(tr, 'B_MAINSEND', 0)
    r.CreateTrackSend(tr, bus)
  end
  return track_info(bus)
end

-- Sidechain: the src signal arrives on channels 3/4 of track dst (src pre-fader), where the
-- plugin's sidechain input picks it up. Returns plugin parameters that look like a sidechain
-- switch: the external input has to be enabled in the plugin itself. ReaComp gets it enabled right away.
function rx.sidechain(src, dst, fxref)
  local s, d = rx.track(src), rx.track(dst)
  if r.GetMediaTrackInfo_Value(d, 'I_NCHAN') < 4 then r.SetMediaTrackInfo_Value(d, 'I_NCHAN', 4) end
  local send
  for i = 0, r.GetTrackNumSends(s, 0) - 1 do
    local ok, same = pcall(function() return r.GetTrackSendInfo_Value(s, 0, i, 'P_DESTTRACK') == d end)
    if ok and same and r.GetTrackSendInfo_Value(s, 0, i, 'I_DSTCHAN') == 2 then send = i end
  end
  if not send then
    send = r.CreateTrackSend(s, d)
    r.SetTrackSendInfo_Value(s, 0, send, 'I_DSTCHAN', 2)
    r.SetTrackSendInfo_Value(s, 0, send, 'I_SENDMODE', 3)
    r.SetTrackSendInfo_Value(s, 0, send, 'D_VOL', 1)
  end
  local result = { send = send + 1, channels = math.floor(r.GetMediaTrackInfo_Value(d, 'I_NCHAN')) }
  if not fxref then return result end

  local _, fx = rx.fx(d, fxref)
  local _, name = r.TrackFX_GetFXName(d, fx, '')
  local _, inputs = r.TrackFX_GetIOSize(d, fx)
  result.plugin_inputs = inputs
  if inputs < 4 then result.note = 'the plugin has no sidechain input (fewer than four inputs)' end
  if name:find('ReaComp', 1, true) or name:find('ReaXcomp', 1, true) or name:find('ReaGate', 1, true) then
    -- Cockos plugins take the detector input as a number: 2 of 1084 is the auxiliary input L+R.
    r.TrackFX_SetParam(d, fx, rx.param(d, fx, 'SignIn'), 2 / 1084)
    result.enabled = true
    return result
  end
  local hints = A {}
  for p = 0, r.TrackFX_GetNumParams(d, fx) - 1 do
    local pname = param_name(d, fx, p):lower()
    if #hints < 12 and (pname:find('side') or pname:find('sidechain') or pname:find('ext') or pname:find('key') or pname:find('detector')) then
      hints[#hints + 1] = p .. ' ' .. param_name(d, fx, p) .. ' = ' .. param_fmt(d, fx, p)
    end
  end
  result.switch_candidates = hints
  return result
end

-- ── Listening and history ─────────────────────────────────────────────────

-- Starts playback. range = {t0, t1} loops this range (loop = false plays it once).
function rx.play(range, loop)
  if range then
    r.GetSet_LoopTimeRange2(0, true, true, range[1], range[2], false)
    r.GetSetRepeat(loop == false and 0 or 1)
    r.SetEditCurPos(range[1], true, true)
  end
  r.OnPlayButton()
  return { playing = r.GetPlayState() & 1 == 1, position = r.GetPlayPosition() }
end

function rx.stop()
  r.OnStopButton()
  return { playing = false }
end

-- Tops of the undo and redo history.
function rx.history()
  return { undo = r.Undo_CanUndo2(0) or '', redo = r.Undo_CanRedo2(0) or '' }
end

-- Scratch points (rx.scratch, rx.fx_defaults) can sit under an edit: undoing the edit brings them to the
-- top. They are nobody's change, so an undo steps over them (undoing one only takes a temporary track or
-- an invisible key away).
local function skip_scratch()
  for _ = 1, 20 do
    if not is_scratch(r.Undo_CanUndo2(0)) then return end
    r.Undo_DoUndo2(0)
  end
end

-- The label of the reamix edit on top of the undo history; fails when the top is something else.
local function last_edit()
  skip_scratch()
  local top = r.Undo_CanUndo2(0)
  if top == nil then fail('nothing to undo: the undo history is empty') end
  if not is_edit(top) then fail('the last action in the history is not a reamix edit: ' .. top) end
  return top
end

-- Toggles the last edit: 'before' is the state before it, 'after' is with it,
-- no argument switches to the other state. Goes through undo/redo, so it is instant and exact.
function rx.ab(want)
  local preview = rx.preview()
  if preview then
    if want == 'before' then return { state = 'before', label = preview } end
    r.Undo_DoRedo2(0)
    r.SetExtState('reamix', 'preview', '', false)
    return { state = 'after', label = preview }
  end
  local top = last_edit()
  if want == 'after' then return { state = 'after', label = top } end
  r.Undo_DoUndo2(0)
  r.SetExtState('reamix', 'preview', top, false)
  return { state = 'before', label = top }
end

-- Undoes the last reamix edit. If it was being heard in the "before" state, leaves
-- things as they are: the undo has already happened.
-- any: undo whatever is on top of the history, a change made by hand too, as Cmd+Z does
-- (the undo button beside Claude's prompt); without it only a reamix edit.
function rx.undo_edit(any)
  local preview = rx.preview()
  if preview then
    r.SetExtState('reamix', 'preview', '', false)
    return preview
  end
  local top
  if any then
    skip_scratch()
    top = r.Undo_CanUndo2(0)
    if top == nil or is_scratch(top) then fail('nothing to undo: the undo history is empty') end
  else
    top = last_edit()
  end
  r.Undo_DoUndo2(0)
  return top
end

-- Brings back what the last undo took away, as Cmd+Shift+Z does. While "before" is on (reamix ab)
-- that is the edit being heard: the same as reamix ab after.
function rx.redo_edit()
  local preview = rx.preview()
  -- Scratch points step over as in undo: one undone along with an edit lies between it and the next one,
  -- and rx.drop_last leaves its invisible key in redo. Redoing one brings back nothing anybody sees.
  for _ = 1, 20 do
    if not is_scratch(r.Undo_CanRedo2(0)) then break end
    r.Undo_DoRedo2(0)
  end
  local next_up = r.Undo_CanRedo2(0)
  if next_up == nil or is_scratch(next_up) then fail('nothing to redo') end
  r.Undo_DoRedo2(0)
  if preview then r.SetExtState('reamix', 'preview', '', false) end
  return next_up
end

-- ── Envelopes ─────────────────────────────────────────────────────────────

local TRACK_ENVELOPES = { volume = '<VOLENV2', pan = '<PANENV2', mute = '<MUTEENV' }

local function env_flag(env, key, value)
  local _, current = r.GetSetEnvelopeInfo_String(env, key, value or '', value ~= nil)
  return current
end

-- target: 'volume' | 'pan' | 'mute' | {fx = ..., param = ...}. create — create it if missing.
-- Built-in envelopes always exist on a track, but disabled: "create" means enable
-- and show. When volume is enabled, REAPER moves the fader level into the envelope and
-- sets the fader to 0 dB; from then on the fader works as a trim on top of the envelope.
function rx.envelope(track, target, create)
  local tr = rx.track(track)
  if type(target) == 'table' then
    local _, fx = rx.fx(tr, target.fx)
    local p = rx.param(tr, fx, target.param)
    return r.GetFXEnvelope(tr, fx, p, create or false) or fail('the parameter has no envelope'), tr
  end
  local chunk = TRACK_ENVELOPES[target] or fail('unknown envelope: ' .. tostring(target))
  local env = r.GetTrackEnvelopeByChunkName(tr, chunk) or fail('no envelope: ' .. target)
  if env_flag(env, 'ACTIVE') ~= '1' then
    if not create then fail('envelope is disabled: ' .. target) end
    env_flag(env, 'ACTIVE', '1')
    env_flag(env, 'VISIBLE', '1')
  end
  return env, tr
end

local function lines_of(path)
  local f = io.open(path, 'rb') or fail('cannot open file: ' .. path)
  local text = f:read('a')
  f:close()
  return text:gmatch('[^\r\n]+')
end

-- Envelope points with all fields. path writes them to a file (TSV) bypassing the response,
-- which then holds only a summary.
function rx.env_read(track, target, path)
  local env = rx.envelope(track, target)
  local mode = r.GetEnvelopeScalingMode(env)
  local points, lo, hi = A {}, nil, nil
  for i = 0, r.CountEnvelopePoints(env) - 1 do
    local _, time, value, shape, tension = r.GetEnvelopePoint(env, i)
    local v = r.ScaleFromEnvelopeMode(mode, value)
    if not lo or v < lo then lo = v end
    if not hi or v > hi then hi = v end
    points[#points + 1] = { t = time, v = v, shape = shape, tension = tension }
  end
  local summary = {
    points = #points, min = lo, max = hi,
    start = points[1] and points[1].t, stop = points[#points] and points[#points].t,
    auto_items = r.CountAutomationItems(env),
  }
  if not path then summary.list = points return summary end
  -- Binary: in text mode Windows would write \r\n.
  local f = assert(io.open(path, 'wb'))
  f:write('t\tv\tshape\ttension\n')
  for _, pt in ipairs(points) do
    f:write(string.format('%.17g\t%.17g\t%d\t%.17g\n', pt.t, pt.v, pt.shape, pt.tension))
  end
  f:close()
  summary.file = path
  return summary
end

-- Linear interpolation of v over a list of points sorted by t.
local function interpolate(points, t)
  if t <= points[1].t then return points[1].v end
  for i = 2, #points do
    local a, b = points[i - 1], points[i]
    if t <= b.t then
      if b.t == a.t then return b.v end
      return a.v + (b.v - a.v) * (t - a.t) / (b.t - a.t)
    end
  end
  return points[#points].v
end

-- Writes points into an envelope. points is a list of {t, v, shape?, tension?} or a path to a
-- TSV file of the same shape (as env_read writes it). opts.db — values in dB (volume);
-- opts.clear = {t0, t1} — first remove the points in that range; by default, in the
-- range of the new points. opts.add — values are not absolute but a correction to the
-- curve already drawn: old points in the range keep their shape and shift.
function rx.env_write(track, target, points, opts)
  opts = opts or {}
  local env = rx.envelope(track, target, true)
  if type(points) == 'string' then
    local list = {}
    for line in lines_of(points) do
      local t, v, shape, tension = line:match('^(%S+)\t(%S+)\t?(%S*)\t?(%S*)')
      if tonumber(t) then
        list[#list + 1] = { t = tonumber(t), v = tonumber(v), shape = tonumber(shape), tension = tonumber(tension) }
      end
    end
    points = list
  end
  if #points == 0 then fail('no points') end
  local t0, t1 = points[1].t, points[1].t
  for _, pt in ipairs(points) do
    if pt.t < t0 then t0 = pt.t end
    if pt.t > t1 then t1 = pt.t end
  end
  local clear = opts.clear or { t0, t1 }
  local mode = r.GetEnvelopeScalingMode(env)
  if opts.add then
    table.sort(points, function(a, b) return a.t < b.t end)
    -- The correction is needed at the old points too, otherwise their shape inside the range is lost.
    local merged = {}
    for _, pt in ipairs(points) do merged[#merged + 1] = { t = pt.t, v = pt.v, shape = pt.shape, tension = pt.tension } end
    for i = 0, r.CountEnvelopePoints(env) - 1 do
      local _, time, _, shape, tension = r.GetEnvelopePoint(env, i)
      if time > clear[1] and time < clear[2] then
        merged[#merged + 1] = { t = time, v = interpolate(points, time), shape = shape, tension = tension }
      end
    end
    local srate = rx.project().srate
    for _, pt in ipairs(merged) do
      local _, raw = r.Envelope_Evaluate(env, pt.t, srate, 1)
      local base = r.ScaleFromEnvelopeMode(mode, raw)
      pt.v = opts.db and base * db_to_gain(pt.v) or base + pt.v
    end
    points = merged
  end
  r.DeleteEnvelopePointRange(env, clear[1] - 1e-9, clear[2] + 1e-9)
  for _, pt in ipairs(points) do
    local v = (opts.db and not opts.add) and db_to_gain(pt.v) or pt.v
    r.InsertEnvelopePoint(env, pt.t, r.ScaleToEnvelopeMode(mode, v), pt.shape or 0, pt.tension or 0, false, true)
  end
  r.Envelope_SortPoints(env)
  return { points = r.CountEnvelopePoints(env), written = #points, from = t0, to = t1 }
end

-- ── Render ────────────────────────────────────────────────────────────────

local RENDER_NUM = {
  'RENDER_SETTINGS', 'RENDER_BOUNDSFLAG', 'RENDER_CHANNELS', 'RENDER_SRATE', 'RENDER_STARTPOS',
  'RENDER_ENDPOS', 'RENDER_TAILFLAG', 'RENDER_ADDTOPROJ', 'RENDER_DITHER', 'RENDER_NORMALIZE',
}
local RENDER_STR = { 'RENDER_FILE', 'RENDER_PATTERN', 'RENDER_FORMAT', 'RENDER_FORMAT2' }

local function path_exists(path)
  local f = io.open(path, 'r')
  if f then f:close() return true end
  if not WINDOWS then return false end
  -- Windows does not open a folder as a file: it is looked for among its parent's subfolders.
  local parent, name = (path:gsub('[/\\]+$', '')):match('^(.*)[/\\]([^/\\]+)$')
  if not parent then return false end
  if parent:find('^%a:$') then parent = parent .. '\\' end  -- "C:" alone is the current folder of that drive
  r.EnumerateSubdirectories(parent, -1)  -- re-read the folder: REAPER caches what it listed
  name = name:lower()
  local i = 0
  while true do
    local sub = r.EnumerateSubdirectories(parent, i)
    if not sub then return false end
    if sub:lower() == name then return true end
    i = i + 1
  end
end

-- Source files REAPER could not open.
local function offline_sources()
  local out = A {}
  for i = 0, r.CountMediaItems(0) - 1 do
    local take = r.GetActiveTake(r.GetMediaItem(0, i))
    local src = take and r.GetMediaItemTake_Source(take)
    if src and r.GetMediaSourceType(src, '') ~= 'MIDI' and r.GetMediaSourceLength(src) == 0 then
      out[#out + 1] = r.GetMediaSourceFileName(src, '')
    end
  end
  return out
end

-- The sample rate renders are made at. RENDER_SRATE 0 means the project rate only when the project
-- forces it (PROJECT_SRATE_USE); otherwise REAPER renders at the audio device's rate, 44.1 kHz while
-- the device is closed in the background, whatever the files (live, REAPER 7.84). Then the rate most
-- of the project's audio files have is taken: analysis hears the sources without resampling.
local function render_srate()
  if r.GetSetProjectInfo(0, 'PROJECT_SRATE_USE', 0, false) ~= 0 then
    return r.GetSetProjectInfo(0, 'PROJECT_SRATE', 0, false)
  end
  local count, best = {}, 0
  for i = 0, r.CountMediaItems(0) - 1 do
    local take = r.GetActiveTake(r.GetMediaItem(0, i))
    local src = take and r.GetMediaItemTake_Source(take)
    local rate = src and r.GetMediaSourceSampleRate(src) or 0
    if rate > 0 then
      count[rate] = (count[rate] or 0) + 1
      if best == 0 or count[rate] > count[best] or (count[rate] == count[best] and rate > best) then best = rate end
    end
  end
  return best
end

-- The project's recording folder. Computed here: GetProjectPath creates it when called.
local function record_dir()
  local _, rec = r.GetSetProjectInfo_String(0, 'RECORD_PATH', '', false)
  local _, proj = r.EnumProjects(-1)
  local dir = proj and proj:match('^(.*)[/\\][^/\\]*$')
  if rec == '' or not dir then return nil end
  -- Absolute: "/…"; on Windows also "\…", "\\server\…" and a drive letter, "C:\…" or "C:/…".
  local absolute = rec:sub(1, 1) == '/' or (WINDOWS and (rec:find('^[/\\]') or rec:find('^%a:')) ~= nil)
  return absolute and rec or join(dir, rec)
end

-- Offline render into the folder opts.dir. opts.tracks — list of tracks for stems (post-FX
-- and post-fader; with opts.prefader — pre-fader and pre-pan); opts.mix — the full mix too;
-- opts.range = {t0, t1} — the range, otherwise the whole project.
-- The project's render settings and track selection are put back as they were.
-- Solo is a listening state, not part of the mix: with it the "mix" would consist of the soloed
-- tracks only, and the other stems would be empty. It is lifted for the render.
function rx.render(opts)
  local saved_num, saved_str, selected = {}, {}, {}
  for _, k in ipairs(RENDER_NUM) do saved_num[k] = r.GetSetProjectInfo(0, k, 0, false) end
  for _, k in ipairs(RENDER_STR) do
    local _, v = r.GetSetProjectInfo_String(0, k, '', false)
    saved_str[k] = v
  end
  for i = 0, r.CountSelectedTracks(0) - 1 do selected[#selected + 1] = r.GetSelectedTrack(0, i) end
  local soloed, unsoloed = {}, A {}
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    local mode = r.GetMediaTrackInfo_Value(tr, 'I_SOLO')
    if mode ~= 0 then
      soloed[#soloed + 1] = { tr = tr, mode = mode }
      unsoloed[#unsoloed + 1] = (i + 1) .. ' ' .. track_name(tr)
      r.SetMediaTrackInfo_Value(tr, 'I_SOLO', 0)
    end
  end

  local function num(k, v) r.GetSetProjectInfo(0, k, v, true) end
  local function str(k, v) r.GetSetProjectInfo_String(0, k, v, true) end
  local files = A {}

  local function pass(settings, pattern)
    num('RENDER_SETTINGS', settings)
    str('RENDER_PATTERN', pattern)
    local _, targets = r.GetSetProjectInfo_String(0, 'RENDER_TARGETS', '', false)
    r.Main_OnCommand(42230, 0)  -- render with the current settings, the window closes by itself
    for path in targets:gmatch('[^;]+') do files[#files + 1] = path end
  end

  -- While REAPER is inactive it may keep media offline (the "Set media
  -- items offline when application is not active" setting), and then the render comes out empty.
  r.Main_OnCommand(40101, 0)  -- Item: Set all media online
  -- When rendering, REAPER creates the project's recording folder; if there was none, remove the empty one.
  local media_dir = record_dir()
  local had_media_dir = media_dir and path_exists(media_dir)

  local ok, err = pcall(function()
    r.RecursiveCreateDirectory(opts.dir, 0)
    str('RENDER_FILE', opts.dir)
    str('RENDER_FORMAT', opts.format or 'ZXZhdyAAAA==')
    str('RENDER_FORMAT2', '')
    num('RENDER_CHANNELS', 2)
    num('RENDER_SRATE', render_srate())
    num('RENDER_TAILFLAG', 0)
    num('RENDER_ADDTOPROJ', 0)
    num('RENDER_DITHER', 0)
    num('RENDER_NORMALIZE', 0)
    if opts.range then
      num('RENDER_BOUNDSFLAG', 0)
      num('RENDER_STARTPOS', opts.range[1])
      num('RENDER_ENDPOS', opts.range[2])
    else
      num('RENDER_BOUNDSFLAG', 1)
    end
    if opts.mix then pass(0, 'mix') end
    if opts.tracks and #opts.tracks > 0 then
      for i, ref in ipairs(opts.tracks) do
        local tr = rx.track(ref)
        if i == 1 then r.SetOnlyTrackSelected(tr) else r.SetTrackSelected(tr, true) end
      end
      pass(3 + (opts.prefader and 8192 or 0), 'stem-$tracknumber')
    end
  end)

  for _, k in ipairs(RENDER_NUM) do num(k, saved_num[k]) end
  for _, k in ipairs(RENDER_STR) do str(k, saved_str[k]) end
  for i = 0, r.CountTracks(0) - 1 do r.SetTrackSelected(r.GetTrack(0, i), false) end
  r.SetTrackSelected(r.GetMasterTrack(0), false)
  for _, tr in ipairs(selected) do r.SetTrackSelected(tr, true) end
  for _, s in ipairs(soloed) do r.SetMediaTrackInfo_Value(s.tr, 'I_SOLO', s.mode) end
  -- os.remove takes an empty folder away on macOS. On Windows it removes no folder (it fails without an
  -- error), and the empty one stays.
  if media_dir and not had_media_dir then os.remove(media_dir) end
  if not ok then error(err, 0) end
  return {
    dir = opts.dir, files = files, offline = offline_sources(), unsoloed = unsoloed,
    rev = r.GetProjectStateChangeCount(0),
  }
end

-- ── Gain staging ──────────────────────────────────────────────────────────

local TRIM = 'JS:utility/volume'

-- A trim is "JS: Volume Adjustment" as the track's first plugin. Its ident is a path under Effects/,
-- which on Windows may come with \.
local function has_trim(tr)
  if r.TrackFX_GetCount(tr) == 0 then return false end
  local _, ident = r.TrackFX_GetNamedConfigParm(tr, 0, 'fx_ident')
  return (ident:gsub('\\', '/')) == 'utility/volume'
end

local function fx_active(tr, fx)
  return r.TrackFX_GetEnabled(tr, fx) and not r.TrackFX_GetOffline(tr, fx)
end

-- Puts a trim as the first plugin (or takes the existing one) and sets the correction in dB.
function rx.trim(track, db)
  local tr = rx.track(track)
  if not has_trim(tr) then rx.fx_add(tr, TRIM, 1) end
  r.TrackFX_SetEnabled(tr, 0, true)
  return rx.fx_set(tr, 1, 0, { raw = db })
end

-- Pre-fader stems at each stage of a track's FX chain: the input (the chain bypassed), then after
-- each active plugin. The input goes through the track's FX bypass (I_FXEN), which makes no undo point;
-- the later stages are taken from the end of the chain to its start, each with one more plugin
-- bypassed, and bypassing a plugin does make one (see rx.scratch). The last stage is the chain as it is,
-- so a chain with one active plugin is measured without a single undo point.
function rx.chain_render(track, dir, range)
  local tr = rx.track(track)
  local n = r.TrackFX_GetCount(tr)
  local on, off, active = {}, A {}, {}
  for fx = 0, n - 1 do
    on[fx] = fx_active(tr, fx)
    if on[fx] then
      active[#active + 1] = fx
    else
      local _, name = r.TrackFX_GetFXName(tr, fx, '')
      off[#off + 1] = { fx = fx + 1, name = name }
    end
  end
  local steps = rx.scratch(function(set)
    local stages = {}
    local function stage(k)
      local res = rx.render({ dir = join(dir, k), tracks = { tr }, range = range, prefader = true })
      local name = ''
      if k > 0 then _, name = r.TrackFX_GetFXName(tr, k - 1, '') end
      stages[#stages + 1] = { fx = k, name = name, file = res.files[1] }
    end
    local bypassed = {}
    local ok, err = pcall(function()
      for i = #active, 1, -1 do
        stage(active[i] + 1)
        if i > 1 then
          r.TrackFX_SetEnabled(tr, active[i], false)
          bypassed[#bypassed + 1] = active[i]
        end
      end
    end)
    for _, fx in ipairs(bypassed) do r.TrackFX_SetEnabled(tr, fx, true) end
    if not ok then error(err, 0) end
    set(tr, 'I_FXEN', 0)
    stage(0)
    local steps = A {}
    for i = #stages, 1, -1 do steps[#steps + 1] = stages[i] end
    return steps
  end)
  return { steps = steps, off = off, trim = has_trim(tr) and on[0] }
end

-- Pre-FX, pre-fader track stems: the source level the trim is set for. The plugins are bypassed
-- through the track's FX bypass (I_FXEN): it makes no undo point.
-- For each track: the correction of an existing trim and the other active plugins.
function rx.input_render(tracks, dir, range)
  local list, info = {}, A {}
  for _, ref in ipairs(tracks) do
    local tr = rx.track(ref)
    local trim, others = has_trim(tr), A {}
    for fx = trim and 1 or 0, r.TrackFX_GetCount(tr) - 1 do
      if fx_active(tr, fx) then
        local _, name = r.TrackFX_GetFXName(tr, fx, '')
        others[#others + 1] = name
      end
    end
    list[#list + 1] = tr
    info[#info + 1] = { n = track_number(tr), trim = trim and r.TrackFX_GetParam(tr, 0, 0) or nil, others = others }
  end
  local res = rx.scratch(function(set)
    for _, tr in ipairs(list) do set(tr, 'I_FXEN', 0) end
    return rx.render({ dir = dir, tracks = list, range = range, prefader = true })
  end)
  return { files = res.files, tracks = info }
end

-- ── Snapshots ─────────────────────────────────────────────────────────────

local function write_file(path, text)
  local f = assert(io.open(path, 'wb'))
  f:write(text)
  f:close()
end

-- Instruments can have tens of thousands of parameters; the first ones are enough for the change list.
local PARAMS_KEPT = 2048

-- Plugin parameter values of a track: a line per plugin, GUID and numbers in the parameter's
-- native units. From them the change list names which knob was turned: in the chunk the plugin
-- state is opaque. The normalized value won't do: for AU the parameter's scale depends on the
-- sample rate, and the same value reads differently. A parameter under an active envelope is
-- written as "~": automation controls it, not the knob.
local function params_text(tr)
  local automated = {}
  for i = 0, r.CountTrackEnvelopes(tr) - 1 do
    local env = r.GetTrackEnvelope(tr, i)
    local _, fx, p = r.Envelope_GetParentTrack(env)
    local _, active = r.GetSetEnvelopeInfo_String(env, 'ACTIVE', '', false)
    if fx and fx >= 0 and active == '1' then automated[fx .. ':' .. p] = true end
  end
  local lines = {}
  for fx = 0, r.TrackFX_GetCount(tr) - 1 do
    local values = {}
    for p = 0, math.min(r.TrackFX_GetNumParams(tr, fx), PARAMS_KEPT) - 1 do
      values[#values + 1] = automated[fx .. ':' .. p] and '~' or string.format('%.9g', (r.TrackFX_GetParam(tr, fx, p)))
    end
    lines[#lines + 1] = r.TrackFX_GetFXGUID(tr, fx) .. '\t' .. table.concat(values, ' ')
  end
  return table.concat(lines, '\n')
end

-- The full state of each track as REAPER's native chunks, plus the skeleton, into the folder dir.
function rx.snapshot(dir)
  r.RecursiveCreateDirectory(dir, 0)
  local index = A {}
  local function dump(tr)
    local n = track_number(tr)
    local ok, chunk = r.GetTrackStateChunk(tr, '', false)
    if not ok then fail('cannot read the state of track #' .. n) end
    local file = string.format('%03d.rtrack', n)
    write_file(join(dir, file), chunk)
    local params = params_text(tr)
    if params ~= '' then write_file(join(dir, string.format('%03d.params', n)), params) end
    index[#index + 1] = { n = n, guid = r.GetTrackGUID(tr), name = track_name(tr), file = file, bytes = #chunk }
  end
  dump(r.GetMasterTrack(0))
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    if not is_temp(tr) then dump(tr) end
  end
  write_file(join(dir, 'skeleton.json'), json.encode(rx.skeleton()))
  return { dir = dir, rev = r.GetProjectStateChangeCount(0), tracks = index }
end

local function track_by_guid(guid)
  local master = r.GetMasterTrack(0)
  if r.GetTrackGUID(master) == guid then return master end
  for i = 0, r.CountTracks(0) - 1 do
    local tr = r.GetTrack(0, i)
    if r.GetTrackGUID(tr) == guid then return tr end
  end
end

-- For the change list: names of the moved parameters and their display values, was and now.
-- list = { {track = guid, fx = guid, params = { {p, was, now}, … }}, … }, values in native
-- units; the response is in the same order. The display value is taken by value without
-- touching the parameter; a plugin that can't do that gets the numbers themselves.
function rx.params_describe(list)
  local out = A {}
  for _, item in ipairs(list) do
    local entry = { params = A {} }
    local tr = track_by_guid(item.track)
    for fx = 0, (tr and r.TrackFX_GetCount(tr) or 0) - 1 do
      if r.TrackFX_GetFXGUID(tr, fx) == item.fx then
        local _, name = r.TrackFX_GetFXName(tr, fx, '')
        entry.i, entry.name = fx + 1, name
        for _, move in ipairs(item.params) do
          local p = move[1]
          local _, lo, hi = r.TrackFX_GetParam(tr, fx, p)
          local function shown(raw)
            local ok, text = r.TrackFX_FormatParamValueNormalized(tr, fx, p, hi > lo and (raw - lo) / (hi - lo) or raw, '')
            return ok and text ~= '' and text or string.format('%.4g', raw)
          end
          entry.params[#entry.params + 1] = { name = param_name(tr, fx, p), was = shown(move[2]), now = shown(move[3]) }
        end
      end
    end
    out[#out + 1] = entry
  end
  return out
end

-- The Ableton import workbench (import.lua), loaded on demand: requests don't need to know where the bridge lives.
function rx.import()
  local chunk, err = loadfile(join(dir, 'import.lua'))
  if not chunk then fail('cannot load import.lua: ' .. tostring(err)) end
  return chunk(rx, A)
end

-- Restores a track's state from a chunk file.
function rx.restore_track(track, path)
  local tr = rx.track(track)
  local f = io.open(path, 'rb') or fail('cannot open file: ' .. path)
  local chunk = f:read('a')
  f:close()
  if not r.SetTrackStateChunk(tr, chunk, false) then fail('REAPER did not accept the track state') end
  return track_info(tr)
end

return rx
