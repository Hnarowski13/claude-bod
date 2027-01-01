"""Tests for bod.py. Run: python3 -m unittest discover scripts"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# Never her real choices: each test starts from the defaults (easy, every 5).
SETTINGS_DIR = tempfile.mkdtemp()
os.environ["BOD_SETTINGS"] = os.path.join(SETTINGS_DIR, "settings.json")
import bod  # noqa: E402
import merged  # noqa: E402


def setUpModule():
    # Nudges pick at random; these tests see the list in order instead.
    patch = mock.patch.object(bod, "pick", lambda count, level="easy": bod.pool(level)[:count])
    patch.start()
    unittest.addModuleCleanup(patch.stop)


PICK = bod.pick  # the real one, before setUpModule swaps it
NOW = datetime(2026, 10, 13, 10, 0).astimezone()
NOT_OVER = lambda now: timedelta(hours=1)  # noqa: E731
OVER = lambda now: timedelta(hours=9)  # noqa: E731


def minutes(n):
    return timedelta(minutes=n)


def working(now=NOW, **ago):
    """A state where she just prompted; `move=11` puts last_move 11 minutes back."""
    state = bod.fresh_state(now)
    for name, n in ago.items():
        state[f"last_{name}"] = now - minutes(n)
    return state


class Advance(unittest.TestCase):
    def test_nothing_is_due_right_after_a_break(self):
        state = working()
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])

    def test_an_exercise_goes_on_show_after_ten_minutes(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "move")
        self.assertEqual(state["pending"]["text"], "5 push ups")
        self.assertIsNone(state["pending"]["started"])

    def test_the_plank_counts_down(self):
        state = working(move=11)
        plank = [e for e in bod.EXERCISES if "plank" in e[0]]
        with mock.patch.object(bod, "pick", lambda count, level="easy": plank):
            bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["seconds"], 20)

    def test_one_nudge_at_a_time(self):
        state = working(move=50, cap=50, kind=50)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "move")
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "move")

    def test_nothing_new_while_she_is_away(self):
        state = working(move=50, prompt=25)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])

    def test_an_unstarted_nudge_is_dropped_once_she_walks_off(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER)
        bod.advance(state, NOW + minutes(bod.BREAK_MINUTES), NOT_OVER)
        self.assertIsNone(state["pending"])

    def test_there_is_no_standing_desk_nudge_any_more(self):
        state = working(cap=31)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])
        self.assertIsNone(state["stop"])
        self.assertEqual(state["last_cap"], NOW)

    def test_over_the_cap_a_stop_line_stays_up_for_the_day(self):
        state = working(cap=31)
        bod.advance(state, NOW, OVER)
        self.assertIsNone(state["pending"])
        self.assertIn("Stop for the day", state["stop"]["text"])
        self.assertIn("Stop for the day", bod.view(state, NOW)["stop"])

        state["last_prompt"] = NOW + timedelta(days=1)
        bod.advance(state, NOW + timedelta(days=1), NOT_OVER)
        self.assertIsNone(state["stop"])


class OldState(unittest.TestCase):
    def test_a_state_file_from_when_there_was_a_standing_nudge_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            when = (NOW - minutes(10)).isoformat()
            with open(path, "w") as fh:
                json.dump({
                    "last_prompt": when, "last_move": when, "last_stand": when, "last_kind": when,
                    "moves": 3, "kinds": 1,
                    "pending": {"kind": "stand", "text": "x", "seconds": None, "started": None, "snoozed_until": None},
                }, fh)
            old, bod.STATE_PATH = bod.STATE_PATH, path
            try:
                state = bod.load_state()
            finally:
                bod.STATE_PATH = old
        self.assertEqual(state["last_cap"], NOW - minutes(10))
        self.assertEqual(state["moves"], 3)
        self.assertIsNone(state["pending"])


class Press(unittest.TestCase):
    def shown(self, **ago):
        state = working(**ago)
        bod.advance(state, NOW, NOT_OVER)
        return state

    def test_go_starts_the_timer_and_done_reports_how_long_it_took(self):
        state = self.shown(move=11)
        bod.press(state, "go", NOW)
        self.assertEqual(bod.view(state, NOW)["nudge"]["started"], int(NOW.timestamp() * 1000))

        said = bod.press(state, "done", NOW + timedelta(seconds=41))
        self.assertEqual(said, {"took": 41})
        self.assertIsNone(state["pending"])
        self.assertEqual(state["moves"], 1)
        self.assertEqual(state["last_move"], NOW + timedelta(seconds=41))

    def test_after_done_the_band_stays_empty_for_a_minute(self):
        state = self.shown(move=11, kind=46)
        bod.press(state, "done", NOW)
        bod.advance(state, NOW + timedelta(seconds=30), NOT_OVER)
        self.assertIsNone(state["pending"])
        bod.advance(state, NOW + timedelta(seconds=61), NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "kind")

    def test_done_on_a_kindness_nudge_has_no_time_to_report(self):
        state = self.shown(kind=46)
        self.assertEqual(bod.press(state, "done", NOW), {})
        self.assertEqual(state["kinds"], 1)

    def test_kindness_keeps_its_schedule_however_long_it_sat_on_show(self):
        # Due at 10:00 (last one 15 minutes back), done at 10:04: the next
        # one is due at 10:15, not 10:19.
        state = self.shown(kind=15)
        self.assertEqual(state["pending"]["due"], NOW)
        bod.press(state, "done", NOW + minutes(4))
        self.assertEqual(state["last_kind"], NOW)
        kind_only = {"move": "off", "check": "off"}
        bod.advance(state, NOW + minutes(14), NOT_OVER, kind_only)
        self.assertIsNone(state["pending"])
        bod.advance(state, NOW + minutes(15), NOT_OVER, kind_only)
        self.assertEqual(state["pending"]["kind"], "kind")
        self.assertEqual(state["pending"]["due"], NOW + minutes(15))

    def test_kindness_that_waited_behind_an_exercise_is_still_due_on_the_dot(self):
        # Both due at 10:00; the exercise goes first and takes a minute, then
        # the quiet minute, so kindness shows at 10:02 and is done at 10:03.
        state = self.shown(move=5, kind=15)
        self.assertEqual(state["pending"]["kind"], "move")
        bod.press(state, "done", NOW + minutes(1))
        bod.advance(state, NOW + minutes(2), NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "kind")
        bod.press(state, "done", NOW + minutes(3))
        self.assertEqual(state["last_kind"], NOW)

    def test_kindness_done_past_the_next_slot_skips_it_rather_than_coming_straight_back(self):
        state = self.shown(kind=15)
        bod.press(state, "snooze", NOW)
        bod.press(state, "snooze", NOW + minutes(5))
        bod.press(state, "snooze", NOW + minutes(10))
        bod.press(state, "done", NOW + minutes(16))
        # Due at 10:00, done at 10:16: the 10:15 slot has gone by, so 10:30 is next.
        self.assertEqual(state["last_kind"], NOW + minutes(15))

    def test_a_kindness_nudge_from_before_due_was_kept_restarts_from_the_done(self):
        state = self.shown(kind=46)
        del state["pending"]["due"]
        bod.press(state, "done", NOW + minutes(1))
        self.assertEqual(state["last_kind"], NOW + minutes(1))

    def test_not_now_hides_the_nudge_for_five_minutes_then_brings_the_same_one_back(self):
        state = self.shown(move=11)
        bod.press(state, "snooze", NOW)
        self.assertIsNone(bod.view(state, NOW + minutes(4))["nudge"])
        self.assertEqual(bod.view(state, NOW + minutes(5))["nudge"]["text"], "5 push ups")
        self.assertEqual(state["moves"], 0)

    def test_swap_trades_the_exercise_for_one_not_already_on_show(self):
        state = self.shown(move=11)
        with mock.patch.object(bod.random, "sample", lambda pool, count: pool[:count]):
            bod.press(state, "swap", NOW)
        self.assertEqual(state["pending"]["text"], "10 jumping jacks")
        self.assertEqual(state["pending"]["count"], 1)
        self.assertIsNone(state["pending"]["started"])
        self.assertEqual(state["moves"], 0)

    def test_swap_never_brings_back_an_exercise_from_the_set(self):
        text = "10 jumping jacks, then a 20 second plank"
        for _ in range(50):
            swapped, _, count = bod.swapped(text, "medium", 2)
            self.assertEqual(count, 2)
            self.assertNotIn("jumping jacks", swapped)
            self.assertNotIn("plank", swapped)

    def test_swap_leaves_a_started_exercise_alone(self):
        state = self.shown(move=11)
        bod.press(state, "go", NOW)
        bod.press(state, "swap", NOW)
        self.assertEqual(state["pending"]["text"], "5 push ups")

    def test_only_the_first_session_to_ask_gets_to_beep(self):
        state = self.shown(move=11)
        state["pending"]["seconds"] = 20
        bod.press(state, "go", NOW)
        self.assertEqual(bod.press(state, "beep", NOW + timedelta(seconds=5)), {})
        self.assertEqual(bod.press(state, "beep", NOW + timedelta(seconds=20)), {"beep": True})
        self.assertEqual(bod.press(state, "beep", NOW + timedelta(seconds=21)), {})

    def test_a_button_with_nothing_on_show_does_nothing(self):
        state = working()
        self.assertEqual(bod.press(state, "done", NOW), {})


class Skips(unittest.TestCase):
    def test_not_now_counts_on_the_nudge_and_in_the_days_total(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(bod.view(state, NOW)["nudge"]["skipped"], 0)
        bod.press(state, "snooze", NOW)
        bod.press(state, "snooze", NOW + minutes(5))
        back = bod.view(state, NOW + minutes(10))
        self.assertEqual(back["nudge"]["skipped"], 2)
        self.assertEqual(back["skips"], 2)

    def test_a_new_nudge_starts_with_no_skips_but_the_day_keeps_counting(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER)
        bod.press(state, "snooze", NOW)
        bod.press(state, "done", NOW + minutes(5))
        state["last_move"] = NOW - minutes(10)
        bod.advance(state, NOW + minutes(7), NOT_OVER)
        shown = bod.view(state, NOW + minutes(7))
        self.assertEqual(shown["nudge"]["skipped"], 0)
        self.assertEqual(shown["skips"], 1)

    def test_the_count_starts_over_the_next_day_and_survives_a_break(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER)
        bod.press(state, "snooze", NOW)
        state = bod.fresh_state(NOW + minutes(30), state)
        self.assertEqual(bod.view(state, NOW + minutes(30))["skips"], 1)
        self.assertEqual(bod.view(state, NOW + timedelta(days=1))["skips"], 0)


class Upcoming(unittest.TestCase):
    EVERY_5 = {"level": "easy", "every": 5, "kind": 15}

    def next_in(self, state, now=NOW):
        """{kind: seconds until it's due} from what the mod is sent."""
        shown = bod.view(state, now, self.EVERY_5)
        if shown["next"] is None:
            return None
        return {kind: (ms - int(now.timestamp() * 1000)) // 1000 for kind, ms in shown["next"].items()}

    def test_counts_down_to_the_exercise_and_the_kindness_nudge(self):
        state = working(move=2, kind=5)
        self.assertEqual(self.next_in(state), {"move": 180, "kind": 600})

    def test_leaves_out_whichever_is_switched_off(self):
        state = working(move=2, kind=5)
        self.assertEqual(bod.upcoming(state, NOW, {**self.EVERY_5, "kindness": "off"}).keys(), {"move"})
        self.assertEqual(bod.upcoming(state, NOW, {**self.EVERY_5, "move": "off"}).keys(), {"kind"})

    def test_kindness_overdue_behind_an_exercise_counts_down_to_the_quiet_minute(self):
        state = working(move=5, kind=20)
        bod.advance(state, NOW, NOT_OVER, self.EVERY_5)
        self.assertEqual(state["pending"]["kind"], "move")
        bod.press(state, "done", NOW)
        self.assertEqual(self.next_in(state), {"move": 300, "kind": bod.QUIET_SECONDS})

    def test_hits_zero_the_moment_the_nudge_goes_on_show(self):
        state = working(move=2, kind=5)
        due = NOW + minutes(3)
        self.assertEqual(self.next_in(state, due), {"move": 0, "kind": 420})
        bod.advance(state, due, NOT_OVER, self.EVERY_5)
        self.assertEqual(state["pending"]["kind"], "move")

    def test_nothing_to_count_while_a_nudge_is_on_show(self):
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, self.EVERY_5)
        self.assertIsNone(self.next_in(state))

    def test_not_now_counts_down_to_the_same_nudge_coming_back(self):
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, self.EVERY_5)
        bod.press(state, "snooze", NOW)
        self.assertEqual(self.next_in(state)["move"], bod.DEFAULT_SETTINGS["snooze"] * 60)

    def test_not_now_on_kindness_keeps_the_exercise_countdown(self):
        state = working(move=2, kind=46)
        bod.advance(state, NOW, NOT_OVER, self.EVERY_5)
        self.assertEqual(state["pending"]["kind"], "kind")
        bod.press(state, "snooze", NOW)
        # The exercise waits for the kindness nudge to come back and be done.
        self.assertEqual(self.next_in(state), {"move": bod.DEFAULT_SETTINGS["snooze"] * 60, "kind": bod.DEFAULT_SETTINGS["snooze"] * 60})
        later = NOW + minutes(4)
        self.assertEqual(self.next_in(state, later), {"move": 60, "kind": 60})

    def test_after_done_nothing_is_due_before_the_quiet_minute_ends(self):
        state = working(move=4.5, kind=46)
        bod.advance(state, NOW, NOT_OVER, self.EVERY_5)
        bod.press(state, "done", NOW)
        self.assertEqual(self.next_in(state)["move"], bod.QUIET_SECONDS)

    def test_away_long_enough_it_says_paused_instead(self):
        state = working(move=2, prompt=bod.BREAK_MINUTES)
        shown = bod.view(state, NOW, self.EVERY_5)
        self.assertTrue(shown["paused"])
        self.assertIsNone(shown["next"])


class RightNow(unittest.TestCase):
    EASY = {"level": "easy", "every": 5, "kind": 15}

    def test_the_next_exercise_goes_up_without_waiting(self):
        state = working(move=1, kind=10)
        bod.right_now(state, NOW, self.EASY)
        self.assertEqual(state["pending"]["kind"], "move")
        self.assertEqual(state["pending"]["text"], "5 push ups")
        # The other timers carry on as they were.
        self.assertEqual(state["last_kind"], NOW - minutes(10))

    def test_done_restarts_the_exercise_timer_and_counts_the_exercise(self):
        state = working(move=1)
        bod.right_now(state, NOW, self.EASY)
        bod.press(state, "done", NOW + minutes(1))
        self.assertEqual(state["last_move"], NOW + minutes(1))
        self.assertEqual(state["moves"], 1)

    def test_a_nudge_already_up_stays(self):
        state = working(kind=46)
        bod.advance(state, NOW, NOT_OVER, self.EASY)
        bod.right_now(state, NOW, self.EASY)
        self.assertEqual(state["pending"]["kind"], "kind")

    def test_a_nudge_put_off_comes_straight_back(self):
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, self.EASY)
        bod.press(state, "snooze", NOW)
        bod.right_now(state, NOW + minutes(1), self.EASY)
        self.assertEqual(bod.view(state, NOW + minutes(1), self.EASY)["nudge"]["text"], "5 push ups")

    def test_it_shows_even_after_she_was_away_or_just_pressed_done(self):
        state = working(move=1, prompt=bod.BREAK_MINUTES + 5)
        state["quiet_until"] = NOW + minutes(1)
        bod.right_now(state, NOW, self.EASY)
        bod.advance(state, NOW, NOT_OVER, self.EASY)
        self.assertEqual(bod.view(state, NOW, self.EASY)["nudge"]["kind"], "move")

    def test_kind_now_puts_a_kindness_nudge_up_and_leaves_the_exercise_timer(self):
        state = working(move=1, kind=1)
        bod.right_now(state, NOW, self.EASY, kind="kind")
        self.assertEqual(state["pending"]["kind"], "kind")
        self.assertEqual(state["last_move"], NOW - minutes(1))
        bod.press(state, "done", NOW + minutes(1))
        # The schedule runs on from when she asked, not from the done.
        self.assertEqual(state["last_kind"], NOW)
        self.assertEqual(state["kinds"], 1)


    def test_kind_now_with_an_exercise_put_off_shows_kindness_and_the_exercise_comes_back_on_time(self):
        state = working(move=6, kind=1)
        bod.advance(state, NOW, NOT_OVER, self.EASY)
        bod.press(state, "snooze", NOW)
        snoozed_until = state["pending"]["snoozed_until"]
        bod.right_now(state, NOW + minutes(1), self.EASY, kind="kind")
        self.assertEqual(state["pending"]["kind"], "kind")
        bod.press(state, "done", NOW + minutes(2))
        state["quiet_until"] = None
        bod.advance(state, snoozed_until - minutes(1), NOT_OVER, self.EASY)
        self.assertIsNone(state["pending"])
        bod.advance(state, snoozed_until, NOT_OVER, self.EASY)
        self.assertEqual(state["pending"]["kind"], "move")

class Prompted(unittest.TestCase):
    def test_with_the_mod_running_claude_is_handed_nothing(self):
        state = working(move=50, cap=50, kind=50, prompt=1)
        state["mod_seen"] = NOW - timedelta(seconds=5)
        state, nudges = bod.prompted(state, NOW)
        self.assertEqual(nudges, [])
        self.assertEqual(state["last_prompt"], NOW)
        self.assertEqual(state["moves"], 0)

    def test_without_the_mod_claude_still_passes_the_nudges_on(self):
        state = working(move=11, prompt=1)
        state["mod_seen"] = NOW - minutes(30)
        state["pending"] = {"kind": "move", "text": "x", "seconds": None, "started": None, "snoozed_until": None}
        state, nudges = bod.prompted(state, NOW)
        self.assertEqual(nudges, ["Movement break: 5 push ups. Go, I'll wait."])
        self.assertIsNone(state["pending"])

    def test_coming_back_from_a_break_restarts_every_timer(self):
        state = working(move=50, prompt=25)
        state["moves"] = 2
        state, nudges = bod.prompted(state, NOW)
        self.assertEqual(nudges, [])
        self.assertEqual(state["last_move"], NOW)
        self.assertEqual(state["moves"], 2)


class Levels(unittest.TestCase):
    def setUp(self):
        if os.path.exists(bod.SETTINGS_PATH):
            os.remove(bod.SETTINGS_PATH)

    def test_the_exercise_nudge_comes_every_five_minutes_by_default(self):
        state = working(move=4)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])
        state = working(move=5)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "move")

    def test_gentle_asks_for_one_soft_movement_not_an_exercise(self):
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, {"level": "gentle", "every": 5, "kind": 15})
        self.assertEqual(state["pending"]["text"], "3 slow neck rolls each way")
        self.assertEqual(state["pending"]["count"], 1)
        self.assertEqual(bod.per_nudge("gentle"), "one gentle movement")

    def test_chair_asks_for_one_movement_from_the_chair_and_its_swap_stays_seated(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER, {"level": "chair", "every": 5, "kind": 15})
        self.assertEqual(state["pending"]["text"], "5 seated cat-cows, hands on your knees")
        self.assertEqual(bod.per_nudge("chair"), "one movement from your chair")
        text, _, _ = bod.swapped(state["pending"]["text"], "chair")
        self.assertNotIn("cat-cows", text)
        self.assertTrue(any(what.split("{}")[-1].strip() in text for what, _, _ in bod.CHAIR))

    def test_taichi_asks_for_one_tai_chi_movement_and_its_swap_stays_tai_chi(self):
        state = working(move=11)
        bod.advance(state, NOW, NOT_OVER, {"level": "taichi", "every": 5, "kind": 15})
        self.assertEqual(state["pending"]["text"], "6 slow cloud hands, side to side")
        self.assertEqual(bod.per_nudge("taichi"), "one tai chi or qi gong movement")
        text, _, _ = bod.swapped(state["pending"]["text"], "taichi")
        self.assertNotIn("cloud hands", text)
        self.assertTrue(any(what.split("{}")[-1].strip() in text for what, _, _ in bod.TAI_CHI))

    def test_gentle_never_picks_an_exercise_and_its_swap_stays_gentle(self):
        exercises = {what for what, _, _ in bod.EXERCISES}
        for _ in range(50):
            self.assertNotIn(bod.random.choice(bod.pool("gentle"))[0], exercises)
            text, _, _ = bod.swapped("3 slow neck rolls each way", "gentle")
            self.assertTrue(any(what.split("{}")[-1].strip() in text for what, _, _ in bod.GENTLE))
            self.assertNotIn("neck rolls", text)

    def test_gentle_can_say_do_whatever_feels_natural_with_nothing_to_count(self):
        natural = [e for e in bod.GENTLE if e[0] == "do whatever feels natural"]
        self.assertEqual(bod.exercise("gentle", natural), ("do whatever feels natural", None, 1))
        for _ in range(50):
            self.assertNotEqual(bod.swapped("do whatever feels natural", "gentle")[0], "do whatever feels natural")

    def test_every_ten_waits_ten_minutes(self):
        settings = {"level": "easy", "every": 10, "kind": 15}
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, settings)
        self.assertIsNone(state["pending"])

    def test_kindness_comes_on_its_own_chosen_interval(self):
        state = working(kind=16)
        bod.advance(state, NOW, NOT_OVER, {"level": "easy", "every": 5, "kind": 30})
        self.assertIsNone(state["pending"])
        bod.advance(state, NOW, NOT_OVER, {"level": "easy", "every": 5, "kind": 15})
        self.assertEqual(state["pending"]["kind"], "kind")

    def test_easy_is_one_exercise(self):
        self.assertEqual(bod.exercise("easy"), ("5 push ups", None, 1))

    def test_medium_is_two_exercises(self):
        self.assertEqual(bod.exercise("medium"), ("5 push ups, then 10 jumping jacks", None, 2))

    def test_hard_is_three_exercises_with_more_reps(self):
        text, _, count = bod.exercise("hard", bod.EXERCISES[2:5])
        self.assertEqual(text, "15 squats, then a 30 second plank, then 15 calf raises")
        self.assertEqual(count, 3)

    def test_a_lone_plank_counts_down_and_a_set_counts_up(self):
        self.assertEqual(bod.exercise("easy", bod.EXERCISES[3:4])[1], 20)
        self.assertEqual(bod.exercise("hard", bod.EXERCISES[3:6])[1], None)

    def test_each_nudge_is_a_random_set_of_different_exercises(self):
        with mock.patch.object(bod, "pick", PICK):
            sets = [tuple(bod.pick(3)) for _ in range(50)]
        for picked in sets:
            self.assertEqual(len(set(picked)), 3)
        # Not a fixed rotation: the same set doesn't keep coming back.
        self.assertGreater(len(set(sets)), 10)

    def test_done_counts_every_exercise_in_the_set(self):
        state = working(move=6)
        bod.advance(state, NOW, NOT_OVER, {"level": "hard", "move": "on", "every": 5, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})
        bod.press(state, "done", NOW)
        self.assertEqual(state["moves"], 3)

    def test_a_bad_settings_file_falls_back_to_the_defaults(self):
        with open(bod.SETTINGS_PATH, "w") as fh:
            fh.write('{"level": "extreme", "every": 7, "kind": 15}')
        self.assertEqual(bod.load_settings(), {"level": "easy", "move": "on", "every": 5, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})


class CommandLine(unittest.TestCase):
    """The state file round trip, as the mod and the hook really run it."""

    def run_bod(self, mode, path, *args):
        out = subprocess.run(
            [sys.executable, os.path.join(HERE, "bod.py"), mode, *args],
            env={**os.environ, "BOD_STATE": path, "BOD_GH": "/nonexistent/gh"},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return json.loads(out) if out else None

    def test_tick_go_done_through_the_state_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            self.assertIsNone(self.run_bod("tick", path)["nudge"])

            with open(path) as fh:
                raw = json.load(fh)
            raw["last_move"] = (datetime.now().astimezone() - minutes(11)).isoformat()
            with open(path, "w") as fh:
                json.dump(raw, fh)

            self.assertEqual(self.run_bod("tick", path)["nudge"]["kind"], "move")
            self.assertIsNotNone(self.run_bod("go", path)["nudge"]["started"])
            # The mod just ticked, so the hook leaves the nudging to it.
            self.assertIsNone(self.run_bod("hook", path))
            done = self.run_bod("done", path)
            self.assertIsNone(done["nudge"])
            self.assertIn("took", done)

    def test_show_puts_the_asked_nudge_on_the_band_at_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            self.assertEqual(self.run_bod("show", path, "plank")["nudge"]["seconds"], 20)
            self.assertEqual(self.run_bod("show", path, "kind")["nudge"]["kind"], "kind")
            self.assertEqual(self.run_bod("tick", path)["nudge"]["kind"], "kind")
            self.assertEqual(self.run_bod("show", path, "check")["nudge"]["kind"], "check")

    def test_show_break_previews_the_break_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            shown = self.run_bod("show", path, "break")
            self.assertEqual(shown["phase"], "break")
            self.assertEqual(len(shown["stretches"]), 3)
            self.assertEqual(shown["line"], "🎯 Focus session over.")
            self.assertFalse(os.path.exists(path))

    def test_level_and_every_are_kept_and_checked(self):
        run = lambda *args: subprocess.run(  # noqa: E731
            [sys.executable, os.path.join(HERE, "bod.py"), *args], capture_output=True, text=True
        )
        self.assertEqual(run("level", "gentle").stdout.strip(), "Your level is now gentle: one gentle movement per nudge.")
        self.assertEqual(run("level", "hard").stdout.strip(), "Your level is now hard: 3 exercises with more reps per nudge.")
        self.assertEqual(run("every", "15").stdout.strip(), "Your exercises are now every 15 minutes.")
        self.assertEqual(bod.load_settings(), {"level": "hard", "move": "on", "every": 15, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})
        self.assertEqual(run("settings").stdout.strip(), "Claude Bod is on hard: 3 exercises with more reps every 15 minutes, something kind every 15, at most 5 Claudes open at once.")
        both = run("level", "medium", "every", "10")
        self.assertEqual(both.stdout.strip(), "Your level is now medium: 2 exercises per nudge. Your exercises are now every 10 minutes.")
        self.assertEqual(bod.load_settings(), {"level": "medium", "move": "on", "every": 10, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})
        short = run("level", "hard", "15")
        self.assertEqual(short.stdout.strip(), "Your level is now hard: 3 exercises with more reps per nudge. Your exercises are now every 15 minutes.")
        self.assertEqual(bod.load_settings(), {"level": "hard", "move": "on", "every": 15, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})
        run("level", "medium", "every", "10")
        half_bad = run("level", "easy", "every", "7")
        self.assertEqual(half_bad.returncode, 1)
        self.assertEqual(bod.load_settings(), {"level": "medium", "move": "on", "every": 10, "kindness": "on", "kind": 15, "check": "on", "music": "on", "focus": "on", "sounds": "off", "claudes": 5, "snooze": 5})
        bad = run("every", "7")
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout.strip(), "Pick one of: 5, 10, 15. It's 10 now.")
        self.assertEqual(run("kind", "30").stdout.strip(), "Something kind is now every 30 minutes.")
        self.assertEqual(bod.load_settings()["kind"], 30)
        self.assertEqual(run("kind", "20").stdout.strip(), "Pick one of: 5, 10, 15, 30, 45. It's 30 now.")
        self.assertEqual(bod.load_settings()["kind"], 30)
        self.assertEqual(run("claudes", "3").stdout.strip(), "Your Claude cap is now 3 (was 5).")
        self.assertEqual(run("claudes", "3").stdout.strip(), "Your Claude cap is still 3.")
        self.assertEqual(bod.load_settings()["claudes"], 3)
        too_many = run("claudes", "50")
        self.assertEqual(too_many.returncode, 1)
        self.assertEqual(too_many.stdout.strip(), "Pick a number from 1 to 10. It's 3 now.")
        self.assertEqual(run("claudes", "how", "many").stdout.strip(), "Pick a number from 1 to 10. It's 3 now.")
        lines = run("info").stdout.strip().splitlines()
        self.assertEqual(lines[0], "Claude Bod settings (/bod config to change them in one form):")
        self.assertIn("- Snooze: 5 minutes · /bod snooze 2|5|10|15", lines)
        self.assertEqual(run("snooze", "10").stdout.strip(), "Not now puts a nudge off for 10 minutes.")
        self.assertEqual(run("snooze", "7").stdout.strip(), "Pick one of: 2, 5, 10, 15. It's 10 now.")
        self.assertEqual(json.loads(run("choices").stdout), {
            "settings": {"level": "medium", "move": "on", "every": 10, "kindness": "on", "kind": 30, "check": "on",
                         "music": "on", "focus": "on", "sounds": "off", "claudes": 3, "snooze": 10},
            "choices": {"level": ["gentle", "chair", "taichi", "easy", "medium", "hard"], "move": ["on", "off"], "every": [5, 10, 15],
                        "kindness": ["on", "off"], "kind": [5, 10, 15, 30, 45], "check": ["on", "off"],
                        "music": ["on", "off"], "focus": ["on", "off"], "sounds": ["on", "off"], "claudes": list(range(1, 11)), "snooze": [2, 5, 10, 15]},
        })
        self.assertIn("- Level: medium (2 exercises per nudge) · /bod level gentle|chair|taichi|easy|medium|hard", lines)
        self.assertIn("- Exercise every 10 minutes of work · /bod move every 5|10|15 · /bod move off", lines)
        self.assertIn("- Something kind every 30 minutes · /bod kind every 5|10|15|30|45 · /bod kind off", lines)
        self.assertIn("- Claude cap: 3 open at once · /bod claudes 1-10", lines)
        self.assertIn(f"- Daily cap: {bod.DAILY_CAP_HOURS} hours, then prompts are refused until midnight", lines)
        self.assertEqual(bod.load_settings()["claudes"], 3)
        os.remove(bod.SETTINGS_PATH)

    def test_a_state_file_from_before_the_mod_still_loads(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            old = datetime.now().astimezone() - minutes(1)
            with open(path, "w") as fh:
                json.dump({**{key: old.isoformat() for key in bod.TIMES}, "moves": 4, "kinds": 1}, fh)
            self.assertIsNone(self.run_bod("tick", path)["nudge"])
            with open(path) as fh:
                self.assertEqual(json.load(fh)["moves"], 4)



class CheckIn(unittest.TestCase):
    def test_a_check_in_goes_up_every_45_minutes(self):
        state = working(check=44)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])
        state = working(check=45)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "check")
        self.assertEqual(state["pending"]["text"], bod.FOG_FIXES[0])

    def test_it_goes_ahead_of_a_due_exercise(self):
        state = working(move=11, check=46)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "check")

    def test_done_restarts_it_and_the_next_one_offers_a_different_fix(self):
        state = working(check=46)
        bod.advance(state, NOW, NOT_OVER)
        bod.press(state, "done", NOW)
        self.assertEqual(state["last_check"], NOW)
        self.assertEqual(state["checks"], 1)
        later = NOW + minutes(46)
        state["last_prompt"] = later
        bod.advance(state, later, NOT_OVER)
        self.assertEqual(state["pending"]["text"], bod.FOG_FIXES[1])

    def test_without_the_mod_claude_passes_it_on(self):
        state = working(check=46, prompt=1)
        state, nudges = bod.prompted(state, NOW)
        self.assertIn(f"Workflow check-in: {bod.CHECK_IN_QUESTION} Try this: {bod.FOG_FIXES[0]}.", nudges)
        self.assertEqual(state["checks"], 1)


class MusicBreak(unittest.TestCase):
    def setUp(self):
        if os.path.exists(bod.SETTINGS_PATH):
            os.remove(bod.SETTINGS_PATH)

    def tearDown(self):
        self.setUp()

    def test_a_music_break_goes_up_every_60_minutes(self):
        state = working(music=59)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])
        state = working(music=60)
        bod.advance(state, NOW, NOT_OVER)
        self.assertEqual(state["pending"]["kind"], "music")
        self.assertEqual(state["pending"]["text"], bod.MUSIC_TEXT)

    def test_done_restarts_it(self):
        state = working(music=61)
        bod.advance(state, NOW, NOT_OVER)
        bod.press(state, "done", NOW)
        self.assertEqual(state["last_music"], NOW)
        self.assertIsNone(state["pending"])

    def test_switched_off_it_never_goes_up(self):
        state = working(music=120)
        bod.advance(state, NOW, NOT_OVER, {"music": "off"})
        self.assertIsNone(state["pending"])

    def test_without_the_mod_claude_passes_it_on(self):
        state, nudges = bod.prompted(working(music=61, prompt=1), NOW)
        self.assertIn("Music break: put on something you love.", nudges)
        self.assertEqual(state["last_music"], NOW)

    def test_a_state_file_from_before_it_starts_its_timer_from_the_last_prompt(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(bod, "STATE_PATH", os.path.join(folder, "s.json")):
            state = working()
            bod.save_state(state)
            with open(bod.STATE_PATH) as fh:
                raw = json.load(fh)
            del raw["last_music"]
            with open(bod.STATE_PATH, "w") as fh:
                json.dump(raw, fh)
            self.assertEqual(bod.load_state()["last_music"], state["last_prompt"])

    def test_on_off_said_and_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "BOD_STATE": os.path.join(folder, "state.json"), "BOD_GH": "/nonexistent/gh"}
            run = lambda *args: subprocess.run(  # noqa: E731
                [sys.executable, os.path.join(HERE, "bod.py"), *args], env=env, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(json.loads(run("show", "music"))["nudge"]["kind"], "music")
            self.assertEqual(run("music", "off"), "The music break is off.")
            self.assertIsNone(json.loads(run("tick"))["nudge"])
            self.assertEqual(run("settings"), "Claude Bod is on easy: one exercise every 5 minutes, "
                                              "something kind every 15, music break off, at most 5 Claudes open at once.")
            self.assertIn("- Music break: off · /bod music on", run("info").splitlines())
            self.assertEqual(run("music", "on"), "The music break is on, every 60 minutes.")
            self.assertIn("- Music break every 60 minutes · /bod music off", run("info").splitlines())


class FocusSounds(unittest.TestCase):
    """`/bod sounds`: off until she turns them on."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "state.json")
        self.env = {**os.environ, "BOD_STATE": self.path, "BOD_GH": "/nonexistent/gh",
                    "BOD_SETTINGS": os.path.join(folder.name, "settings.json")}

    def run_bod(self, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, "bod.py"), *args],
                              env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def wrap_up_starts(self):
        now = datetime.now().astimezone()
        with mock.patch.object(bod, "STATE_PATH", self.path):
            bod.save_state(focusing(working(now), started=now - minutes(60)))

    def test_off_by_default_with_nothing_to_say_or_count(self):
        self.wrap_up_starts()
        reply = json.loads(self.run_bod("tick"))
        self.assertEqual(reply["focus"]["phase"], "wrap-up")
        self.assertFalse(reply["sounds"])
        self.assertNotIn("sound", reply)
        self.assertFalse(json.loads(self.run_bod("countdown"))["countdown"])
        self.assertEqual(self.run_bod("hush"), "No music to hush: focus session sounds are off.")

    def test_on_they_play(self):
        self.assertEqual(self.run_bod("sounds", "on"), "Focus session sounds are on: the voices, time warnings and music.")
        self.wrap_up_starts()
        reply = json.loads(self.run_bod("tick"))
        self.assertTrue(reply["sounds"])
        self.assertEqual(reply["sound"], "wrap-up")
        self.assertIn("- Focus session sounds (voices, time warnings, music): on · /bod sounds on|off", self.run_bod("info"))

    def test_a_moment_passed_with_them_off_never_rings_late(self):
        self.wrap_up_starts()
        self.run_bod("tick")
        self.run_bod("sounds", "on")
        self.assertNotIn("sound", json.loads(self.run_bod("tick")))


class FocusOff(unittest.TestCase):
    """`/bod focus off`: no focus sessions at all."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "state.json")
        self.env = {**os.environ, "BOD_STATE": self.path, "BOD_GH": "/nonexistent/gh",
                    "BOD_SETTINGS": os.path.join(folder.name, "settings.json"),
                    "BOD_HISTORY": os.path.join(folder.name, "history.jsonl")}

    def run_bod(self, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, "bod.py"), *args],
                              env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def test_prompts_go_through_with_nothing_shown_or_earned(self):
        shown = bod.view(working(), NOW, {"focus": "off"})
        self.assertIsNone(shown["locked"])
        self.assertIsNone(shown["focus"])
        self.assertIsNone(shown["tasks"])

    def test_the_daily_cap_and_a_forced_break_still_hold(self):
        over = bod.view(working(), NOW, {"focus": "off"}, worked=timedelta(hours=8, minutes=1))
        self.assertIn("done for today", over["locked"])
        state = working()
        bod.go_out(state, NOW, ["30", "walk"])
        away = bod.view(state, NOW, {"focus": "off"})
        self.assertEqual(away["focus"]["phase"], "out")
        self.assertIsNotNone(away["locked"])

    def test_turning_it_off_ends_the_break_and_keeps_the_session_in_the_log(self):
        now = datetime.now().astimezone()
        with mock.patch.object(bod, "STATE_PATH", self.path):
            bod.save_state(focusing(working(now), started=now - minutes(66)))
        self.assertEqual(json.loads(self.run_bod("tick"))["locked"], "Focus session over.")
        self.assertEqual(self.run_bod("focus", "off"), "Focus sessions are off: prompts go through without one.")
        self.assertIsNone(json.loads(self.run_bod("tick"))["locked"])
        with open(self.env["BOD_HISTORY"]) as fh:
            self.assertEqual(json.loads(fh.read())["goal"], "fix the sorting bug")

    def test_starting_or_earning_one_says_they_are_off(self):
        self.run_bod("focus", "off")
        for args in (["focus", "30", "x"], ["focus-check", "30", "x"], ["tasks"], ["did", "walk"]):
            self.assertEqual(self.run_bod(*args), bod.FOCUS_OFF)
        self.assertIn("- Focus sessions: off, so prompts go through without one · /bod focus on", self.run_bod("info"))

    def test_back_on_prompts_need_one_again(self):
        self.run_bod("focus", "off")
        self.assertIn("Focus sessions are on", self.run_bod("focus", "on"))
        self.assertIn("No focus session running", json.loads(self.run_bod("tick"))["locked"])


class OffReminder(unittest.TestCase):
    def setUp(self):
        if os.path.exists(bod.SETTINGS_PATH):
            os.remove(bod.SETTINGS_PATH)

    def tearDown(self):
        self.setUp()

    def test_nothing_while_exercises_and_kindness_are_on(self):
        state = working(off=120)
        bod.advance(state, NOW, NOT_OVER, {"check": "off", "music": "off"})
        self.assertIsNone(state["pending"])

    def test_a_line_every_60_minutes_while_one_is_off(self):
        settings = {"move": "off", "check": "off", "music": "off"}
        state = working(off=59, kind=1)
        bod.advance(state, NOW, NOT_OVER, settings)
        self.assertIsNone(state["pending"])
        state = working(off=60, kind=1)
        bod.advance(state, NOW, NOT_OVER, settings)
        self.assertEqual(state["pending"]["kind"], "off")
        self.assertEqual(state["pending"]["text"], "Exercises are still off: /bod move on brings them back")
        bod.press(state, "done", NOW)
        self.assertEqual(state["last_off"], NOW)

    def test_it_names_whichever_are_off(self):
        self.assertEqual(bod.switched_off({**bod.DEFAULT_SETTINGS, "kindness": "off"}),
                         "Kindness nudges are still off: /bod kind on brings them back")
        self.assertEqual(bod.switched_off({**bod.DEFAULT_SETTINGS, "move": "off", "kindness": "off"}),
                         "Exercises and kindness nudges are still off: /bod move on and /bod kind on bring them back")
        self.assertIsNone(bod.switched_off(bod.DEFAULT_SETTINGS))

    def test_without_the_mod_claude_passes_it_on(self):
        bod.save_settings({**bod.DEFAULT_SETTINGS, "move": "off"})
        state, nudges = bod.prompted(working(off=61, prompt=1), NOW)
        self.assertIn("Exercises are still off: /bod move on brings them back.", nudges)
        self.assertEqual(state["last_off"], NOW)

    def test_switching_back_on_takes_the_reminder_down(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "BOD_STATE": os.path.join(folder, "state.json"), "BOD_GH": "/nonexistent/gh"}
            run = lambda *args: subprocess.run(  # noqa: E731
                [sys.executable, os.path.join(HERE, "bod.py"), *args], env=env, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(json.loads(run("show", "off"))["nudge"]["kind"], "off")
            run("move", "off")
            self.assertEqual(json.loads(run("tick"))["nudge"]["kind"], "off")
            run("move", "on")
            self.assertIsNone(json.loads(run("tick"))["nudge"])


class SwitchedOff(unittest.TestCase):
    def setUp(self):
        if os.path.exists(bod.SETTINGS_PATH):
            os.remove(bod.SETTINGS_PATH)

    def tearDown(self):
        self.setUp()

    def test_a_nudge_switched_off_never_goes_up_and_the_others_still_do(self):
        off = {"move": "off", "kindness": "off", "check": "off"}
        state = working(move=60, kind=60, check=60)
        bod.advance(state, NOW, NOT_OVER, off)
        self.assertIsNone(state["pending"])
        bod.advance(state, NOW, NOT_OVER, {**off, "kindness": "on"})
        self.assertEqual(state["pending"]["kind"], "kind")
        state = working(move=60, check=60)
        bod.advance(state, NOW, NOT_OVER, {"check": "off"})
        self.assertEqual(state["pending"]["kind"], "move")

    def test_a_switched_off_nudge_leaves_no_countdown(self):
        self.assertEqual(bod.view(working(), NOW, {"move": "off"})["next"].keys(), {"kind"})
        self.assertEqual(bod.view(working(), NOW, {"move": "off", "kindness": "off"})["next"], {})

    def test_without_the_mod_claude_is_handed_none_of_them(self):
        bod.save_settings({**bod.DEFAULT_SETTINGS, "move": "off", "kindness": "off", "check": "off"})
        state, nudges = bod.prompted(working(move=60, kind=60, check=60, prompt=1), NOW)
        self.assertEqual(nudges, [])

    def test_now_still_puts_an_exercise_up(self):
        state = working()
        bod.right_now(state, NOW, {**bod.DEFAULT_SETTINGS, "move": "off"})
        self.assertEqual(state["pending"]["kind"], "move")

    def test_off_is_kept_said_and_takes_down_an_unstarted_nudge_of_that_kind(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "BOD_STATE": os.path.join(folder, "state.json"), "BOD_GH": "/nonexistent/gh"}
            run = lambda *args: subprocess.run(  # noqa: E731
                [sys.executable, os.path.join(HERE, "bod.py"), *args], env=env, capture_output=True, text=True
            ).stdout.strip()
            self.assertEqual(json.loads(run("show", "kind"))["nudge"]["kind"], "kind")
            self.assertEqual(run("move", "off"), "Exercises are off.")
            self.assertEqual(json.loads(run("tick"))["nudge"]["kind"], "kind")
            self.assertEqual(run("kind", "off", "check", "off"),
                             "Kindness nudges are off. The workflow check-in is off.")
            self.assertIsNone(json.loads(run("tick"))["nudge"])
            self.assertEqual(bod.load_settings(), {**bod.DEFAULT_SETTINGS, "move": "off", "kindness": "off", "check": "off"})
            self.assertEqual(run("settings"), "Claude Bod is on easy: exercises off, kindness off, workflow check-in off, "
                                              "at most 5 Claudes open at once.")
            lines = run("info").splitlines()
            self.assertIn("- Exercises: off · /bod move on", lines)
            self.assertIn("- Kindness: off · /bod kind on", lines)
            self.assertIn("- Workflow check-in: off · /bod check on", lines)
            # Trying the band out still works with it off.
            self.assertEqual(json.loads(run("show", "check"))["nudge"]["kind"], "check")
            self.assertEqual(run("check", "on"), "The workflow check-in is on, every 45 minutes.")
            self.assertEqual(run("move", "on"), "Exercises are on, every 5 minutes.")
            self.assertEqual(run("kind", "on"), "Kindness nudges are on, every 15 minutes.")
            # The minutes are still minutes.
            self.assertEqual(run("kind", "30"), "Something kind is now every 30 minutes.")
            self.assertEqual(run("move", "maybe"), "Pick one of: on, off. It's on now.")

    def test_setting_the_minutes_switches_it_back_on(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "BOD_STATE": os.path.join(folder, "state.json"), "BOD_GH": "/nonexistent/gh"}
            run = lambda *args: subprocess.run(  # noqa: E731
                [sys.executable, os.path.join(HERE, "bod.py"), *args], env=env, capture_output=True, text=True
            ).stdout.strip()
            run("move", "off")
            run("kind", "off")
            self.assertEqual(run("move", "10"), "Your exercises are now every 10 minutes. They're back on.")
            self.assertEqual(bod.load_settings()["move"], "on")
            self.assertEqual(run("kind", "every", "30"), "Something kind is now every 30 minutes. Kindness nudges are back on.")
            self.assertEqual(bod.load_settings()["kindness"], "on")
            # Already on: nothing extra said.
            self.assertEqual(run("every", "5"), "Your exercises are now every 5 minutes.")
            # Off on purpose in the same call stays off.
            run("move", "off", "every", "15")
            self.assertEqual(bod.load_settings()["move"], "off")

    def test_minutes_said_the_natural_way(self):
        run = lambda *args: subprocess.run(  # noqa: E731
            [sys.executable, os.path.join(HERE, "bod.py"), *args], capture_output=True, text=True
        ).stdout.strip()
        self.assertEqual(run("move", "every", "10"), "Your exercises are now every 10 minutes.")
        self.assertEqual(run("move", "15"), "Your exercises are now every 15 minutes.")
        self.assertEqual(run("kind", "every", "30"), "Something kind is now every 30 minutes.")
        self.assertEqual(run("level", "hard", "move", "every", "5", "kind", "every", "45"),
                         "Your level is now hard: 3 exercises with more reps per nudge. "
                         "Your exercises are now every 5 minutes. Something kind is now every 45 minutes.")
        self.assertEqual(run("move", "every", "7"), "Pick one of: 5, 10, 15. It's 5 now.")
        # The old way still works.
        self.assertEqual(run("every", "10"), "Your exercises are now every 10 minutes.")
        self.assertEqual(run("kind", "15"), "Something kind is now every 15 minutes.")


class Worked(unittest.TestCase):
    def test_the_view_carries_todays_hours_in_seconds(self):
        shown = bod.view(working(), NOW, worked=timedelta(hours=2, minutes=5))
        self.assertEqual(shown["worked"], 7500)

    def test_hours_that_could_not_be_counted_are_left_out(self):
        self.assertIsNone(bod.view(working(), NOW)["worked"])

    def counted(self, ago, at=NOW):
        state = working()
        state["worked"] = {"seconds": 3600, "at": (at - timedelta(seconds=ago)).isoformat()}
        return state

    def test_nothing_counted_yet_means_a_scan(self):
        self.assertIsNone(bod.last_counted(working(), NOW, "go"))

    def test_a_button_press_uses_the_last_count_however_old(self):
        self.assertEqual(bod.last_counted(self.counted(600), NOW, "snooze"), timedelta(hours=1))

    def test_a_tick_uses_a_fresh_count(self):
        self.assertEqual(bod.last_counted(self.counted(30), NOW, "tick"), timedelta(hours=1))

    def test_a_tick_counts_again_after_a_minute(self):
        self.assertIsNone(bod.last_counted(self.counted(60), NOW, "tick"))

    def test_yesterdays_count_is_never_used(self):
        self.assertIsNone(bod.last_counted(self.counted(0, at=NOW - timedelta(days=1)), NOW, "done"))

    def test_the_count_survives_a_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, bod.STATE_PATH = bod.STATE_PATH, os.path.join(tmp, "state.json")
            try:
                bod.save_state(self.counted(10))
                self.assertEqual(bod.last_counted(bod.load_state(), NOW, "go"), timedelta(hours=1))
            finally:
                bod.STATE_PATH = old


def focusing(state, started=NOW, minutes=60, goal="fix the sorting bug"):
    """`state` with a focus session that started at `started`."""
    state["focus"] = {"started": started.isoformat(), "minutes": minutes, "goal": goal}
    return state


def earning(state, sessions=1, at=NOW):
    """`state` with that many focus sessions earned and not used."""
    state["earned"] = {"date": at.date().isoformat(), "done": {"walk": sessions}, "used": 0}
    return state


class HardCap(unittest.TestCase):
    def test_under_the_cap_prompts_go_through(self):
        self.assertIsNone(bod.view(focusing(working()), NOW, worked=timedelta(hours=7, minutes=59))["locked"])

    def test_past_the_cap_prompts_are_refused_until_midnight(self):
        locked = bod.view(working(), NOW, worked=timedelta(hours=8, minutes=1))["locked"]
        self.assertIn("8h 01m", locked)
        self.assertIn("midnight", locked)

    def test_hours_that_could_not_be_counted_never_lock(self):
        self.assertIsNone(bod.view(focusing(working()), NOW)["locked"])

    def test_the_cap_comes_before_the_focus_session(self):
        locked = bod.view(focusing(working()), NOW, worked=timedelta(hours=8, minutes=1))["locked"]
        self.assertIn("midnight", locked)


class Focus(unittest.TestCase):
    def test_no_session_refuses_prompts_and_says_only_how_to_earn_one(self):
        shown = bod.view(working(), NOW)
        self.assertEqual(shown["focus"]["phase"], "none")
        self.assertIsNone(shown["focus"]["goal"])
        self.assertEqual(shown["locked"], "No focus session running. Earn one first /bod did <thing>")
        self.assertIn(shown["locked"], shown["focus"]["line"])

    def test_during_the_session_prompts_go_through(self):
        shown = bod.view(focusing(working(), started=NOW - minutes(59)), NOW)
        self.assertIsNone(shown["locked"])
        self.assertEqual(shown["focus"]["phase"], "working")
        self.assertEqual(shown["focus"]["goal"], "fix the sorting bug")
        self.assertEqual(shown["focus"]["minutes"], 60)
        self.assertIsNone(shown["focus"]["line"])
        self.assertEqual(shown["focus"]["ends"], int((NOW + minutes(1)).timestamp() * 1000))

    def test_five_minutes_to_wrap_up_with_prompts_still_going_through(self):
        shown = bod.view(focusing(working(), started=NOW - minutes(64)), NOW)
        self.assertIsNone(shown["locked"])
        self.assertEqual(shown["focus"]["phase"], "wrap-up")
        self.assertIn("5 minutes to wrap up", shown["focus"]["line"])
        self.assertIn("fix the sorting bug", shown["focus"]["line"])
        self.assertEqual(shown["focus"]["ends"], int((NOW + minutes(1)).timestamp() * 1000))

    def test_then_a_ten_minute_break_with_prompts_refused(self):
        shown = bod.view(focusing(working(), started=NOW - minutes(65)), NOW)
        self.assertEqual(shown["focus"]["phase"], "break")
        self.assertEqual(shown["locked"], "Focus session over.")
        self.assertEqual(shown["focus"]["line"], "🎯 Focus session over.")

    def test_the_break_has_three_stretches_the_same_all_break_and_a_new_set_next_time(self):
        state = focusing(working(), started=NOW - minutes(65))
        stretches = bod.view(state, NOW)["focus"]["stretches"]
        self.assertEqual(len(stretches), 3)
        self.assertEqual(len(set(stretches)), 3)
        self.assertTrue(set(stretches) <= set(bod.YOGA))
        self.assertEqual(bod.view(state, NOW + minutes(9))["focus"]["stretches"], stretches)
        self.assertIsNone(bod.view(state, NOW - minutes(1))["focus"]["stretches"])
        sets = {tuple(bod.stretches_for(NOW + minutes(90 * n))) for n in range(5)}
        self.assertGreater(len(sets), 1)

    def test_no_nudge_goes_up_on_the_break_until_it_is_over(self):
        state = focusing(working(move=11, music=61), started=NOW - minutes(66))
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(state["pending"])
        self.assertEqual(bod.upcoming(state, NOW)["move"], NOW + minutes(9))
        bod.advance(state, NOW + minutes(9), NOT_OVER)
        self.assertIsNotNone(state["pending"])

    def test_a_nudge_put_off_waits_for_the_end_of_the_break(self):
        state = focusing(working(), started=NOW - minutes(66))
        bod.right_now(state, NOW, bod.DEFAULT_SETTINGS)
        state["pending"]["snoozed_until"] = NOW + minutes(2)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNone(bod.view(state, NOW + minutes(8))["nudge"])
        self.assertIsNotNone(bod.view(state, NOW + minutes(9))["nudge"])

    def test_a_nudge_already_up_or_asked_for_stays_up_on_the_break(self):
        state = focusing(working(), started=NOW - minutes(66))
        bod.right_now(state, NOW, bod.DEFAULT_SETTINGS)
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNotNone(bod.view(state, NOW)["nudge"])
        state = focusing(working(move=11), started=NOW - minutes(66))
        bod.advance(state, NOW, NOT_OVER, asked=True)
        self.assertEqual(state["pending"]["kind"], "move")

    def test_after_the_break_a_new_session_is_needed(self):
        shown = bod.view(focusing(working(), started=NOW - minutes(75)), NOW)
        self.assertEqual(shown["focus"]["phase"], "none")
        self.assertIn("/bod did", shown["locked"])

    def test_start_with_minutes_and_a_goal(self):
        state = earning(working())
        said = bod.start_focus(state, NOW, ["30", "fix", "the", "sorting", "bug"])
        self.assertIn("30 minutes", said)
        self.assertIn("10:30 am", said)
        self.assertEqual(state["focus"], {"started": NOW.isoformat(), "minutes": 30, "goal": "fix the sorting bug", "song": 0})

    def test_each_focus_session_gets_the_next_wrap_up_song(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["30", "first", "thing"])
        self.assertEqual(bod.view(state, NOW + minutes(31))["focus"]["song"], 0)
        earning(state, at=NOW + minutes(50))
        bod.start_focus(state, NOW + minutes(50), ["30", "next", "thing"])
        self.assertEqual(bod.view(state, NOW + minutes(81))["focus"]["song"], 1)

    def test_a_session_started_before_songs_counted_plays_the_first(self):
        state = focusing(working(), started=NOW - minutes(62))
        self.assertEqual(bod.view(state, NOW)["focus"]["song"], 0)

    def test_hush_works_on_the_break_too(self):
        state = focusing(working(), started=NOW - minutes(66))
        bod.hush_music(state, NOW)
        self.assertTrue(bod.view(state, NOW)["focus"]["hushed"])

    def test_hush_turns_the_music_off_for_this_session_only(self):
        state = focusing(working(), started=NOW - minutes(62))
        self.assertFalse(bod.view(state, NOW)["focus"]["hushed"])
        self.assertIn("No music this session", bod.hush_music(state, NOW))
        self.assertTrue(bod.view(state, NOW)["focus"]["hushed"])
        self.assertTrue(bod.view(state, NOW + minutes(2))["focus"]["hushed"])
        earning(state, at=NOW + minutes(20))
        bod.start_focus(state, NOW + minutes(20), ["30", "next", "thing"])
        self.assertFalse(bod.view(state, NOW + minutes(20))["focus"]["hushed"])

    def test_hush_with_no_session_running_changes_nothing(self):
        for state in (working(), focusing(working(), started=NOW - minutes(80))):
            before = state.get("focus")
            self.assertIn("no focus session is running", bod.hush_music(state, NOW))
            self.assertIs(state.get("focus"), before)

    def test_the_check_before_the_desk_question_says_only_why_not_and_starts_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "s.json")
            for state, args, said in (
                (earning(working()), ["30", "fix", "it"], ""),
                (working(), ["30", "fix", "it"], "Earn this session first"),
                (working(), ["30"], "What do you want to get done"),
                (focusing(working(), started=NOW - minutes(10)), ["30", "fix", "it"], "already running"),
            ):
                out = io.StringIO()
                with mock.patch.object(bod, "load_state", return_value=state), \
                        mock.patch.object(bod, "save_state") as save, \
                        mock.patch.object(bod, "STATE_PATH", path), \
                        mock.patch.object(bod, "focus_phase", lambda s, _now, real=bod.focus_phase: real(s, NOW)), \
                        mock.patch.object(bod, "earned_today", lambda s, _now, real=bod.earned_today: real(s, NOW)), \
                        contextlib.redirect_stdout(out):
                    bod.focus_check(args)
                save.assert_not_called()
                self.assertIn(said, out.getvalue())
                self.assertEqual(bool(out.getvalue()), bool(said))

    def test_sixty_minutes_when_no_length_is_given(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["write", "tests"])
        self.assertEqual(state["focus"]["minutes"], 60)

    def test_a_goal_is_required(self):
        state = working()
        said = bod.start_focus(state, NOW, ["60"])
        self.assertIn("What do you want to get done", said)
        self.assertIsNone(state.get("focus"))

    def test_short_sessions_of_five_ten_twenty_and_twenty_five_minutes(self):
        for length in (5, 10, 20, 25):
            state = earning(working())
            bod.start_focus(state, NOW, [str(length), "quick", "thing"])
            self.assertEqual(state["focus"]["minutes"], length)

    def test_only_the_listed_lengths(self):
        state = working()
        self.assertIn("Pick one of", bod.start_focus(state, NOW, ["40", "stuff"]))
        self.assertIsNone(state.get("focus"))

    def test_no_new_session_while_one_runs_wraps_up_or_breaks(self):
        for ago in (10, 62, 70):
            state = earning(focusing(working(), started=NOW - minutes(ago)))
            before = dict(state["focus"])
            bod.start_focus(state, NOW, ["30", "something", "else"])
            self.assertEqual(state["focus"], before)

    def test_a_new_session_once_the_break_is_over(self):
        state = earning(focusing(working(), started=NOW - minutes(75)))
        bod.start_focus(state, NOW, ["15", "next", "thing"])
        self.assertEqual(state["focus"]["goal"], "next thing")

    def test_no_sound_while_working_or_with_no_session(self):
        self.assertIsNone(bod.focus_sound(working(), NOW))
        self.assertIsNone(bod.focus_sound(focusing(working(), started=NOW - minutes(30)), NOW))

    def test_one_sound_when_wrap_up_starts_and_one_when_the_break_starts(self):
        state = focusing(working(), started=NOW - minutes(60))
        self.assertEqual(bod.focus_sound(state, NOW), "wrap-up")
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(1)))
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(3)))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(4)), "last-minute")
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(4) + timedelta(seconds=30)))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(5)), "break")
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(6)))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(15)), "break-over")
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(16)))

    def test_break_over_is_never_said_late(self):
        state = focusing(working(), started=NOW - minutes(60))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(17)), "break-over")
        state = focusing(working(), started=NOW - minutes(60))
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(17) + timedelta(seconds=1)))
        self.assertIsNone(bod.focus_sound(focusing(working(), started=NOW - minutes(60 * 5)), NOW))

    def test_a_sound_skipped_past_never_rings_late(self):
        state = focusing(working(), started=NOW - minutes(60))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(4)), "last-minute")
        self.assertEqual(bod.focus_sound(state, NOW + minutes(5)), "break")
        state = focusing(working(), started=NOW - minutes(60))
        self.assertEqual(bod.focus_sound(state, NOW + minutes(6)), "break")
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(7)))

    def test_one_session_counts_down_the_end_of_wrap_up(self):
        state = focusing(working(), started=NOW - minutes(60))
        end = NOW + minutes(5)
        bod.focus_sound(state, NOW + minutes(4))
        self.assertFalse(bod.claim_countdown(state, end - timedelta(seconds=28)))
        self.assertTrue(bod.claim_countdown(state, end - timedelta(seconds=27)))
        self.assertFalse(bod.claim_countdown(state, end - timedelta(seconds=26)))
        self.assertFalse(bod.claim_countdown(state, end))
        self.assertEqual(bod.focus_sound(state, end), "break")
        self.assertFalse(bod.claim_countdown(working(), NOW))

    def test_a_new_session_rings_again(self):
        state = earning(focusing(working(), started=NOW - minutes(75)))
        bod.focus_sound(state, NOW - minutes(14))
        bod.start_focus(state, NOW, ["5", "next", "thing"])
        self.assertEqual(bod.focus_sound(state, NOW + minutes(5)), "wrap-up")

    def test_a_break_away_keeps_the_session(self):
        state = focusing(working())
        self.assertEqual(bod.fresh_state(NOW, state)["focus"], state["focus"])

    def test_the_session_survives_the_state_file(self):
        with tempfile.TemporaryDirectory() as folder:
            old = bod.STATE_PATH
            bod.STATE_PATH = os.path.join(folder, "state.json")
            try:
                bod.save_state(focusing(working()))
                self.assertEqual(bod.load_state()["focus"]["goal"], "fix the sorting bug")
            finally:
                bod.STATE_PATH = old


class ForcedBreak(unittest.TestCase):
    def on_one(self, state=None):
        state = state or focusing(working())
        bod.go_out(state, NOW, ["30", "go", "for", "a", "walk"])
        return state

    def test_it_refuses_prompts_until_its_minutes_are_up_even_in_a_focus_session(self):
        state = self.on_one()
        shown = bod.view(state, NOW + minutes(29))
        self.assertIn("10:30 am", shown["locked"])
        self.assertIn("go for a walk", shown["locked"])
        self.assertEqual(shown["focus"]["phase"], "out")
        self.assertEqual(shown["focus"]["ends"], int((NOW + minutes(30)).timestamp() * 1000))
        shown = bod.view(state, NOW + minutes(30))
        self.assertIsNone(shown["locked"])
        self.assertEqual(shown["focus"]["phase"], "working")

    def test_it_needs_a_listed_length_and_something_to_do(self):
        for args, said in (([], "How long"), (["walk"], "How long"), (["5", "walk"], "Pick one of"),
                           (["999", "walk"], "Pick one of"), (["30"], "What are you off to do")):
            state = working()
            self.assertIn(said, bod.go_out(state, NOW, args))
            self.assertIsNone(state.get("out"))

    def test_it_cannot_be_changed_or_swapped_for_a_focus_session(self):
        state = self.on_one(earning(working()))
        before = dict(state["out"])
        self.assertIn("forced break", bod.go_out(state, NOW + minutes(1), ["10", "nap"]))
        self.assertIn("forced break", bod.start_focus(state, NOW + minutes(1), ["30", "fix", "it"]))
        self.assertEqual(state["out"], before)
        self.assertIsNone(state.get("focus"))

    def test_only_an_emergency_put_into_words_ends_it(self):
        state = self.on_one()
        self.assertIn("Say what the emergency is", bod.go_out(state, NOW + minutes(1), ["emergency"]))
        self.assertIsNotNone(bod.out_ends(state, NOW + minutes(1)))
        self.assertIn("over", bod.go_out(state, NOW + minutes(1), ["emergency", "site", "is", "down"]))
        self.assertIsNone(bod.view(state, NOW + minutes(1))["locked"])
        self.assertIn("not on a forced break", bod.go_out(state, NOW + minutes(2), ["emergency", "again"]))

    def test_no_nudge_or_focus_sound_during_one(self):
        state = focusing(working(move=6), started=NOW - minutes(50))
        bod.advance(state, NOW, NOT_OVER)
        self.assertIsNotNone(bod.view(state, NOW)["nudge"])
        self.on_one(state)
        shown = bod.view(state, NOW + minutes(10))
        self.assertIsNone(shown["nudge"])
        self.assertIsNone(shown["next"])
        self.assertIsNone(bod.focus_sound(state, NOW + minutes(10)))
        self.assertFalse(bod.claim_countdown(state, NOW + minutes(15) - timedelta(seconds=10)))

    def test_it_survives_being_away_and_the_state_file(self):
        state = self.on_one()
        self.assertEqual(bod.fresh_state(NOW, state)["out"], state["out"])
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(bod, "STATE_PATH", os.path.join(folder, "s.json")):
            bod.save_state(state)
            self.assertEqual(bod.load_state()["out"], state["out"])

    def test_one_that_cannot_be_read_never_locks_her_out(self):
        for broken in ("soon", {}, {"ends": "soon"}, {"ends": None}, {"ends": (NOW + minutes(9)).isoformat()},
                       {"activity": "walk", "ends": (NOW + minutes(9999)).isoformat()}):
            state = focusing(working())
            state["out"] = broken
            self.assertIsNone(bod.view(state, NOW)["locked"])


class BodyQuestion(unittest.TestCase):
    def on_break(self, sessions=2, last_session="mine"):
        """A focus session whose break starts at NOW, the last of `sessions` in a row."""
        state = focusing(working(), started=NOW - minutes(65))
        state["focus"]["last_session"] = last_session
        state["unrested"] = {"date": NOW.date().isoformat(), "count": sessions}
        return state

    def test_it_is_asked_once_when_the_second_session_ends(self):
        state = self.on_break()
        self.assertFalse(bod.claim_body_question(state, NOW - timedelta(seconds=1), "mine"))
        self.assertTrue(bod.claim_body_question(state, NOW, "mine"))
        self.assertFalse(bod.claim_body_question(state, NOW + minutes(1), "mine"))

    def test_not_after_only_one_session(self):
        self.assertFalse(bod.claim_body_question(self.on_break(sessions=1), NOW, "mine"))

    def test_the_claude_she_last_used_asks_and_any_other_only_if_it_has_not(self):
        state = self.on_break()
        self.assertFalse(bod.claim_body_question(state, NOW + timedelta(seconds=29), "other"))
        self.assertTrue(bod.claim_body_question(state, NOW + timedelta(seconds=30), "other"))
        self.assertFalse(bod.claim_body_question(state, NOW + timedelta(seconds=30), "mine"))

    def test_a_claude_that_cannot_ask_never_gets_it(self):
        state = self.on_break(last_session=None)
        self.assertFalse(bod.claim_body_question(state, NOW + minutes(1), None))
        self.assertTrue(bod.claim_body_question(state, NOW + minutes(1), "other"))

    def test_one_missed_is_asked_after_the_next_session(self):
        state = earning(self.on_break())
        bod.start_focus(state, NOW + minutes(10), ["5", "next"])
        self.assertTrue(bod.claim_body_question(state, NOW + minutes(21), "other"))

    def test_each_session_started_counts_and_a_new_day_starts_over(self):
        state = earning(working(), sessions=2)
        bod.start_focus(state, NOW, ["5", "first"])
        bod.start_focus(state, NOW + minutes(20), ["5", "second"])
        self.assertEqual(state["unrested"]["count"], 2)
        self.assertEqual(bod.unrested_today(state, NOW + timedelta(days=1)), 0)

    def test_a_forced_break_starts_the_count_over_and_nothing_is_asked_during_one(self):
        state = self.on_break()
        bod.go_out(state, NOW, ["60", "rest"])
        self.assertIsNone(state["unrested"])
        state["unrested"] = {"date": NOW.date().isoformat(), "count": 2}
        self.assertFalse(bod.claim_body_question(state, NOW + minutes(1), "mine"))

    def test_a_yes_makes_the_break_an_hour_from_when_it_started(self):
        state = self.on_break()
        self.assertIn("11:00 am", bod.longer_break(state, NOW + minutes(4)))
        self.assertIsNotNone(bod.view(state, NOW + minutes(59))["locked"])
        self.assertEqual(bod.view(state, NOW + minutes(59))["focus"]["phase"], "out")
        self.assertIsNone(bod.out_ends(state, NOW + minutes(60)))
        self.assertIsNone(state["unrested"])

    def test_a_yes_once_the_break_is_over_locks_nothing(self):
        state = self.on_break()
        self.assertIn("already over", bod.longer_break(state, NOW + minutes(10)))
        self.assertIsNone(state.get("out"))

    def test_a_yes_never_changes_a_forced_break_already_on(self):
        state = self.on_break()
        bod.go_out(state, NOW, ["90", "hike"])
        before = dict(state["out"])
        self.assertIn("hike", bod.longer_break(state, NOW + minutes(1)))
        self.assertEqual(state["out"], before)

    def test_a_prompt_keeps_which_claude_it_was_sent_in(self):
        state = focusing(working(), started=NOW - minutes(10))
        bod.note_prompt(state, NOW, "fix it", "mine")
        self.assertEqual(state["focus"]["last_session"], "mine")

    def test_the_count_survives_being_away_and_the_state_file(self):
        state = self.on_break()
        self.assertEqual(bod.fresh_state(NOW, state)["unrested"], state["unrested"])
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(bod, "STATE_PATH", os.path.join(folder, "s.json")):
            bod.save_state(state)
            self.assertEqual(bod.load_state()["unrested"], state["unrested"])


class EarnedSessions(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        patch = mock.patch.object(bod, "TASKS_PATH", os.path.join(self.folder, "tasks.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def left(self, state, now=NOW):
        return bod.sessions_left(bod.earned_today(state, now))

    def write_tasks(self, text):
        with open(bod.TASKS_PATH, "w") as fh:
            fh.write(text)

    def test_with_nothing_done_no_session_starts_and_the_checklist_shows(self):
        state = working()
        said = bod.start_focus(state, NOW, ["30", "fix", "it"])
        self.assertIn("Earn this session first", said)
        self.assertIn("[ ] go for a walk · /bod did walk", said)
        self.assertIsNone(state.get("focus"))

    def test_one_task_earns_one_session_of_any_length(self):
        for length in ("5", "90"):
            state = working()
            self.assertEqual(bod.did_task(state, NOW, ["walk"]), "✅ go for a walk · 1 session to use")
            bod.start_focus(state, NOW, [length, "fix", "it"])
            self.assertEqual(state["focus"]["minutes"], int(length))
            self.assertEqual(self.left(state), 0)

    def test_a_used_session_has_to_be_earned_again(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["5", "first"])
        self.assertIn("Earn this session first", bod.start_focus(state, NOW + minutes(20), ["5", "second"]))
        self.assertEqual(state["focus"]["goal"], "first")

    def test_a_session_that_does_not_start_costs_nothing(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["40", "wrong", "length"])
        bod.start_focus(state, NOW, ["30"])
        self.assertEqual(self.left(state), 1)

    def test_a_task_done_twice_earns_two(self):
        state = working()
        bod.did_task(state, NOW, ["clean"])
        self.assertEqual(bod.did_task(state, NOW, ["clean"]), "✅ daily cleaning · 2 sessions to use")
        self.assertIn("[x] daily cleaning x2", bod.checklist(state, NOW))
        self.assertEqual(self.left(state), 2)

    def test_the_freebie_counts_once_a_day(self):
        state = working()
        bod.did_task(state, NOW, ["freebie"])
        self.assertIn("already had", bod.did_task(state, NOW, ["freebie"]))
        self.assertEqual(self.left(state), 1)
        bod.did_task(state, NOW + timedelta(days=1), ["freebie"])
        self.assertEqual(self.left(state, NOW + timedelta(days=1)), 1)

    def test_undo_takes_back_one_time_and_its_session(self):
        state = earning(working(), sessions=2)
        self.assertEqual(bod.undo_task(state, NOW, ["walk"]), "Removed go for a walk · 1 session to use")
        bod.undo_task(state, NOW, ["walk"])
        self.assertIn("isn't checked off", bod.undo_task(state, NOW, ["walk"]))
        self.assertIn("Which one", bod.undo_task(state, NOW, ["nap"]))
        self.assertEqual(self.left(state), 0)
        self.assertNotIn("[x]", bod.checklist(state, NOW))

    def test_a_used_session_cannot_be_undone(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["5", "first"])
        self.assertIn("Can't remove", bod.undo_task(state, NOW, ["walk"]))
        self.assertEqual(self.left(state), 0)

    def test_clear_unchecks_everything(self):
        state = earning(working(), sessions=2)
        bod.did_task(state, NOW, ["freebie"])
        self.assertEqual(bod.clear_tasks(state, NOW), "Cleared · 0 sessions to use")
        self.assertNotIn("[x]", bod.checklist(state, NOW))
        # Nothing was used, so the freebie is still there to have.
        bod.did_task(state, NOW, ["freebie"])
        self.assertEqual(self.left(state), 1)

    def test_clear_after_using_a_session_leaves_none_owed_and_none_free(self):
        state = earning(working())
        bod.start_focus(state, NOW, ["5", "first"])
        bod.clear_tasks(state, NOW)
        self.assertEqual(self.left(state), 0)
        bod.did_task(state, NOW, ["clean"])
        self.assertEqual(self.left(state), 1)

    def test_clear_never_gives_a_second_freebie(self):
        state = working()
        bod.did_task(state, NOW, ["freebie"])
        bod.start_focus(state, NOW, ["5", "first"])
        for _ in range(2):
            self.assertIn("freebie sesh stays checked", bod.clear_tasks(state, NOW))
            self.assertIn("already had", bod.did_task(state, NOW, ["freebie"]))
            self.assertEqual(self.left(state), 0)

    def test_the_view_carries_the_checklist(self):
        tasks = bod.view(earning(working(), sessions=2), NOW)["tasks"]
        self.assertEqual(tasks["left"], 2)
        self.assertIn({"name": "walk", "label": "go for a walk", "times": 2}, tasks["rows"])
        self.assertIn({"name": "clean", "label": "daily cleaning", "times": 0}, tasks["rows"])

    def test_everything_resets_the_next_day(self):
        state = earning(working(), sessions=3)
        tomorrow = NOW + timedelta(days=1)
        self.assertEqual(self.left(state, tomorrow), 0)
        self.assertNotIn("[x]", bod.checklist(state, tomorrow))

    def test_the_view_carries_the_sessions_left_for_the_status_line(self):
        state = working()
        self.assertEqual(bod.view(state, NOW)["focus"]["earned"], 0)
        earning(state, sessions=2)
        self.assertEqual(bod.view(state, NOW)["focus"]["earned"], 2)
        bod.start_focus(state, NOW, ["5", "first"])
        self.assertEqual(bod.view(state, NOW)["focus"]["earned"], 1)
        self.assertEqual(bod.view(state, NOW + timedelta(days=1))["focus"]["earned"], 0)

    def test_an_unknown_task_earns_nothing(self):
        for args in ([], ["nap"]):
            state = working()
            self.assertIn("What did you do?", bod.did_task(state, NOW, args))
            self.assertEqual(self.left(state), 0)

    def test_her_own_list_replaces_the_default_one(self):
        self.write_tasks('{"read": "read a book"}')
        said = bod.checklist(working(), NOW)
        self.assertIn("[ ] read a book · /bod did read", said)
        self.assertNotIn("walk", said)

    def test_capitals_and_extra_spaces_in_her_list_still_match(self):
        self.write_tasks('{" Long  Walk ": "go for a long walk"}')
        for args in (["long", "walk"], ["Long", "Walk"]):
            state = working()
            bod.did_task(state, NOW, args)
            self.assertIn("[x] go for a long walk · /bod did long walk", bod.checklist(state, NOW))
            self.assertEqual(self.left(state), 1)

    def test_a_list_that_cannot_be_read_falls_back_to_the_default_one(self):
        for broken in ("{oops", "[]", "{}", '{"walk": 3}', '{" ": "nothing"}'):
            self.write_tasks(broken)
            self.assertEqual(bod.load_tasks(), bod.DEFAULT_TASKS)

    def test_it_survives_being_away_and_the_state_file(self):
        state = earning(working())
        self.assertEqual(bod.fresh_state(NOW, state)["earned"], state["earned"])
        with mock.patch.object(bod, "STATE_PATH", os.path.join(self.folder, "s.json")):
            bod.save_state(state)
            self.assertEqual(bod.load_state()["earned"], state["earned"])


class FocusLog(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        patch = mock.patch.object(bod, "HISTORY_PATH", os.path.join(folder, "history.jsonl"))
        patch.start()
        self.addCleanup(patch.stop)

    def test_prompts_during_a_session_are_logged(self):
        state = focusing(working())
        bod.note_prompt(state, NOW + minutes(5), "fix the   sorting\nbug please")
        bod.note_prompt(state, NOW + minutes(62), "write the PR")
        self.assertEqual([e["text"] for e in state["focus"]["log"]], ["fix the sorting bug please", "write the PR"])

    def test_no_log_outside_a_session_or_on_its_break(self):
        state = working()
        bod.note_prompt(state, NOW, "hello")
        self.assertIsNone(state.get("focus"))
        state = focusing(working(), started=NOW - minutes(66))
        bod.note_prompt(state, NOW, "hello")
        self.assertNotIn("log", state["focus"])

    def test_a_long_prompt_is_cut_short(self):
        state = focusing(working())
        bod.note_prompt(state, NOW, "x" * 500)
        text = state["focus"]["log"][0]["text"]
        self.assertEqual(len(text), bod.LOG_PROMPT_CHARS)
        self.assertTrue(text.endswith("…"))

    def test_the_break_line_no_longer_asks_for_recall(self):
        state = focusing(working(), started=NOW - minutes(66))
        self.assertNotIn("/bod recall", bod.view(state, NOW)["focus"]["line"])

    def test_recall_keeps_her_words_then_shows_the_log(self):
        state = focusing(working(), started=NOW - minutes(62))
        bod.note_prompt(state, NOW - minutes(30), "pu bod 115")
        said = bod.recall(state, ["the", "bod", "memory", "thing"])
        self.assertEqual(state["focus"]["recall"], "the bod memory thing")
        self.assertIn("- pu bod 115", said)
        self.assertIn("You remembered: the bod memory thing", said)

    def test_recall_with_no_words_asks_and_saves_nothing(self):
        state = focusing(working())
        self.assertIn("in your own words", bod.recall(state, []))
        self.assertNotIn("recall", state["focus"])

    def test_a_new_session_moves_the_last_one_into_the_history(self):
        state = earning(focusing(working(), started=NOW - minutes(80)))
        bod.note_prompt(state, NOW - minutes(70), "first thing")
        finished = state["focus"]
        bod.start_focus(state, NOW, ["30", "next", "thing"])
        bod.keep_in_history(finished)
        self.assertEqual([s["goal"] for s in bod.history()], ["fix the sorting bug"])
        log = bod.todays_log(state, NOW)
        self.assertIn("fix the sorting bug", log)
        self.assertIn("- first thing", log)
        self.assertIn("next thing", log)

    def test_only_todays_sessions_in_the_log(self):
        bod.keep_in_history({"started": (NOW - timedelta(days=1)).isoformat(), "minutes": 30, "goal": "yesterday"})
        self.assertIn("No focus sessions today", bod.todays_log(working(), NOW))


class Merged(unittest.TestCase):
    def pr(self, repo, closed):
        return {"repository": {"name": repo}, "closedAt": closed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")}

    def test_counts_only_since_local_midnight_with_bod_prs_as_half(self):
        midnight = NOW.replace(hour=0, minute=0)
        prs = [
            self.pr("new-goats", NOW - timedelta(hours=1)),
            self.pr("claude-bod", NOW - timedelta(hours=2)),
            self.pr("new-goats", midnight - timedelta(minutes=1)),
        ]
        self.assertEqual(merged.count(prs, midnight), 1.5)

    def test_the_view_carries_the_count_and_the_cap(self):
        shown = bod.view(working(), NOW, merged=12.5)
        self.assertEqual(shown["merged"], {"count": 12.5, "cap": bod.DAILY_PR_CAP})

    def test_a_count_that_could_not_be_had_is_left_out(self):
        self.assertIsNone(bod.view(working(), NOW)["merged"])

    def counted(self, ago, at=NOW):
        state = working()
        state["merged"] = {"count": 3, "at": (at - timedelta(seconds=ago)).isoformat()}
        return state

    def test_a_tick_reuses_a_count_under_five_minutes_old(self):
        self.assertEqual(bod.last_merged(self.counted(200), NOW, "tick"), 3)

    def test_a_tick_asks_again_after_five_minutes(self):
        self.assertIsNone(bod.last_merged(self.counted(300), NOW, "tick"))

    def test_a_button_press_never_waits_on_github(self):
        self.assertEqual(bod.last_merged(self.counted(3000), NOW, "done"), 3)

    def test_yesterdays_count_is_never_used(self):
        self.assertIsNone(bod.last_merged(self.counted(0, at=NOW - timedelta(days=1)), NOW, "done"))

    def test_no_gh_means_no_count(self):
        with mock.patch("merged.subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(merged.merged_today(NOW))


class WorkedOn(unittest.TestCase):
    """What a focus session's calendar event is updated with once it's over."""

    def over(self):
        state = working()
        state["focus"] = {"started": (NOW - minutes(65)).isoformat(), "minutes": 60, "goal": "workflow stuff"}
        return state

    def test_one_claude_updates_the_event_once_wrap_up_is_over(self):
        state = self.over()
        self.assertFalse(bod.claim_calendar(state, NOW - timedelta(seconds=1), "mine"))
        self.assertTrue(bod.claim_calendar(state, NOW, "mine"))
        self.assertFalse(bod.claim_calendar(state, NOW, "other"))

    def test_a_late_tick_still_updates_it(self):
        self.assertTrue(bod.claim_calendar(self.over(), NOW + minutes(120), "mine"))

    def test_not_by_a_claude_she_cannot_answer_in_or_with_no_session(self):
        self.assertFalse(bod.claim_calendar(self.over(), NOW, None))
        self.assertFalse(bod.claim_calendar(working(), NOW, "mine"))

    def test_it_keeps_prs_merged_during_the_session_and_open_ones(self):
        def pr(title, state, closed):
            return {"title": title, "url": f"https://x/{title}", "state": state,
                    "closedAt": closed.isoformat() if closed else None}

        found = [
            pr("open", "open", None),
            pr("merged", "merged", NOW - minutes(10)),
            pr("merged-before", "merged", NOW - minutes(90)),
            pr("merged-after", "merged", NOW + minutes(1)),
            pr("given-up", "closed", NOW - minutes(10)),
        ]
        with mock.patch("merged.search", return_value=found):
            worked = merged.worked_on(NOW - minutes(65), NOW)
        self.assertEqual([(p["title"], p["merged"]) for p in worked], [("merged", True), ("open", False)])

    def test_it_gives_the_prompts_she_sent(self):
        state = self.over()
        state["focus"]["log"] = [{"at": NOW.isoformat(), "text": "add a tree"}]
        with mock.patch("bod.load_state", return_value=state), mock.patch("bod.worked_on", return_value=[]):
            self.assertEqual(bod.session_work()["prompts"], ["add a tree"])
            del state["focus"]["log"]
            self.assertEqual(bod.session_work()["prompts"], [])

    def test_no_gh_means_no_prs(self):
        with mock.patch("merged.subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(merged.worked_on(NOW - minutes(65), NOW), [])


if __name__ == "__main__":
    unittest.main()
