import { expect, test } from 'claude-code/testing'

const BAND = {
  plugin: 'reamix-controls',
  surface: 'desktop',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 10 },
    view: {},
  },
} as const

const NOW_MS = 1_800_000_000_000

// The engine as the controls meet it: a home folder, a launcher at the plugin's root, a heartbeat.
function engine(on: any, beat: object | null, ran: string[][], said = 'undone: reamix: mute') {
  on('env.get', (_: unknown, e: { name: string }) => ({ value: e.name === 'HOME' ? '/home/u' : undefined }))
  on('session.machine', () => ({ value: { sysname: 'Darwin', release: '24', machine: 'arm64', tools: [] } }))
  on('fs.stat', (_: unknown, e: { path: string }) =>
    e.path.endsWith('/bin/reamix') || !e.path.includes('bin')
      ? { value: { type: 'file', size: 1, realPath: e.path } }
      : { deny: 'no such file' },
  )
  on('fs.read', (_: unknown, e: { path: string }) =>
    e.path === '/home/u/.reamix/.ipc/alive.json' && beat
      ? { value: JSON.stringify(beat) }
      : { deny: 'no such file' },
  )
  on('clock.now', () => ({ value: NOW_MS }))
  on('clock.every', () => ({ value: undefined }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('process.run', (_: unknown, e: { argv: string[] }) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: `${said}\n`, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('ui.toast', () => ({ value: undefined }))
}

const fresh = (extra: object) => ({ time: NOW_MS / 1000 - 1, project: '/songs/a/a.rpp', play: 0, ...extra })

test('the controls run reamix with the whole history: undo --any, redo, play, stop', async ($, on) => {
  const ran: string[][] = []
  engine(on, fresh({ undo: 'reamix: mute', redo: 'reamix: louder' }), ran)
  await $.session.start({ cwd: '/songs/a', surface: 'desktop', isInteractive: true })

  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Text', text: /REAPER/ }))?.text).toBe('REAPER')
  for (const key of ['play', 'stop', 'undo', 'redo', 'ab']) await ui.press({ key })
  expect(ran.map(argv => argv.slice(1).join(' '))).toEqual([
    'play --any-project',
    'stop --any-project',
    'undo --any --any-project',
    'redo --any-project',
    'ab --any-project',
  ])
  expect(ran[0]?.[0]).toMatch(/\/bin\/reamix$/)
  await ui.unmount()
})

test('nothing is drawn while the bridge is not running', async ($, on) => {
  engine(on, null, [])
  await $.session.start({ cwd: '/songs/a', surface: 'desktop', isInteractive: true })
  const ui = await $.ui.mount(BAND)
  expect(await ui.find({ type: 'Button' })).toBeUndefined()
  await ui.unmount()
})

test('a stale heartbeat is a stopped bridge', async ($, on) => {
  engine(on, { ...fresh({}), time: NOW_MS / 1000 - 60 }, [])
  await $.session.start({ cwd: '/songs/a', surface: 'desktop', isInteractive: true })
  const ui = await $.ui.mount(BAND)
  expect(await ui.find({ type: 'Button' })).toBeUndefined()
  await ui.unmount()
})

test('A/B shows only for a reamix edit, and says when "before" is on', async ($, on) => {
  engine(on, fresh({ undo: 'Track volume change', play: 1 }), [])
  await $.session.start({ cwd: '/songs/a', surface: 'desktop', isInteractive: true })
  const ui = await $.ui.mount(BAND)
  expect(await ui.find({ type: 'Button', key: 'ab' })).toBeUndefined()
  expect((await ui.find({ type: 'Text', text: /playing/ }))?.text).toBe('playing · a.rpp')
  await ui.unmount()
})

test('while "before" is on the band says which edit is heard without it', async ($, on) => {
  engine(on, fresh({ undo: 'reamix: first', redo: 'reamix: quieter kick', preview: 'reamix: quieter kick' }), [])
  await $.session.start({ cwd: '/songs/a', surface: 'desktop', isInteractive: true })
  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Button', key: 'ab' }))?.props.label).toBe('A/B: before')
  expect((await ui.find({ type: 'Text', text: /BEFORE/ }))?.text).toBe('hearing BEFORE "quieter kick"')
  await ui.unmount()
})
