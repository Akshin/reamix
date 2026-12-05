// REAPER controls above Claude's prompt: play, stop, undo, redo and A/B of the last edit.
// Shown only while the reamix bridge runs in REAPER. Every press runs the reamix command, so an undo or
// a redo keeps the snapshots and the edit log in step (reamix changes does not take it for a hand edit).
// The bridge's heartbeat (~/.reamix/.ipc/alive.json) says what is playing and what undo and redo would
// take; it is written at once when either changes, so the space bar or Cmd+Z in REAPER show here too.
import type { EngineInterface, Register } from 'claude-code'

type Beat = {
  time: number
  project?: string
  play?: number
  undo?: string
  redo?: string
  preview?: string
}

// A heartbeat older than this: the bridge is gone (it beats every 2 s).
const STALE_SECONDS = 6
const POLL_MS = 1000
// rx.scratch leaves these in the history; they are nobody's change.
const isScratch = (label?: string) =>
  label === undefined || label === 'reamix: scratch' || label === 'reamix: служебное действие'
const isEdit = (label?: string) => !isScratch(label) && label!.startsWith('reamix: ')
const short = (label: string) => {
  const name = label.replace(/^reamix: /, '')
  return name.length > 48 ? `${name.slice(0, 47)}…` : name
}
const parent = (path: string) => path.replace(/[\\/]+[^\\/]*[\\/]*$/, '')
const baseName = (path: string) => path.split(/[\\/]/).pop() ?? path

let beat: Beat | null = null
let seen = ''
let busy = ''
let reamix: string[] | null = null
let alivePath = ''
let timer: { cancel: () => void } | null = null

// One session per module instance: the state below is that session's.
async function locate($: EngineInterface) {
  const home = (await $.env.get('HOME')) || (await $.env.get('USERPROFILE')) || ''
  const data = (await $.env.get('REAMIX_DATA')) || `${home}/.reamix`
  alivePath = `${data}/.ipc/alive.json`
  // The reamix plugin carries bin/reamix at its root; a checkout links controls/ on its own,
  // one folder below the root.
  const windows = (await $.session.machine()).sysname === 'Windows_NT'
  let root: string = $.plugin.root
  try {
    root = (await $.fs.stat(root, { resolve: true })).realPath ?? root
  } catch {}
  for (const base of [root, parent(root)]) {
    const launcher = `${base}/bin/reamix`
    try {
      await $.fs.stat(launcher)
      reamix = windows ? ['bash', launcher] : [launcher]
      return
    } catch {}
  }
}

async function poll($: EngineInterface) {
  let next: Beat | null = null
  try {
    const read: Beat = JSON.parse(await $.fs.read(alivePath))
    const now = (await $.clock.now()) / 1000
    if (now - read.time < STALE_SECONDS) next = read
  } catch {
    // Gone, or caught mid-rename on Windows: the next poll tells.
    next = beat && (await $.clock.now()) / 1000 - beat.time < STALE_SECONDS ? beat : null
  }
  const key = next ? `${next.project}|${next.play}|${next.undo}|${next.redo}|${next.preview}` : ''
  beat = next
  if (key !== seen) {
    seen = key
    $.ui.invalidate('ui.render')
  }
}

async function press($: EngineInterface, label: string, args: string[]) {
  if (busy || !reamix) return
  busy = label
  $.ui.invalidate('ui.render')
  try {
    const ran = await $.process.run([...reamix, ...args, '--any-project'], { timeoutMs: 30000 })
    const said = (ran.exitCode === 0 ? ran.stdout : ran.stderr || ran.stdout).trim().split('\n').pop() ?? ''
    // play and stop speak for themselves; the history steps say what they took.
    if (ran.exitCode !== 0 || !['play', 'stop'].includes(args[0] ?? '')) {
      $.ui.toast(`REAPER: ${said.replace(/^error: /, '')}`, { timeoutMs: 4000 })
    }
  } catch (err) {
    $.ui.toast(`REAPER: ${String(err)}`, { timeoutMs: 4000 })
  } finally {
    busy = ''
    await poll($)
    $.ui.invalidate('ui.render')
  }
}


export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await locate($)
    timer?.cancel()
    timer = $.clock.every(POLL_MS, () => {
      void poll($)
    })
    await poll($)
    return next(e)
  })

  on('session.end', async ($, e, next) => {
    timer?.cancel()
    timer = null
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, ($, e, next) => {
    if (!beat || !reamix || e.props.hasSurvey) return next(e)
    const { Box, Button, Text } = $.ui.resolve(e)
    const playing = ((beat.play ?? 0) & 1) === 1
    const canUndo = !isScratch(beat.undo)
    const canRedo = !isScratch(beat.redo)
    const before = beat.preview
    // A/B compares the last reamix edit: while "before" is on, or when an edit is on top of the history.
    const canAB = !!before || isEdit(beat.undo)
    const status = busy
      ? `${busy}…`
      : before
        ? `hearing BEFORE "${short(before)}"`
        : playing
          ? `playing · ${baseName(beat.project ?? '')}`
          : baseName(beat.project ?? '')
    return (
      <Box flexDirection="row" columnGap={1} alignItems="center">
        <Text bold>REAPER</Text>
        <Button key="play" label={playing ? '▶ Playing' : '▶ Play'} dimColor={playing} onPress={() => press($, 'play', ['play'])} />
        <Button key="stop" label="■ Stop" dimColor={!playing} onPress={() => press($, 'stop', ['stop'])} />
        <Button key="undo" label="↶ Undo" dimColor={!canUndo} onPress={() => press($, 'undo', ['undo', '--any'])} />
        <Button key="redo" label="↷ Redo" dimColor={!canRedo} onPress={() => press($, 'redo', ['redo'])} />
        {canAB ? (
          <Button key="ab" label={before ? 'A/B: before' : 'A/B: after'} onPress={() => press($, 'A/B', ['ab'])} />
        ) : null}
        <Text dimColor>{status}</Text>
      </Box>
    )
  })
}
