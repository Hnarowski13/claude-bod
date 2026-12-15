# Makes wrap-up-lofi.wav, one of the tunes that take turns looping through a
# focus session's wrap-up: an original, laid-back electric piano over a slow
# swung beat.
# Usage: python3 sounds/make-wrap-up-lofi.py sounds/wrap-up-lofi.wav
import math
import random
import struct
import sys
import wave

# Low enough that the file stays under the 1 MiB a clip may be.
RATE = 16000
BEAT = 60 / 76
BAR = 4 * BEAT
# The second eighth of each beat lands late, for the swing.
SWING = 0.62

# One bar each: the bass note, then the chord. Notes are MIDI numbers: 60 is middle C.
DM9 = (38, (57, 60, 64, 65))
G13 = (43, (59, 64, 65, 69))
CMAJ9 = (36, (55, 59, 62, 64))
AM7 = (45, (55, 60, 64, 67))
FMAJ7 = (41, (57, 60, 64, 65))
E7 = (40, (56, 59, 62, 64))
CHORDS = [DM9, G13, CMAJ9, AM7, DM9, G13, FMAJ7, E7]

# The tune, one bar each, as (note, beat it starts on, how many beats it lasts).
MELODY = [
    [(69, 0.5, 1), (72, 1.5, 1.5), (74, 3, 1)],
    [(71, 0, 2), (69, 2.5, 1)],
    [(67, 0, 1), (71, 1, 0.5), (74, 1.5, 2)],
    [(76, 0.5, 1.5), (72, 2, 2)],
    [(77, 0, 1), (76, 1, 0.5), (74, 1.5, 1), (72, 2.5, 1.5)],
    [(71, 0, 3)],
    [(69, 0.5, 1), (72, 1.5, 1), (76, 2.5, 1.5)],
    [(74, 0, 1.5), (71, 2, 2)],
]

out = [0.0] * int(BAR * len(CHORDS) * RATE)


def add(start, seconds, sample):
    """Mixes sample(t) in at `start`. What rings past the end carries on at
    the beginning, so the loop has no seam."""
    first = int(start * RATE)
    for i in range(int(seconds * RATE)):
        t = i / RATE
        fade = min(1, t / 0.005, (seconds - t) / 0.06)
        out[(first + i) % len(out)] += sample(t) * fade


def pitch(note):
    return 440 * 2 ** ((note - 69) / 12)


def keys(note, volume):
    """An electric piano: a soft bell on top of the pitch, a slow tremolo."""
    f = pitch(note)

    def sample(t):
        tremolo = 1 - 0.25 * (0.5 + 0.5 * math.sin(2 * math.pi * 4 * t))
        body = math.sin(2 * math.pi * f * t) + 0.2 * math.sin(2 * math.pi * f * 2 * t)
        bell = 0.25 * math.exp(-12 * t) * math.sin(2 * math.pi * f * 7 * t)
        return volume * math.exp(-1.3 * t) * tremolo * (body + bell)

    return sample


def bass(note, volume):
    f = pitch(note)
    return lambda t: volume * math.exp(-1.5 * t) * math.sin(2 * math.pi * f * t)


def kick(volume):
    # A low thump that drops in pitch.
    return lambda t: volume * math.exp(-18 * t) * math.sin(2 * math.pi * (55 + 60 * math.exp(-30 * t)) * t)


def hiss(volume, decay):
    return lambda t: volume * math.exp(-decay * t) * random.uniform(-1, 1)


def swung(beat):
    """Where an eighth-note beat (0, 0.5, 1, ...) lands, swung."""
    whole = math.floor(beat)
    return whole + (SWING if beat - whole else 0)


# The same drums every time this runs.
random.seed(3)

for bar, (root, chord) in enumerate(CHORDS):
    start = bar * BAR

    add(start, BAR, bass(root, 0.45))
    add(start + swung(2.5) * BEAT, 1.5 * BEAT, bass(root + 7, 0.3))

    # The chord on the one and pushed a little before three.
    for beat in (0, swung(1.5)):
        for note in chord:
            add(start + beat * BEAT, 2 * BEAT, keys(note, 0.08))

    for beat in (0, swung(2.5)):
        add(start + beat * BEAT, 0.3, kick(0.55))
    for beat in (1, 3):
        add(start + beat * BEAT, 0.2, hiss(0.12, 25))
    for eighth in range(8):
        add(start + swung(eighth / 2) * BEAT, 0.05, hiss(0.035 if eighth % 2 else 0.05, 90))

    for note, beat, length in MELODY[bar]:
        add(start + swung(beat) * BEAT, length * BEAT + 0.3, keys(note, 0.3))

peak = max(abs(x) for x in out)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.8 * 32767)) for x in out))
