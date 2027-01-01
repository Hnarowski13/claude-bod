# Claude Bod

Looks after the person at the keyboard while Claude Code runs. Works in every project.

- **Movement nudges** in a band above the prompt: a quick exercise every 5 minutes of work (or 10, or 15) and something kind to yourself every 15 (or 10, 30, 45). They have go / done / not now buttons and an exercise timer. The exercise timer restarts when you press done; kindness keeps a fixed schedule, so one that waited behind an exercise doesn't push the next one back.
- **Workflow check-in**: every 45 minutes of work, Bod asks how the workflow is going and offers one thing to try against Claude-FOG (too many Claudes, lost track of what each is doing): close merged tabs, finish one session first, and so on. It takes the session over like an exercise does, with done / not now.
- **Music break**: every 60 minutes of work, a line in the band says "🎵 Music break: put on something you love." with done / not now. It never blocks a prompt.
- **Countdown**: the status line under the prompt shows how long until the next exercise and kindness nudges (`🤸 move in 3:12 · 💛 kind in 9:40`), or that Bod is paused after 20 minutes without a prompt.
- **Phase**: the status line leads with what this session is doing, as a little progress bar (`▰▰▱▱▱▱▱ coding`), read from its own tool calls: reading → researching, editing → coding, `/built-in-review`, `/simplify`, `/code-review`, a test run (rspec, vitest, e2e, unittest, ...) → testing, `gh pr create` → handing back.
- **Merged PRs**: the status line also shows today's merged PRs against a daily cap of 15, as a bar that fills up (`▰▰▰▰▰▰▱▱▱▱ 9/15 PRs`), so you can see how many more you can do. It asks GitHub through `gh` every 5 minutes; a claude-bod PR counts as half. Without `gh` it's simply left out.
- **Takeover**: an exercise nudge or check-in takes the session over (a box above the prompt, one exercise per line). Prompts are refused until it's done or put off with "not now". Kindness nudges and the music break never block.
- **Stop for the day**: past 8 hours of Claude time today, a "stop for the day" line stays up in the band and every session refuses prompts until midnight. The hours are a rough count from every project's transcripts; if they can't be counted, nothing is refused.
- **On your calendar**: each focus session that starts goes on your Google Calendar, from then for its minutes, titled "🎯 Focus sesh: <goal>", through Claude Code's Google Calendar connector (claude.ai). Once its wrap-up is over, the event's description says what you generally worked on, grouped by category, such as "Goat maker" or "Legal and privacy". Claude (Sonnet) sums it up from the prompts you sent during the session and the PRs you merged or had in progress, in any repo (through `gh`), which are linked. Work with no PR counts too. If Claude can't be reached, it's just the list of PRs. With no prompts or PRs, or if you renamed the event or wrote a description yourself, it's left as it was. Without the connector, nothing is added and the session runs as usual.
- **At your desk?**: `/bod focus` asks if you're at your desk, and the session only starts on a yes. `/bod focus desk <minutes> <goal>` starts it without the question.
- **No focus sessions**: `/bod focus off` turns focus sessions off altogether: prompts go through without one, there's nothing to earn, and the status line, the break and the background colors for them go away. It ends a session or break that's running, which stays in `/bod log`. Forced breaks still work. `/bod focus on` brings sessions back. On by default.
- **Focus session sounds**: off by default. `/bod sounds on` turns on everything a focus session says or plays: the voices, the time warnings, the countdown, the wrap-up and break music, and the sounds for earning one. `/bod sounds off` stops them all, music that's playing too. The band and the background still show each step. The exercise timer's sound isn't part of it.
- **Wrap-up and break music**: with the sounds on, music plays quietly through a focus session's wrap-up (three songs take turns, one per session: elevator music, a lo-fi electric piano and a mellow synth tune), then soft, slow chords through its break (not a forced one), stopping when the break is over. Only one Claude plays it. `/bod hush` turns both off for the session that's running, even on the break (`/bod` is never refused); the next one plays them again.
- **Earned sessions**: each focus session has to be earned by doing something else first: cleaning, a walk, guitar, journaling, PT exercises, or the one freebie a day. `/bod tasks` opens today's checklist: Enter checks a task off, `remove` takes one back and `c` clears them all. `/bod did walk`, `/bod undo walk` and `/bod tasks clear` do the same without opening it. `/bod did clean focus 30 work on tms` checks a task off and starts the 30-minute session it earned in one command. Removing or clearing never gives back a session you've used, or a second freebie. Each task you do earns one session of any length, doing one again (except the freebie) earns another, and it all resets at midnight. `/bod focus` with nothing earned yet opens the checklist; check off a task there (or with `/bod did`) and the session you asked for starts, with no need to type it again. With the sounds on, having nothing earned plays macOS's error sound, and checking a task off plays a fanfare.
- **Break lines**: during the break after a focus session, the line above the prompt says "🎯 Focus session over.", with 3 gentle yoga stretches under it in bold green, one per row (5 breaths each, a different set each break). A prompt sent on the break comes back with the yoga. No new nudge goes up during that break, and one put off with "not now" waits until it's over.
- **Break background**: the terminal's background turns dark purple in every open Claude during a break (a forced one too), and goes back to its own color when the break ends or that Claude closes. `/bod show break` previews it. The purple is made for a dark theme. Once the break is over and no session is running, the background is golden yellow instead, until the next session starts. During a focus session's wrap-up it takes a slight blue-gray tint, so the wrap-up shows even when the music can't be heard.
- **Forced break**: `/bod out 30 go for a walk` refuses every prompt in every Claude until it's over. Work a Claude has already started carries on. Only an emergency ends it early: `/bod out emergency <what happened>`.
- **Body question**: after every 2 focus sessions without a forced break, as the break starts, Bod asks "Are you having fun but your body needs you? Should this break be an hour instead of 10 minutes?" in the Claude you used last. A yes makes it a forced break, an hour long from when it started.
- **Refused prompts**: whenever Bod refuses a prompt, the whole prompt goes on its own line under the refusal so you can copy it (its line breaks become spaces).
- **Claude cap**: at most 5 Claudes open at once (change it with `/bod claudes <n>`). A newer session refuses prompts until an older one closes.
- **`/work-check`**: hours today, the current stretch, and a verdict (keep going, take a break, or stop).

Hours are estimated from Claude Code's transcripts across every project. Every session shares one state file, `~/.claude/bod-state.json`, so five sessions still add up to one nudge per interval.

## Install

At the prompt of a Claude Code terminal session:

```
/plugin install bod --marketplace Hnarowski13/claude-bod
```

Answer `y` to add the marketplace, then pick a scope (user, so it works in every project). Or from a shell:

```
claude plugin install bod --marketplace Hnarowski13/claude-bod
```

Needs `python3` on your PATH. The movement timer's sound uses macOS's `afplay`, and with `/bod sounds on` a focus session's start (its minutes and goal), wrap-up, last minute, last 25 seconds (a countdown from 10), break and the end of the break ("Break is over, game time baby") are said out loud in macOS's Samantha and Daniel voices (a sound plays instead if one isn't installed).

### Developing

To run it from a local clone, so edits show up after `/reload-plugins`:

```
claude plugin marketplace add ~/Projects/claude-bod
claude plugin install bod@bod
```

## Level and timing

- `/bod level gentle|chair|taichi|easy|medium|hard`: one gentle movement per nudge (stretches and rolls, no exercise at all), one movement you can do without getting up (chair yoga), one tai chi or qi gong movement (cloud hands, standing post, the eight brocades), one exercise, two, or three with more reps and longer holds. Easy by default.
- `/bod move every 5|10|15`: minutes of work between exercise nudges. 5 by default.
- `/bod kind every 5|10|15|30|45`: minutes of work between kindness nudges. 15 by default.
- `/bod claudes 1-10`: how many Claudes may be open at once. 5 by default.
- `/bod snooze 2|5|10|15`: how many minutes "not now" puts a nudge off for. 5 by default.
- `/bod move off`, `/bod kind off`, `/bod check off`, `/bod music off`: switch exercises, kindness nudges, the workflow check-in or the music break off, each on its own. `on` brings it back. All on by default. While exercises or kindness are off, a line every 60 minutes of work says so (🔕), so they don't get forgotten.
- `/bod focus on|off`: focus sessions altogether. On by default.
- `/bod sounds on|off`: everything a focus session says or plays. Off by default.
- `/bod out 10|15|20|30|45|60|90|120 <activity>`: a forced break from Claude for that many minutes.
- `/bod config`: every setting above in one form, each set to what it is now; change what you like and Save.
- `/bod now`: an exercise right away, without waiting for the timer. The kindness timer carries on as they were.
- `/bod kind now`: a kindness nudge right away, the same way.
- `/bod show break`: a 20 second preview of the break's lines and background in this Claude, without starting a break.
- `/bod settings` says what it's set to; `/bod info` lists every setting, the fixed timers too. Your choices are kept in `~/.claude/bod-settings.json`.

## Tuning

- Timers, the daily cap and the check-in's fixes (`FOG_FIXES`): constants at the top of `scripts/bod.py`.
- Claude cap: `/bod claudes <n>`, or its default in `DEFAULT_SETTINGS` in `scripts/bod.py`.

- Tasks that earn focus sessions: your own list goes in `~/.claude/bod-tasks.json`, as `{"walk": "go for a walk"}` (what you type after `/bod did`, then the task). Without that file it's `DEFAULT_TASKS` in `scripts/bod.py`. A task called `freebie` counts once a day.

## Trying and testing

- Show a nudge now: `python3 scripts/bod.py show plank` (or `move`, `kind`, `check`).
- Tests: `python3 -m unittest discover scripts` and `claude plugin test .`
