-- reamix: the bridge between REAPER and the CLI.
-- Runs in the background (defer), waits for .ipc/request.lua, runs it as Lua code
-- and writes the response to .ipc/response.json. Protocol: docs/architecture.md.
-- REAPER runs the copy in ~/.reamix/bridge, and .ipc is next to that folder: ~/.reamix/.ipc.

local VERSION = 7

-- REAPER on Windows: GetOS() is "Win64" or "Win32" there ("macOS-arm64" or "OSX64" on a Mac). Paths take \
-- as well as /, and a file cannot be renamed over an existing one.
local WINDOWS = reaper.GetOS():find('^[Ww]in') ~= nil

-- A name added to a path with the separator the path already uses: \ for a Windows path written with \
-- only, / otherwise (always on macOS, where every absolute path has a /).
local function join(base, name)
  local sep = base:find('\\', 1, true) and not base:find('/', 1, true) and '\\' or '/'
  return base .. sep .. name
end

local source = debug.getinfo(1, 'S').source:gsub('^@', '')
local bridge_dir = source:match('^(.*)[/\\][^/\\]*$')
local root = bridge_dir:match('^(.*)[/\\][^/\\]*$')
local ipc = join(root, '.ipc')

local req_path = join(ipc, 'request.lua')
local resp_path = join(ipc, 'response.json')
local alive_path = join(ipc, 'alive.json')

local json = dofile(join(bridge_dir, 'json.lua'))

-- ── What a request sees ──────────────────────────────────────────────────
-- Request code is whatever the CLI sends, and Claude writes much of it (reamix do, reamix eval). It
-- gets a whitelist instead of the bridge's globals: rx, json, A, the reaper.* API without the functions
-- below, math, string, table, utf8, coroutine, the base functions, and os with only the clock. No io,
-- os.execute, debug, package/require, dofile/loadfile; load takes text only, into this same environment.
-- lib.lua and import.lua are our own code and keep the full environment: they read and write files.
--
-- This is NOT a sandbox. It closes the obvious path from a request to a shell, nothing more: the
-- REAPER API itself writes files (it saves a project or renders anywhere it is told), runs any action,
-- including scripts already registered in REAPER, and rx.* functions write files where they are told.
--
-- reaper.* functions a request does not get:
--   ExecProcess            (REAPER) runs a command line
--   CF_ShellExecute        (SWS) opens a file, program or URL with the system
--   BR_Win32_ShellExecute  (SWS) the same through ShellExecute
--   AddRemoveReaScript     (REAPER) registers any script file as an action, and Main_OnCommand
--                          would then run it with the full environment
-- and any other name with "Exec" or "Shell" in it: a function an extension adds later under such a name.
local BLOCKED = { ExecProcess = true, CF_ShellExecute = true, BR_Win32_ShellExecute = true, AddRemoveReaScript = true }

local function blocked(name)
  return type(name) == 'string' and (BLOCKED[name] or name:find('Exec') or name:find('Shell')) and true or false
end

local function copy(t)
  local out = {}
  for k, v in pairs(t) do out[k] = v end
  return out
end

-- The whitelist, built once.
local SAFE = {
  reaper = {},
  json = copy(json),
  os = { time = os.time, clock = os.clock, date = os.date, difftime = os.difftime },
}
for name, value in pairs(reaper) do
  if not blocked(name) then SAFE.reaper[name] = value end
end
for _, name in ipairs({ 'math', 'string', 'table', 'utf8', 'coroutine' }) do SAFE[name] = copy(_G[name]) end
for _, name in ipairs({
  'pairs', 'ipairs', 'next', 'select', 'type', 'tostring', 'tonumber', 'error', 'assert', 'pcall', 'xpcall',
  'setmetatable', 'getmetatable', 'rawget', 'rawset', 'rawequal', 'rawlen', 'print',
}) do
  SAFE[name] = _G[name]
end

-- Fresh tables per request, library tables included: what one request sets or replaces (a global,
-- string.format, json.encode) does not reach the next request, lib.lua or the response encoder.
local function request_env(rx)
  local env = {}
  for name, value in pairs(SAFE) do env[name] = type(value) == 'table' and copy(value) or value end
  env.rx, env.A = rx, json.array
  env._G = env
  env.load = function(chunk, name) return load(chunk, name, 't', env) end
  return env
end

reaper.RecursiveCreateDirectory(ipc, 0)
-- A request left over from the previous run must not be run: it may be stale.
os.remove(req_path)

-- An instance started later displaces the previous one. The mark must differ from the previous
-- instance's even when the clock has not moved (a --@reload runs within the same tick).
local previous = reaper.GetExtState('reamix', 'instance')
local instance
repeat
  instance = string.format('%.6f/%d', reaper.time_precise(), math.random(0, 0x3fffffff))
until instance ~= previous
reaper.SetExtState('reamix', 'instance', instance, false)

-- Project change count at the last "after" snapshot: if it has not moved,
-- the next edit needs no "before" snapshot.
local last_snap = {}

-- A response or a heartbeat is written to a temporary file and renamed over the old one, so a reader
-- never sees half a file. On macOS the rename replaces the old file in one step: a reader never finds
-- the file missing, which the CLI would take for a stopped bridge. On Windows rename fails while the old
-- file exists: it is removed first (for that moment a reader finds no file), and while a reader holds it
-- open even that fails. A file that could not be put in place waits in pending and is tried again on the
-- next tick: a failed write never stops the bridge.
local pending = {}

local function put(path, text)
  local tmp = path .. '.tmp'
  -- Binary: in text mode Windows would write \r\n.
  local f = io.open(tmp, 'wb')
  if not f then return false end
  local written = f:write(text)
  f:close()
  if not written then return false end
  if os.rename(tmp, path) then return true end
  os.remove(path)
  return os.rename(tmp, path) ~= nil
end

local function write_atomic(path, text)
  local ok, done = pcall(put, path, text)
  if ok and done then pending[path] = nil else pending[path] = text end
end

local function flush()
  for path, text in pairs(pending) do write_atomic(path, text) end
end

local function project_path()
  local _, path = reaper.EnumProjects(-1)
  return path or ''
end

local function dirname(path)
  return path:match('^(.*)[/\\][^/\\]*$') or ''
end

-- How a path compares: letter case does not matter (the default on macOS and Windows), and on
-- Windows \ and / are the same separator.
local function path_key(path)
  path = path:lower()
  if WINDOWS then path = path:gsub('\\', '/') end
  return path
end

-- The active project must be in the folder the CLI was called from (or above it).
local function check_project(expected)
  local path = project_path()
  if path == '' then return 'the active project in REAPER is not saved' end
  local dir, want = path_key(dirname(path)), path_key(expected)
  if want == dir or want:sub(1, #dir + 1) == dir .. '/' then return nil end
  return 'the active project in REAPER is ' .. path .. ', but the command was called from ' .. expected
end

-- Header values end at the line end; a \r before it (a request written on Windows) is not part of them.
local function header(text, name)
  local value = text:match('%-%-@' .. name .. ' ([^\n]*)')
  return value and (value:gsub('\r$', ''))
end

-- A header without a value, on a line of its own.
local function flag(text, name)
  return text:find('%-%-@' .. name .. '\r?\n') ~= nil
end

local function handle(text)
  local t0 = reaper.time_precise()
  local resp = { id = header(text, 'id') or '' }
  local undo, snap, expected = header(text, 'undo'), header(text, 'snap'), header(text, 'project')

  local function run()
    if flag(text, 'reload') then
      -- The bridge's own file runs anew: the new instance displaces this one (see tick).
      dofile(source)
      return true
    end
    if expected then
      local mismatch = check_project(expected)
      if mismatch then error(mismatch, 0) end
    end
    -- lib.lua is re-read on every request: edits to it don't need a bridge restart.
    local rx = assert(loadfile(join(bridge_dir, 'lib.lua')))(json, root, { releases = true })
    local env = request_env(rx)
    local chunk, syntax = load(text, '=request', 't', env)
    if not chunk then error(syntax, 0) end

    -- Temporary tracks their own request did not remove (the CLI was interrupted) go before the snapshot and the edit.
    if rx.temp_cleanup then rx.temp_cleanup(2) end

    local proj = project_path()
    if snap and last_snap[proj] ~= reaper.GetProjectStateChangeCount(0) then
      resp.snap_before = rx.snapshot(join(snap, 'before'))
    end

    local label
    if undo then
      rx.ensure_no_preview()
      label = 'reamix: ' .. undo
      reaper.Undo_BeginBlock2(0)
      reaper.PreventUIRefresh(1)
    end
    -- A traceback is only needed for unexpected errors; lib.lua throws expected ones as a table.
    local ok, result = xpcall(chunk, function(e)
      if type(e) == 'table' and e.reamix then return e.reamix end
      return debug.traceback(tostring(e), 2)
    end)
    -- An audio device opened to write parameters is closed before the undo block ends.
    rx.release()
    if #rx.warnings > 0 then resp.warnings = rx.warnings end
    if undo then
      reaper.PreventUIRefresh(-1)
      reaper.Undo_EndBlock2(0, label, -1)
      -- The edit failed midway: undo what was already applied, and leave nothing in redo that
      -- would bring the half-done edit back (rx.drop_last).
      if not ok and reaper.Undo_CanUndo2(0) == label then
        rx.drop_last()
        resp.rolled_back = true
      end
      reaper.UpdateArrange()
      reaper.TrackList_AdjustWindows(false)
    end
    if not ok then error(result, 0) end

    if snap then
      resp.snap_after = rx.snapshot(join(snap, 'after'))
      last_snap[proj] = reaper.GetProjectStateChangeCount(0)
    end
    return result
  end

  local ok, result = xpcall(run, function(e) return tostring(e) end)
  resp.ok = ok
  if ok then resp.result = result else resp.error = result end
  resp.project = project_path()
  resp.rev = reaper.GetProjectStateChangeCount(0)
  resp.ms = math.floor((reaper.time_precise() - t0) * 1000 + 0.5)

  local encoded_ok, encoded = pcall(json.encode, resp)
  if not encoded_ok then
    encoded = json.encode({ id = resp.id, ok = false, error = 'result cannot be serialized: ' .. tostring(encoded) })
  end
  write_atomic(resp_path, encoded)
end

-- The "before" edit of reamix ab while it is on (rx.preview: it must still be next in redo).
local function preview_label()
  local label = reaper.GetExtState('reamix', 'preview')
  if label ~= '' and label == reaper.Undo_CanRedo2(0) then return label end
  return nil
end

local function heartbeat()
  write_atomic(alive_path, json.encode({
    version = VERSION,
    file = source,
    time = os.time(),
    project = project_path(),
    rev = reaper.GetProjectStateChangeCount(0),
    -- For the controls beside Claude's prompt: playback (GetPlayState: 1 playing, 2 paused, 4 recording)
    -- and what undo and redo would take.
    play = reaper.GetPlayState(),
    undo = reaper.Undo_CanUndo2(0),
    redo = reaper.Undo_CanRedo2(0),
    preview = preview_label(),
  }))
end

local last_beat = -math.huge
local last_seen = nil

-- The text of a new request, or nil.
local function take_request()
  -- Binary, as it is written: Windows text mode would stop at a Ctrl-Z byte. header() and flag() take \r\n.
  local f = io.open(req_path, 'rb')
  if not f then return nil end
  local text = f:read('a')
  f:close()
  if not text then return nil end
  os.remove(req_path)
  -- Windows may refuse to delete the file for a moment (a virus scanner holding it): a request found
  -- again is not run a second time. The id is kept in an ExtState, so an instance started by
  -- --@reload knows it too.
  local id = header(text, 'id')
  if id ~= nil and id == reaper.GetExtState('reamix', 'request') then return nil end
  if id then reaper.SetExtState('reamix', 'request', id, false) end
  return text
end

local function tick()
  if reaper.GetExtState('reamix', 'instance') ~= instance then
    -- A newer instance took over (--@reload). The reload's own response may still wait in pending:
    -- one last try. The heartbeat is the new instance's now, and this loop ends here.
    local text = pending[resp_path]
    if text then pcall(put, resp_path, text) end
    return
  end
  local text = take_request()
  -- A client waits for its response holding the exchange lock: a new request means the previous client
  -- gave up. Its response, still waiting in pending, would only reach the new client, which removes a
  -- response with another id, perhaps just as its own one is put in place.
  if text then pending[resp_path] = nil end
  flush()
  if text then handle(text) end
  local now = reaper.time_precise()
  -- Playback started or stopped, or the project changed (an edit, an undo): beat at once, so the controls
  -- beside Claude's prompt follow the space bar and Cmd+Z in REAPER too. Both calls are cheap.
  local seen = reaper.GetPlayState() .. ':' .. reaper.GetProjectStateChangeCount(0)
  if now - last_beat >= 2 or seen ~= last_seen then
    last_beat, last_seen = now, seen
    heartbeat()
  end
  reaper.defer(tick)
end

reaper.atexit(function()
  if reaper.GetExtState('reamix', 'instance') == instance then os.remove(alive_path) end
end)

tick()
