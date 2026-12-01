"""Stage 2 (MIDI): a clean, recognizable arrangement from a MIDI file.

A MIDI file has exact notes, but often far more of them than note blocks can
play clearly (string sections, pads, doubled parts, full drum kits). So the
same reduction as for audio is applied:

    lead     the track that behaves most like a melody (mostly one note at a
             time, in the singing range, many notes, and playing through most
             of the song), reduced to its top line.
             Override with --lead-track N (numbers from the track table).
    fill     where the lead track is silent for a while, the top line of the
             track playing highest there becomes the lead (a piano solo...).
    counter  the next most melody-like track, top line, when it scores well and
             is not just doubling the lead (DOUBLING_SHARE of the same notes).
    choir    the lead track's own extra simultaneous notes (style.choir_voices).
    bass     GM bass programs (32-39), or the lowest-sounding track, reduced
             to its lowest note at a time.
    harmony  all other pitched tracks are reduced to their chord progression
             (same recognizer as audio), voiced on guitar, re-hit on the
             accompaniment's strong attacks.
    drums    channel-10 tracks, every hit (drums are never simplified). Kick,
             snare/clap and hi-hat/ride use the core sounds; toms, tambourine
             and crash-type cymbals get their own pitches (see DRUM_MAP).

Notes in a MIDI file are exact, so they are never snapped to the key; the key
only guides chord recognition.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from arranger import (CLEAN, HOP, SR, Arrangement, Style, _event, arrange_harmony, clear_lead,
                      detect_key, recognize_chords, sounding)
from extractor import BASS_RANGE, ExtractionError, NoteEvent
from midi_io import load_midi
from tempo import TempoMap

# GM drum note -> drum voice (quantizer.DRUMS gives each voice its block and pitch).
DRUM_MAP = {35: "kick", 36: "kick",
            37: "snare", 38: "snare", 39: "snare", 40: "snare",
            42: "hat", 44: "hat", 46: "hat", 51: "hat", 53: "hat", 59: "hat",
            41: "tom_low", 43: "tom_low", 45: "tom_low",
            47: "tom_high", 48: "tom_high", 50: "tom_high",
            54: "tambourine", 56: "tambourine",
            49: "crash", 52: "crash", 55: "crash", 57: "crash"}
COUNTER_MIN_SCORE = 0.55     # counter track's melody shape (coverage ignored) must reach this
MIN_MELODY_NOTES = 16
SFX_PROGRAMS = 112           # GM 112-127: percussive instruments and sound effects
FILL_MIN_S = 2.0             # lead-track silence long enough to fill from another track
FILL_MIN_PITCH = 64          # fill notes must be at least E4 (melody register)
FILL_MIN_MONO = 0.3          # chord-pad tracks (mostly chords) never provide melody
FILL_MIN_SHARE = 0.2         # ... and that track must play that high this often in the gap
ACTIVITY_STEP_S = 0.25      # time resolution for coverage / doubling checks
DOUBLING_SHARE = 0.8         # counter candidate playing the lead's notes this often = a doubling
MELODY_REGISTER = (60, 84)   # mean pitch range of a typical melody (C4..C6)


@dataclass
class TrackInfo:
    index: int
    name: str
    program: int
    is_drum: bool
    notes: int
    mean_pitch: float
    mono: float              # share of notes that start alone (not as part of a chord)
    active: float = 0.0      # share of the song during which the track sounds
    score: float = 0.0       # melody-likeness 0-1, counting coverage (lead choice)
    shape: float = 0.0       # melody-likeness 0-1 ignoring coverage (counter choice)
    role: str = "-"

    def row(self) -> str:
        kind = "drums" if self.is_drum else f"program {self.program:3d}"
        return (f"  [{self.index:2d}] {self.name[:24]:24s} {kind:12s} {self.notes:5d} notes  "
                f"mean pitch {self.mean_pitch:5.1f}  single notes {self.mono:4.0%}  "
                f"plays {self.active:4.0%} of song  "
                f"melody score {self.score:4.2f}  -> {self.role}")


def _mono_share(notes) -> float:
    starts: dict[int, int] = {}
    for n in notes:
        k = round(n.start * 50)          # 20 ms buckets
        starts[k] = starts.get(k, 0) + 1
    return sum(1 for c in starts.values() if c == 1) / max(1, len(starts))


def melody_score(t: TrackInfo, most_active: float = 1.0) -> float:
    """0-1: how much a track looks like a lead melody. A track that plays
    through less of the song than the busiest track (often a doubling of
    the melody in one section only) scores lower."""
    if t.is_drum or t.notes < MIN_MELODY_NOTES or t.program >= SFX_PROGRAMS:
        return 0.0
    lo, hi = MELODY_REGISTER
    off = max(lo - t.mean_pitch, t.mean_pitch - hi, 0.0)
    register = float(np.exp(-(off / 10.0) ** 2))                    # 1 inside C4..C6
    pad_like = 0.5 if 88 <= t.program <= 103 or 48 <= t.program <= 51 else 1.0
    busy = min(1.0, np.log10(t.notes) / 2.5)                         # ~300 notes = 1
    coverage = 0.2 + 0.8 * min(1.0, t.active / max(most_active, 1e-9))
    return float(register * (0.15 + 0.85 * t.mono) * pad_like * busy * coverage)


def top_pitches(notes, grid: np.ndarray) -> np.ndarray:
    """Highest sounding pitch at each grid time, -1 where silent."""
    top = np.full(len(grid), -1)
    for n in notes:
        k = (grid >= n.start) & (grid < n.end)
        top[k] = np.maximum(top[k], n.pitch)
    return top


def doubling_share(a: np.ndarray, b: np.ndarray) -> float:
    """Share of the time both play where they play the same pitch class."""
    both = (a >= 0) & (b >= 0)
    if both.sum() < 8:
        return 0.0
    return float(np.mean((a[both] - b[both]) % 12 == 0))


def describe_tracks(midi) -> list[TrackInfo]:
    grid = np.arange(0.0, max(midi.get_end_time(), ACTIVITY_STEP_S), ACTIVITY_STEP_S)
    tracks = []
    for i, inst in enumerate(midi.instruments):
        notes = inst.notes
        tracks.append(TrackInfo(
            index=i, name=inst.name.strip() or f"track {i}", program=inst.program,
            is_drum=inst.is_drum, notes=len(notes),
            mean_pitch=float(np.mean([n.pitch for n in notes])) if notes else 0.0,
            mono=_mono_share(notes) if notes else 0.0,
            active=float(np.mean(top_pitches(notes, grid) >= 0)) if notes else 0.0))
    most_active = max((t.active for t in tracks if not t.is_drum), default=1.0)
    for t in tracks:
        t.score = melody_score(t, most_active)
        t.shape = melody_score(t, t.active)    # coverage factor = 1
    return tracks


def line(notes, tmap: TempoMap, pick: str) -> tuple[list[tuple], list]:
    """One note per grid step: the highest (pick="top") or lowest ("bottom").
    A new note cuts the previous one short. Returns (line, leftover notes)."""
    by_step: dict[int, list] = {}
    for n in notes:
        by_step.setdefault(tmap.step(n.start), []).append(n)
    steps = sorted(by_step)
    out, rest = [], []
    for i, s in enumerate(steps):
        group = sorted(by_step[s], key=lambda n: n.pitch, reverse=(pick == "top"))
        chosen, others = group[0], group[1:]
        rest += others
        end = max(tmap.step(chosen.end), s + 1)
        if i + 1 < len(steps):
            end = min(end, steps[i + 1])
        out.append((s, end, chosen.pitch, chosen.velocity / 127))
    return out, rest


def chroma_from_notes(notes, duration: float) -> tuple[np.ndarray, np.ndarray]:
    """12 x frames chroma (frames of HOP/SR seconds, like the audio path)."""
    frames = int(duration * SR / HOP) + 1
    chroma = np.zeros((12, frames))
    for n in notes:
        a, b = int(n.start * SR / HOP), max(int(n.end * SR / HOP), int(n.start * SR / HOP) + 1)
        chroma[n.pitch % 12, a:b] += n.velocity / 127
    energy = chroma.sum(axis=0)
    peak = chroma.max(axis=0, keepdims=True)
    return np.where(peak > 0, chroma / np.maximum(peak, 1e-9), 0.0), energy


def accompaniment_onsets(notes, tmap: TempoMap) -> dict[int, float]:
    """Grid step -> 0-1 attack strength (summed velocity of notes starting there)."""
    raw: dict[int, float] = {}
    for n in notes:
        s = tmap.step(n.start)
        raw[s] = raw.get(s, 0.0) + n.velocity / 127
    top = float(np.percentile(list(raw.values()), 95)) if raw else 1.0
    return {s: min(1.0, v / top) for s, v in raw.items()}


def melody_fill(insts, lead_top: np.ndarray, grid: np.ndarray, candidates: list[int],
                tmap: TempoMap) -> tuple[list[NoteEvent], set[int]]:
    """Lead notes for the stretches where the lead track is silent.

    Arrangers often hand the melody to another instrument for a section (a
    piano solo, a different synth). For every silence of the lead track of at
    least FILL_MIN_S, the track with the most high notes (>= FILL_MIN_PITCH)
    there provides its top line; only tracks that play single notes at least
    FILL_MIN_MONO of the time qualify, so a pad's top note never becomes melody.
    Returns the fill notes and the grid steps they cover."""
    events: list[NoteEvent] = []
    covered: set[int] = set()
    silent = np.append(lead_top < 0, False)
    start = None
    for i, quiet in enumerate(silent):
        if quiet and start is None:
            start = i
        elif not quiet and start is not None:
            a, b = grid[start], grid[i - 1] + ACTIVITY_STEP_S
            start = None
            if b - a < FILL_MIN_S:
                continue
            window = (grid >= a) & (grid < b)
            best, share = None, FILL_MIN_SHARE
            for k in candidates:
                high = float(np.mean(top_pitches(insts[k].notes, grid[window]) >= FILL_MIN_PITCH))
                if high > share:
                    best, share = k, high
            if best is None:
                continue
            notes = [n for n in insts[best].notes if a <= n.start < b]
            for s, e, p, st in line(notes, tmap, "top")[0]:
                if p >= FILL_MIN_PITCH:
                    events.append(_event(tmap, s, e, p, st, "lead"))
            covered.update(range(tmap.step(a), tmap.step(b) + 1))
    return events, covered


def arrange_midi(path: Path, tmap: TempoMap, style: Style = CLEAN,
                 lead_track: int | None = None) -> tuple[Arrangement, list[TrackInfo]]:
    """Entry point. Returns the arrangement and the annotated track table."""
    try:
        midi = load_midi(path)
    except Exception as exc:
        raise ExtractionError(f"Could not read MIDI file {path}: {exc}") from exc
    tracks = describe_tracks(midi)
    insts = midi.instruments
    if lead_track is not None and not (0 <= lead_track < len(insts)) :
        raise ExtractionError(f"--lead-track {lead_track} does not exist (0-{len(insts) - 1})")

    pitched = [t for t in tracks if not t.is_drum and t.notes]
    bass_ids = {t.index for t in pitched if 32 <= t.program <= 39}
    if not bass_ids and pitched:
        low = min(pitched, key=lambda t: t.mean_pitch)
        if low.mean_pitch <= BASS_RANGE[1] - 3:
            bass_ids = {low.index}
    melodic = sorted((t for t in pitched if t.index not in bass_ids), key=lambda t: -t.score)
    counters = sorted(melodic, key=lambda t: -t.shape)
    if lead_track is not None:
        lead_id = lead_track
    elif melodic and melodic[0].score > 0:
        lead_id = melodic[0].index
    else:
        raise ExtractionError("No melody-like track found in the MIDI file; pass --lead-track N.")
    grid = np.arange(0.0, max(midi.get_end_time(), ACTIVITY_STEP_S), ACTIVITY_STEP_S)
    lead_top = top_pitches(insts[lead_id].notes, grid)
    counter_id = next((t.index for t in counters
                       if t.index != lead_id and t.shape >= COUNTER_MIN_SCORE
                       and doubling_share(top_pitches(insts[t.index].notes, grid), lead_top)
                       < DOUBLING_SHARE), None)

    events: list[NoteEvent] = []
    lead_line, lead_rest = line(insts[lead_id].notes, tmap, "top")
    events += [_event(tmap, s, e, p, st, "lead") for s, e, p, st in lead_line]
    # The counter-melody may take over the lead where the lead track rests; it
    # then yields those steps (no double melody).
    others = [t.index for t in pitched if t.index not in bass_ids and t.mono >= FILL_MIN_MONO
              and t.program < SFX_PROGRAMS and t.index != lead_id]
    fill, filled = melody_fill(insts, lead_top, grid, others, tmap)
    events += fill
    lead_sound = sounding(events, tmap)

    if counter_id is not None:
        counter_line = [n for n in line(insts[counter_id].notes, tmap, "top")[0]
                        if n[0] not in filled]
        if len(counter_line) < MIN_MELODY_NOTES:   # it all moved to the lead: no deck for leftovers
            counter_line, counter_id = [], None
        events += [_event(tmap, s, e, p, st, "counter", "bit") for s, e, p, st in counter_line]

    # choir: the lead track's own extra notes, below the lead, style.choir_voices per step
    per_step: dict[int, list] = {}
    for n in lead_rest:
        per_step.setdefault(tmap.step(n.start), []).append(n)
    for s, group in per_step.items():
        for n in sorted(group, key=lambda n: -n.pitch)[:style.choir_voices]:
            p = n.pitch
            while s in lead_sound and p >= lead_sound[s]:
                p -= 12
            e = max(tmap.step(n.end), s + 1)
            events.append(_event(tmap, s, e, p, n.velocity / 127, "choir", "flute" if p >= 66 else "harp"))

    lo, hi = BASS_RANGE
    bass_notes = [n for i in bass_ids for n in insts[i].notes]
    for s, e, p, st in line(bass_notes, tmap, "bottom")[0]:
        while p > hi:
            p -= 12
        while p < lo:
            p += 12
        events.append(_event(tmap, s, e, p, st, "bass"))

    used = {lead_id, *bass_ids} | ({counter_id} if counter_id is not None else set())
    accomp = [n for t in pitched if t.index not in used for n in insts[t.index].notes]
    harmony_source = accomp or [n for t in pitched for n in insts[t.index].notes]
    chroma, energy = chroma_from_notes(harmony_source, midi.get_end_time())
    key = detect_key(chroma_from_notes([n for t in pitched for n in insts[t.index].notes],
                                       midi.get_end_time())[0])
    chords = recognize_chords(chroma, energy, tmap, key, tmap.step(midi.get_end_time()))
    harmony = arrange_harmony(accompaniment_onsets(harmony_source, tmap), tmap, chords,
                              style.chord_min_onset)
    events += clear_lead(harmony, lead_sound, tmap)

    drums = []
    for t in tracks:
        if t.is_drum:
            for n in insts[t.index].notes:
                hint = DRUM_MAP.get(n.pitch)
                if hint:
                    drums.append(NoteEvent(n.start, n.end - n.start, n.pitch, n.velocity,
                                           "drum", hint))
    events += drums

    for t in tracks:
        t.role = ("lead" if t.index == lead_id else "counter" if t.index == counter_id
                  else "bass" if t.index in bass_ids else "drums" if t.is_drum
                  else "chords" if t.notes else "-")
    return Arrangement(key, chords, events), tracks
