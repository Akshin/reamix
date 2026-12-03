-- reamix: the bridge between REAPER and the CLI.
-- Runs in the background (defer), waits for .ipc/request.lua, runs it as Lua code
-- and writes the response to .ipc/response.json. Protocol: docs/architecture.md.
-- REAPER runs the copy in ~/.reamix/bridge, and .ipc is next to that folder: ~/.reamix/.ipc.

local VERSION = 4

local source = debug.getinfo(1, 'S').source:gsub('^@', '')
local bridge_dir = source:match('^(.*)[/\\][^/\\]*$')
local root = bridge_dir:match('^(.*)[/\\][^/\\]*$')
local ipc = root .. '/.ipc'

local req_path = ipc .. '/request.lua'
local resp_path = ipc .. '/response.json'
local alive_path = ipc .. '/alive.json'

local json = dofile(bridge_dir .. '/json.lua')

reaper.RecursiveCreateDirectory(ipc, 0)
-- A request left over from the previous run must not be run: it may be stale.
os.remove(req_path)

-- An instance started later displaces the previous one.
local instance = tostring(reaper.time_precise())
reaper.SetExtState('reamix', 'instance', instance, false)

-- Project change count at the last "after" snapshot: if it has not moved,
-- the next edit needs no "before" snapshot.
local last_snap = {}

local function write_atomic(path, text)
  local tmp = path .. '.tmp'
  local f = assert(io.open(tmp, 'w'))
  f:write(text)
  f:close()
  os.remove(path)
  assert(os.rename(tmp, path))
end

local function project_path()
  local _, path = reaper.EnumProjects(-1)
  return path or ''
end

local function dirname(path)
  return path:match('^(.*)[/\\][^/\\]*$') or ''
end

-- The active project must be in the folder the CLI was called from (or above it).
local function check_project(expected)
  local path = project_path()
  if path == '' then return 'the active project in REAPER is not saved' end
  local dir, want = dirname(path):lower(), expected:lower()
  if want == dir or want:sub(1, #dir + 1) == dir .. '/' then return nil end
  return 'the active project in REAPER is ' .. path .. ', but the command was called from ' .. expected
end

local function header(text, name)
  return text:match('%-%-@' .. name .. ' ([^\n]*)')
end

-- A header without a value, on a line of its own.
local function flag(text, name)
  return text:find('%-%-@' .. name .. '\n') ~= nil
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
    local rx = assert(loadfile(bridge_dir .. '/lib.lua'))(json, root, { releases = true })
    local env = setmetatable({ rx = rx, json = json, A = json.array }, { __index = _G })
    local chunk, syntax = load(text, '=request', 't', env)
    if not chunk then error(syntax, 0) end

    -- Temporary tracks their own request did not remove (the CLI was interrupted) go before the snapshot and the edit.
    if rx.temp_cleanup then rx.temp_cleanup(2) end

    local proj = project_path()
    if snap and last_snap[proj] ~= reaper.GetProjectStateChangeCount(0) then
      resp.snap_before = rx.snapshot(snap .. '/before')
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
      -- The edit failed midway: undo what was already applied.
      if not ok and reaper.Undo_CanUndo2(0) == label then
        reaper.Undo_DoUndo2(0)
        resp.rolled_back = true
      end
      reaper.UpdateArrange()
      reaper.TrackList_AdjustWindows(false)
    end
    if not ok then error(result, 0) end

    if snap then
      resp.snap_after = rx.snapshot(snap .. '/after')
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

local function heartbeat()
  write_atomic(alive_path, json.encode({
    version = VERSION,
    file = source,
    time = os.time(),
    project = project_path(),
    rev = reaper.GetProjectStateChangeCount(0),
  }))
end

local last_beat = -math.huge

local function tick()
  if reaper.GetExtState('reamix', 'instance') ~= instance then return end
  local f = io.open(req_path, 'r')
  if f then
    local text = f:read('a')
    f:close()
    os.remove(req_path)
    handle(text)
  end
  local now = reaper.time_precise()
  if now - last_beat >= 2 then
    last_beat = now
    heartbeat()
  end
  reaper.defer(tick)
end

reaper.atexit(function()
  if reaper.GetExtState('reamix', 'instance') == instance then os.remove(alive_path) end
end)

tick()
