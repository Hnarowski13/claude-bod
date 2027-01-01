import { expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'
import type { On } from 'claude-code'

import type { Focus, Nudge, SessionWork, Tasks } from '../types'
import { bandRoom, calendarTime, cardTextRows, categoryDescription, fitter, plainTitle, prBar, songFor, workDescription, wrappedRows } from './register'

const BAND = {
  plugin: 'bod',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isWorking: false,
    maxRows: 6,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 6 },
    view: {},
  },
} as const
const PROMPT = { text: 'fix the bug', wait: false, origin: { kind: 'composer' } } as const
// What's added to the chat under every refusal: the prompt, to copy.
const REPEATED = '🟡🟡🟡 Your prompt: fix the bug'
const START = 1_000_000
// `/bod <args>` as she'd type it.
const BOD = (args: string) =>
  ({ command: 'bod', args, origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } }) as const
const SESSION = { cwd: '/repo', surface: 'terminal', isInteractive: true } as const

// Stands in for bod.py: holds the nudge on show and answers each command as
// the script would, with the mocked clock as its time.
const fakeBod = (on: On, clock: { now: () => number }, first: Omit<Nudge, 'started'> | null) => {
  const world = {
    nudge: first === null ? null : ({ ...first, started: null } as Nudge),
    commands: [] as string[],
    toasts: [] as string[],
    sounds: 0,
    // Every sound file afplay was asked to play, in order.
    played: [] as string[],
    // Everything said out loud, with its voice, in order; and whether saying it fails.
    spoken: [] as string[],
    isMute: false,
    // Every calendar event the mod asked the Google Calendar connector for; and whether that fails.
    calendar: [] as Record<string, unknown>[],
    isCalendarDown: false,
    // The events already on it, as the connector lists them.
    events: [] as { id: string; summary: string; description?: string }[],
    // Whether the next tick that gives a session id is to update the calendar
    // (cleared once said), and what `worked-on` prints.
    isCalendarDue: false,
    work: null as SessionWork | null,
    // What the model answers when asked to sum a sesh up (null: it can't), and what it was asked.
    summary: null as string | null,
    summaryPrompts: [] as string[],
    // Each change of the terminal's background the mod asked for, in order.
    backgrounds: [] as string[],
    // The clips the mod played itself, and whether its music is playing now.
    clips: [] as unknown[],
    isMusicOn: false,
    // Her answer to the desk question (null: it's closed, or can't be shown), and every question asked.
    answer: "Yes, I'm at my desk" as string | null,
    asked: [] as string[],
    // Whether exercises are switched on, and her answer to turning them back on (null: closed).
    move: 'on' as 'on' | 'off',
    moveAnswer: 'Yes, turn them on' as string | null,
    // Today's checklist, as bod.py would print it; null leaves it out.
    tasks: null as Tasks | null,
    // Whether bod.py's next answer to a tick that gives a session id is to ask
    // if the break should be an hour (cleared once said), and the ids the ticks gave.
    isBodyQuestionDue: false,
    tickIds: [] as string[],
    // Why bod.py says a focus session can't start; '' when it can.
    focusRefusal: '',
    // Whether bod.py lets this session count down the end of wrap-up.
    isCounter: true,
    // What the next tick says to play for the focus session, as bod.py would; cleared once said.
    focusSound: null as 'wrap-up' | 'last-minute' | 'break' | 'break-over' | null,
    // Whether `/bod sounds` is on.
    hasSounds: true,
    hasBeeped: false,
    // Wide enough for the engine to place a panel the mod opens on its own.
    isWide: false,
    isPanelOpen: false,
    // Every pane the mod asked the engine to open, as it asked.
    opens: [] as unknown[],
    isBroken: false,
    // claude-limit.py: what it prints, '' when this session is within the cap.
    limit: '',
    refilled: [] as string[],
    // The prompts the mod sent bod.py for the focus session's log.
    notes: [] as string[],
    // The lines the mod added to the chat.
    logs: [] as string[],
    // When the move nudge is due, as bod.py would send it.
    next: null as { move?: number; kind?: number } | null,
    paused: false,
    // Seconds worked today, as bod.py would count them; undefined leaves it out.
    worked: undefined as number | undefined,
    // Today's merged PRs against the cap, as bod.py would count them; null leaves it out.
    merged: null as { count: number; cap: number } | null,
    // Why bod.py says prompts are refused (past the daily cap); null lets them through.
    locked: null as string | null,
    // The focus session, as bod.py would print it; null leaves it out.
    focus: null as Focus | null,
    // How many times she's said "not now" today, as bod.py would count them.
    skips: 0,
    // What the status line says, as the engine would draw it.
    status: undefined as string | undefined,
    // A nudge bod.py puts on show once the clock reaches `at`.
    due: null as { at: number; nudge: Nudge } | null,
  }
  // $.store, kept in memory: where the band's learned room goes.
  mock.store(on)

  on('session.start', () => ({ cwd: '/repo' }))
  on('session.end', (_$, e) => ({ sessionId: e.sessionId }))
  // What the engine draws when the mod has nothing to show: an empty band.
  on('ui.render', ($, e) => {
    const { Box } = $.ui.resolve(e)

    return <Box />
  })
  on('command.register', (_$, e) => ({ value: { command: e.name } }))
  on('session.id', () => ({ value: 'session-1' }))
  on('prompt.submit', (_$, e) => ({ text: e.text }))
  on('prompt.fill', (_$, e) => {
    world.refilled.push(e.text)

    return { isFilled: true }
  })
  on('ui.open', (_$, e) => {
    world.isPanelOpen = true
    world.opens.push(e)

    return { value: world.isWide ? { isPlaced: true } : { isPlaced: false, reason: 'narrow' } }
  })
  on('ui.close', () => {
    world.isPanelOpen = false

    return { value: undefined }
  })
  on('ui.panes', () => ({
    value: world.isPanelOpen
      ? [{ id: 'bod', title: 'Claude Bod', isShown: true, isFocused: true, isPlaced: world.isWide }]
      : [],
  }))
  on('ui.status', (_$, e) => {
    world.status = e.text

    return { value: undefined }
  })
  on('ui.log', (_$, e) => {
    world.logs.push(e.text)

    return { value: undefined }
  })
  on('ui.toast', (_$, e) => {
    world.toasts.push(e.text)

    return { value: undefined }
  })
  // `$.ui.ask` is a call of the AskUserQuestion tool.
  on('tool.call', { tool: 'AskUserQuestion' }, (_$, e) => {
    const question = e.questions[0]?.question ?? ''

    world.asked.push(question)
    const answer = question === 'Exercises are off. Turn bod move on?' ? world.moveAnswer : world.answer

    if (answer === null) {
      return { deny: 'dismissed' }
    }

    return { result: { questions: e.questions, answers: { [question]: answer } } }
  })
  on('audio.speak', (_$, e) => {
    if (world.isMute) {
      throw new Error('the voice is not installed')
    }

    world.spoken.push(`${e.voice}: ${e.text}`)

    return { value: { via: 'system' } }
  })
  on('mcp.call', (_$, e) => {
    if (world.isCalendarDown) {
      throw new Error('not connected')
    }

    world.calendar.push({ server: e.server, tool: e.tool, ...e.args })

    const content = e.tool === 'list_events' ? [{ type: 'text' as const, text: JSON.stringify({ events: world.events }) }] : []

    return { value: { content, isError: false } }
  })
  on('model.complete', (_$, e) => {
    world.summaryPrompts.push(String(e.prompt))

    const usage = { input_tokens: 0, output_tokens: 0, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 }

    return { value: world.summary === null ? { isAnswered: false, reason: 'empty-reply', usage } : { isAnswered: true, text: world.summary, usage } }
  })
  // A loop plays until it's stopped, as the engine's does.
  on('audio.play', async (_$, e, next) => {
    world.clips.push(e.clip)
    world.isMusicOn = true

    await new Promise<void>(resolve => next.signal.addEventListener('abort', () => resolve()))
    world.isMusicOn = false

    return { value: undefined }
  })
  on('process.run', (_$, e) => {
    const [program, script, command] = e.argv
    const ok = (stdout: string) => ({
      value: { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false },
    })

    if (program === 'git') {
      return ok('/repo\n')
    }

    if (program === 'afplay') {
      world.sounds += 1
      world.played.push(e.argv[1] ?? '')

      return ok('')
    }

    if (script?.endsWith('break-background.py')) {
      world.backgrounds.push(command ?? '')

      return ok('')
    }

    if (script?.endsWith('claude-limit.py')) {
      return world.isBroken ? { value: { exitCode: 1, stdout: '', stderr: 'boom', isStdoutTruncated: false, isStderrTruncated: false } } : ok(world.limit)
    }

    if (command === 'settings') {
      return ok('Claude Bod is on easy.\n')
    }

    if (command === 'choices') {
      return ok(JSON.stringify({
        settings: { level: 'easy', move: world.move, every: 5, kindness: 'on', kind: 15, check: 'on', music: 'on', focus: 'on', sounds: world.hasSounds ? 'on' : 'off', claudes: 5, snooze: 5 },
        choices: { level: ['gentle', 'easy', 'medium', 'hard'], move: ['on', 'off'], every: [5, 10, 15], kindness: ['on', 'off'], kind: [5, 10, 15, 30, 45], check: ['on', 'off'], music: ['on', 'off'], focus: ['on', 'off'], sounds: ['on', 'off'], claudes: Array.from({ length: 10 }, (_, i) => i + 1), snooze: [2, 5, 10, 15] },
      }))
    }

    if (command === 'info') {
      return ok('Claude Bod settings:\n- Claude cap: 5\n')
    }

    if (command === 'level' || command === 'every' || command === 'kind' || command === 'move' || command === 'check' || command === 'music' || command === 'claudes' || (command === 'snooze' && e.argv.length > 3)) {
      world.commands.push(e.argv.slice(2).join(' '))

      return ok(`Claude Bod is on ${e.argv.slice(3).join(' ')}.\n`)
    }

    if (command === 'sounds') {
      world.hasSounds = e.argv[3] === 'on'

      return ok(`Focus session sounds are ${e.argv[3]}.\n`)
    }

    if (command === 'show') {
      world.commands.push(e.argv.slice(2).join(' '))

      return ok(JSON.stringify({ phase: 'break', ends: clock.now() + 20_000, goal: null, minutes: null, line: '🎯 Focus session over.', stretches: ['forward fold', 'cat-cow', 'cobra'] }))
    }

    if (command === 'note') {
      world.notes.push(e.init?.stdin ?? '')

      return ok('')
    }

    if (command === 'undo' || (command === 'tasks' && e.argv[3] === 'clear')) {
      world.commands.push(e.argv.slice(2).join(' '))

      if (world.tasks) {
        world.tasks = { rows: world.tasks.rows.map(row => ({ ...row, times: 0 })), left: 0 }
      }

      return ok(command === 'undo' ? 'Removed go for a walk · 0 sessions to use\n' : 'Cleared · 0 sessions to use\n')
    }

    if (command === 'did' && e.argv[3] === 'nap') {
      world.commands.push(e.argv.slice(2).join(' '))

      return ok('What did you do? Pick one: /bod did walk\n')
    }

    if (command === 'did' || command === 'tasks') {
      world.commands.push(e.argv.slice(2).join(' '))

      if (command === 'did' && world.tasks) {
        const { rows, left } = world.tasks
        world.tasks = { rows: rows.map(row => (row.name === e.argv[3] ? { ...row, times: row.times + 1 } : row)), left: left + 1 }
      }

      if (command === 'did' && world.focus) {
        world.focus = { ...world.focus, earned: (world.focus.earned ?? 0) + 1 }
      }

      return ok(command === 'did' ? '✅ go for a walk · 1 session to use\n' : "Today's tasks:\n[x] go for a walk\n")
    }

    if (command === 'recall' || command === 'log') {
      world.commands.push(e.argv.slice(2).join(' '))

      return ok('Today\'s focus sessions:\n')
    }

    if (command === 'out') {
      world.commands.push(e.argv.slice(2).join(' '))
      world.focus =
        e.argv[3] === 'emergency'
          ? null
          : { phase: 'out', ends: clock.now() + 30 * 60 * 1000, goal: e.argv.slice(4).join(' '), line: "🚶 You're on a forced break." }
      world.locked = world.focus === null ? null : "You're on a forced break."

      return ok('Said.\n')
    }

    if (command === 'longer') {
      world.commands.push('longer')
      world.focus = { phase: 'out', ends: clock.now() + 60 * 60 * 1000, goal: 'take care of your body', line: "🚶 You're on a forced break." }

      return ok('🚶 Your break is now an hour.\n')
    }

    if (command === 'worked-on') {
      return ok(JSON.stringify(world.work))
    }

    if (command === 'focus-check') {
      return ok(world.focusRefusal)
    }

    if (command === 'hush') {
      world.commands.push('hush')
      world.focus = world.focus && { ...world.focus, hushed: true }

      return ok('🤫 No music this session.\n')
    }

    if (command === 'focus' && e.argv[3] === 'off') {
      world.commands.push('focus off')
      world.focus = null
      world.locked = null

      return ok('Focus sessions are off.\n')
    }

    if (command === 'focus') {
      world.commands.push(e.argv.slice(2).join(' '))
      world.focus = { phase: 'working', ends: clock.now() + 60 * 60 * 1000, goal: e.argv.slice(4).join(' '), minutes: Number(e.argv[3]), line: null }
      world.locked = null

      return ok('🎯 Focus session started.\n')
    }

    if (world.isBroken) {
      return { value: { exitCode: 1, stdout: '', stderr: 'boom', isStdoutTruncated: false, isStderrTruncated: false } }
    }

    world.commands.push(command ?? '')

    if (world.due && clock.now() >= world.due.at) {
      world.nudge = world.due.nudge
      world.next = null
      world.due = null
    }

    const tickId = command === 'tick' ? e.argv[3] : undefined

    if (tickId !== undefined) {
      world.tickIds.push(tickId)
    }

    const said: { calendar?: boolean; bodyQuestion?: boolean; took?: number; beep?: boolean; countdown?: boolean; sound?: 'wrap-up' | 'last-minute' | 'break' | 'break-over' } = {}
    const { nudge } = world

    if (command === 'swap' && nudge && nudge.kind === 'move' && nudge.started === null) {
      world.nudge = { ...nudge, text: '10 calf raises' }
    } else if (command === 'go' && nudge) {
      world.nudge = { ...nudge, started: clock.now() }
    } else if (command === 'snooze') {
      world.nudge = null
      world.skips += 1
    } else if (command === 'done' && nudge) {
      if (nudge.started !== null) {
        said.took = Math.floor((clock.now() - nudge.started) / 1000)
      }

      world.nudge = null
    } else if (command === 'beep' && !world.hasBeeped) {
      world.hasBeeped = true
      said.beep = true
    } else if (command === 'countdown') {
      said.countdown = world.isCounter
    } else if (command === 'tick' && world.focusSound) {
      said.sound = world.focusSound
      world.focusSound = null
    }

    if (tickId !== undefined && world.isBodyQuestionDue) {
      said.bodyQuestion = true
      world.isBodyQuestionDue = false
    }

    if (tickId !== undefined && world.isCalendarDue) {
      said.calendar = true
      world.isCalendarDue = false
    }

    return ok(
      JSON.stringify({ now: clock.now(), nudge: world.nudge, stop: null, next: world.next, paused: world.paused, worked: world.worked, merged: world.merged, focus: world.focus, tasks: world.tasks, locked: world.locked, skips: world.skips, sounds: world.hasSounds, ...said })
    )
  })

  return world
}

test('the status line counts down to the next nudge, and it shows the second it is due', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000 }
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await clock.advance(1_000)

  expect(world.status).toBe('🤸 move in 3:01')

  await clock.advance(60_000)

  expect(world.status).toBe('🤸 move in 2:01')

  // Due at 3:02. The 5 second poll last ran at 3:00 and next runs at 3:05;
  // the mod asks bod.py itself the second the countdown ends.
  world.due = { at: START + 182_000, nudge: { kind: 'move', text: '10 squats', seconds: null, started: null } }
  await clock.advance(121_000)

  expect(await ui.find({ text: /squats/ })).toBeDefined()
  expect(world.status).toBeUndefined()
})

test('the countdown leaves the status line the moment a nudge goes up, not a second later', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000 }
  await $.session.start(SESSION)
  await clock.advance(1_000)

  expect(world.status).toBe('🤸 move in 3:01')

  // As bod.py answers /bod now: the nudge up, no countdown.
  world.nudge = { kind: 'move', text: '10 squats', seconds: null, started: null }
  world.next = null
  await $.command.run(BOD('now'))

  expect(world.status).toBeUndefined()
})

test('the status line counts down to the kindness nudge beside the exercise', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000, kind: START + 581_000 }
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await clock.advance(1_000)

  expect(world.status).toBe('🤸 move in 3:01 · 💛 kind in 9:40')

  // Kindness alone, with exercises switched off: the mod asks bod.py the
  // second it's due, the same as for an exercise.
  world.next = { kind: START + 61_000 }
  await clock.advance(5_000)

  expect(world.status).toBe('💛 kind in 0:55')

  world.due = { at: START + 61_000, nudge: { kind: 'kind', text: 'sip some water', seconds: null, started: null } }
  await clock.advance(55_000)

  expect(await ui.find({ text: /sip some water/ })).toBeDefined()
  expect(world.status).toBeUndefined()
})

test('the status line says when Claude Bod is paused', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.paused = true
  await $.session.start(SESSION)
  await clock.advance(1_000)

  expect(world.status).toBe('⏸ Claude Bod is paused until your next prompt')
})

test("the status line leads with today's hours, and keeps them while a nudge is on show", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000 }
  world.worked = 2 * 3600 + 5 * 60 + 30
  await $.session.start(SESSION)
  await clock.advance(1_000)

  expect(world.status).toBe('⏱ 2h 05m today · 🤸 move in 3:01')

  world.due = { at: START + 182_000, nudge: { kind: 'move', text: '10 squats', seconds: null, started: null } }
  world.worked = 14 * 60
  await clock.advance(182_000)

  expect(world.status).toBe('⏱ 14m today')
})

test("the status line shows today's merged PRs as a bar filling up to the cap", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000 }
  world.worked = 2 * 3600 + 5 * 60
  world.merged = { count: 12.5, cap: 20 }
  await $.session.start(SESSION)
  await clock.advance(1_000)

  expect(world.status).toBe('⏱ 2h 05m today · ▰▰▰▰▰▰▱▱▱▱ 12½/20 PRs · 🤸 move in 3:01')

  world.merged = { count: 21, cap: 20 }
  await clock.advance(5_000)

  expect(world.status).toBe('⏱ 2h 05m today · ▰▰▰▰▰▰▰▰▰▰ 21/20 PRs, cap reached · 🤸 move in 2:56')
})

test('the PR bar starts empty and counts halves', () => {
  expect(prBar(0, 20)).toBe('▱▱▱▱▱▱▱▱▱▱ 0/20 PRs')
  expect(prBar(0.5, 20)).toBe('▱▱▱▱▱▱▱▱▱▱ 0½/20 PRs')
  expect(prBar(20, 20)).toBe('▰▰▰▰▰▰▰▰▰▰ 20/20 PRs, cap reached')
})

test("the status line leads with this session's phase, read from its own tool calls", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.next = { move: START + 182_000 }
  on('tool.call', () => ({ result: { text: 'ok' } }))
  await $.session.start(SESSION)
  await clock.advance(1_000)

  // No phase yet: just the countdown, as before.
  expect(world.status).toBe('🤸 move in 3:01')

  await $.tool.call({ tool: 'Read', file_path: '/repo/a.ts' })
  await clock.advance(1_000)

  expect(world.status).toBe('▰▱▱▱▱▱▱ researching  │  🤸 move in 3:00')

  await $.tool.call({ tool: 'Edit', file_path: '/repo/a.ts', old_string: 'a', new_string: 'b' })
  // Reading while coding is still coding.
  await $.tool.call({ tool: 'Read', file_path: '/repo/b.ts' })
  await clock.advance(1_000)

  expect(world.status).toBe('▰▰▱▱▱▱▱ coding  │  🤸 move in 2:59')

  await $.tool.call({ tool: 'Skill', skill: 'code-review' })
  await clock.advance(1_000)

  expect(world.status).toBe('▰▰▰▰▰▱▱ reviewing  │  🤸 move in 2:58')

  await $.tool.call({ tool: 'Bash', command: 'bundle exec rspec spec/models' })
  await clock.advance(1_000)

  expect(world.status).toBe('▰▰▰▰▰▰▱ testing  │  🤸 move in 2:57')

  await $.tool.call({ tool: 'Bash', command: 'gh pr create --fill' })
  await clock.advance(1_000)

  expect(world.status).toBe('▰▰▰▰▰▰▰ handing back  │  🤸 move in 2:56')
})

test('an exercise: go starts a timer that counts up, done ends it', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  // Too short for even the tight box (5 rows), so this is the one-line nudge.
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 4 }, surface: 'terminal' })

  expect(await ui.find({ text: /Movement break: 10 squats/ })).toBeDefined()
  expect(await ui.find({ key: 'done' })).toBeUndefined()

  await ui.press({ key: 'go' })
  await clock.advance(23_000)

  expect((await ui.find({ type: 'Text', text: '⏱' }))?.text).toContain('0:23')
  expect(await ui.find({ key: 'go' })).toBeUndefined()

  await ui.press({ key: 'done' })

  expect(world.toasts).toEqual(['Nice, 0:23 💪'])
  expect(await ui.find({ text: /squats/ })).toBeUndefined()
})

test('a timed hold counts down and rings once at zero', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: 'a 20 second plank', seconds: 20 })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await ui.press({ key: 'go' })
  await clock.advance(5_000)

  expect((await ui.find({ type: 'Text', text: '⏱' }))?.text).toContain('0:15 left')
  expect(world.sounds).toBe(0)

  await clock.advance(20_000)

  expect((await ui.find({ type: 'Text', text: '⏱' }))?.text).toContain("time's up")
  expect(world.sounds).toBe(1)
  expect(world.commands.filter(command => command === 'beep')).toHaveLength(1)
})

test('a focus session says when to wrap up, when one minute of it is left, and when the break starts', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  world.focusSound = 'wrap-up'
  await clock.advance(10_000)
  world.focusSound = 'last-minute'
  await clock.advance(10_000)
  world.focusSound = 'break'
  await clock.advance(10_000)
  world.focusSound = 'break-over'
  await clock.advance(10_000)

  expect(world.spoken).toEqual([
    'Samantha: Time to wrap up',
    'Samantha: One minute left to wrap up',
    'Daniel: Time to take your break. Have a nice break, take a deep breath, and give yourself a hug',
    'Daniel: Break is over, game time baby',
  ])
  expect(world.played).toEqual([])
})

test('a focus session plays a sound for each when the words cannot be spoken', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isMute = true
  await $.session.start(SESSION)

  world.focusSound = 'wrap-up'
  await clock.advance(10_000)
  world.focusSound = 'last-minute'
  await clock.advance(10_000)
  world.focusSound = 'break'
  await clock.advance(10_000)
  world.focusSound = 'break-over'
  await clock.advance(10_000)

  expect(world.played).toEqual([
    '/System/Library/Sounds/Sosumi.aiff',
    '/System/Library/Sounds/Ping.aiff',
    '/System/Library/Sounds/Blow.aiff',
    '/System/Library/Sounds/Funk.aiff',
  ])
})

test('a kindness nudge has done and no timer', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'kind', text: 'take three slow breaths', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /Be nice to yourself: take three slow breaths/ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeUndefined()

  await ui.press({ key: 'done' })

  expect(world.toasts).toEqual(['Nice 💛'])
})

test('a music break is one line with done and not now, and never holds a prompt back', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'music', text: 'put on something you love', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /🎵 Music break: put on something you love\./ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeUndefined()
  expect(await ui.find({ key: 'swap' })).toBeUndefined()
  expect(await ui.find({ key: 'snooze' })).toBeDefined()
  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })

  await ui.press({ key: 'done' })

  expect(world.commands).toContain('done')
})

test('the switched-off reminder is one line with done and not now, and never holds a prompt back', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'off', text: 'Exercises are still off: /bod move on brings them back', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /🔕 Exercises are still off: \/bod move on brings them back\./ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeUndefined()
  expect(await ui.find({ key: 'done' })).toBeDefined()
  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
})

test('a workflow check-in takes over the band with the question, one fix, done and not now', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'check', text: 'close every tab whose PR has merged', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /Workflow check-in/ })).toBeDefined()
  expect(await ui.find({ text: /Feeling the Claude-FOG\?/ })).toBeDefined()
  expect(await ui.find({ text: /Try this: close every tab whose PR has merged/ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeUndefined()
  expect(await ui.find({ key: 'snooze' })).toBeDefined()

  await ui.press({ key: 'done' })

  expect(world.commands).toContain('done')
})

test('no prompt is sent while a check-in is on show', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'check', text: 'close every tab whose PR has merged', seconds: null })
  await $.session.start(SESSION)

  const { drop } = await $.prompt.submit(PROMPT)

  expect(drop).toContain('🧭 Workflow check-in')
  expect(drop).toContain('Press done, or "not now"')
})

test('past the daily cap, no prompt is sent, with no nudge on show', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect((await $.prompt.submit(PROMPT)).drop).toBeUndefined()

  world.locked = "You've been at this about 2h 01m today, past your 2 hour cap."

  const { drop } = await $.prompt.submit(PROMPT)

  expect(drop).toBe(`🛑 You've been at this about 2h 01m today, past your 2 hour cap.`)
})

test('swap trades the exercise for a different one', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 jumping jacks', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await ui.press({ key: 'swap' })

  expect(world.commands).toContain('swap')
  expect(await ui.find({ text: /calf raises/ })).toBeDefined()
  expect(await ui.find({ text: /jumping jacks/ })).toBeUndefined()
})

test('a kindness nudge and a running timer have no swap', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'kind', text: 'you are doing fine', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ key: 'swap' })).toBeUndefined()

  world.nudge = { kind: 'move', text: '10 squats', seconds: null, started: START }
  await clock.advance(1_000)

  expect(await ui.find({ key: 'swap' })).toBeUndefined()
})

test('not now takes the nudge off the band', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await ui.press({ key: 'snooze' })

  expect(world.commands).toContain('snooze')
  expect(await ui.find({ text: /squats/ })).toBeUndefined()
})

test('the status line counts the day\'s skips, and a nudge that comes back says it was skipped', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  world.next = { move: START + 182_000 }
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal', props: { ...BAND.props, maxRows: 20 } })

  await ui.press({ key: 'snooze' })
  await clock.advance(1_000)

  expect(world.status).toBe('🤸 move in 3:01 · 🙈 1 skipped today')

  world.nudge = { kind: 'move', text: '10 squats', seconds: null, started: null, skipped: 1 }
  world.next = null
  await clock.advance(5_000)

  expect(await ui.find({ text: /you skipped once already/ })).toBeDefined()
  expect(world.status).toBe('🙈 1 skipped today')
})

test('a nudge another session raised shows up on the next poll', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ key: 'go' })).toBeUndefined()

  world.nudge = { kind: 'move', text: '10 calf raises', seconds: null, started: null }
  await clock.advance(5_000)

  expect(await ui.find({ text: /calf raises/ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeDefined()
})

test('an exercise set takes over the band in a box, one exercise per line, never a side panel', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '8 push ups, then 15 jumping jacks, then 15 squats', seconds: null })
  world.isWide = true
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 20 }, surface: 'terminal' })

  expect(world.isPanelOpen).toBe(false)
  expect(await ui.find({ text: '1. 8 push ups' })).toBeDefined()
  expect(await ui.find({ text: '2. 15 jumping jacks' })).toBeDefined()
  expect(await ui.find({ text: '3. 15 squats' })).toBeDefined()

  await ui.press({ key: 'go' })
  await clock.advance(7_000)

  expect(await ui.find({ type: 'Text', text: '⏱ 0:07' })).toBeDefined()

  await ui.press({ key: 'done' })

  expect(world.toasts).toEqual(['Nice, 0:07 💪'])
  expect(await ui.find({ text: /squats/ })).toBeUndefined()
})

test('where the band is too short for the box, the nudge is one line', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'move', text: '8 push ups, then 15 jumping jacks, then 15 squats', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /Movement break: 8 push ups → 15 jumping jacks → 15 squats/ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeDefined()
})

test('the box never falls back to one line just because the band is still small, only on a short terminal', async ($, on) => {
  expect(bandRoom(3, 40)).toBe(17)
  expect(bandRoom(12, 10)).toBe(12)
  expect(bandRoom(6, undefined)).toBe(6)

  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'move', text: '8 push ups, then 15 jumping jacks, then 15 squats', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 3 }, viewport: { columns: 100, rows: 40 }, surface: 'terminal' })

  expect(await ui.find({ text: '1. 8 push ups' })).toBeDefined()
})

test('the box is sized with the prompt box and wrapped lines counted, so it never has to be scrolled', async ($, on) => {
  // Half of a 24-row terminal is 12, and the prompt box takes 3 of those.
  expect(bandRoom(3, 24)).toBe(9)
  expect(wrappedRows('', 10)).toBe(1)
  expect(wrappedRows('a'.repeat(10), 10)).toBe(1)
  expect(wrappedRows('a'.repeat(11), 10)).toBe(2)
  // A heading that fits on one row, and a step too long for one.
  expect(cardTextRows('a'.repeat(20), ['short', 'b'.repeat(30)], 24 + 4)).toBe(1 + 1 + 2)
})

// A 40x100 band drawn again each second with the same `maxRows`, until it counts.
const hold = (fit: ReturnType<typeof fitter>, maxRows: number) => {
  for (let second = 0; second < 4; second += 1) {
    fit.room(maxRows, 40, 100)
    fit.settle()
  }
}

test('a small moment is never learned, and a low room goes back up when the band has more', async () => {
  const fit = fitter()

  // Still small right after the box went up, then the band grows.
  fit.drew(9)
  expect(fit.room(1, 40, 100)).toBe(17)
  expect(fit.settle()).toBe(true)
  expect(fit.room(12, 40, 100)).toBe(17)
  expect(fit.settle()).toBe(false)
  expect(fit.unsaved()).toBe(null)

  // Not drawn again since: no telling whether it's still small, so it doesn't count.
  fit.room(1, 40, 100)
  for (let second = 0; second < 10; second += 1) {
    fit.settle()
  }
  expect(fit.unsaved()).toBe(null)

  // Held low for real (a long prompt, say), then there's room again.
  hold(fit, 4)
  expect(fit.unsaved()).toEqual({ '40x100': 4 })
  fit.drew(0)
  expect(fit.room(12, 40, 100)).toBe(12)
  expect(fit.unsaved()).toEqual({ '40x100': 12 })
})

test('once the box overflows the band, it keeps under the real room the band has at that terminal size', async () => {
  const fit = fitter()

  // The first draw has only the terminal's height to go on: half of 40, less the prompt.
  expect(fit.room(3, 40, 100)).toBe(17)
  // A 17-row box went up, but other rows share the slot and the band only took 12.
  fit.drew(17)
  hold(fit, 12)
  expect(fit.room(12, 40, 100)).toBe(12)
  // The band empties out between nudges (maxRows small again); the real room is kept.
  fit.drew(0)
  expect(fit.room(3, 40, 100)).toBe(12)
  // A different terminal size goes back to the guess.
  expect(fit.room(3, 60, 100)).toBe(27)
})

test('what the band learned about its room is saved, and a new session starts out knowing it', async () => {
  const fit = fitter()

  expect(fit.unsaved()).toBe(null)
  fit.room(3, 40, 100)
  fit.drew(17)
  hold(fit, 12)
  const saved = fit.unsaved()

  expect(saved).toEqual({ '40x100': 12 })
  expect(fit.unsaved()).toBe(null)

  // A restart or reload: the first box at this size already fits.
  const next = fitter()

  next.restore(JSON.parse(JSON.stringify(saved)))
  expect(next.room(3, 40, 100)).toBe(12)
  // Anything that isn't a saved room is ignored.
  next.restore('nonsense')
  next.restore({ '50x100': 'twelve' })
  expect(next.room(3, 50, 100)).toBe(22)
})

test('where the band is a little short, the box drops its blank rows rather than scroll', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'move', text: '8 push ups, then 15 jumping jacks, then 15 squats', seconds: null })
  await $.session.start(SESSION)
  // Frame 2 + heading 1 + three steps + buttons 1 = 7 rows, with no room for the 2 blank ones.
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 8 }, surface: 'terminal' })

  expect(await ui.find({ text: '1. 8 push ups' })).toBeDefined()
  expect(await ui.find({ text: '3. 15 squats' })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeDefined()
})

test('no prompt is sent while an exercise is on show, and the refusal repeats it', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  const { drop } = await $.prompt.submit(PROMPT)

  expect(drop).toContain('Movement break: 10 squats first!')
  await clock.advance(1000)
  expect(world.logs).toContain(REPEATED)
  expect(world.refilled).toEqual([])

  await ui.press({ key: 'go' })

  expect((await $.prompt.submit(PROMPT)).drop).toBeDefined()

  await ui.press({ key: 'done' })

  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
})

test('all of a long prompt goes under its refusal, with no line breaks', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  const text = Array.from({ length: 600 }, (_, line) => `line ${line}`).join('\n')

  expect((await $.prompt.submit({ ...PROMPT, text })).drop).not.toContain('\n')
  await clock.advance(1000)

  expect(world.logs.join('')).toBe(`🟡🟡🟡 Your prompt: ${text.replaceAll('\n', ' ')}`)
  expect(world.logs.every(line => line.length <= 2000)).toBe(true)
})

test('not now lets prompts through again', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await ui.press({ key: 'snooze' })

  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
})

test('a kindness nudge never holds a prompt back', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'kind', text: 'take three slow breaths', seconds: null })
  await $.session.start(SESSION)

  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
  expect(world.isPanelOpen).toBe(false)
})

test('a broken bod.py never locks her out', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  world.isWide = true
  await $.session.start(SESSION)
  world.isBroken = true

  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
  expect(world.isPanelOpen).toBe(false)
})

test('a session past the Claude cap has its prompt refused, and the refusal repeats it', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  world.limit = JSON.stringify({ decision: 'block', reason: 'You have 6 Claudes open — the limit is 4.' })

  expect(await $.prompt.submit(PROMPT)).toEqual({ drop: `🧠 You have 6 Claudes open — the limit is 4.` })
  expect(world.refilled).toEqual([])

  world.limit = ''
  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
})

test('a broken claude-limit.py lets prompts through', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  world.isBroken = true

  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
})

test('every prompt is recorded as work', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  await $.prompt.submit(PROMPT)

  expect(world.commands).toContain('hook')
})

test('/bod level, /bod every, /bod claudes and the on/off switches set Claude Bod, and /bod alone says what it is set to', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('level hard'))).toMatchObject({ text: 'Claude Bod is on hard.' })
  expect(await $.command.run(BOD(' every 10 '))).toMatchObject({ text: 'Claude Bod is on 10.' })
  expect(world.commands).toContain('level hard')
  expect(world.commands).toContain('every 10')
  await $.command.run(BOD('level hard every 15'))
  expect(world.commands).toContain('level hard every 15')
  expect(await $.command.run(BOD('claudes 5'))).toMatchObject({ text: 'Claude Bod is on 5.' })
  expect(world.commands).toContain('claudes 5')
  expect(await $.command.run(BOD('move off'))).toMatchObject({ text: 'Claude Bod is on off.' })
  expect(world.commands).toContain('move off')
  expect(await $.command.run(BOD('check off'))).toMatchObject({ text: 'Claude Bod is on off.' })
  expect(world.commands).toContain('check off')
  expect(await $.command.run(BOD('music off'))).toMatchObject({ text: 'Claude Bod is on off.' })
  expect(world.commands).toContain('music off')
  expect(await $.command.run(BOD('info'))).toMatchObject({ text: 'Claude Bod settings:\n- Claude cap: 5' })
  expect(world.isPanelOpen).toBe(false)

  expect(await $.command.run(BOD(''))).toMatchObject({ text: 'Claude Bod is on easy. /bod now for an exercise right away.' })
  expect(world.isPanelOpen).toBe(false)
})

test('/bod now puts an exercise up at once, in the band', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ key: 'go' })).toBeUndefined()

  world.due = { at: START, nudge: { kind: 'move', text: '10 squats', seconds: null, started: null } }
  expect(await $.command.run(BOD('now'))).toMatchObject({ text: '🤸 Movement break: 10 squats' })
  expect(world.commands).toContain('now')
  expect(world.isPanelOpen).toBe(false)
  expect(await ui.find({ key: 'go' })).toBeDefined()
})

test('/bod kind now puts a kindness nudge up at once, and isn\'t a setting', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  world.due = { at: START, nudge: { kind: 'kind', text: 'take a breath', seconds: null, started: null } }
  expect(await $.command.run(BOD('kind now'))).toMatchObject({ text: '💛 Be nice to yourself: take a breath' })
  expect(world.commands).toContain('kindnow')
  expect(world.commands).not.toContain('kind now')
})

test('/bod move now is /bod now, and isn\'t a setting', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  world.due = { at: START, nudge: { kind: 'move', text: '10 squats', seconds: null, started: null } }
  expect(await $.command.run(BOD('move now'))).toMatchObject({ text: '🤸 Movement break: 10 squats' })
  expect(world.commands).toContain('now')
  expect(world.commands).not.toContain('move now')
})

test('done adds "✅ Nice job!" to the chat, beside the toast', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  await $.session.start(SESSION)
  const band = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await band.press({ key: 'go' })
  await clock.advance(42_000)
  await band.press({ key: 'done' })

  expect(world.toasts).toEqual(['Nice, 0:42 💪'])
  expect(world.logs).toEqual(['✅ Nice job! 0:42'])
})

test('a kindness nudge done says "✅ Nice job!" with no time', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'kind', text: 'take three slow breaths', seconds: null })
  await $.session.start(SESSION)
  const band = await $.ui.mount({ ...BAND, surface: 'terminal' })

  await band.press({ key: 'done' })

  expect(world.logs).toEqual(['✅ Nice job!'])
})

const FORM = {
  plugin: 'bod',
  component: 'Pane',
  requestId: 'bod-config',
  surface: 'terminal',
  props: {
    title: 'Claude Bod settings',
    isFocused: true,
    bodyColumns: 60,
    placement: 'inline',
    scroll: { offset: 0, bodyRows: 8 },
    view: {},
  },
} as const

test('/bod config opens one form with every setting at its current value, and Save sends only what changed', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('config'))).toMatchObject({ text: 'Claude Bod settings: change what you like, then Save (Esc to cancel).' })
  expect(world.isPanelOpen).toBe(true)

  const ui = await $.ui.mount(FORM)
  expect((await ui.find({ type: 'Button', key: 'level' }))?.props).toMatchObject({ autoFocus: true })
  expect((await ui.find({ type: 'Button', key: 'kind' }))?.text).toMatch(/^Kindness every +15 min$/)

  // Enter steps a row to its next value, back to the first after the last.
  await ui.press({ key: 'kind' })
  await ui.press({ key: 'kind' })
  await ui.press({ key: 'snooze' })
  await ui.press({ key: 'level' })
  await ui.press({ key: 'level' })
  await ui.press({ key: 'level' })
  await ui.press({ key: 'level' })
  expect((await ui.find({ type: 'Button', key: 'kind' }))?.text).toMatch(/45 min \(was 15 min\)$/)
  expect((await ui.find({ type: 'Button', key: 'level' }))?.text).toMatch(/easy$/)
  // Each nudge has its own on/off row.
  await ui.press({ key: 'check' })
  expect((await ui.find({ type: 'Button', key: 'check' }))?.text).toMatch(/^Check-in +off \(was on\)$/)
  await ui.press({ key: 'save' })

  expect(world.commands).toContain('kind 45 check off snooze 10')
  expect(world.logs).toEqual(['Claude Bod is on 45 check off snooze 10.'])
  expect(world.isPanelOpen).toBe(false)
  await ui.unmount()
})

test('/bod config Save with nothing changed says so, and Cancel saves nothing', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  await $.session.start(SESSION)

  await $.command.run(BOD('config'))
  let ui = await $.ui.mount(FORM)
  await ui.press({ key: 'save' })
  expect(world.logs).toEqual(['Nothing changed.'])
  await ui.unmount()

  await $.command.run(BOD('config'))
  ui = await $.ui.mount(FORM)
  await ui.press({ key: 'level' })
  await ui.press({ key: 'cancel' })
  expect(world.isPanelOpen).toBe(false)
  expect(world.commands.filter(c => c.startsWith('level'))).toEqual([])
  await ui.unmount()
})

test('/bod config asks for the keys again once the command is done, so the arrows reach the form', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  await $.session.start(SESSION)

  await $.command.run(BOD('config'))
  expect(world.opens).toHaveLength(1)

  await clock.advance(300)
  expect(world.opens).toHaveLength(2)
  expect(world.opens[1]).toMatchObject({ id: 'bod-config', focus: true })
})

test('/bod config lists the settings instead when the form cannot be drawn', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('config'))).toMatchObject({ text: 'Claude Bod settings:\n- Claude cap: 5' })
  expect(world.isPanelOpen).toBe(false)
})

test('/bod with something it does not know says so and points at info and config', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('can i set my snooze?'))).toMatchObject({
    text: 'Claude Bod doesn\'t know "/bod can i set my snooze?". /bod info lists every setting and /bod config sets them all in one form.',
  })
  expect(await $.command.run(BOD('snooze 10'))).toMatchObject({ text: 'Claude Bod is on 10.' })
})

test('/bod focus starts a session through bod.py, and the status line leads with its time left and goal', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({ text: '🎯 Focus session started.' })
  expect(world.commands).toContain('focus 60 fix the sorting bug')
  expect(world.spoken).toEqual(['Samantha: Starting focus sesh, 60 minutes. fix the sorting bug'])

  await clock.advance(1000)

  expect(world.status).toMatch(/^🎯 59:59 left: fix the sorting bug/)
})

test('/bod focus puts the sesh on her Google Calendar, from now for its minutes, titled with its goal', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.command.run(BOD('focus 60 fix the sorting bug'))

  expect(world.calendar).toEqual([
    {
      server: 'claude.ai Google Calendar',
      tool: 'create_event',
      summary: '🎯 Focus sesh: fix the sorting bug',
      startTime: calendarTime(START),
      endTime: calendarTime(START + 60 * 60 * 1000),
      useDefaultReminders: false,
    },
  ])
})

test('/bod focus still starts the sesh when the calendar fails', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isCalendarDown = true
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({ text: '🎯 Focus session started.' })
  expect(world.calendar).toEqual([])
})

const WORK: SessionWork = {
  goal: 'workflow stuff',
  started: START,
  ends: START + 60 * 60 * 1000,
  prompts: ['add a tree', 'lets make it 18+'],
  prs: [
    { title: 'feat: a tree on the board (#2409)', url: 'https://github.com/a/b/pull/1', merged: true },
    { title: 'Snow <falls>', url: 'https://github.com/a/b/pull/2', merged: false },
  ],
}

// Ticks a fake Bod whose focus sesh just ended, and gives back what the calendar was asked to change.
const updatesAfterSesh = async ($: Parameters<TestBody>[0], on: On, setUp: (world: ReturnType<typeof fakeBod>) => void) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.events = [{ id: 'other', summary: 'Dentist' }, { id: 'sesh', summary: '🎯 Focus sesh: workflow stuff' }]
  world.work = WORK
  setUp(world)
  await $.session.start(SESSION)
  world.isCalendarDue = true
  await clock.advance(5000)
  await clock.advance(5000)

  return world.calendar.filter(call => call.tool === 'update_event')
}

const CATEGORIES = [
  { name: 'Christmas', items: [{ text: 'A tree', pr: 1 }, { text: 'Snow', pr: 2 }] },
  { name: 'Legal & privacy', items: [{ text: 'Decided on 18+', pr: null }] },
]

test("once a sesh is over, its calendar event's description sums it up by category", async ($, on) => {
  let asked: string[] = []
  const updates = await updatesAfterSesh($, on, world => {
    world.summary = JSON.stringify({ categories: CATEGORIES })
    asked = world.summaryPrompts
  })

  expect(updates.map(update => update.description)).toEqual([categoryDescription(CATEGORIES, WORK.prs)])
  expect(asked.length).toBe(1)
  expect(asked[0]).toContain('- lets make it 18+')
  expect(asked[0]).toContain('1. a tree on the board (merged)')
})

test('a sesh with prompts but no PRs is summed up too', async ($, on) => {
  const categories = [{ name: 'Legal', items: [{ text: 'Decided on 18+', pr: null }] }]
  const updates = await updatesAfterSesh($, on, world => {
    world.work = { ...WORK, prs: [] }
    world.summary = JSON.stringify({ categories })
  })

  expect(updates.map(update => update.description)).toEqual(['<b>Legal</b><br>• Decided on 18+'])
})

test('a summary that cannot be read falls back to the list of PRs', async ($, on) => {
  const updates = await updatesAfterSesh($, on, world => {
    world.summary = 'Sorry, '
  })

  expect(updates.map(update => update.description)).toEqual([workDescription(WORK.prs)])
})

test('categoryDescription links each PR, and lists the ones the model left out', () => {
  const categories = [{ name: 'Fun & <games>', items: [{ text: 'A tree', pr: 1 }, { text: 'Made up', pr: 9 }] }]

  expect(categoryDescription(categories, WORK.prs).split('<br>')).toEqual([
    '<b>Fun &amp; &lt;games&gt;</b>',
    '• A tree (<a href="https://github.com/a/b/pull/1">PR</a>)',
    '• Made up',
    '',
    'In progress:',
    '• <a href="https://github.com/a/b/pull/2">Snow &lt;falls&gt;</a>',
  ])
})

test('when the model cannot sum it up, the description is the list of PRs', async ($, on) => {
  expect(await updatesAfterSesh($, on, () => undefined)).toEqual([
    {
      server: 'claude.ai Google Calendar',
      tool: 'update_event',
      eventId: 'sesh',
      description: workDescription(WORK.prs),
    },
  ])
})

test('the event is left alone when the sesh had no prompts or PRs', async ($, on) => {
  const updates = await updatesAfterSesh($, on, world => {
    world.work = { ...WORK, prompts: [], prs: [] }
  })

  expect(updates).toEqual([])
})

test('an event she renamed is left alone', async ($, on) => {
  const updates = await updatesAfterSesh($, on, world => {
    world.events = [{ id: 'sesh', summary: 'My own title' }]
  })

  expect(updates).toEqual([])
})

test('an event she described herself is left alone', async ($, on) => {
  const updates = await updatesAfterSesh($, on, world => {
    world.events = [{ id: 'sesh', summary: '🎯 Focus sesh: workflow stuff', description: 'My notes' }]
  })

  expect(updates).toEqual([])
})

test('workDescription lists the merged PRs and the ones in progress', () => {
  expect(workDescription(WORK.prs).split('<br>')).toEqual([
    'Merged:',
    '• <a href="https://github.com/a/b/pull/1">a tree on the board</a>',
    '',
    'In progress:',
    '• <a href="https://github.com/a/b/pull/2">Snow &lt;falls&gt;</a>',
  ])
})

test('plainTitle drops the prefix and the ticket numbers', () => {
  expect(plainTitle('feat(board): a tree (#2409) (#2414)')).toBe('a tree')
  expect(plainTitle('Goat maker: a cap (#2400)')).toBe('Goat maker: a cap')
})

test('calendarTime spells a time in local time with no offset', () => {
  const at = new Date(2026, 11, 4, 9, 5, 30).getTime()

  expect(calendarTime(at)).toBe('2026-12-04T09:05:00')
})

test('/bod did and /bod tasks go to bod.py and show its checklist', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('did walk'))).text).toBe('✅ go for a walk · 1 session to use')
  expect((await $.command.run(BOD('tasks'))).text).toContain('[x] go for a walk')
  expect(world.commands).toEqual(expect.arrayContaining(['did walk', 'tasks']))
})

test('/bod did <task> focus <minutes> <goal> checks the task off, then starts the session it earned', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('did walk focus 30 work on tms'))).text).toBe('✅ go for a walk · 1 session to use\n🎯 Focus session started.')
  expect(world.commands).toEqual(expect.arrayContaining(['did walk', 'focus 30 work on tms']))
  expect(world.commands.indexOf('did walk')).toBeLessThan(world.commands.indexOf('focus 30 work on tms'))
})

test('/bod did <task> focus ... starts no session when the task is not checked off', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('did nap focus 30 work on tms'))).text).toBe('What did you do? Pick one: /bod did walk')
  expect(world.commands).not.toContain('focus 30 work on tms')
})

test('checking a task off plays the earned sound; a task that is not on the list does not', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.command.run(BOD('did nap'))
  await $.command.run(BOD('undo walk'))
  expect(world.played).toEqual([])

  await $.command.run(BOD('did walk'))
  expect(world.played).toEqual(['/System/Library/PrivateFrameworks/ToneLibrary.framework/Versions/A/Resources/AlertTones/Classic/Fanfare.m4r'])
})

const CHECKLIST = { ...FORM, requestId: 'bod-tasks' } as const

test('/bod tasks opens a checklist where a task can be checked off, again, removed and cleared', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 0 }, { name: 'long walk', label: 'go for a long walk', times: 0 }], left: 0 }
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('tasks'))).text).toContain("Today's tasks")
  await clock.advance(300)
  expect(world.opens[1]).toMatchObject({ id: 'bod-tasks', focus: true })

  const ui = await $.ui.mount(CHECKLIST)
  const walk = async () => (await ui.find({ type: 'Button', key: 'did:walk' }))?.text

  expect(await walk()).toBe('[ ] go for a walk')
  expect(await ui.find({ type: 'Button', key: 'undo:walk' })).toBeUndefined()

  await ui.press({ key: 'did:walk' })
  expect(await walk()).toBe('[x] go for a walk')
  expect(await ui.find({ text: /^1 session to use$/ })).toBeDefined()

  await ui.press({ key: 'did:walk' })
  expect(await walk()).toBe('[x] go for a walk x2')
  expect(await ui.find({ text: /^2 sessions to use$/ })).toBeDefined()

  await ui.press({ key: 'undo:walk' })
  expect(await walk()).toBe('[ ] go for a walk')
  expect(await ui.find({ text: /^Removed go for a walk/ })).toBeDefined()

  await ui.press({ key: 'did:long walk' })
  await ui.press({ key: 'clear' })
  expect((await ui.find({ type: 'Button', key: 'did:long walk' }))?.text).toBe('[ ] go for a long walk')
  expect(world.commands).toEqual(expect.arrayContaining(['did walk', 'undo walk', 'did long walk', 'tasks clear']))

  await ui.press({ key: 'close' })
  expect(world.isPanelOpen).toBe(false)
  await ui.unmount()
})

test('/bod undo and /bod tasks clear work without the checklist, and /bod tasks is text where it cannot be drawn', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 1 }], left: 1 }
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('tasks'))).text).toContain('[x] go for a walk')
  expect(world.isPanelOpen).toBe(false)

  expect((await $.command.run(BOD('undo walk'))).text).toContain('Removed go for a walk')
  expect((await $.command.run(BOD('tasks clear'))).text).toContain('Cleared')
  expect(world.opens).toHaveLength(1)
})

test('/bod task means /bod tasks, clear included', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 1 }], left: 1 }
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('task'))).text).toContain("Today's tasks")
  expect(world.opens[0]).toMatchObject({ id: 'bod-tasks' })

  expect((await $.command.run(BOD('task clear'))).text).toContain('Cleared')
  expect(world.commands).toContain('tasks clear')
})

test('with no session running, the status line says how many are earned, or where to earn one', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'none', ends: null, goal: null, earned: 0, line: null }
  await $.session.start(SESSION)

  expect(world.status).toMatch(/^🎯 earn a focus session: \/bod tasks/)

  // Straight away, without waiting for the next poll.
  await $.command.run(BOD('did walk'))

  expect(world.status).toMatch(/^🎯 1 session earned: \/bod focus/)

  await $.command.run(BOD('did walk'))

  expect(world.status).toMatch(/^🎯 2 sessions earned: \/bod focus/)
})

test('a focus session only starts once she says she is at her desk', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  for (const answer of ['Not yet', 'in a minute', null]) {
    world.answer = answer

    expect((await $.command.run(BOD('focus 60 fix the sorting bug'))).text).toContain('No focus session started')
  }

  expect(world.asked).toEqual(Array(3).fill('Are you at your desk?'))
  expect(world.spoken).toEqual([])
  expect(world.focus).toBeNull()

  world.answer = "Yes, I'm at my desk"

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({ text: '🎯 Focus session started.' })
})

test('starting a focus session while exercises are off asks to turn bod move back on', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.move = 'off'
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({
    text: '🎯 Focus session started.\nClaude Bod is on on.',
  })
  expect(world.asked).toEqual(['Are you at your desk?', 'Exercises are off. Turn bod move on?'])
  expect(world.commands).toContain('move on')
})

test('keeping exercises off, or closing the question, still starts the focus session', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.move = 'off'
  await $.session.start(SESSION)

  for (const moveAnswer of ['Keep them off', null]) {
    world.focus = null
    world.moveAnswer = moveAnswer

    expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({ text: '🎯 Focus session started.' })
  }

  expect(world.asked).toHaveLength(4)
  expect(world.commands).not.toContain('move on')
})

test('bod move is not asked about when exercises are on, or after /bod focus desk', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.command.run(BOD('focus 60 fix the sorting bug'))

  expect(world.asked).toEqual(['Are you at your desk?'])

  world.focus = null
  world.move = 'off'
  await $.command.run(BOD('focus desk 60 fix the sorting bug'))

  expect(world.asked).toEqual(['Are you at your desk?'])
})

test('/bod focus desk starts without the question, and a goal may still start with desk', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.answer = null
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('focus desk cleanup'))).text).toContain('/bod focus desk <minutes> <goal>')
  expect(world.asked).toHaveLength(1)

  expect(await $.command.run(BOD('focus desk 60 fix the sorting bug'))).toMatchObject({ text: '🎯 Focus session started.' })
  expect(world.asked).toHaveLength(1)
  expect(world.commands).toContain('focus 60 fix the sorting bug')
})

test('the desk question is not asked when no focus session can start', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focusRefusal = 'Break first: the next focus session can start at 1:39 pm.\n'
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({ text: 'Break first: the next focus session can start at 1:39 pm.' })
  expect(await $.command.run(BOD('focus desk 60 fix the sorting bug'))).toMatchObject({ text: 'Break first: the next focus session can start at 1:39 pm.' })
  expect(world.asked).toEqual([])
  expect(world.spoken).toEqual([])
  expect(world.focus).toBeNull()
})

test('/bod focus with no session earned opens the checklist instead of asking about the desk', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isWide = true
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 0 }], left: 0 }
  world.focusRefusal = 'Earn this session first: do one of these, then check it off.\n[ ] go for a walk\n'
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('focus 60 fix the sorting bug'))).toMatchObject({
    text: 'Earn this session first: check off a task and it starts.',
  })
  expect(world.opens[0]).toMatchObject({ id: 'bod-tasks', focus: true })
  expect(world.played).toEqual(['/System/Library/Sounds/Basso.aiff'])
  expect(world.asked).toEqual([])
  expect(world.focus).toBeNull()
})

// Runs /bod focus with nothing earned, so the sesh waits for a task to be checked off.
const wantFocus = async ($: Parameters<TestBody>[0], on: On) => {
  const world = fakeBod(on, mock.clock(on, { now: START }), null)
  world.isWide = true
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 0 }], left: 0 }
  world.focusRefusal = 'Earn this session first: do one of these, then check it off.\n[ ] go for a walk\n'
  await $.session.start(SESSION)
  await $.command.run(BOD('focus 60 fix the sorting bug'))
  world.focusRefusal = ''

  return world
}

test('checking a task off in the checklist starts the focus session that was waiting for it', async ($, on) => {
  const world = await wantFocus($, on)
  const ui = await $.ui.mount(CHECKLIST)

  await ui.press({ key: 'did:walk' })

  expect(world.isPanelOpen).toBe(false)
  expect(world.asked).toEqual(['Are you at your desk?'])
  expect(world.commands).toContain('focus 60 fix the sorting bug')
  expect(world.focus?.phase).toBe('working')
  await ui.unmount()
})

test('/bod did starts the focus session that was waiting for it, once', async ($, on) => {
  const world = await wantFocus($, on)

  expect((await $.command.run(BOD('did walk'))).text).toContain('🎯 Focus session started.')
  expect(world.commands).toContain('focus 60 fix the sorting bug')

  world.focus = null
  expect((await $.command.run(BOD('did walk'))).text).not.toContain('Focus session started')
  expect(world.asked).toHaveLength(1)
})

test('removing a task does not start the focus session that is waiting', async ($, on) => {
  const world = await wantFocus($, on)

  await $.command.run(BOD('undo walk'))

  expect(world.asked).toEqual([])
  expect(world.focus).toBeNull()
})

test('/bod focus with no session earned says the checklist in text where it cannot be drawn', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.tasks = { rows: [{ name: 'walk', label: 'go for a walk', times: 0 }], left: 0 }
  world.focusRefusal = 'Earn this session first: do one of these, then check it off.\n[ ] go for a walk\n'
  await $.session.start(SESSION)

  expect((await $.command.run(BOD('focus 60 fix the sorting bug'))).text).toContain('[ ] go for a walk')
  expect(world.isPanelOpen).toBe(false)
})

test('the break is made an hour only on a yes, and it is asked once', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  for (const answer of ['No, 10 minutes is good', 'maybe later', null]) {
    world.answer = answer
    world.isBodyQuestionDue = true
    await clock.advance(5_000)
  }

  expect(world.asked).toEqual(Array(3).fill('Are you having fun but your body needs you? Should this break be an hour instead of 10 minutes?'))
  expect(world.commands).not.toContain('longer')

  world.answer = 'Yes, make it an hour'
  world.isBodyQuestionDue = true
  await clock.advance(5_000)
  await clock.advance(20_000)

  expect(world.asked).toHaveLength(4)
  expect(world.commands.filter(command => command === 'longer')).toHaveLength(1)
  expect(world.logs).toContain('🚶 Your break is now an hour.')
  expect(world.status).toContain('take care of your body')
  expect(new Set(world.tickIds)).toEqual(new Set(['session-1']))
})

test('a Claude with no one to answer is never picked to ask about the break', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isBodyQuestionDue = true
  await $.session.start({ ...SESSION, isInteractive: false })
  await clock.advance(10_000)

  expect(world.tickIds).toEqual([])
  expect(world.asked).toEqual([])
})

test('a long goal is cut short in the status line', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'working', ends: START + 600_000, goal: 'a'.repeat(60), line: null }
  await $.session.start(SESSION)
  await clock.advance(1000)

  expect(world.status).toContain(`${'a'.repeat(39)}…`)
})

test('a prompt sent on the break comes back with the yoga to do instead', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.', stretches: ['forward fold', 'cat-cow', 'cobra'] }
  world.locked = 'Focus session over.'
  await $.session.start(SESSION)

  expect(await $.prompt.submit(PROMPT)).toEqual({ drop: '🧘 YOGA, 5 breaths each: forward fold · cat-cow · cobra' })
})

test('with no focus session running, prompts are refused but /bod still goes through', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'none', ends: null, goal: null, line: '🎯 No focus session running.' }
  world.locked = 'No focus session running. Start one on purpose: /bod focus 60 <goal>.'
  await $.session.start(SESSION)

  expect((await $.prompt.submit(PROMPT)).drop).toBe(`🛑 No focus session running. Start one on purpose: /bod focus 60 <goal>.`)

  const command = await $.prompt.submit({ ...PROMPT, text: '/bod focus 60 x', command: { name: 'bod', args: 'focus 60 x' } })

  expect(command.drop).toBeUndefined()

  await clock.advance(1000)

  expect(world.status).toMatch(/^🎯 earn a focus session: \/bod tasks/)

  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /No focus session running/ })).toBeDefined()
})

test("when the session's time is up, the band says to wrap up and repeats the goal", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up. You set out to: fix the sorting bug" }
  await $.session.start(SESSION)
  await clock.advance(1000)

  expect(world.status).toMatch(/^⏰ wrap up: 4:59 left/)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /You set out to: fix the sorting bug/ })).toBeDefined()
  expect((await $.prompt.submit(PROMPT)).drop).toBeUndefined()
})

test('Samantha counts down from 10 over the last 25 seconds of wrap-up', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 35_500, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  await $.session.start(SESSION)

  await clock.advance(10_000)
  expect(world.spoken).toEqual([])

  for (let left = 10; left > 0; left -= 1) {
    await clock.advance(left === 10 ? 500 : 2500)
    expect(world.spoken.at(-1)).toBe(`Samantha: ${left}`)
  }

  await clock.advance(5_000)

  expect(world.spoken).toHaveLength(10)
  expect(world.commands.filter(command => command === 'countdown')).toHaveLength(1)
})

test('the session that says to wrap up loops the elevator music until wrap-up ends', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(290_000)

  expect(world.clips).toEqual([{ asset: 'sounds/wrap-up.wav' }])
  expect(world.isMusicOn).toBe(true)

  await clock.advance(11_000)

  expect(world.isMusicOn).toBe(false)
  expect(world.clips).toHaveLength(1)
})

test('every focus session plays the next wrap-up song, and they take turns', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up.", song: 4 }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.clips).toEqual([{ asset: 'sounds/wrap-up-lofi.wav' }])
  expect(songFor('wrap-up', 0)).toBe('sounds/wrap-up.wav')
  expect(songFor('wrap-up', 2)).toBe('sounds/wrap-up-dreamy.wav')
  expect(songFor('wrap-up', 3)).toBe('sounds/wrap-up.wav')
  expect(songFor('break', 1)).toBe('sounds/break.wav')
})

test('/bod hush stops the elevator music for the rest of wrap-up', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.isMusicOn).toBe(true)

  expect((await $.command.run(BOD('hush'))).text).toBe('🤫 No music this session.')
  expect(world.commands).toContain('hush')
  expect(world.isMusicOn).toBe(false)

  await clock.advance(60_000)

  expect(world.clips).toHaveLength(1)
})

test('/bod sounds off stops the music that is playing and the countdown', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 60_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(40_000)

  expect(world.isMusicOn).toBe(true)
  const spoken = world.spoken.length

  expect((await $.command.run(BOD('sounds off'))).text).toBe('Focus session sounds are off.')
  expect(world.isMusicOn).toBe(false)

  await clock.advance(30_000)

  expect(world.spoken).toHaveLength(spoken)
})

test('/bod focus off lets prompts through and asks nothing', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.' }
  world.locked = 'Focus session over.'
  await $.session.start(SESSION)
  await clock.advance(1_000)

  expect((await $.command.run(BOD('focus off'))).text).toBe('Focus sessions are off.')
  expect(world.asked).toEqual([])
  expect((await $.prompt.submit(PROMPT)).drop).toBeUndefined()

  await clock.advance(1_000)

  expect(world.status ?? '').not.toContain('🎯')
  expect(world.backgrounds.at(-1)).toBe('off')
})

test('with the sounds off, starting and earning a focus session is silent', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.hasSounds = false
  await $.session.start(SESSION)

  await $.command.run(BOD('did walk'))
  await $.command.run(BOD('focus 60 fix the sorting bug'))
  await clock.advance(5_000)

  expect(world.commands).toContain('focus 60 fix the sorting bug')
  expect(world.spoken).toEqual([])
  expect(world.played).toEqual([])
})

test('a focus session hushed before its wrap-up says to wrap up but plays no music', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up.", hushed: true }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.spoken).toContain('Samantha: Time to wrap up')
  expect(world.clips).toEqual([])
})

test('when the break starts, the elevator music gives way to the break music, which stops when the break is over', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 10_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  world.focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.' }
  world.focusSound = 'break'
  await clock.advance(6_000)

  expect(world.clips).toEqual([{ asset: 'sounds/wrap-up.wav' }, { asset: 'sounds/break.wav' }])
  expect(world.isMusicOn).toBe(true)

  await clock.advance(60_000)

  expect(world.isMusicOn).toBe(true)

  world.focus = { phase: 'none', ends: null, goal: null, line: 'No focus session running.' }
  await clock.advance(6_000)

  expect(world.isMusicOn).toBe(false)
  expect(world.clips).toHaveLength(2)
})

test('/bod hush stops the break music too', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.' }
  world.focusSound = 'break'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.isMusicOn).toBe(true)

  await $.command.run(BOD('hush'))

  expect(world.isMusicOn).toBe(false)
})

test('a forced break stops the elevator music', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  world.focusSound = 'wrap-up'
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.isMusicOn).toBe(true)

  await $.command.run(BOD('out 30 go for a walk'))
  await clock.advance(6_000)

  expect(world.isMusicOn).toBe(false)
})

test('a session that did not say to wrap up plays no elevator music', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  await $.session.start(SESSION)
  await clock.advance(60_000)

  expect(world.clips).toEqual([])
})

test('a session that is not the one counting stays quiet', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.isCounter = false
  world.focus = { phase: 'wrap-up', ends: START + 20_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  await $.session.start(SESSION)
  await clock.advance(25_000)

  expect(world.spoken).toEqual([])
})

const BREAK: Focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.' }

test("the terminal's background changes for the break, and back once it's over", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  await clock.advance(5_000)

  expect(world.backgrounds).toEqual([])

  world.focus = BREAK
  await clock.advance(30_000)

  expect(world.backgrounds).toEqual(['on'])

  world.focus = null
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['on', 'off'])
})

test('a forced break changes the background too, until an emergency ends it', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.command.run(BOD('out 30 go for a walk'))
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['on'])

  await $.command.run(BOD('out emergency the site is down'))
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['on', 'off'])
})

test("/bod show break previews the background, then puts it back", async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.command.run(BOD('show break'))
  await clock.advance(2_000)

  expect(world.backgrounds).toEqual(['on'])

  await clock.advance(25_000)

  expect(world.backgrounds).toEqual(['on', 'off'])
})

test('the background turns golden yellow while no focus session is running, earned or not, and back once one starts', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'none', ends: null, goal: null, earned: 0, line: 'No focus session running.' }
  await $.session.start(SESSION)
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['idle'])

  await $.command.run(BOD('did walk'))
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['idle'])

  await $.command.run(BOD('focus desk 60 fix the sorting bug'))
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['idle', 'off'])

  world.focus = BREAK
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['idle', 'off', 'on'])
})

test('the background takes a slight tint through wrap-up, and the break color after', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'wrap-up', ends: START + 300_000, goal: 'fix the sorting bug', line: "⏰ Time's up." }
  await $.session.start(SESSION)
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['wrap-up'])

  world.focus = BREAK
  await clock.advance(6_000)

  expect(world.backgrounds).toEqual(['wrap-up', 'on'])
})

test('a Claude closed on the break puts the background back', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = BREAK
  await $.session.start(SESSION)
  await clock.advance(2_000)
  await $.session.end({ reason: 'prompt_input_exit', sessionId: 'session-1', resume: { id: 'session-1' } })

  expect(world.backgrounds).toEqual(['on', 'off'])
})

test('a session with no terminal of its own never changes the background', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = BREAK
  await $.session.start({ ...SESSION, isInteractive: false })
  await clock.advance(10_000)

  expect(world.backgrounds).toEqual([])
})

test('the break counts down in the status line', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { phase: 'break', ends: START + 600_000, goal: 'fix the sorting bug', line: '🎯 Focus session over.' }
  await $.session.start(SESSION)
  await clock.advance(1000)

  expect(world.status).toMatch(/^☕ break: 9:59 left/)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /Focus session over/ })).toBeDefined()
})

test('the break above the prompt: the break line, then its yoga with a row for each stretch, and no big banner', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  world.focus = { ...BREAK, stretches: ['forward fold', 'cat-cow', 'cobra'] }
  await $.session.start(SESSION)
  await clock.advance(1000)
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 20 }, surface: 'terminal' })

  expect(await ui.find({ text: /█▀▄ █▀▄/ })).toBeUndefined()
  expect(await ui.find({ text: '🎯 Focus session over.' })).toBeDefined()
  expect(await ui.find({ text: '🧘 YOGA, 5 breaths each:' })).toBeDefined()

  for (const stretch of ['forward fold', 'cat-cow', 'cobra']) {
    expect(await ui.find({ text: `   • ${stretch}` })).toBeDefined()
  }
})

test('/bod show break previews the break lines for a moment, and prompts still go through', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 8 }, surface: 'terminal' })

  expect(await ui.find({ text: /Focus session over/ })).toBeUndefined()
  expect((await $.command.run(BOD('show break'))).text).toBe("👀 Break preview, up for 20 seconds in this Claude. It's not a real break.")
  expect(world.commands).toContain('show break')
  expect(await ui.find({ text: /Focus session over/ })).toBeDefined()
  expect(await ui.find({ text: /🧘 YOGA/ })).toBeDefined()
  expect(await $.prompt.submit(PROMPT)).toEqual({ text: 'fix the bug' })
  // A poll doesn't take it down early.
  await clock.advance(10_000)
  expect(await ui.find({ text: /Focus session over/ })).toBeDefined()
  await clock.advance(11_000)
  expect(await ui.find({ text: /Focus session over/ })).toBeUndefined()
})

test('a nudge on the break shows under the break lines', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, { kind: 'move', text: '10 squats', seconds: null })
  world.focus = { ...BREAK, stretches: ['forward fold', 'cat-cow', 'cobra'] }
  await $.session.start(SESSION)
  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows: 20 }, surface: 'terminal' })

  expect(await ui.find({ text: /Focus session over/ })).toBeDefined()
  expect(await ui.find({ text: /🧘 YOGA/ })).toBeDefined()
  expect(await ui.find({ key: 'go' })).toBeDefined()
})

test('/bod out refuses prompts and counts down, and /bod out emergency still gets through to end it', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('out 30 go for a walk'))).toMatchObject({ text: 'Said.' })
  expect(world.commands).toContain('out 30 go for a walk')
  expect((await $.prompt.submit(PROMPT)).drop).toBe(`🛑 You're on a forced break.`)

  await clock.advance(1000)

  expect(world.status).toMatch(/^🚶 29:59 left: go for a walk/)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })

  expect(await ui.find({ text: /on a forced break/ })).toBeDefined()

  const emergency = { name: 'bod', args: 'out emergency the site is down' }

  expect((await $.prompt.submit({ ...PROMPT, text: '/bod out emergency the site is down', command: emergency })).drop).toBeUndefined()
  await $.command.run(BOD('out emergency the site is down'))

  expect(world.commands).toContain('out emergency the site is down')
  expect((await $.prompt.submit(PROMPT)).drop).toBeUndefined()
})

test('a prompt that goes through is sent to the focus log; a refused one is not', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  await $.prompt.submit(PROMPT)

  expect(world.notes).toEqual(['fix the bug'])

  world.locked = 'No focus session running.'
  await $.prompt.submit({ ...PROMPT, text: 'refused one' })

  expect(world.notes).toEqual(['fix the bug'])
})

test('/bod recall and /bod log go to bod.py', async ($, on) => {
  const clock = mock.clock(on, { now: START })
  const world = fakeBod(on, clock, null)
  await $.session.start(SESSION)

  expect(await $.command.run(BOD('recall the memory thing'))).toMatchObject({ text: "Today's focus sessions:" })
  await $.command.run(BOD('log'))

  expect(world.commands).toEqual(expect.arrayContaining(['recall the memory thing', 'log']))
})
