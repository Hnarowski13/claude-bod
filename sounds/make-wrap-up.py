# Makes wrap-up.wav, the elevator music that loops during a focus session's
# wrap-up: an original 16-bar bossa nova with a cheesy vibraphone on top.
# Usage: python3 sounds/make-wrap-up.py sounds/wrap-up.wav
import math
import random
import struct
import sys
import wave

# Low enough that the file stays under the 1 MiB a clip may be.
RATE = 16000
EIGHTH = 60 / 132 / 2
BAR = 8 * EIGHTH

# One bar each: the bass's two notes (root, fifth), then the chord above them.
# Notes are MIDI numbers: 60 is middle C.
C = ((36, 43), (64, 67, 71, 74))
AM = ((45, 40), (60, 64, 67, 71))
DM = ((38, 45), (60, 65, 69, 76))
G = ((43, 38), (59, 65, 69, 76))
EM = ((40, 47), (62, 67, 71, 74))
A = ((45, 40), (61, 67, 71, 76))
F = ((41, 36), (64, 69, 72, 79))
FM = ((41, 36), (62, 68, 72, 77))
CHORDS = [C, AM, DM, G, EM, A, DM, G, F, FM, EM, A, DM, G, C, G]

# The tune, one bar each, as (note, how many eighths it lasts). None is a rest.
MELODY = [
    [(79, 3), (76, 1), (74, 2), (71, 2)],
    [(72, 3), (76, 3), (None, 2)],
    [(77, 1), (76, 1), (74, 1), (69, 3), (72, 2)],
    [(71, 5), (None, 3)],
    [(74, 3), (79, 1), (78, 2), (79, 2)],
    [(76, 3), (73, 3), (None, 2)],
    [(74, 1), (77, 1), (81, 1), (79, 3), (77, 2)],
    [(76, 2), (74, 4), (None, 2)],
    [(81, 3), (79, 1), (76, 2), (72, 2)],
    [(80, 3), (77, 3), (None, 2)],
    [(79, 1), (78, 1), (79, 1), (74, 3), (71, 2)],
    [(73, 3), (76, 3), (None, 2)],
    [(77, 2), (76, 1), (74, 2), (72, 1), (69, 2)],
    [(71, 3), (74, 1), (77, 2), (76, 2)],
    [(79, 6), (None, 2)],
    [(None, 4), (74, 1), (76, 1), (77, 2)],
]

# Which eighths of a bar the chords and the rim click land on.
CHORD_HITS = (0, 3, 6)
CLICK_HITS = (0, 3, 6)

out = [0.0] * int(BAR * len(CHORDS) * RATE)


def add(start, seconds, sample):
    """Mixes sample(t) in at `start`. What rings past the end carries on at
    the beginning, so the loop has no seam."""
    first = int(start * RATE)
    for i in range(int(seconds * RATE)):
        t = i / RATE
        fade = min(1, t / 0.004, (seconds - t) / 0.03)
        out[(first + i) % len(out)] += sample(t) * fade


def tone(note, volume, decay, overtones, wobble=0):
    """A note that fades at `decay`; `wobble` is how deep its vibraphone
    tremolo goes. `overtones` are (multiple of the pitch, how loud)."""
    pitch = 440 * 2 ** ((note - 69) / 12)

    def sample(t):
        tremolo = 1 - wobble * (0.5 + 0.5 * math.sin(2 * math.pi * 5.5 * t))
        wave_ = sum(loud * math.sin(2 * math.pi * pitch * times * t) for times, loud in overtones)
        return volume * math.exp(-decay * t) * tremolo * wave_

    return sample


def noise(volume, decay):
    return lambda t: volume * math.exp(-decay * t) * random.uniform(-1, 1)


# The same shaker every time this runs.
random.seed(1)

for bar, ((root, fifth), chord) in enumerate(CHORDS):
    start = bar * BAR

    # Bass: the root, a little push, then the fifth and its push.
    for eighth, note, length in ((0, root, 3), (3, fifth, 1), (4, fifth, 3), (7, root, 1)):
        add(start + eighth * EIGHTH, length * EIGHTH, tone(note, 0.5, 2.5, ((1, 1), (2, 0.4), (3, 0.15))))

    for eighth in CHORD_HITS:
        for note in chord:
            add(start + eighth * EIGHTH, 1.6 * EIGHTH, tone(note, 0.1, 5, ((1, 1), (2, 0.3))))

    for eighth in range(8):
        add(start + eighth * EIGHTH, 0.06, noise(0.06 if eighth % 2 else 0.035, 60))

    for eighth in CLICK_HITS:
        add(start + eighth * EIGHTH, 0.05, tone(96, 0.1, 90, ((1, 1), (1.5, 0.5))))

    at = start
    for note, length in MELODY[bar]:
        if note is not None:
            add(at, length * EIGHTH + 0.4, tone(note, 0.34, 2.2, ((1, 1), (4, 0.15)), wobble=0.45))
        at += length * EIGHTH

peak = max(abs(x) for x in out)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.8 * 32767)) for x in out))
