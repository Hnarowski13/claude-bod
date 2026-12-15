import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# The script's name has a dash, so it can't be imported the usual way.
spec = importlib.util.spec_from_file_location("break_background", Path(__file__).with_name("break-background.py"))
break_background = importlib.util.module_from_spec(spec)
spec.loader.exec_module(break_background)


def ps_answers(*answers):
    """Stands in for ps: one answer per process asked about, in order."""
    return mock.patch.object(
        break_background.subprocess, "run", side_effect=[SimpleNamespace(stdout=a) for a in answers]
    )


class ParentTerminal(unittest.TestCase):
    def test_finds_the_nearest_parent_with_a_terminal(self):
        with ps_answers("??  200\n", "ttys004  300\n"):
            self.assertEqual(break_background.parent_terminal(100), "/dev/ttys004")

    def test_none_when_no_parent_has_one(self):
        with ps_answers("??  200\n", "?  1\n"):
            self.assertIsNone(break_background.parent_terminal(100))

    def test_none_when_a_process_is_gone(self):
        with ps_answers(""):
            self.assertIsNone(break_background.parent_terminal(100))



class Codes(unittest.TestCase):
    def test_break_idle_and_wrap_up_set_their_colors_and_off_puts_the_terminal_back(self):
        self.assertIn(break_background.BREAK_COLOR, break_background.CODES["on"])
        self.assertIn(break_background.IDLE_COLOR, break_background.CODES["idle"])
        self.assertIn(break_background.WRAP_UP_COLOR, break_background.CODES["wrap-up"])
        self.assertEqual(break_background.CODES["off"], "\033]111\a")


if __name__ == "__main__":
    unittest.main()
