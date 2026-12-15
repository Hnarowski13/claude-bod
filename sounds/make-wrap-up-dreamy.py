# Makes wrap-up-dreamy.wav, one of the tunes that take turns looping through
# a focus session's wrap-up: an original, mellow late-night synth tune, a
# soft round lead over warm held chords, a slow bass and a brushed beat.
# Usage: python3 sounds/make-wrap-up-dreamy.py sounds/wrap-up-dreamy.wav
import math
import random
import struct
import sys
import wave

# Low enough that the file stays under the 1 MiB a clip may be.
RATE = 16000
BEAT = 60 / 84
BAR = 4 * BEAT

# One bar each: the bass note, then the chord held above it. Notes are MIDI
# numbers: 60 is middle C.
EBMAJ7 = (39, (55, 58, 62, 63))
CM9 = (36, (55, 58, 62, 63))
ABMAJ7 = (44, (55, 60, 63, 67))
BB6 = (46, (55, 58, 62, 65))
GM7 = (43, (55, 58, 62, 65))
CHORDS = [EBMAJ7, CM9, ABMAJ7, BB6, EBMAJ7, GM7, ABMAJ7, BB6, CM9]

# The tune, one bar each, as (note, beat it starts on, how many beats it lasts).
MELODY = [
    [(70, 0, 1.5), (74, 1.5, 1), (75, 2.5, 1.5)],
    [(74, 0, 2), (70, 2.5, 1.5)],
    [(72, 0, 1), (75, 1, 1), (79, 2, 2)],
    [(77, 0, 3), (74, 3, 1)],
    [(75, 0, 1.5), (79, 1.5, 1), (82, 2.5, 1.5)],
    [(79, 0, 1), (77, 1, 1), (74, 2, 2)],
    [(75, 0, 1.5), (72, 1.5, 1), (75, 2.5, 1.5)],
    [(74, 0, 4)],
    [(None, 0, 2), (67, 2, 1), (70, 3, 1)],
]

out = [0.0] * int(BAR * len(CHORDS) * RATE)


def add(start, seconds, sample, attack=0.01, release=0.08):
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
    """A warm held note: two sines a hair apart, so it slowly shimmers."""
    f = pitch(note)
    return lambda t: volume * (math.sin(2 * math.pi * f * t) + 0.7 * math.sin(2 * math.pi * f * 1.004 * t))


def lead(note, volume):
    """A soft, round lead with a gentle vibrato that comes in late."""
    f = pitch(note)

    def sample(t):
        vibrato = 0.004 * min(1, t / 0.6) * math.sin(2 * math.pi * 5 * t)
        phase = 2 * math.pi * f * (t + vibrato / (2 * math.pi * 5))
        return volume * math.exp(-0.6 * t) * (math.sin(phase) + 0.15 * math.sin(2 * phase))

    return sample


def bass(note, volume):
    f = pitch(note)
    return lambda t: volume * math.exp(-1.2 * t) * math.sin(2 * math.pi * f * t)


def kick(volume):
    return lambda t: volume * math.exp(-16 * t) * math.sin(2 * math.pi * (50 + 50 * math.exp(-30 * t)) * t)


def brush(volume, decay):
    return lambda t: volume * math.exp(-decay * t) * random.uniform(-1, 1)


# The same brushes every time this runs.
random.seed(4)

for bar, (root, chord) in enumerate(CHORDS):
    start = bar * BAR

    for note in chord:
        add(start, BAR + 0.6, pad(note, 0.05), attack=0.5, release=0.6)

    add(start, 2.5 * BEAT, bass(root, 0.5))
    add(start + 2.5 * BEAT, 1.5 * BEAT, bass(root + 7, 0.3))

    for beat in (0, 2.5):
        add(start + beat * BEAT, 0.3, kick(0.45))
    for beat in (1, 3):
        add(start + beat * BEAT, 0.25, brush(0.08, 14))
    for half in range(8):
        add(start + half * BEAT / 2, 0.05, brush(0.025, 80))

    for note, beat, length in MELODY[bar]:
        if note is not None:
            add(start + beat * BEAT, length * BEAT + 0.4, lead(note, 0.3), attack=0.03, release=0.3)

peak = max(abs(x) for x in out)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(x / peak * 0.8 * 32767)) for x in out))
