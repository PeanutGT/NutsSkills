"""Read MIDI files robustly.

pretty_midi only honours tempo, key and time-signature events in the first
track of a type-1 file. Many exported or converted MIDI files put the tempo
somewhere else (TheFatRat - Unity from MIDIShow sets 210 BPM in track 1), and
pretty_midi then silently falls back to 120 BPM: every note time and the
song length come out wrong. `load_midi` moves those meta events into the
first track before parsing. Files are only parsed, never executed.
"""

from __future__ import annotations

import io
import warnings
from pathlib import Path

GLOBAL_META = {"set_tempo", "time_signature", "key_signature"}


def load_midi(path: Path):
    import mido
    import pretty_midi

    midi = mido.MidiFile(str(path))
    if midi.type == 1 and len(midi.tracks) > 1:
        moved = []
        for i, track in enumerate(midi.tracks):
            tick, keep = 0, []
            pending = 0                       # delta time of removed events
            for msg in track:
                tick += msg.time
                if i > 0 and msg.is_meta and msg.type in GLOBAL_META:
                    moved.append((tick, msg))
                    pending += msg.time
                    continue
                keep.append(msg.copy(time=msg.time + pending))
                pending = 0
            track[:] = keep
        if moved:
            # rebuild track 0 with absolute times, merge, convert back to deltas
            first = midi.tracks[0]
            absolute, tick = [], 0
            for msg in first:
                tick += msg.time
                absolute.append((tick, msg))
            absolute += moved
            absolute.sort(key=lambda e: (e[0], e[1].type != "set_tempo"))
            end = [e for e in absolute if e[1].type == "end_of_track"]
            body = [e for e in absolute if e[1].type != "end_of_track"]
            if end:
                body.append((max(t for t, _ in absolute), end[0][1]))
            first.clear()
            last = 0
            for t, msg in body:
                first.append(msg.copy(time=t - last))
                last = t
    buffer = io.BytesIO()
    midi.save(file=buffer)
    buffer.seek(0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return pretty_midi.PrettyMIDI(buffer)
