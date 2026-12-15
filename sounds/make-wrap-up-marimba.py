# Makes wrap-up-marimba.wav, one of the tunes that take turns looping through
# a focus session's wrap-up: an original, sunny marimba groove over a soft
# bass and a shaker.
# Usage: python3 sounds/make-wrap-up-marimba.py sounds/wrap-up-marimba.wav
import math
import random
import struct
import sys
import wave

# Low enough that the file stays under the 1 MiB a clip may be.
RATE = 16000
EIGHTH = 60 / 100 / 2
BAR = 8 * EIGHTH

# One bar each: the bass note, then the chord the marimba rolls through.
# Notes are MIDI numbers: 60 is middle C.
F = (41, (65, 69, 72, 77))
BB = (46, (65, 70, 74, 77))
C = (48, (64, 67, 72, 76))
DM = (50, (65, 69, 74, 77))
GM = (43, (67, 70, 74, 79))
CHORDS = [F, BB, C, F, DM, GM, C, C, F, BB, C, F]

# The marimba's pattern through each chord, by eighth: which chord note (0-3).
ROLL = (0, 2, 1, 3, 2, 1, 3, 2)

# The tune, one bar each, as (note, how many eighths it lasts). None is a rest.
MELODY = [
    [(None, 2), (81, 1), (79, 1), (77, 2), (72, 2)],
    [(74, 3), (77, 3), (None, 2)],
    [(76, 1), (77, 1), (79, 2), (84, 2), (79, 2)],
    [(81, 4), (None, 4)],
    [(77, 2), (81, 2), (86, 3), (84, 1)],
    [(82, 3), (79, 3), (None, 2)],
    [(79, 1), (81, 1), (79, 1), (76, 3), (72, 2)],
    [(None, 4), (72, 1), (74, 1), (76, 2)],
    [(77, 3), (81, 1), (84, 2), (81, 2)],
    [(82, 2), (81, 2), (79, 2), (77, 2)],
    [(76, 3), (79, 3), (72, 2)],
    [(77, 5), (None, 3)],
]

out = [0.0] * int(BAR * len(CHORDS) * RATE)


def add(start, seconds, sample):
    """Mixes sample(t) in at `start`. What rings past the end carries on at
    the beginning, so the loop has no seam."""
    first = int(start * RATE)
    for i in range(int(seconds * RATE)):
        t = i / RATE
        fade = min(1, t / 0.003, (seconds - t) / 0.03)
        out[(first + i) % len(out)] += sample(t) * fade


def pitch(note):
    return 440 * 2 ** ((note - 69) / 12)


def marimba(note, volume):
    """A wooden bar: the pitch and its high 4th overtone, which dies fast."""
    f = pitch(note)
    return lambda t: volume * (math.exp(-6 * t) * math.sin(2 * math.pi * f * t)
                               + 0.35 * math.exp(-30 * t) * math.sin(2 * math.pi * f * 4 * t))


def bass(note, volume):
    f = pitch(note)
    return lambda t: volume * math.exp(-2 * t) * (math.sin(2 * math.pi * f * t) + 0.3 * math.sin(2 * math.pi * f * 2 * t))


def shaker(volume):
    return lambda t: volume * math.exp(-70 * t) * random.uniform(-1, 1)


# The same shaker every time this runs.
random.seed(2)

for bar, (root, chord) in enumerate(CHORDS):
    start = bar * BAR

    # Bass: the root on the one, an octave up on the and of two, the root on four.
    for eighth, note, length in ((0, root, 3), (3, root + 12, 1), (6, root, 2)):
        add(start + eighth * EIGHTH, length * EIGHTH, bass(note, 0.5))

    for eighth, which in enumerate(ROLL):
        add(start + eighth * EIGHTH, 1.5 * EIGHTH, marimba(chord[which] - 12, 0.12))

    for eighth in range(8):
        add(start + eighth * EIGHTH, 0.05, shaker(0.05 if eighth % 2 else 0.03))

    at = start
    for note, length in MELODY[bar]:
        if note is not None:
            add(at, length * EIGHTH + 0.3, marimba(note, 0.4))
            # Long notes get the marimba's roll: the bar struck again, softer.
            for again in range(1, length):
                add(at + again * EIGHTH, EIGHTH + 0.2, marimba(note, 0.18))
        at += length * EIGHTH

peak = max(abs(x) for x in out)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.8 * 32767)) for x in out))
