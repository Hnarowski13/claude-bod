/** The nudge on show, as `bod.py` prints it; times are epoch milliseconds. */
export type Nudge = {
  kind: 'move' | 'kind' | 'check' | 'music' | 'off'
  text: string
  /** Seconds to count down from once started; null counts up instead. */
  seconds: number | null
  /** When go was pressed; null until then. */
  started: number | null
  /** How many times this nudge was put off with "not now". */
  skipped?: number
}

/** What the band draws from. */
export type View = {
  nudge: Nudge | null
  /** The "stop for the day" line, once today's hours are past the cap. */
  stop: string | null
  /** When the exercise and kindness nudges are next due, each left out while it's off; null while a nudge is on show. */
  next?: { move?: number; kind?: number } | null
  /** She's been away long enough that nothing shows until her next prompt. */
  paused?: boolean
  /** Seconds worked today, for the status line; null when they couldn't be counted. */
  worked?: number | null
  /** How many times she's said "not now" today, for the status line. */
  skips?: number
  /** Today's merged PRs (a Bod PR counts as half) and the daily cap, for the status line; null when GitHub couldn't be asked. */
  merged?: { count: number; cap: number } | null
  /** Where the focus session stands: running, wrapping up, on the break after, or none running. */
  focus?: Focus | null
  /** Today's tasks that earn focus sessions, for the `/bod tasks` checklist. */
  tasks?: Tasks | null
  /** Why prompts are refused: she's on a forced break, today's hours are past the hard cap, or no focus session is running. Null while they go through. */
  locked?: string | null
}

/** The focus session, as `bod.py` prints it, or the forced break (`out`) she's on instead: its goal is what she's off to do. */
export type Focus = {
  phase: 'working' | 'wrap-up' | 'break' | 'none' | 'out'
  /** When this phase ends, in epoch milliseconds; null when no session is running. */
  ends: number | null
  /** What she said she wants to get done; null when no session is running. */
  goal: string | null
  /** How many minutes the session was started for; null when no session is running. */
  minutes?: number | null
  /** How many focus sessions she's earned today and not used, for the status line; left out on a forced break. */
  earned?: number
  /** Counts up by one each focus session, so its wrap-up plays the next of the wrap-up songs. */
  song?: number
  /** True once `/bod hush` turned the wrap-up music off for this session. */
  hushed?: boolean
  /** The band's line: time to wrap up, or why prompts are refused; null while the session runs. */
  line: string | null
  /** The yoga stretches for the break, a different set each break; null outside a break. */
  stretches?: string[] | null
}

/** Today's checklist: each task and how many times she's done it, and the sessions left to use. */
export type Tasks = {
  /** `name` is what she types after `/bod did`; `label` is the task itself. */
  rows: { name: string; label: string; times: number }[]
  left: number
}

/** What `bod.py tick` and each button print: the view, and what just happened. */
export type Reply = View & {
  now: number
  /** Whether focus sessions may make any sound (`/bod sounds on`). */
  sounds?: boolean
  /** After done: how many seconds the exercise took, when it was timed. */
  took?: number
  /** After beep: this session is the one that plays the sound. */
  beep?: boolean
  /** After countdown: this session is the one that counts down the end of wrap-up out loud. */
  countdown?: boolean
  /** After tick: a focus session just reached wrap-up, its last minute or its break, and this session says so out loud. */
  sound?: 'wrap-up' | 'last-minute' | 'break' | 'break-over'
  /** After tick: this session is the one that asks her if the break should be an hour. */
  bodyQuestion?: boolean
  /** After tick: a focus session is over, and this session is the one that puts what got worked on on its calendar event. */
  calendar?: boolean
}

/** What `bod.py worked-on` prints: the last focus session, its times in epoch milliseconds, the prompts she sent in it, and the PRs merged or in progress during it. */
export type SessionWork = {
  goal: string
  started: number
  ends: number
  prompts: string[]
  prs: { title: string; url: string; merged: boolean }[]
}

/** A setting `/bod config` shows a row for, as bod.py names it. */
export type Setting = 'level' | 'move' | 'every' | 'kindness' | 'kind' | 'check' | 'music' | 'focus' | 'sounds' | 'claudes' | 'snooze'

/** The `/bod config` form while it's open: what's saved, what she's picked, what each may be. */
export type Form = {
  saved: Record<Setting, string>
  picked: Record<Setting, string>
  choices: Record<Setting, string[]>
}

declare module 'claude-code' {
  interface PluginState {
    'bod': { view: View | null; now: number; form: Form | null; taskNote: string | null }
  }
}
