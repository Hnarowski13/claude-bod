# Makes break.wav, the gentle music that loops quietly through a focus
# session's break: slow, soft chords, original.
# Usage: python3 sounds/make-break.py sounds/break.wav
import math
import struct
import sys
import wave

# Low enough that the file stays under the 1 MiB a clip may be.
RATE = 16000
BEAT = 60 / 66
BAR = 4 * BEAT

# One bar each: a low root, then the soft chord above it. Notes are MIDI
# numbers: 60 is middle C.
FMAJ7 = (41, (57, 60, 64, 69))
EM7 = (40, (55, 59, 62, 67))
DM7 = (38, (57, 60, 62, 65))
CMAJ7 = (36, (55, 59, 64, 67))
CHORDS = [FMAJ7, EM7, DM7, CMAJ7, FMAJ7, EM7, DM7, (43, (55, 59, 62, 65))]

out = [0.0] * int(BAR * len(CHORDS) * RATE)


def add(start, seconds, sample, attack=0.004, release=0.03):
    """Mixes sample(t) in at `start`. What rings past the end carries on at
    the beginning, so the loop has no seam."""
    first = int(start * RATE)
    for i in range(int(seconds * RATE)):
        t = i / RATE
        fade = min(1, t / attack, (seconds - t) / release)
        out[(first + i) % len(out)] += sample(t) * fade


def pitch(note):
    return 440 * 2 ** ((note - 69) / 12)


def pad(note, volume):
    """A soft held note: two sines a hair apart, so it slowly shimmers."""
    f = pitch(note)
    return lambda t: volume * (math.sin(2 * math.pi * f * t) + 0.6 * math.sin(2 * math.pi * f * 1.003 * t))


for bar, (root, chord) in enumerate(CHORDS):
    start = bar * BAR
    add(start, BAR + 0.8, pad(root, 0.25), attack=0.8, release=0.9)
    for note in chord:
        add(start, BAR + 0.8, pad(note, 0.09), attack=1.2, release=1.2)

peak = max(abs(x) for x in out)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.8 * 32767)) for x in out))
