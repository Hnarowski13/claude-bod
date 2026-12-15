#!/usr/bin/env python3
"""Turn this Claude's terminal background purple for a break, golden yellow once the
break is over and no focus session is running, a slightly lighter blue-gray while
wrapping up, and back.

    break-background.py on       the break's color
    break-background.py idle     the color for no focus session running
    break-background.py wrap-up  the color while a focus session wraps up
    break-background.py off   the terminal's own color again

Claude Code's hooks have no terminal of their own (/dev/tty doesn't open), so
this walks up to the first parent process that has one, the `claude` itself,
and writes the color change there. With no terminal to find, it does nothing.
"""
import os
import subprocess
import sys

# Dark, so a dark theme's text and the banner's green stay readable on it.
BREAK_COLOR = "#3d1a5c"
IDLE_COLOR = "#4d3800"
# Only a little lighter than a dark theme's black: enough to notice that it's
# time to wrap up without hearing the music.
WRAP_UP_COLOR = "#232a33"
# The standard terminal codes to set the background (OSC 11) and to go back
# to the terminal's own (OSC 111).
CODES = {
    "on": f"\033]11;{BREAK_COLOR}\a",
    "idle": f"\033]11;{IDLE_COLOR}\a",
    "wrap-up": f"\033]11;{WRAP_UP_COLOR}\a",
    "off": "\033]111\a",
}


def parent_terminal(pid):
    """The terminal of `pid` or its nearest parent that has one
    ("/dev/ttys001"), or None."""
    while pid > 1:
        found = subprocess.run(["ps", "-o", "tty=,ppid=", "-p", str(pid)], capture_output=True, text=True)
        fields = found.stdout.split()
        if len(fields) != 2:
            return None
        tty, parent = fields
        # A process with no terminal shows as "??" on macOS, "?" on Linux.
        if not tty.startswith("?"):
            return f"/dev/{tty}"
        pid = int(parent)
    return None


def main(args):
    if len(args) != 1 or args[0] not in CODES:
        sys.exit("usage: break-background.py on|idle|wrap-up|off")
    terminal = parent_terminal(os.getpid())
    if terminal is None:
        return
    # A terminal that has just closed can't be written to, and needs no color.
    try:
        with open(terminal, "w") as out:
            out.write(CODES[args[0]])
    except OSError:
        return


if __name__ == "__main__":
    main(sys.argv[1:])
