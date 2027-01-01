#!/usr/bin/env python3
"""Claude nudges Helena to move: get off the chair, do a quick exercise, stop
for the day.

Two nudges on two separate timers: a short exercise every 5, 10 or 15
minutes of work (her pick, 5 by default), and something kind to herself
every 5, 10, 15, 30 or 45 (her pick too, 15 by default). The exercise timer
restarts when she presses done; kindness keeps a fixed schedule, each one due
its interval after the last was due, however long that one waited behind an
exercise or sat on show. Every CHECK_IN_MINUTES a
workflow check-in asks how it's going and offers one way out of Claude-FOG
(too many Claudes, lost track of what each one is doing), and every
MUSIC_MINUTES a music break suggests putting on something she loves. Each of
the four can be switched off on its own; while exercises or kindness are off,
a line every OFF_REMINDER_MINUTES says so, so they aren't forgotten. Every CAP_CHECK_MINUTES it checks today's hours, and once
they pass DAILY_CAP_HOURS a "stop for the day" line stays up. The cap is hard:
past it, every session refuses prompts until midnight (the mod reads
"locked" from the view).

Entry points:

  bod.py hook     Run by the mod on every prompt she sends.
                  Records that she's working. While the bod mod is
                  showing nudges it does nothing else; without the mod it
                  hands Claude the nudges to pass on in its reply.
  bod.py tick [session id]
                  What the mod (hooks/register.tsx) polls:
                  puts the next nudge on show once one is due and prints
                  what the band above the prompt and the status line should
                  show, as JSON, today's hours worked among it. Given the
                  id of a Claude that can ask her things, it also says when
                  that one should ask if the break should be an hour.
  bod.py go | swap | done | snooze | beep
                  The mod's buttons: start the exercise timer, trade the
                  exercise for a different one, finish the nudge, put it
                  off for her snooze minutes, and claim the sound at the
                  end of a countdown (one session plays it, not all).
  bod.py now      `/bod now`: the next exercise on show right away, the
                  other timers left as they are.
  bod.py kindnow  `/bod kind now`: a kindness nudge on show right away,
                  the same way.
  bod.py show move | plank | kind | check | music | off
                  Puts that nudge on show right now, to try the band out
                  without waiting for a timer.
  bod.py show break
                  `/bod show break`: what the break's lines would say, as
                  JSON, for the mod to preview. Changes nothing.
  bod.py level gentle | chair | taichi | easy | medium | hard
                  How much exercise each nudge asks for: one gentle
                  movement (no exercise at all), one movement done
                  sitting down, one tai chi or qi gong movement, one exercise, two, or three with more reps.
                  Easy by default.
  bod.py every 5 | 10 | 15
                  How many minutes of work between exercise nudges. Both can
                  go in one call: bod.py level hard every 10, or
                  just bod.py level hard 10.
  bod.py move every 5 | 10 | 15, kind every 5 | 10 | 15 | 30 | 45
                  The same minutes said the natural way (`move 10` too).
  bod.py move on | off, kind on | off, check on | off, music on | off
                  Exercises, kindness nudges, the workflow check-in or the
                  music break on or off, each on its own (on by default).
  bod.py sounds on | off
                  Everything a focus session says or plays: the voices, the
                  time warnings, the countdown, the music, and the sounds for
                  earning one (off by default).
  bod.py focus on | off
                  Focus sessions altogether (on by default). While they're
                  off, prompts go through without one, and turning them off
                  ends the one that's running, or its break.
  bod.py snooze 2 | 5 | 10 | 15
                  How many minutes "not now" puts a nudge off for (bare
                  `snooze` is the button itself).
  bod.py focus [5 | 10 | 15 | 20 | 25 | 30 | 45 | 60 | 75 | 90] <what she wants to get done>
                  Starts a focus session (60 minutes when no length is
                  given), which uses up one task she's done today. Prompts only go through while one runs; when its
                  time is up she gets a few minutes to wrap up, then a break.
  bod.py focus-check <the same>
                  Says why `focus` wouldn't start a session, or nothing when
                  it would. The mod runs it before asking if she's at her
                  desk. Changes nothing.
  bod.py hush     `/bod hush`: no wrap-up or break music for the focus
                  session that's running; the next one plays it again.
  bod.py tasks    `/bod tasks`: today's checklist of things that earn focus
                  sessions, and how many sessions she has to use.
  bod.py did <task>
                  `/bod did walk`: checks a task off, which earns one focus
                  session of any length. Doing it again earns another.
  bod.py undo <task>
                  `/bod undo walk`: takes one back, and the session it earned.
  bod.py tasks clear
                  `/bod tasks clear`: unchecks everything.
  bod.py out 10 | 15 | 20 | 30 | 45 | 60 | 90 | 120 <what she's off to do>
                  Starts a forced break: every prompt is refused, in every
                  session, until its minutes are up.
  bod.py out emergency <what happened>
                  The only way to end one early.
  bod.py longer   Her yes to a longer break: makes the focus session's break
                  a forced one, an hour long from when it started.
  bod.py note [session id]
                  Run by the mod on every prompt that goes through, the
                  prompt on stdin: adds it to the focus session's log, and
                  keeps which Claude it was sent in.
  bod.py recall <what she remembers>
                  `/bod recall`: at the end of a session she says what it
                  worked on from memory (if she likes), then sees the log.
  bod.py log      `/bod log`: today's focus sessions, goals and prompts.
  bod.py worked-on
                  The last focus session's goal, start and end, the prompts
                  sent in it, and the PRs merged or in progress during it, as
                  JSON, for the mod to sum up on its calendar event.
  bod.py settings What Claude Bod is set to, in a sentence.
  bod.py choices  Her settings and what each may be, as JSON, for the
                  mod's /bod config form.
  bod.py info     Every setting, one per line: her choices and the fixed
                  timers alike.
  bod.py status   What the work-check skill runs: hours today, the current
                  stretch without a break, and a verdict.

The timers and the nudge on show live in one state file shared by every
session and worktree, so five sessions open at once still add up to one nudge
per interval, not five, and pressing done in one tab clears it in all of them.
A gap of BREAK_MINUTES or more between prompts counts as having been away,
and restarts every timer rather than nudging the moment she sits back down.

Hours come from a transcript estimate across every project (hours.py), so
they have its caveats: time Claude was
busy alone counts, work away from Claude doesn't.
"""
import contextlib
import fcntl
import json
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hours import GAP_MINUTES, timestamps  # noqa: E402
from merged import merged_today, worked_on  # noqa: E402

# How often to add up today's hours (a scan of every transcript) for the cap.
CAP_CHECK_MINUTES = 30
# How often the workflow check-in comes up.
CHECK_IN_MINUTES = 45
# How often the music break comes up, and what it says.
MUSIC_MINUTES = 60
MUSIC_TEXT = "put on something you love"
# While exercises or kindness nudges are switched off, how often a line says so.
OFF_REMINDER_MINUTES = 60
BREAK_MINUTES = 20
# Hours of Claude time a day. Past them, prompts are refused until midnight.
DAILY_CAP_HOURS = 8
STRETCH_LIMIT_MINUTES = 90
# After a done, how long the band stays empty before the next nudge may show.
QUIET_SECONDS = 60
# The mod polls every few seconds; no tick for this long means it isn't running.
MOD_ALIVE_SECONDS = 60
# How often a tick adds up today's hours again for the status line. Button
# presses never do: the scan takes most of a second and the band waits on it.
WORKED_REFRESH_SECONDS = 60
# How many merged PRs a day the status line's progress bar fills up to.
DAILY_PR_CAP = 15
# How often a tick asks GitHub again for today's merged PRs (a network call).
MERGED_REFRESH_SECONDS = 300
# Focus sessions: prompts only go through while one is running, started on
# purpose with `/bod focus <minutes> <what she wants to get done>`. When its
# time is up she gets WRAP_UP_MINUTES to wrap up, then a FOCUS_BREAK_MINUTES
# break with prompts refused before the next one can start.
FOCUS_CHOICES = (5, 10, 15, 20, 25, 30, 45, 60, 75, 90)
FOCUS_DEFAULT_MINUTES = 60
WRAP_UP_MINUTES = 5
# A sound this long before wrap-up ends, so the break doesn't catch her mid-sentence.
LAST_MINUTE_SECONDS = 60
# How long after a focus session's break ends "break is over" may still be
# said: later than this (a laptop asleep, say) it would only be a surprise.
BREAK_OVER_SECONDS = 120
FOCUS_BREAK_MINUTES = 10
# What earns focus sessions, as {what she types after `/bod did`: the task}.
# Each one done earns a session of any length, and all of it resets at
# midnight. Her own list, when there is one, is in TASKS_PATH.
DEFAULT_TASKS = {
    "clean": "daily cleaning",
    "walk": "go for a walk",
    "guitar": "play guitar",
    "journal": "journal",
    "pt": "PT exercises",
    "freebie": "freebie sesh",
}
# The tasks that only count once a day; the rest can be done again and again.
ONCE_A_DAY = ("freebie",)
# How long `/bod show break` keeps its preview of the break up.
PREVIEW_SECONDS = 20
# How close to the end of wrap-up a session may claim its spoken countdown,
# which starts 25 seconds before the end: a little early, so "10" is said on
# time. The same as COUNT_CLAIM_MS in hooks/register.tsx.
COUNTDOWN_CLAIM_SECONDS = 27
# A forced break she starts on purpose (/bod out), to go for a walk or some
# other activity: no prompts for this many minutes, and only an emergency,
# which she has to put into words, ends it early.
OUT_CHOICES = (10, 15, 20, 30, 45, 60, 90, 120)
# After this many focus sessions without a forced break, the break asks if it
# should be an hour instead (the mod asks; a yes runs `longer`, which makes it
# a forced break). It's asked in the Claude she last sent a prompt in. If that
# one hasn't asked this long into the break (it was closed, say), any open one asks.
SESSIONS_PER_BODY_QUESTION = 2
LONGER_BREAK_MINUTES = 60
LONGER_BREAK_ACTIVITY = "take care of your body"
BODY_QUESTION_WAIT_SECONDS = 30

# Each focus session keeps a log of the prompts she sends during it. A long
# prompt (a paste) is cut to its first LOG_PROMPT_CHARS characters, and a
# session keeps at most LOG_MAX_PROMPTS of them.
LOG_PROMPT_CHARS = 200
LOG_MAX_PROMPTS = 100

STATE_PATH = os.environ.get("BOD_STATE") or os.path.expanduser("~/.claude/bod-state.json")
# Her choices, kept apart from the state so a reset never loses them.
SETTINGS_PATH = os.environ.get("BOD_SETTINGS") or os.path.expanduser("~/.claude/bod-settings.json")
# Her own tasks, in place of DEFAULT_TASKS. Kept out of the code because the repo is public.
TASKS_PATH = os.environ.get("BOD_TASKS") or os.path.expanduser("~/.claude/bod-tasks.json")
# Every finished focus session, one JSON line each: goal, prompts, what she recalled.
HISTORY_PATH = os.environ.get("BOD_HISTORY") or os.path.expanduser("~/.claude/bod-focus-history.jsonl")

# level: (exercises per nudge, how much the reps and seconds grow)
LEVELS = {"gentle": (1, 1), "chair": (1, 1), "taichi": (1, 1), "easy": (1, 1), "medium": (2, 1), "hard": (3, 1.5)}
EVERY_CHOICES = (5, 10, 15)
KIND_CHOICES = (5, 10, 15, 30, 45)
# How many Claudes may be open at once (scripts/claude-limit.py enforces it).
CLAUDES_CHOICES = range(1, 11)
# How long "not now" puts a nudge off for.
SNOOZE_CHOICES = (2, 5, 10, 15)
SWITCH_CHOICES = ("on", "off")
# The setting that switches each nudge on or off ("kind on|off" sets kindness).
SWITCH = {"move": "move", "kind": "kindness", "check": "check", "music": "music"}
DEFAULT_SETTINGS = {"level": "easy", "move": "on", "every": 5, "kindness": "on", "kind": 15, "check": "on",
                    "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5}
# What each setting may be, in the order /bod config shows them.
CHOICES = {"level": tuple(LEVELS), "move": SWITCH_CHOICES, "every": EVERY_CHOICES, "kindness": SWITCH_CHOICES,
           "kind": KIND_CHOICES, "check": SWITCH_CHOICES, "music": SWITCH_CHOICES, "focus": SWITCH_CHOICES,
           "sounds": SWITCH_CHOICES, "claudes": CLAUDES_CHOICES, "snooze": SNOOZE_CHOICES}

# (what to do, with {} for how many, how many on easy, whether it's seconds
# to count down from rather than reps)
EXERCISES = [
    ("{} push ups", 5, False),
    ("{} jumping jacks", 10, False),
    ("{} squats", 10, False),
    ("a {} second plank", 20, True),
    ("{} calf raises", 10, False),
    ("{} lunges each leg", 5, False),
    ("{} high knees", 20, False),
    ("a {} second wall sit", 20, True),
    ("{} glute bridges", 10, False),
    ("{} arm circles each way", 10, False),
    ("{} toe touches", 10, False),
    ("{} chair dips", 5, False),
]
# The gentle level's: soft movements, not exercise, the same shape as EXERCISES.
GENTLE = [
    ("{} slow neck rolls each way", 3, False),
    ("{} slow shoulder rolls", 5, False),
    ("a {} second reach up to the ceiling", 15, True),
    ("{} wrist circles each way", 5, False),
    ("{} ankle circles each foot", 5, False),
    ("a {} second side stretch each side", 15, True),
    ("a {} second seated twist each side", 15, True),
    ("a {} second chest opener, hands clasped behind you", 15, True),
    ("{} shoulder blade squeezes", 5, False),
    ("a {} second forward fold, arms hanging", 15, True),
    ("a {} second cactus arms stretch, elbows bent and pressed back", 15, True),
    ("a {} second neck stretch each side, a hand gently drawing your ear to your shoulder", 15, True),
    ("{} standing chin tucks, back of your head toward a wall", 10, False),
    # Nothing to count: no {}, so its number is never shown.
    ("do whatever feels natural", 1, False),
]
# The chair level's: chair yoga, all of it done without getting up.
CHAIR = [
    ("{} seated cat-cows, hands on your knees", 5, False),
    ("a {} second seated twist each side", 15, True),
    ("{} seated marches", 20, False),
    ("{} seated leg lifts each leg", 8, False),
    ("a {} second seated forward fold", 15, True),
    ("a {} second seated figure four stretch each side", 20, True),
    ("{} seated heel raises", 15, False),
    ("a {} second seated reach up, fingers laced", 15, True),
    ("{} seated side bends each side", 5, False),
    ("{} slow ear-to-shoulder neck tilts each side", 3, False),
    ("a {} second wrist and finger stretch each hand", 15, True),
    ("a {} second seated eagle arms each side", 15, True),
]
# The taichi level's: slow tai chi and qi gong movements, the same shape again.
TAI_CHI = [
    ("{} slow cloud hands, side to side", 6, False),
    ("a {} second standing post, arms round as if hugging a tree", 30, True),
    ("{} slow lifts of the sky, breathing in as your hands rise", 6, False),
    ("{} draws of the bow each side", 4, False),
    ("{} loose waist turns, arms swinging", 10, False),
    ("{} slow partings of the wild horse's mane each side", 4, False),
    ("{} separations of heaven and earth, one hand up and one down", 4, False),
    ("a {} second golden rooster, standing on one leg each side", 15, True),
    ("{} slow pushes, palms out as if moving a mountain", 6, False),
    ("{} heel drops to shake the whole body loose", 7, False),
]
# What each level picks its movements from; a level not here does exercises.
POOLS = {"gentle": GENTLE, "chair": CHAIR, "taichi": TAI_CHI}
# Gentle yoga for a focus session's break: STRETCHES_PER_BREAK of them, a
# different set each break.
YOGA = [
    "downward dog",
    "low lunge, each side",
    "forward fold",
    "cat-cow",
    "child's pose",
    "cobra",
    "seated twist, each side",
    "mountain pose, arms up",
    "standing side bend, each side",
    "thread the needle, each side",
]
STRETCHES_PER_BREAK = 3
COMPASSION = [
    "give yourself a hug",
    "take three slow breaths",
    "drop your shoulders and unclench your jaw",
    "say one kind thing to yourself",
    "notice one thing you did well today",
    "sip some water",
    "look out a window for a few seconds",
    "talk to yourself the way you'd talk to a friend",
    "put a hand on your heart and breathe",
    "forgive yourself one mistake from today",
    "stretch your arms up and smile",
    "remember you don't have to finish everything today",
]
# Ways out of Claude-FOG, one per check-in, in turn.
FOG_FIXES = [
    "close every tab whose PR has merged",
    "answer the hot pink tabs first, then look at the rest",
    "go through your tabs and say what each one is doing",
    "pick the one session that matters most and finish it before touching another",
    "don't start a new ticket until one of the open ones is merged",
    "drop your Claude cap by one for the next hour (/bod claudes)",
    "write down the one thing you want done this hour",
    "step away from the screen for two minutes, then come back to one tab",
]
CHECK_IN_QUESTION = "How's the workflow going? Feeling the Claude-FOG?"


TIMES = ("last_prompt", "last_move", "last_cap", "last_kind", "last_check", "last_music", "last_off")
COUNTS = ("moves", "kinds", "checks")
# Only set while the mod runs: its last tick, and the pause after a done.
OPTIONAL_TIMES = ("mod_seen", "quiet_until")
# The nudge on show is {"kind": move | kind | check | music | off, "text", "seconds",
# "beeped", and these times}. "started" is when she pressed go; "due" is when
# a kindness nudge was due, which its done sets last_kind from.
PENDING_TIMES = ("started", "snoozed_until", "due")
LAST = {"move": "last_move", "kind": "last_kind", "check": "last_check", "music": "last_music", "off": "last_off"}


def load_state():
    try:
        with open(STATE_PATH) as fh:
            raw = json.load(fh)
        # last_cap was last_stand while there was a standing desk nudge.
        raw.setdefault("last_cap", raw.get("last_stand"))
        # From before the check-in: its timer starts now-ish, with the others.
        raw.setdefault("last_check", raw.get("last_prompt"))
        # From before the music break: the same.
        raw.setdefault("last_music", raw.get("last_prompt"))
        # From before the switched-off reminder: the same.
        raw.setdefault("last_off", raw.get("last_prompt"))
        state = {key: datetime.fromisoformat(raw[key]) for key in TIMES}
        for key in COUNTS:
            state[key] = int(raw.get(key, 0))
        for key in OPTIONAL_TIMES:
            state[key] = datetime.fromisoformat(raw[key]) if raw.get(key) else None
        pending = raw.get("pending")
        if pending and pending.get("kind") not in LAST:
            pending = None
        if pending:
            pending = dict(pending)
            for key in PENDING_TIMES:
                pending[key] = datetime.fromisoformat(pending[key]) if pending.get(key) else None
        state["pending"] = pending or None
        # {"text", "date"}: the "stop for the day" line, and the day it is for.
        state["stop"] = raw.get("stop") or None
        # {"count", "date"}: how many times she's said "not now" today.
        state["skips"] = raw.get("skips") or None
        # {"seconds", "at"}: today's hours as last counted, and when.
        state["worked"] = raw.get("worked") or None
        # {"count", "at"}: today's merged PRs as last counted, and when.
        state["merged"] = raw.get("merged") or None
        # {"started", "minutes", "goal", "song"}: the last focus session she started.
        state["focus"] = raw.get("focus") or None
        # {"date", "done": {task: times}, "used"}: the tasks done that day, and the sessions they've paid for.
        state["earned"] = raw.get("earned") or None
        # {"ends", "activity"}: the last forced break she started.
        state["out"] = raw.get("out") or None
        # {"date", "count"}: the focus sessions started that day since the last
        # forced break, or since she was last asked if the break should be longer.
        state["unrested"] = raw.get("unrested") or None
        return state
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fresh_state(now, state=None):
    """Every timer restarted, as after a break; the counts carry on."""
    fresh = {key: now for key in TIMES}
    for key in COUNTS:
        fresh[key] = state[key] if state else 0
    fresh["mod_seen"] = state["mod_seen"] if state else None
    fresh["quiet_until"] = None
    fresh["pending"] = None
    fresh["stop"] = state["stop"] if state else None
    fresh["skips"] = state["skips"] if state else None
    fresh["worked"] = state["worked"] if state else None
    fresh["merged"] = state["merged"] if state else None
    # A focus session runs on the clock, not on prompts: a break doesn't end it.
    fresh["focus"] = state["focus"] if state else None
    # The walk that earned a session is time away too: it has to still count.
    fresh["earned"] = state.get("earned") if state else None
    # So does a forced break, which is all about being away.
    fresh["out"] = state.get("out") if state else None
    # The breaks between focus sessions aren't forced ones: the count carries on.
    fresh["unrested"] = state.get("unrested") if state else None
    return fresh


def save_state(state):
    def iso(when):
        return when.isoformat() if when else None

    raw = {key: state[key].isoformat() for key in TIMES}
    raw.update({key: state[key] for key in COUNTS})
    raw.update({key: iso(state[key]) for key in OPTIONAL_TIMES})
    pending = state["pending"]
    if pending:
        pending = {**pending, **{key: iso(pending[key]) for key in PENDING_TIMES}}
    raw["pending"] = pending
    raw["stop"] = state["stop"]
    raw["skips"] = state["skips"]
    raw["worked"] = state["worked"]
    raw["merged"] = state.get("merged")
    raw["focus"] = state.get("focus")
    raw["earned"] = state.get("earned")
    raw["out"] = state.get("out")
    raw["unrested"] = state.get("unrested")
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(raw, fh)
    os.replace(tmp, STATE_PATH)


@contextlib.contextmanager
def locked():
    """One reader-writer of the state file at a time, across every session."""
    with open(STATE_PATH + ".lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def today(now):
    """(time worked today, start of the current stretch without a break)."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    events = sorted(timestamps(midnight))
    worked = timedelta(0)
    stretch_start = None
    prev = None
    for when in events:
        if prev and when - prev <= timedelta(minutes=GAP_MINUTES):
            worked += when - prev
        if prev is None or when - prev >= timedelta(minutes=BREAK_MINUTES):
            stretch_start = when
        prev = when
    if prev is None or now - prev >= timedelta(minutes=BREAK_MINUTES):
        stretch_start = None
    return worked, stretch_start


def fmt(delta):
    minutes = int(delta.total_seconds() // 60)
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def over_cap(worked):
    return worked >= timedelta(hours=DAILY_CAP_HOURS)


def stop_nudge(worked):
    return (
        f"You've been at this about {fmt(worked)} today, past your {DAILY_CAP_HOURS} hour cap. "
        "Stop for the day. The backlog will still be there tomorrow."
    )


def lock_text(worked):
    """Why a prompt is refused once today's hours are past the hard cap."""
    return (
        f"You've been at this about {fmt(worked)} today, past your {DAILY_CAP_HOURS} hour cap, "
        "so Claude is done for today. It opens again at midnight. Go love yourself 💛"
    )


FOCUS_HOW = (
    "/bod focus <minutes> <what you want to get done>, e.g. /bod focus 60 fix the sorting bug "
    f"(minutes: {', '.join(map(str, FOCUS_CHOICES))})"
)
RECALL_HOW = "/bod recall <in your own words>"
FOCUS_OFF = "Focus sessions are off. Turn them back on: /bod focus on"


def time_of_day(when):
    """3:42 pm."""
    return when.strftime("%-I:%M %p").lower()


def next_song(state):
    """The number of the wrap-up song for a new focus session: one more than
    the last session's, so the songs take turns (the mod picks the song)."""
    last = state["focus"].get("song", -1) if state["focus"] else -1
    return last + 1


def focus_phase(state, now):
    """Where the focus session stands, as (phase, when that phase ends):
    "working" until its minutes are up, "wrap-up" for WRAP_UP_MINUTES after,
    "break" for FOCUS_BREAK_MINUTES after that, and "none" (ending None) when
    no session is running and one may start."""
    focus = state.get("focus")
    if not focus:
        return "none", None
    work_ends = datetime.fromisoformat(focus["started"]) + timedelta(minutes=focus["minutes"])
    wrap_up_ends = work_ends + timedelta(minutes=WRAP_UP_MINUTES)
    break_ends = wrap_up_ends + timedelta(minutes=FOCUS_BREAK_MINUTES)
    if now < work_ends:
        return "working", work_ends
    if now < wrap_up_ends:
        return "wrap-up", wrap_up_ends
    if now < break_ends:
        return "break", break_ends
    return "none", None


def focus_line(phase, ends, goal):
    """The band's line for the focus session: time to wrap up, or why prompts
    are refused. None while the session is running."""
    if phase == "wrap-up":
        return (f"⏰ Time's up. You have {WRAP_UP_MINUTES} minutes to wrap up: leave notes for next time. "
                f"You set out to: {goal}")
    lock = focus_lock_text(phase, ends)
    return f"🎯 {lock}" if lock else None


def break_stretches(state, phase):
    """The break's yoga: STRETCHES_PER_BREAK of YOGA, picked by
    when the session started, so it's the same in every Claude for the whole
    break and a different set next time. None outside a break."""
    if phase != "break":
        return None
    return stretches_for(datetime.fromisoformat(state["focus"]["started"]))


def stretches_for(started):
    return random.Random(int(started.timestamp())).sample(YOGA, STRETCHES_PER_BREAK)


def focus_lock_text(phase, ends):
    """Why a prompt is refused for want of a focus session, or None when it may go through."""
    if phase == "none":
        return "No focus session running. Earn one first /bod did <thing>"
    if phase == "break":
        return "Focus session over."
    return None


def task_name(words):
    """A task's name from its words, lowercase, so capitals and extra spaces never stop a match."""
    return " ".join(words).lower()


def load_tasks():
    """Her own list of tasks, or DEFAULT_TASKS when there isn't one or it can't
    be read: a typo in the file must never leave her nothing to earn with."""
    try:
        with open(TASKS_PATH) as fh:
            tasks = json.load(fh)
    except (OSError, ValueError):
        return DEFAULT_TASKS
    if not isinstance(tasks, dict):
        return DEFAULT_TASKS
    tasks = {task_name(name.split()): label for name, label in tasks.items()}
    is_usable = tasks and all(name and isinstance(label, str) for name, label in tasks.items())
    return tasks if is_usable else DEFAULT_TASKS


def earned_today(state, now):
    """The tasks done today and the sessions they've paid for. Starts empty each day."""
    today_date = now.date().isoformat()
    earned = state.get("earned")
    if earned and earned["date"] == today_date:
        return earned
    return {"date": today_date, "done": {}, "used": 0}


def sessions_left(earned):
    """How many focus sessions she's earned and not used yet."""
    return sum(earned["done"].values()) - earned["used"]


def checklist(state, now):
    """`/bod tasks`: today's tasks, the done ones checked off, and the sessions left to use."""
    earned = earned_today(state, now)
    lines = ["Today's tasks (each one earns a focus session, as long as you like):"]
    for task, label in load_tasks().items():
        times = earned["done"].get(task, 0)
        box = "[x]" if times else "[ ]"
        again = f" x{times}" if times > 1 else ""
        lines.append(f"{box} {label}{again} · /bod did {task}")
    lines.append(f"Focus sessions to use: {sessions_left(earned)}")
    return "\n".join(lines)


def to_use(earned):
    """2 sessions to use."""
    left = sessions_left(earned)
    return f"{left} {'session' if left == 1 else 'sessions'} to use"


def did_task(state, now, args):
    """`/bod did <task>`: checks a task off, which earns a focus session.
    Returns what to tell her."""
    tasks = load_tasks()
    task = task_name(args)
    if task not in tasks:
        return f"What did you do? Pick one: /bod did {'|'.join(tasks)}"
    earned = earned_today(state, now)
    times = earned["done"].get(task, 0)
    if times and task in ONCE_A_DAY:
        return f"You've already had today's {tasks[task]}."
    state["earned"] = {**earned, "done": {**earned["done"], task: times + 1}}
    return f"✅ {tasks[task]} · {to_use(state['earned'])}"


def undo_task(state, now, args):
    """`/bod undo <task>`: takes back one time she did a task, and the session
    it earned. Once every session is used there's none to take back."""
    tasks = load_tasks()
    task = task_name(args)
    if task not in tasks:
        return f"Which one should be removed? Pick one: /bod undo {'|'.join(tasks)}"
    earned = earned_today(state, now)
    times = earned["done"].get(task, 0)
    if not times:
        return f"{tasks[task]} isn't checked off today."
    if sessions_left(earned) < 1:
        return f"Can't remove {tasks[task]}: you've used every session you earned."
    state["earned"] = {**earned, "done": {**earned["done"], task: times - 1}}
    return f"Removed {tasks[task]} · {to_use(state['earned'])}"


def clear_tasks(state, now):
    """`/bod tasks clear`: unchecks everything, so there are no sessions left to
    use. Once she's used a session today, a once-a-day task stays checked:
    otherwise clearing would hand her the freebie again."""
    earned = earned_today(state, now)
    kept = {task: times for task, times in earned["done"].items()
            if times and task in ONCE_A_DAY and earned["used"]}
    state["earned"] = {**earned, "done": kept, "used": sum(kept.values())}
    if kept:
        tasks = load_tasks()
        labels = ", ".join(tasks.get(task, task) for task in kept)
        return f"Cleared, but {labels} stays checked because you've used a session today · {to_use(state['earned'])}"
    return f"Cleared · {to_use(state['earned'])}"


def task_rows(state, now):
    """Today's tasks as the mod's checklist draws them."""
    done = earned_today(state, now)["done"]
    return [{"name": task, "label": label, "times": done.get(task, 0)} for task, label in load_tasks().items()]


def task_command(mode, args):
    """`bod.py tasks`, `tasks clear`, `did <task>` and `undo <task>`. They only
    earn focus sessions, so there's nothing to do while those are off."""
    if not has_focus(load_settings()):
        print(FOCUS_OFF)
        return
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
        if mode == "did":
            said = did_task(state, now, args)
        elif mode == "undo":
            said = undo_task(state, now, args)
        elif args == ["clear"]:
            said = clear_tasks(state, now)
        else:
            said = checklist(state, now)
        save_state(state)
    print(said)


OUT_HOW = (
    "/bod out <minutes> <what you're off to do>, e.g. /bod out 30 go for a walk "
    f"(minutes: {', '.join(map(str, OUT_CHOICES))})"
)


def out_ends(state, now):
    """When the forced break she's on ends, or None when she isn't on one.
    One that can't be read is no break: it must never lock her out."""
    try:
        ends = datetime.fromisoformat(state["out"]["ends"])
        return ends if state["out"]["activity"] and now < ends <= now + timedelta(minutes=OUT_CHOICES[-1]) else None
    except (KeyError, TypeError, ValueError):
        return None


def out_text(state, ends):
    """Why prompts are refused during a forced break."""
    return (f"You're on a forced break until {time_of_day(ends)}: {state['out']['activity']}. "
            "Only for an emergency: /bod out emergency <what happened>")


def go_out(state, now, args):
    """`/bod out <minutes> <activity>` starts a forced break, and `/bod out
    emergency <what happened>` ends it. Returns what to tell her."""
    ends = out_ends(state, now)
    if args and args[0] == "emergency":
        if not ends:
            return "You're not on a forced break."
        if not " ".join(args[1:]).strip():
            return "Say what the emergency is: /bod out emergency <what happened>. If it isn't one, it can wait."
        state["out"] = None
        return "Forced break over. Take care of what you need to. 💛"
    if ends:
        return out_text(state, ends)
    if not args or not args[0].isdigit():
        return f"How long, and what are you off to do? {OUT_HOW}."
    minutes = int(args[0])
    if minutes not in OUT_CHOICES:
        return f"Pick one of: {', '.join(map(str, OUT_CHOICES))} minutes."
    activity = " ".join(args[1:]).strip()
    if not activity:
        return f"What are you off to do? Say it after the minutes: {OUT_HOW}."
    ends = now + timedelta(minutes=minutes)
    force_break(state, ends, activity)
    return f"🚶 Forced break started: {minutes} minutes to {activity}. No prompts in any Claude until {time_of_day(ends)}. Enjoy!"


def longer_break(state, now):
    """Her yes to a longer break: the focus session's break becomes a forced
    one, LONGER_BREAK_MINUTES long from when it started. Returns what to tell her."""
    if out_ends(state, now):
        return out_text(state, out_ends(state, now))
    phase, ends = focus_phase(state, now)
    if phase != "break":
        return (f"That break is already over. For an hour off now: "
                f"/bod out {LONGER_BREAK_MINUTES} {LONGER_BREAK_ACTIVITY}")
    longer_ends = ends + timedelta(minutes=LONGER_BREAK_MINUTES - FOCUS_BREAK_MINUTES)
    force_break(state, longer_ends, LONGER_BREAK_ACTIVITY)
    return f"🚶 Your break is now an hour. No prompts in any Claude until {time_of_day(longer_ends)}. Go {LONGER_BREAK_ACTIVITY} 💛"


def force_break(state, ends, activity):
    """Refuses prompts until `ends`, and starts the count to the next body question over."""
    state["out"] = {"ends": ends.isoformat(), "activity": activity}
    state["unrested"] = None


def out(mode, args):
    """`bod.py out` and `bod.py longer`."""
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
        said = longer_break(state, now) if mode == "longer" else go_out(state, now, args)
        save_state(state)
    print(said)


def unrested_today(state, now):
    """How many focus sessions she's started today since the last forced break
    or the last time she was asked if the break should be longer."""
    unrested = state.get("unrested")
    return unrested["count"] if unrested and unrested["date"] == now.date().isoformat() else 0


def claim_body_question(state, now, session_id):
    """Whether the Claude asking is the one that asks her if the break should
    be an hour: once a focus session's break starts, when it's been enough sessions.
    One Claude gets a yes, and the count starts over."""
    phase, ends = focus_phase(state, now)
    if not session_id or phase != "break" or out_ends(state, now):
        return False
    # Not only today's: a session that runs past midnight still counts.
    unrested = state.get("unrested")
    if not unrested or unrested["count"] < SESSIONS_PER_BODY_QUESTION:
        return False
    on_break_for = now - (ends - timedelta(minutes=FOCUS_BREAK_MINUTES))
    is_last_used = state["focus"].get("last_session") == session_id
    if not is_last_used and on_break_for < timedelta(seconds=BODY_QUESTION_WAIT_SECONDS):
        return False
    state["unrested"] = None
    return True


def start_focus(state, now, args):
    """`/bod focus [minutes] <goal>`: starts a focus session when none is
    running, the break after the last one is over, and she's done a task to
    earn it. Returns what to tell her."""
    if out_ends(state, now):
        return out_text(state, out_ends(state, now))
    phase, ends = focus_phase(state, now)
    if phase == "working":
        return f"A focus session is already running, {fmt(ends - now)} left: {state['focus']['goal']}."
    if phase == "wrap-up":
        return (f"Your session's time is up: wrap up, then take your {FOCUS_BREAK_MINUTES} minute break. "
                f"The next one can start at {time_of_day(ends + timedelta(minutes=FOCUS_BREAK_MINUTES))}.")
    if phase == "break":
        return f"Break first: the next focus session can start at {time_of_day(ends)}."

    minutes = FOCUS_DEFAULT_MINUTES
    if args and args[0].isdigit():
        minutes, args = int(args[0]), args[1:]
    if minutes not in FOCUS_CHOICES:
        return f"Pick one of: {', '.join(map(str, FOCUS_CHOICES))} minutes."
    goal = " ".join(args).strip()
    if not goal:
        return f"What do you want to get done this session? Say it after the minutes: {FOCUS_HOW}."

    earned = earned_today(state, now)
    if sessions_left(earned) < 1:
        return f"Earn this session first: do one of these, then check it off.\n{checklist(state, now)}"

    state["earned"] = {**earned, "used": earned["used"] + 1}
    state["focus"] = {"started": now.isoformat(), "minutes": minutes, "goal": goal, "song": next_song(state)}
    state["unrested"] = {"date": now.date().isoformat(), "count": unrested_today(state, now) + 1}
    work_ends = now + timedelta(minutes=minutes)
    return (f"🎯 Focus session started: {minutes} minutes for \"{goal}\". "
            f"It ends at {time_of_day(work_ends)}, then you get {WRAP_UP_MINUTES} minutes to wrap up.")


def focus_sound(state, now):
    """On a tick: the sound that should play now, once each across every
    session, or None: "wrap-up" when wrap-up starts, "last-minute" with
    LAST_MINUTE_SECONDS of it left, "break" when the break starts, and
    "break-over" when it ends (see break_over). Each
    tick runs under the state lock, so only the first session to see the
    change rings."""
    # Nothing to call her back for on a forced break.
    if out_ends(state, now):
        return None
    phase, ends = focus_phase(state, now)
    if phase == "none":
        return break_over(state, now)
    if phase not in ("wrap-up", "break"):
        return None
    moment = phase
    if phase == "wrap-up" and ends - now <= timedelta(seconds=LAST_MINUTE_SECONDS):
        moment = "last-minute"
    rang = state["focus"].setdefault("rang", [])
    if moment in rang:
        return None
    # A later moment covers the earlier ones it skipped past (a laptop asleep), so they never ring late.
    order = ("wrap-up", "last-minute", "countdown", "break")
    rang.extend(m for m in order[:order.index(moment) + 1] if m not in rang)
    return moment


def break_over(state, now):
    """"break-over" once, right after a focus session's break ends, or None:
    with no session, once it's been said, or more than BREAK_OVER_SECONDS late."""
    focus = state.get("focus")
    if not focus:
        return None
    break_ends = (datetime.fromisoformat(focus["started"])
                  + timedelta(minutes=focus["minutes"] + WRAP_UP_MINUTES + FOCUS_BREAK_MINUTES))
    rang = focus.setdefault("rang", [])
    if "break-over" in rang or now - break_ends > timedelta(seconds=BREAK_OVER_SECONDS):
        return None
    rang.append("break-over")
    return "break-over"


def claim_countdown(state, now):
    """Whether the session asking is the one that counts down the end of
    wrap-up out loud: the first to ask once it's close, and only that one."""
    # Nor on a forced break, as with the sounds above.
    if out_ends(state, now):
        return False
    phase, ends = focus_phase(state, now)
    if phase != "wrap-up" or ends - now > timedelta(seconds=COUNTDOWN_CLAIM_SECONDS):
        return False
    rang = state["focus"].setdefault("rang", [])
    if "countdown" in rang:
        return False
    rang.append("countdown")
    return True


def claim_calendar(state, now, session_id):
    """Whether the Claude asking is the one that updates the focus session's
    calendar event with what got worked on: the first one she can answer in
    (it gives its id) to ask once wrap-up is over, forced break or not."""
    focus = state.get("focus")
    if not session_id or not focus or focus_phase(state, now)[0] in ("working", "wrap-up"):
        return False
    rang = focus.setdefault("rang", [])
    if "calendar" in rang:
        return False
    rang.append("calendar")
    return True


def session_work():
    """`bod.py worked-on`. PRs merged during wrap-up count too."""
    with locked():
        state = load_state()
    session = state and state.get("focus")
    if not session:
        return None
    started = datetime.fromisoformat(session["started"])
    ends = started + timedelta(minutes=session["minutes"])
    return {
        "goal": session["goal"],
        "started": int(started.timestamp() * 1000),
        "ends": int(ends.timestamp() * 1000),
        "prompts": [entry["text"] for entry in session.get("log") or []],
        "prs": worked_on(started, ends + timedelta(minutes=WRAP_UP_MINUTES)),
    }


def focus(args):
    if not has_focus(load_settings()):
        print(FOCUS_OFF)
        return
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
        finished = state.get("focus")
        said = start_focus(state, now, args)
        # The session before this one goes into the history once a new one starts.
        if finished and state.get("focus") is not finished:
            keep_in_history(finished)
        save_state(state)
    print(said)


def hush_music(state, now):
    """`/bod hush`: no wrap-up or break music for the focus session that's
    running. It's kept on the session itself, so the next one plays it again."""
    phase, _ = focus_phase(state, now)
    if phase == "none":
        return "No music to hush: no focus session is running."
    state["focus"] = {**state["focus"], "hushed": True}
    return "🤫 No music this session, through its wrap-up and break. The next one plays it again."


def hush():
    if load_settings()["sounds"] == "off":
        print("No music to hush: focus session sounds are off.")
        return
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
        said = hush_music(state, now)
        save_state(state)
    print(said)


def focus_check(args):
    """Prints why a session wouldn't start, or nothing. Tries it on state that's never saved."""
    if not has_focus(load_settings()):
        print(FOCUS_OFF)
        return
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
    before = state.get("focus")
    said = start_focus(state, now, args)
    if state.get("focus") is before:
        print(said)


def keep_in_history(session):
    """Adds a finished focus session (its goal, its prompts, what she recalled) to the history file."""
    kept = {key: session.get(key) for key in ("started", "minutes", "goal", "log", "recall")}
    with open(HISTORY_PATH, "a") as fh:
        fh.write(json.dumps(kept) + "\n")


def history():
    """Every focus session in the history file, oldest first. A line that can't be read is skipped."""
    try:
        with open(HISTORY_PATH) as fh:
            lines = fh.readlines()
    except OSError:
        return []
    sessions = []
    for line in lines:
        with contextlib.suppress(ValueError):
            sessions.append(json.loads(line))
    return sessions


def note_prompt(state, now, text, session_id=None):
    """Adds a prompt she sent to the running focus session's log, and keeps
    which Claude (`session_id`) it was sent in. Only while it's running or
    wrapping up; a long prompt is cut short."""
    phase, _ = focus_phase(state, now)
    if phase not in ("working", "wrap-up"):
        return
    state["focus"]["last_session"] = session_id
    text = " ".join(text.split())
    if not text:
        return
    if len(text) > LOG_PROMPT_CHARS:
        text = text[:LOG_PROMPT_CHARS - 1] + "…"
    log = state["focus"].setdefault("log", [])
    if len(log) < LOG_MAX_PROMPTS:
        log.append({"at": now.isoformat(), "text": text})


def session_summary(session):
    """One focus session, for her to read: when, the goal, then every prompt she sent."""
    started = datetime.fromisoformat(session["started"])
    lines = [f"🎯 {time_of_day(started)}, {session['minutes']} min: {session['goal']}"]
    log = session.get("log") or []
    lines += [f"  - {entry['text']}" for entry in log] or ["  (no prompts logged)"]
    if session.get("recall"):
        lines.append(f"  You remembered: {session['recall']}")
    return "\n".join(lines)


def recall(state, args):
    """`/bod recall <what she remembers>`: keeps her own words on the current
    or last session, then shows what it actually worked on to compare."""
    session = state.get("focus")
    if not session:
        return f"No focus session to look back on yet. Start one: {FOCUS_HOW}."
    words = " ".join(args).strip()
    if not words:
        return (f"What did we work on this session? Say it in your own words before looking: {RECALL_HOW}. "
                "Or /bod log to just see it.")
    session["recall"] = words
    return f"Nice, you remembered. Here's what the session actually worked on:\n{session_summary(session)}"


def todays_log(state, now):
    """`/bod log`: today's focus sessions, oldest first, the current one included."""
    sessions = [*history(), *([state["focus"]] if state.get("focus") else [])]
    todays = [s for s in sessions if datetime.fromisoformat(s["started"]).date() == now.date()]
    if not todays:
        return f"No focus sessions today yet. Start one: {FOCUS_HOW}."
    return "Today's focus sessions:\n" + "\n".join(session_summary(s) for s in todays)


def focus_record(mode, args):
    """`bod.py note` (the prompt comes on stdin), `bod.py recall <words>` and `bod.py log`."""
    now = datetime.now().astimezone()
    with locked():
        state = load_state() or fresh_state(now)
        if mode == "note":
            note_prompt(state, now, sys.stdin.read(), args[0] if args else None)
            said = None
        elif mode == "recall":
            said = recall(state, args)
        else:
            said = todays_log(state, now)
        save_state(state)
    if said:
        print(said)


def load_settings():
    try:
        with open(SETTINGS_PATH) as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        raw = {}
    return {key: raw.get(key) if raw.get(key) in choices else DEFAULT_SETTINGS[key] for key, choices in CHOICES.items()}


def save_settings(settings):
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(settings, fh)
    os.replace(tmp, SETTINGS_PATH)


def pool(level):
    """What a level picks from: its own movements (gentle, chair, taichi), exercises otherwise."""
    return POOLS.get(level, EXERCISES)


def pick(count, level="easy"):
    """`count` different exercises, at random, so sets don't keep coming up together."""
    return random.sample(pool(level), count)


def exercise(level="easy", picked=None):
    """(text, seconds to count down from or None, how many exercises): as
    many random ones as the level asks for, or the `picked` ones. Only a lone
    timed exercise counts down; a set of them counts up."""
    count, scale = LEVELS[level]
    picked = picked or pick(count, level)
    count = len(picked)
    amounts = [int(amount * scale + 0.5) for _, amount, _ in picked]
    text = ", then ".join(what.format(n) for (what, _, _), n in zip(picked, amounts))
    seconds = amounts[0] if count == 1 and picked[0][2] else None
    return text, seconds, count


def swapped(text, level="easy", count=1):
    """Another set of `count` exercises for the "swap" button, none of them
    one that's in `text`, so she never gets the jumping jacks back."""
    others = [e for e in pool(level) if e[0].split("{}")[-1].strip() not in text]
    return exercise(level, random.sample(others, count))


def move_nudge(level="easy"):
    return f"Movement break: {exercise(level)[0]}. Go, I'll wait."


def compassion(kinds):
    return COMPASSION[kinds % len(COMPASSION)]


def kind_nudge(kinds):
    return f"Be nice to yourself: {compassion(kinds)}."


def fog_fix(checks):
    return FOG_FIXES[checks % len(FOG_FIXES)]


def check_nudge(checks):
    return f"Workflow check-in: {CHECK_IN_QUESTION} Try this: {fog_fix(checks)}."


def music_nudge():
    return f"Music break: {MUSIC_TEXT}."


def switched_off(settings):
    """What the switched-off reminder says, or None while exercises and kindness are both on."""
    off = [(name, command) for kind, name, command in
           (("move", "Exercises", "/bod move on"), ("kind", "kindness nudges", "/bod kind on"))
           if not is_on(settings, kind)]
    if not off:
        return None
    if len(off) == 2:
        return "Exercises and kindness nudges are still off: /bod move on and /bod kind on bring them back"
    name, command = off[0]
    return f"{name[0].upper() + name[1:]} are still off: {command} brings them back"


def skips_today(state, now):
    skips = state["skips"]
    return skips["count"] if skips and skips["date"] == now.date().isoformat() else 0


def away(state, now):
    return now - state["last_prompt"] >= timedelta(minutes=BREAK_MINUTES)


def due(state, key, minutes, now):
    return now - state[key] >= timedelta(minutes=minutes)


def on_schedule(was_due, minutes, now):
    """Where a fixed schedule of every `minutes` stands at `now`: the last
    due time at or before it, starting from `was_due`. A kindness nudge done at
    10:16 that was due at 10:15 leaves the next one due at 10:30; one that sat
    until 10:31 skips the 10:30 slot, so two never come back to back."""
    step = timedelta(minutes=minutes)
    while was_due + step <= now:
        was_due += step
    return was_due


def kindness(state, due):
    """A kindness nudge, due at `due`, as the pending dict holds it."""
    return {"kind": "kind", "text": compassion(state["kinds"]), "seconds": None, "due": due}


def is_on(settings, kind):
    """Whether a nudge is switched on; one with no switch (the switched-off reminder) always is."""
    return kind not in SWITCH or settings[SWITCH[kind]] == "on"


def has_focus(settings):
    """Whether focus sessions are switched on."""
    return settings["focus"] == "on"


def mod_alive(state, now):
    return bool(state["mod_seen"]) and now - state["mod_seen"] < timedelta(seconds=MOD_ALIVE_SECONDS)


def prompted(state, now):
    """Record a prompt. Returns (state, nudges for Claude to pass on); there
    are only nudges to pass on when no mod is showing them itself."""
    if state is None or away(state, now):
        return fresh_state(now, state), []
    state["last_prompt"] = now
    if mod_alive(state, now):
        return state, []
    # No mod: nothing draws a nudge left on show, and it would hold up the rest.
    state["pending"] = None

    settings = load_settings()
    nudges = []
    if is_on(settings, "move") and due(state, "last_move", settings["every"], now):
        text, _, count = exercise(settings["level"])
        nudges.append(f"Movement break: {text}. Go, I'll wait.")
        state["last_move"] = now
        state["moves"] += count
    if due(state, "last_cap", CAP_CHECK_MINUTES, now):
        worked, _ = today(now)
        if over_cap(worked):
            nudges.append(stop_nudge(worked))
        state["last_cap"] = now
    if is_on(settings, "kind") and due(state, "last_kind", settings["kind"], now):
        nudges.append(kind_nudge(state["kinds"]))
        state["last_kind"] = now
        state["kinds"] += 1
    if is_on(settings, "check") and due(state, "last_check", CHECK_IN_MINUTES, now):
        nudges.append(check_nudge(state["checks"]))
        state["last_check"] = now
        state["checks"] += 1
    if is_on(settings, "music") and due(state, "last_music", MUSIC_MINUTES, now):
        nudges.append(music_nudge())
        state["last_music"] = now
    if switched_off(settings) and due(state, "last_off", OFF_REMINDER_MINUTES, now):
        nudges.append(f"{switched_off(settings)}.")
        state["last_off"] = now
    return state, nudges


def hook():
    now = datetime.now().astimezone()
    with locked():
        state, nudges = prompted(load_state(), now)
        save_state(state)
    if not nudges:
        return

    print(
        json.dumps(
            {
                "systemMessage": "\n".join(nudges),
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": (
                        "Movement and workflow nudges for the user (they asked for these, from the Claude Bod plugin). "
                        "Open your next reply with each one as a short line of its own, in these words "
                        "or close to them, then carry on with what they asked:\n" + "\n".join(nudges)
                    ),
                },
            }
        )
    )


def advance(state, now, worked_today=lambda now: today(now)[0], settings=None, asked=False):
    """Put the next nudge on show once one is due and nothing else is showing.
    On a focus session's break none goes up, and one put off with "not now"
    waits for its end, unless she `asked` for it."""
    settings = {**DEFAULT_SETTINGS, **(settings or load_settings())}
    if state["stop"] and state["stop"]["date"] != now.date().isoformat():
        state["stop"] = None
    pending = state["pending"]
    if away(state, now):
        # She walked off: an unstarted nudge is stale by the time she's back.
        if pending and not pending["started"]:
            state["pending"] = None
        return
    phase, phase_ends = focus_phase(state, now)
    on_break = phase == "break" and not asked
    if on_break and pending and pending["snoozed_until"] and now < pending["snoozed_until"] < phase_ends:
        pending["snoozed_until"] = phase_ends
    if pending or (state["quiet_until"] and now < state["quiet_until"]):
        return

    if due(state, "last_cap", CAP_CHECK_MINUTES, now):
        worked = worked_today(now)
        if over_cap(worked):
            # Not a nudge to finish: it stays up for the day, beside the others.
            state["stop"] = {"text": stop_nudge(worked), "date": now.date().isoformat()}
        state["last_cap"] = now
    if on_break:
        return
    # The check-in first: it's the rare one, and the exercise is never far behind.
    if is_on(settings, "check") and due(state, "last_check", CHECK_IN_MINUTES, now):
        pending = {"kind": "check", "text": fog_fix(state["checks"]), "seconds": None}
    elif is_on(settings, "music") and due(state, "last_music", MUSIC_MINUTES, now):
        pending = {"kind": "music", "text": MUSIC_TEXT, "seconds": None}
    elif switched_off(settings) and due(state, "last_off", OFF_REMINDER_MINUTES, now):
        pending = {"kind": "off", "text": switched_off(settings), "seconds": None}
    elif is_on(settings, "move") and due(state, "last_move", settings["every"], now):
        text, seconds, count = exercise(settings["level"])
        pending = {"kind": "move", "text": text, "seconds": seconds, "count": count}
    elif is_on(settings, "kind") and due(state, "last_kind", settings["kind"], now):
        pending = kindness(state, state["last_kind"] + timedelta(minutes=settings["kind"]))
    if pending:
        state["pending"] = {"due": None, **pending, "started": None, "snoozed_until": None, "beeped": False}


def right_now(state, now, settings=None, kind="move"):
    """`/bod now`: the next exercise on show at once, without waiting for its
    timer or touching the others; `/bod kind now` (kind="kind") does the same
    with a kindness nudge. A nudge already up stays; one put off with
    "not now" comes straight back, unless she asked for the other kind: then
    that one goes up and the put-off one is due again when its snooze ends."""
    pending = state["pending"]
    # Asking counts as being here: a tick won't drop it as stale.
    state["last_prompt"] = now
    state["quiet_until"] = None
    snoozed = pending and pending["snoozed_until"] and now < pending["snoozed_until"]
    if snoozed and pending["kind"] != kind:
        settings = {**DEFAULT_SETTINGS, **(settings or load_settings())}
        every = {"move": settings["every"], "kind": settings["kind"], "check": CHECK_IN_MINUTES,
                 "music": MUSIC_MINUTES, "off": OFF_REMINDER_MINUTES}[pending["kind"]]
        state[LAST[pending["kind"]]] = pending["snoozed_until"] - timedelta(minutes=every)
        pending = None
    if pending:
        pending["snoozed_until"] = None
        return
    if kind == "kind":
        # Asked for, so due now: the schedule runs on from here.
        state["pending"] = {**kindness(state, now), "started": None, "snoozed_until": None, "beeped": False}
        return
    settings = settings or load_settings()
    text, seconds, count = exercise(settings["level"])
    state["pending"] = {
        "kind": "move", "text": text, "seconds": seconds, "count": count, "due": None,
        "started": None, "snoozed_until": None, "beeped": False,
    }


def press(state, button, now):
    """Apply one of the mod's buttons. Returns what to tell the mod besides
    the view: how long a finished exercise took, or that it should beep."""
    pending = state["pending"]
    if not pending:
        return {}
    if button == "go":
        pending["started"] = pending["started"] or now
        pending["snoozed_until"] = None
    elif button == "swap":
        # Only an exercise not yet started; a running timer stays as it is.
        if pending["kind"] == "move" and not pending["started"]:
            text, seconds, count = swapped(pending["text"], load_settings()["level"], pending.get("count", 1))
            pending.update(text=text, seconds=seconds, count=count, beeped=False)
    elif button == "snooze":
        pending["snoozed_until"] = now + timedelta(minutes=load_settings()["snooze"])
        pending["started"] = None
        pending["beeped"] = False
        # This nudge says so when it comes back; the status line keeps the day's total.
        pending["skipped"] = pending.get("skipped", 0) + 1
        state["skips"] = {"count": skips_today(state, now) + 1, "date": now.date().isoformat()}
    elif button == "done":
        state[LAST[pending["kind"]]] = now
        if pending["kind"] == "move":
            # How many exercises she's done, the whole set counted.
            state["moves"] += pending.get("count", 1)
        elif pending["kind"] == "kind":
            # The schedule runs from when it was due, not from the done, so
            # waiting behind an exercise never pushes the next one back.
            state["last_kind"] = on_schedule(pending.get("due") or now, load_settings()["kind"], now)
            state["kinds"] += 1
        elif pending["kind"] == "check":
            state["checks"] += 1
        state["pending"] = None
        state["quiet_until"] = now + timedelta(seconds=QUIET_SECONDS)
        if pending["started"]:
            return {"took": int((now - pending["started"]).total_seconds())}
    elif button == "beep":
        is_over = (
            pending["started"]
            and pending["seconds"]
            and now - pending["started"] >= timedelta(seconds=pending["seconds"])
        )
        if is_over and not pending["beeped"]:
            pending["beeped"] = True
            return {"beep": True}
    return {}


def upcoming(state, now, settings=None):
    """When the exercise and kindness nudges will next show, each left out
    while it's switched off, or None while a nudge is on show. Nothing new
    shows during the pause after a done, and a nudge put off with "not now"
    comes back when its snooze ends, ahead of the rest, so neither can show
    before then either. Nor does anything new on a focus session's break."""
    pending = state["pending"]
    earliest = state["quiet_until"] or now
    phase, phase_ends = focus_phase(state, now)
    if phase == "break":
        earliest = max(earliest, phase_ends)
    if pending:
        snoozed = pending["snoozed_until"]
        if not (snoozed and now < snoozed):
            return None
        earliest = max(earliest, snoozed)
    settings = {**DEFAULT_SETTINGS, **(settings or load_settings())}
    every = {"move": settings["every"], "kind": settings["kind"]}
    return {
        kind: max(state[LAST[kind]] + timedelta(minutes=minutes), earliest)
        for kind, minutes in every.items() if is_on(settings, kind)
    }


def view(state, now, settings=None, worked=None, merged=None):
    """What the band shows, with times in epoch milliseconds for the mod.
    "next" is when each nudge is due; "paused" means she's been away long
    enough that nothing shows until her next prompt restarts the timers;
    "worked" is how many seconds she's worked today, when it was counted;
    "skips" is how many times she's said "not now" today;
    "merged" is today's merged PRs against the daily cap, when they were counted;
    "focus" is where the focus session stands (its phase, when that ends, its goal) and how many she's earned and not used;
    "tasks" is today's checklist and how many sessions it has left to use;
    both are None while focus sessions are off (a forced break still shows);
    "locked" is why prompts are refused: she's on a forced break, today's hours
    are past the hard cap, or no focus session is running. None while they may
    go through. A forced break stands in for the focus session, and no nudge
    shows during one."""

    def ms(when):
        return int(when.timestamp() * 1000)

    focus_on = has_focus({**DEFAULT_SETTINGS, **(settings or load_settings())})
    phase, phase_ends = focus_phase(state, now)
    goal = state["focus"]["goal"] if phase != "none" else None
    cap_lock = lock_text(worked) if worked is not None and over_cap(worked) else None
    out_until = out_ends(state, now)
    out_lock = out_text(state, out_until) if out_until else None
    paused = away(state, now)
    due_at = None if paused or out_until else upcoming(state, now, settings)
    nudge = state["pending"]
    if nudge and (out_until or (nudge["snoozed_until"] and now < nudge["snoozed_until"])):
        nudge = None
    if nudge:
        nudge = {
            "kind": nudge["kind"],
            "text": nudge["text"],
            "seconds": nudge["seconds"],
            "started": ms(nudge["started"]) if nudge["started"] else None,
            "skipped": nudge.get("skipped", 0),
        }
    return {
        "now": ms(now),
        "nudge": nudge,
        "stop": state["stop"]["text"] if state["stop"] else None,
        "next": {kind: ms(when) for kind, when in due_at.items()} if due_at is not None else None,
        "paused": paused,
        "worked": int(worked.total_seconds()) if worked is not None else None,
        "skips": skips_today(state, now),
        "merged": {"count": merged, "cap": DAILY_PR_CAP} if merged is not None else None,
        "focus": {"phase": "out", "ends": ms(out_until), "goal": state["out"]["activity"], "minutes": None,
                  "line": f"🚶 {out_lock}"} if out_until else
                 None if not focus_on else
                 {"phase": phase, "ends": ms(phase_ends) if phase_ends else None, "goal": goal,
                  "minutes": state["focus"]["minutes"] if phase != "none" else None,
                  "stretches": break_stretches(state, phase),
                  "earned": sessions_left(earned_today(state, now)),
                  "hushed": bool(phase != "none" and state["focus"].get("hushed")),
                  "song": state["focus"].get("song", 0) if phase != "none" else 0,
                  "line": focus_line(phase, phase_ends, goal)},
        "tasks": {"rows": task_rows(state, now), "left": sessions_left(earned_today(state, now))} if focus_on else None,
        "locked": out_lock or cap_lock or (focus_lock_text(phase, phase_ends) if focus_on else None),
    }


def worked_so_far(now):
    """Today's hours for the status line, or None when the transcripts can't
    be read (one deleted mid-read, say): a missing timer beats a broken tick."""
    try:
        return today(now)[0]
    except OSError:
        return None


def last_counted(state, now, button):
    """Today's hours as last counted, when they'll do instead of a new scan:
    always for a button press, and for a tick while they're under a minute old.
    None when they need counting again (none yet, or from another day)."""
    cached = state.get("worked")
    if not cached:
        return None
    at = datetime.fromisoformat(cached["at"])
    if at.date() != now.date():
        return None
    if button == "tick" and (now - at).total_seconds() >= WORKED_REFRESH_SECONDS:
        return None
    return timedelta(seconds=cached["seconds"])


def last_merged(state, now, button):
    """Today's merged PRs as last counted, when they'll do instead of asking
    GitHub again: always for a button press, and for a tick while they're
    under MERGED_REFRESH_SECONDS old. None when they need counting again."""
    cached = state.get("merged")
    if not cached:
        return None
    at = datetime.fromisoformat(cached["at"])
    if at.date() != now.date():
        return None
    if button == "tick" and (now - at).total_seconds() >= MERGED_REFRESH_SECONDS:
        return None
    return cached["count"]


def remember(key, value, now):
    """Save a fresh count under `key` without losing what other sessions saved."""
    with locked():
        latest = load_state()
        if latest is not None:
            latest[key] = {**value, "at": now.isoformat()}
            save_state(latest)


def mod(button, session_id=None):
    now = datetime.now().astimezone()
    has_sounds = load_settings()["sounds"] == "on"
    with locked():
        state = load_state() or fresh_state(now)
        said = {}
        if button == "tick":
            state["mod_seen"] = now
            advance(state, now)
            # Asked even with the sounds off, so none rings late once they're back on.
            sound = focus_sound(state, now)
            if sound and has_sounds:
                said = {"sound": sound}
            if claim_body_question(state, now, session_id):
                said["bodyQuestion"] = True
            if claim_calendar(state, now, session_id):
                said["calendar"] = True
        elif button == "countdown":
            said = {"countdown": has_sounds and claim_countdown(state, now)}
        elif button == "now":
            right_now(state, now)
        elif button == "kindnow":
            right_now(state, now, kind="kind")
        else:
            said = press(state, button, now)
        worked = last_counted(state, now, button)
        merged = last_merged(state, now, button)
        save_state(state)
    # Counted outside the lock, so a press in another session isn't kept waiting.
    if worked is None:
        worked = worked_so_far(now)
        if worked is not None:
            remember("worked", {"seconds": int(worked.total_seconds())}, now)
    if merged is None and button == "tick":
        merged = merged_today(now)
        if merged is not None:
            remember("merged", {"count": merged}, now)
    print(json.dumps({**view(state, now, worked=worked, merged=merged), "sounds": has_sounds, **said}))


def show(kind):
    now = datetime.now().astimezone()
    with locked():
        state = fresh_state(now, load_state())
        plank = kind == "plank"
        kind = "move" if plank else kind
        state[LAST[kind]] = now - timedelta(minutes=max(*EVERY_CHOICES, *KIND_CHOICES, CHECK_IN_MINUTES, MUSIC_MINUTES, OFF_REMINDER_MINUTES))
        # Shown even when it's switched off: this is for trying the band out.
        # The switched-off reminder shows as if exercises were off.
        trying = {"move": "off"} if kind == "off" else {SWITCH[kind]: "on"}
        advance(state, now, lambda now: timedelta(0), {**load_settings(), **trying}, asked=True)
        if plank:
            # A lone plank, to see the countdown.
            text, seconds, count = exercise("easy", [next(e for e in EXERCISES if "plank" in e[0])])
            state["pending"].update(text=text, seconds=seconds, count=count)
        save_state(state)
    print(json.dumps(view(state, now)))


def show_break():
    """The break as the mod draws it, up for PREVIEW_SECONDS, its line the
    one a break starting now would have. No break starts."""
    now = datetime.now().astimezone()
    print(json.dumps({
        "phase": "break",
        "ends": int((now + timedelta(seconds=PREVIEW_SECONDS)).timestamp() * 1000),
        "goal": None,
        "minutes": None,
        "line": focus_line("break", now + timedelta(minutes=FOCUS_BREAK_MINUTES), None),
        "stretches": stretches_for(now),
    }))


def per_nudge(level):
    """What each nudge asks for on `level`, in a few words."""
    if level == "gentle":
        return "one gentle movement"
    if level == "chair":
        return "one movement from your chair"
    if level == "taichi":
        return "one tai chi or qi gong movement"
    count, _ = LEVELS[level]
    return "one exercise" if count == 1 else f"{count} exercises" + (" with more reps" if level == "hard" else "")


def describe(settings):
    what = per_nudge(settings["level"])
    move = f"{what} every {settings['every']} minutes" if is_on(settings, "move") else "exercises off"
    kind = f"something kind every {settings['kind']}" if is_on(settings, "kind") else "kindness off"
    check = "" if is_on(settings, "check") else ", workflow check-in off"
    music = "" if is_on(settings, "music") else ", music break off"
    return f"Claude Bod is on {settings['level']}: {move}, {kind}{check}{music}, at most {settings['claudes']} Claudes open at once."


def info(settings):
    """Every setting, one per line: her choices first, then the ones fixed in this file."""
    what = per_nudge(settings["level"])
    focus_lines = [
        f"- Focus session sounds (voices, time warnings, music): {settings['sounds']} · /bod sounds on|off",
        (f"- Focus sessions: prompts only go through during one, then {WRAP_UP_MINUTES} minutes to wrap up "
         f"and a {FOCUS_BREAK_MINUTES} minute break · {FOCUS_HOW} · /bod focus off"),
        "- Tasks: each one you do earns a focus session of any length, until midnight · /bod tasks to check them off, remove one or clear them all · /bod did <task> · /bod undo <task>",
        (f"- Body question: after every {SESSIONS_PER_BODY_QUESTION} focus sessions without a forced break, "
         f"Bod asks if the break should be {LONGER_BREAK_MINUTES} minutes instead of {FOCUS_BREAK_MINUTES}"),
        "- Focus log: every prompt in a session is kept · /bod log for today's · /bod recall <in your own words> to test your memory first",
    ] if has_focus(settings) else ["- Focus sessions: off, so prompts go through without one · /bod focus on"]
    return "\n".join([
        "Claude Bod settings (/bod config to change them in one form):",
        f"- Level: {settings['level']} ({what} per nudge) · /bod level {'|'.join(LEVELS)}",
        (f"- Exercise every {settings['every']} minutes of work · /bod move every {'|'.join(map(str, EVERY_CHOICES))} · /bod move off"
         if is_on(settings, "move") else "- Exercises: off · /bod move on"),
        (f"- Something kind every {settings['kind']} minutes · /bod kind every {'|'.join(map(str, KIND_CHOICES))} · /bod kind off"
         if is_on(settings, "kind") else "- Kindness: off · /bod kind on"),
        f"- Claude cap: {settings['claudes']} open at once · /bod claudes {CLAUDES_CHOICES[0]}-{CLAUDES_CHOICES[-1]}",
        (f"- Workflow check-in every {CHECK_IN_MINUTES} minutes · /bod check off"
         if is_on(settings, "check") else "- Workflow check-in: off · /bod check on"),
        (f"- Music break every {MUSIC_MINUTES} minutes · /bod music off"
         if is_on(settings, "music") else "- Music break: off · /bod music on"),
        f"- Snooze: {settings['snooze']} minutes · /bod snooze {'|'.join(map(str, SNOOZE_CHOICES))}",
        f"- Away for {BREAK_MINUTES} minutes counts as a break and restarts the timers",
        f"- Daily cap: {DAILY_CAP_HOURS} hours, then prompts are refused until midnight",
        *focus_lines,
        f"- Forced break: no prompts in any Claude until it's over, unless there's an emergency · {OUT_HOW}",
        f"- Take a break after {STRETCH_LIMIT_MINUTES} minutes without one (/work-check)",
    ])


def choose(args):
    """Set the level, the minutes, the kindness minutes, the Claude cap and/or switch a nudge on or off, given as
    pairs ("level hard move every 10 kind every 30 claudes 5 check off", or just "level hard 10"); prints only what changed. Nothing is
    saved unless every pair is valid."""
    settings = load_settings()
    before = dict(settings)
    args = natural(args)
    # A bare number is the minutes: "level hard 10" means "level hard every 10".
    args = [part for i, arg in enumerate(args)
            for part in (["every", arg] if arg.isdigit() and (i == 0 or args[i - 1] not in ("every", "kind", "claudes", "snooze")) else [arg])]
    if not args or len(args) % 2:
        args = [*args, ""]
    keys = []
    for key, value in zip(args[::2], args[1::2]):
        if key == "kind" and value in SWITCH_CHOICES:
            key = SWITCH["kind"]
        if key in ("move", "kindness", "check", "music", "focus", "sounds"):
            choices = SWITCH_CHOICES
        elif key == "every":
            value = int(value) if value.isdigit() else None
            choices = EVERY_CHOICES
        elif key == "kind":
            value = int(value) if value.isdigit() else None
            choices = KIND_CHOICES
        elif key == "claudes":
            value = int(value) if value.isdigit() else None
            choices = CLAUDES_CHOICES
        elif key == "snooze":
            value = int(value) if value.isdigit() else None
            choices = SNOOZE_CHOICES
        elif key == "level":
            choices = tuple(LEVELS)
        else:
            print(f"Use: level {'|'.join(LEVELS)}, move every 5|10|15, kind every 5|10|15|30|45, claudes 1-10, "
                  "snooze 2|5|10|15, move on|off, kind on|off, check on|off, music on|off, focus on|off, sounds on|off.")
            sys.exit(1)
        if value not in choices:
            pick = (f"Pick a number from {choices[0]} to {choices[-1]}." if isinstance(choices, range)
                    else f"Pick one of: {', '.join(str(c) for c in choices)}.")
            print(f"{pick} It's {settings[key]} now.")
            sys.exit(1)
        settings[key] = value
        keys.append(key)
    switch_on_by_minutes(settings, keys)
    save_settings(settings)
    drop_switched_off(settings)
    if not has_focus(settings):
        end_focus()
    print(" ".join(confirm(key, settings, before) for key in dict.fromkeys(keys)))


# Setting how often a nudge comes means she wants it: its minutes switch it on.
SWITCHED_ON_BY = {"every": "move", "kind": "kindness"}


def switch_on_by_minutes(settings, keys):
    """Switches exercises or kindness on when she set their minutes, unless the
    same call also switched that one off on purpose ("move off every 10")."""
    for minutes_key, switch in SWITCHED_ON_BY.items():
        if minutes_key in keys and switch not in keys:
            settings[switch] = "on"


def natural(args):
    """The words she'd say, as the pairs choose() takes: "move every 10" and
    "move 10" are "every 10", "kind every 30" is "kind 30"."""
    out = []
    i = 0
    while i < len(args):
        word = args[i]
        after = args[i + 1] if i + 1 < len(args) else ""
        if word in ("move", "kind") and after == "every":
            out.append("every" if word == "move" else "kind")
            i += 2
        elif word == "move" and after.isdigit():
            out.append("every")
            i += 1
        else:
            out.append(word)
            i += 1
    return out


def drop_switched_off(settings):
    """A nudge on show whose kind was just switched off goes, unless she's already doing it,
    and so does the switched-off reminder once nothing it names is off."""
    with locked():
        state = load_state()
        pending = state and state["pending"]
        if pending and pending["kind"] == "off":
            stale = switched_off(settings) is None
        else:
            stale = pending and not pending["started"] and not is_on(settings, pending["kind"])
        if stale:
            state["pending"] = None
            save_state(state)


def end_focus():
    """Ends the focus session, or its break, when sessions are switched off. It's kept in the history."""
    with locked():
        state = load_state()
        if state and state.get("focus"):
            keep_in_history(state["focus"])
            state["focus"] = None
            save_state(state)


def confirm(key, settings, before):
    """One line saying what a setting is now (and, for the Claude cap, what it was)."""
    if key == "level":
        what = per_nudge(settings["level"])
        return f"Your level is now {settings['level']}: {what} per nudge."
    if key == "every":
        back = " They're back on." if before["move"] == "off" and is_on(settings, "move") else ""
        return f"Your exercises are now every {settings['every']} minutes.{back}"
    if key == "kind":
        back = " Kindness nudges are back on." if before["kindness"] == "off" and is_on(settings, "kind") else ""
        return f"Something kind is now every {settings['kind']} minutes.{back}"
    if key == "move":
        return f"Exercises are on, every {settings['every']} minutes." if is_on(settings, "move") else "Exercises are off."
    if key == "kindness":
        return (f"Kindness nudges are on, every {settings['kind']} minutes." if is_on(settings, "kind")
                else "Kindness nudges are off.")
    if key == "check":
        return (f"The workflow check-in is on, every {CHECK_IN_MINUTES} minutes." if is_on(settings, "check")
                else "The workflow check-in is off.")
    if key == "music":
        return (f"The music break is on, every {MUSIC_MINUTES} minutes." if is_on(settings, "music")
                else "The music break is off.")
    if key == "focus":
        return ("Focus sessions are on: prompts only go through during one. /bod tasks to earn one." if has_focus(settings)
                else "Focus sessions are off: prompts go through without one.")
    if key == "sounds":
        return f"Focus session sounds are {settings['sounds']}: the voices, time warnings and music."
    if key == "snooze":
        return f"Not now puts a nudge off for {settings['snooze']} minutes."
    if settings["claudes"] == before["claudes"]:
        return f"Your Claude cap is still {settings['claudes']}."
    return f"Your Claude cap is now {settings['claudes']} (was {before['claudes']})."


def status():
    now = datetime.now().astimezone()
    worked, stretch_start = today(now)
    print(f"Worked today: {fmt(worked)} (cap {DAILY_CAP_HOURS}h)")
    print(describe(load_settings()))
    if stretch_start:
        print(f"Current stretch: {fmt(now - stretch_start)} without a {BREAK_MINUTES} minute break")
    else:
        print(f"Current stretch: none (no activity in the last {BREAK_MINUTES} minutes)")
    state = load_state()
    if state:
        print(f"Last movement nudge: {fmt(now - state['last_move'])} ago")
        print(f"Last compassion nudge: {fmt(now - state['last_kind'])} ago")
        print(f"Last workflow check-in: {fmt(now - state['last_check'])} ago")
        print(f"Last music break: {fmt(now - state['last_music'])} ago")

    if over_cap(worked):
        print("Verdict: STOP for the day, over the cap")
    elif stretch_start and now - stretch_start >= timedelta(minutes=STRETCH_LIMIT_MINUTES):
        print("Verdict: BREAK now, the stretch is too long")
    else:
        left = timedelta(hours=DAILY_CAP_HOURS) - worked
        print(f"Verdict: OK, about {fmt(left)} left today")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "status"
    if mode == "hook":
        # A nudge is never worth blocking a prompt over.
        try:
            hook()
        except Exception:
            pass
    elif mode in ("tick", "now", "kindnow", "go", "swap", "done", "snooze", "beep", "countdown") and not (mode == "snooze" and sys.argv[2:]):
        mod(mode, sys.argv[2] if mode == "tick" and sys.argv[2:] else None)
    elif mode in ("level", "every", "kind", "claudes", "snooze", "move", "check", "music", "sounds"):
        choose(sys.argv[1:])
    elif mode == "focus" and sys.argv[2:] in (["on"], ["off"]):
        choose(sys.argv[1:])
    elif mode == "focus":
        focus(sys.argv[2:])
    elif mode in ("tasks", "did", "undo"):
        task_command(mode, sys.argv[2:])
    elif mode in ("out", "longer"):
        out(mode, sys.argv[2:])
    elif mode == "focus-check":
        focus_check(sys.argv[2:])
    elif mode == "hush":
        hush()
    elif mode in ("note", "recall", "log"):
        focus_record(mode, sys.argv[2:])
    elif mode == "worked-on":
        print(json.dumps(session_work()))
    elif mode == "settings":
        print(describe(load_settings()))
    elif mode == "choices":
        print(json.dumps({"settings": load_settings(),
                          "choices": {key: list(choices) for key, choices in CHOICES.items()}}))
    elif mode == "info":
        print(info(load_settings()))
    elif mode == "show" and sys.argv[2:] == ["break"]:
        show_break()
    elif mode == "show" and sys.argv[2:] and sys.argv[2] in (*LAST, "plank"):
        show(sys.argv[2])
    else:
        status()
