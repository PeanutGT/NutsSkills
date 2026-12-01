"""Stage 2 (stems): turn separated stems into a clean, beat-aligned arrangement.

Raw polyphonic transcription of a full production gives hundreds of wrong or
smeared notes, which sounds messy on note blocks. Instead, each part is
reduced to what a note block band can play clearly:

    lead     one note at a time. The vocal line comes from CREPE pitch tracking
             (torchcrepe) on the vocals stem. Where nobody sings for a while,
             the top line of the "other" stem (the synth hook in a drop) takes
             over, transcribed with basic-pitch.
    counter  the synth hook WHILE someone sings (it used to be thrown away),
             one note at a time, on its own deck with the "bit" synth timbre.
    choir    the other voices of the melody layers: vocal harmonies / backing
             choir (basic-pitch on the vocals stem) and the stacked notes of the
             upper synth register (thirds, octaves, high stabs), up to 3 per
             step, always kept below the lead so the lead stays on top.
    bass     one note at a time: basic-pitch on the bass stem, loudest note wins.
    harmony  the chord progression, not the individual pad notes: beat-
             synchronous chroma of the other + bass stems is matched against
             major/minor triads with a Viterbi smoother and a bias toward the
             song's key. Each chord is played as a 3-note voicing that moves
             as little as possible, on the rhythm of the other stem's onsets.
    drums    unchanged (onset classifier in extractor.py).

Every pitched note is snapped to the detected key (or to the current chord),
and all notes are placed on the 16th-note grid of the song's TempoMap, so the
parts line up with each other and with the drums.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from extractor import (BASS_RANGE, NoteEvent, extract_drums,
                       transcribe)
from tempo import TempoMap

SR = 22050
HOP = 512

# Krumhansl-Kessler key profiles.
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

CHORD_STAY = 0.85            # Viterbi self-transition probability per beat
CHORD_DIATONIC_BONUS = 1.5   # likelihood multiplier for chords that fit the key
CHORD_MIN_ENERGY = 0.08      # beats quieter than this (relative) get no chord
VOICING_RANGE = (48, 64)     # C3..E4 on guitar: under the melody, above the bass
VOICING_CENTER = 57
CHORD_INSTRUMENT = "guitar"  # a different timbre and register from the pling melody
LEAD_VOICED = 0.5            # CREPE periodicity threshold for "someone sings"
FILL_GAP_STEPS = 8           # vocal silence (in 16ths) before the synth hook takes over
MIN_LEVEL_DB = -45.0         # frames quieter than this (relative to peak) are unvoiced
RETRIGGER_MIN_ONSET = 0.25   # bass-stem onset strength that re-attacks a held note
LEAD_CLEARANCE = 2           # chord tones this close below the lead are dropped
KEY_MIN_CONFIDENCE = 0.70    # key-profile correlation needed to trust the key
KEY_MIN_MARGIN = 0.03        # and its lead over the runner-up scale


@dataclass(frozen=True)
class Style:
    """How much of the recording to keep.

    CLEAN (default) aims at a clean, recognizable note block version: the
    melody stays on top, with one harmony voice at most and chord hits only
    on strong accents. FULL (--full) keeps as much as the analysis finds.
    Drums are never simplified in either style: every hit is kept."""
    choir_voices: int            # harmony voices of the melody layers per step
    choir_min_level: float       # quieter than this share of the loud notes = left out
    chord_min_onset: float       # accompaniment onset strength that re-hits a chord


CLEAN = Style(choir_voices=1, choir_min_level=0.6, chord_min_onset=0.4)
FULL = Style(choir_voices=3, choir_min_level=0.45, chord_min_onset=0.2)


@dataclass(frozen=True)
class Key:
    tonic: int               # pitch class 0-11
    minor: bool
    confidence: float        # correlation of the best profile, -1..1
    margin: float = 1.0      # lead over the best key with a different scale

    @property
    def confident(self) -> bool:
        """Only a clear key is used to snap notes and bias chords. An ambiguous
        one (e.g. A major 0.604 vs A minor 0.601 for a song that uses both C
        and C#) would push real notes a semitone out of tune."""
        return self.confidence >= KEY_MIN_CONFIDENCE and self.margin >= KEY_MIN_MARGIN

    @property
    def scale(self) -> set[int]:
        steps = MINOR_SCALE if self.minor else MAJOR_SCALE
        return {(self.tonic + s) % 12 for s in steps}

    def __str__(self) -> str:
        name = f"{NOTE_NAMES[self.tonic]} {'minor' if self.minor else 'major'}"
        return name if self.confident else name + " (ambiguous, notes not snapped)"


@dataclass(frozen=True)
class Chord:
    start_step: int
    end_step: int
    root: int                # pitch class
    minor: bool

    @property
    def tones(self) -> tuple[int, int, int]:
        third = 3 if self.minor else 4
        return (self.root, (self.root + third) % 12, (self.root + 7) % 12)

    @property
    def name(self) -> str:
        return NOTE_NAMES[self.root] + ("m" if self.minor else "")


@dataclass
class Arrangement:
    key: Key
    chords: list[Chord]
    notes: list[NoteEvent]


# --------------------------------------------------------------------------
# Audio helpers
# --------------------------------------------------------------------------

def load(wav: Path, sr: int = SR) -> np.ndarray:
    import librosa
    y, _ = librosa.load(str(wav), sr=sr, mono=True)
    return y


def chroma(y: np.ndarray) -> np.ndarray:
    import librosa
    harmonic = librosa.effects.harmonic(y, margin=2.0)
    return librosa.feature.chroma_cqt(y=harmonic, sr=SR, hop_length=HOP)


def frame_times(n: int) -> np.ndarray:
    return np.arange(n) * HOP / SR


def onset_steps(y: np.ndarray, tmap: TempoMap) -> dict[int, float]:
    """Grid step -> onset strength (0-1) for the onsets of one stem."""
    import librosa
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    peaks = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP,
                                       backtrack=False, delta=0.1)
    # Place each attack where it starts (the envelope minimum before the peak;
    # the peak itself lands a frame or two late), but rate it by its peak.
    starts = librosa.onset.onset_backtrack(peaks, env)
    top = float(env.max()) or 1.0
    steps: dict[int, float] = {}
    for start, peak in zip(starts, peaks):
        s = tmap.step(start * HOP / SR)
        steps[s] = max(steps.get(s, 0.0), float(env[peak]) / top)
    return steps


# --------------------------------------------------------------------------
# Key and chords
# --------------------------------------------------------------------------

def detect_key(chroma_frames: np.ndarray) -> Key:
    profile = chroma_frames.mean(axis=1)
    scored = []
    for tonic in range(12):
        for minor, ref in ((False, MAJOR_PROFILE), (True, MINOR_PROFILE)):
            scored.append((float(np.corrcoef(profile, np.roll(ref, tonic))[0, 1]), tonic, minor))
    scored.sort(reverse=True)
    best_score, tonic, minor = scored[0]
    best_scale = Key(tonic, minor, best_score).scale
    # Relative keys share a scale (C major = A minor), so the runner-up must differ in notes.
    rival = next((sc for sc, t, m in scored[1:] if Key(t, m, sc).scale != best_scale), -1.0)
    return Key(tonic, minor, best_score, best_score - rival)


def chord_templates() -> list[tuple[int, bool, np.ndarray]]:
    out = []
    for root in range(12):
        for minor in (False, True):
            t = np.zeros(12)
            for i in (0, 3 if minor else 4, 7):
                t[(root + i) % 12] = 1.0
            t[root] += 0.3                       # roots tend to be strongest
            out.append((root, minor, t / np.linalg.norm(t)))
    return out


def recognize_chords(chroma_frames: np.ndarray, energy: np.ndarray, tmap: TempoMap,
                     key: Key, last_step: int) -> list[Chord]:
    """One chord label per beat, smoothed with Viterbi; None-chord beats are skipped."""
    import librosa
    sub = tmap.subdivision
    times = frame_times(chroma_frames.shape[1])
    first_beat = int(np.floor(tmap.beat_position(times[0])))
    last_beat = int(np.ceil(last_step / sub))
    beats = list(range(max(first_beat, 0), last_beat))
    if not beats:
        return []
    templates = chord_templates()
    diatonic = _diatonic_triads(key)
    loud = float(np.percentile(energy, 95)) or 1.0

    obs = np.zeros((len(templates) + 1, len(beats)))
    for j, b in enumerate(beats):
        lo, hi = tmap.seconds_at(b), tmap.seconds_at(b + 1)
        mask = (times >= lo) & (times < hi)
        if not mask.any():
            obs[-1, j] = 1.0
            continue
        vec = chroma_frames[:, mask].mean(axis=1)
        level = float(energy[mask].mean()) / loud
        vec = vec / (np.linalg.norm(vec) + 1e-9)
        for i, (root, minor, t) in enumerate(templates):
            score = max(float(vec @ t), 1e-3) ** 4
            if key.confident and (root, minor) in diatonic:
                score *= CHORD_DIATONIC_BONUS
            obs[i, j] = score
        obs[-1, j] = 1.0 if level < CHORD_MIN_ENERGY else 0.01
    obs /= obs.sum(axis=0, keepdims=True)
    trans = librosa.sequence.transition_loop(obs.shape[0], CHORD_STAY)
    path = librosa.sequence.viterbi(obs, trans)

    chords: list[Chord] = []
    for j, state in enumerate(path):
        if state == len(templates):
            continue
        root, minor, _ = templates[state]
        start, end = beats[j] * sub, (beats[j] + 1) * sub
        if chords and chords[-1].end_step == start and (chords[-1].root, chords[-1].minor) == (root, minor):
            chords[-1] = Chord(chords[-1].start_step, end, root, minor)
        else:
            chords.append(Chord(start, end, root, minor))
    return chords


def _diatonic_triads(key: Key) -> set[tuple[int, bool]]:
    scale = MINOR_SCALE if key.minor else MAJOR_SCALE
    triads = set()
    for i in range(7):
        root = scale[i]
        third = (scale[(i + 2) % 7] - root) % 12
        fifth = (scale[(i + 4) % 7] - root) % 12
        if fifth == 7:
            triads.add(((key.tonic + root) % 12, third == 3))
    return triads


def chord_at(chords: list[Chord], step: int) -> Chord | None:
    for c in chords:
        if c.start_step <= step < c.end_step:
            return c
    return None


def snap_pitch(pitch: int, key: Key, chord: Chord | None) -> int:
    if not key.confident:
        return pitch
    allowed = set(key.scale) | (set(chord.tones) if chord else set())
    if pitch % 12 in allowed:
        return pitch
    for delta in (-1, 1, -2, 2):
        if (pitch + delta) % 12 in allowed:
            return pitch + delta
    return pitch


# --------------------------------------------------------------------------
# Monophonic lines (CREPE)
# --------------------------------------------------------------------------

def pitch_track(y: np.ndarray, fmin: float, fmax: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(times, midi pitch, periodicity) at 10 ms hops, with quiet frames zeroed."""
    import librosa
    import torch  # noqa: F401
    import torchcrepe

    import resources
    resources.limit_torch(int(__import__("os").environ.get("OMP_NUM_THREADS", resources.default_threads())))
    y16 = librosa.resample(y, orig_sr=SR, target_sr=16000)
    audio = torch.tensor(y16, dtype=torch.float32)[None]
    hop = 160
    pitch, periodicity = torchcrepe.predict(
        audio, 16000, hop, fmin, fmax, model="tiny", return_periodicity=True,
        batch_size=1024, device="cpu", decoder=torchcrepe.decode.viterbi, pad=True)
    periodicity = torchcrepe.filter.median(periodicity, 3)[0].numpy()
    hz = pitch[0].numpy()
    rms = librosa.feature.rms(y=y16, frame_length=1024, hop_length=hop)[0]
    n = min(len(hz), len(rms))
    hz, periodicity, rms = hz[:n], periodicity[:n], rms[:n]
    db = 20 * np.log10(rms / (rms.max() + 1e-9) + 1e-9)
    periodicity = np.where(db < MIN_LEVEL_DB, 0.0, periodicity)
    midi = 69 + 12 * np.log2(np.maximum(hz, 1e-3) / 440.0)
    return np.arange(n) * hop / 16000, midi, periodicity


def step_pitches(times: np.ndarray, midi: np.ndarray, voiced: np.ndarray,
                 tmap: TempoMap) -> dict[int, int]:
    """Grid step -> median pitch, for steps that are mostly voiced."""
    steps = np.array([tmap.step(t) for t in times])
    out: dict[int, int] = {}
    for s in np.unique(steps):
        mask = steps == s
        if voiced[mask].mean() >= 0.5:
            out[int(s)] = int(round(float(np.median(midi[mask & voiced]))))
    return out


def line_to_notes(pitches: dict[int, int], onsets: dict[int, float]) -> list[tuple[int, int, int, float]]:
    """Merge steps into notes [(start_step, end_step, pitch, strength)].

    A new note starts when the pitch changes, after a gap, or on an onset of
    the stem within one step (a re-sung syllable on the same pitch). A
    one-step note is only absorbed when it lies strictly between its two
    neighbours' pitches (a slide); real 16th-note passing notes are kept.
    """
    def attack(step: int) -> bool:
        return step in onsets or (step + 1) in onsets

    notes: list[list] = []
    for s in sorted(pitches):
        p = pitches[s]
        if notes and notes[-1][1] == s and notes[-1][2] == p and not attack(s):
            notes[-1][1] = s + 1
        else:
            notes.append([s, s + 1, p, onsets.get(s, onsets.get(s + 1, 0.3))])
    cleaned: list[list] = []
    for i, n in enumerate(notes):
        nxt = notes[i + 1] if i + 1 < len(notes) else None
        slide = (n[1] - n[0] == 1 and not attack(n[0]) and cleaned and nxt
                 and cleaned[-1][1] == n[0] and nxt[0] == n[1]
                 and min(cleaned[-1][2], nxt[2]) < n[2] < max(cleaned[-1][2], nxt[2]))
        if slide:
            cleaned[-1][1] = n[1]
            continue
        cleaned.append(n)
    return [tuple(n) for n in cleaned]


def monophonic(notes: list[tuple[float, float, int, int]], tmap: TempoMap,
               floor: float = 0.35) -> list[tuple[int, int, int, float]]:
    """One note at a time on the grid: [(start_step, end_step, pitch, strength)].

    Notes starting on the same step: the loudest wins. A note that starts
    while another still rings CUTS the earlier one short instead of being
    dropped. Dropping it lost most 16th-note off-beats, because transcribed
    notes usually ring into the next attack. Notes quieter than `floor` of
    the loud ones (90th percentile) are bleed and are removed first.
    """
    if not notes:
        return []
    loud = float(np.percentile([n[3] for n in notes], 90))
    by_step: dict[int, tuple[float, float, int, int]] = {}
    for n in notes:
        if n[3] < loud * floor:
            continue
        s = tmap.step(n[0])
        if s not in by_step or n[3] > by_step[s][3]:
            by_step[s] = n
    steps = sorted(by_step)
    out = []
    for i, s in enumerate(steps):
        start, dur, pitch, vel = by_step[s]
        end = max(tmap.step(start + dur), s + 1)
        if i + 1 < len(steps):
            end = min(end, steps[i + 1])
        out.append((s, end, pitch, vel / 127))
    return out


def retrigger(line: list[tuple[int, int, int, float]], onsets: dict[int, float],
              min_strength: float = RETRIGGER_MIN_ONSET) -> list[tuple[int, int, int, float]]:
    """Split a held note wherever the stem has a fresh attack inside it.

    Transcribers often report a pumping 16th-note bass on one pitch as one
    long note; the stem's onsets bring the repeated attacks back."""
    out = []
    for s, e, p, st in line:
        cuts = [k for k in range(s + 1, e) if onsets.get(k, 0.0) >= min_strength]
        bounds = [s, *cuts, e]
        for a, b in zip(bounds, bounds[1:]):
            out.append((a, b, p, st if a == s else onsets[a]))
    return out


# --------------------------------------------------------------------------
# Parts
# --------------------------------------------------------------------------

def _event(tmap: TempoMap, start: int, end: int, pitch: int, strength: float,
           role: str, hint: str | None = None) -> NoteEvent:
    t0, t1 = tmap.step_seconds(start), tmap.step_seconds(end)
    velocity = int(np.clip(50 + 77 * strength, 1, 127))
    return NoteEvent(t0, max(t1 - t0, 0.05), pitch, velocity, role, hint)


def arrange_lead(vocals: Path, other_notes: list, tmap: TempoMap, key: Key,
                 chords: list[Chord]) -> tuple[list[NoteEvent], list[NoteEvent]]:
    """Returns (lead, counter). The vocal line is the lead; the synth top line
    is the lead where nobody sings and the counter-melody where someone does."""
    y = load(vocals)
    times, midi, per = pitch_track(y, 80.0, 1200.0)
    voiced = per >= LEAD_VOICED
    vocal_notes = line_to_notes(step_pitches(times, midi, voiced, tmap), onset_steps(y, tmap))
    vocal_notes = [n for n in vocal_notes if n[1] - n[0] >= 1]

    sung = set()
    for s, e, _, _ in vocal_notes:
        sung.update(range(s - FILL_GAP_STEPS // 2, e + FILL_GAP_STEPS // 2))

    hook = monophonic([n for n in other_notes if n[2] >= 60], tmap)
    lead = [_event(tmap, s, e, snap_pitch(p, key, chord_at(chords, s)), st, "lead")
            for s, e, p, st in vocal_notes]
    counter = []
    for s, e, pitch, strength in hook:
        pitch = snap_pitch(pitch, key, chord_at(chords, s))
        if s in sung:
            counter.append(_event(tmap, s, e, pitch, strength, "counter", "bit"))
            continue
        e = next((k for k in range(s + 1, e) if k in sung), e)   # stop before the singer returns
        lead.append(_event(tmap, s, e, pitch, strength, "lead"))
    return lead, counter


def sounding(events: list[NoteEvent], tmap: TempoMap) -> dict[int, int]:
    """Grid step -> pitch of the monophonic line sounding there."""
    out: dict[int, int] = {}
    for n in sorted(events, key=lambda n: n.start_sec):
        a = tmap.step(n.start_sec)
        for k in range(a, max(tmap.step(n.start_sec + n.duration_sec), a + 1)):
            out[k] = n.midi_pitch
    return out


def arrange_choir(vocal_notes: list, other_notes: list, lines: list[dict[int, int]],
                  lead: dict[int, int], tmap: TempoMap, key: Key,
                  chords: list[Chord], style: Style = CLEAN) -> list[NoteEvent]:
    """The simultaneous voices the monophonic lines leave out.

    Candidates are every basic-pitch note of the vocals stem and of the upper
    register (>= C4) of the other stem. A candidate is skipped if it is the
    note a line (lead / counter) already plays on that step, or bleed (quieter
    than style.choir_min_level of the loud notes). Up to style.choir_voices per step, the
    loudest first; any voice at or above the lead drops an octave, so the lead
    stays the top voice."""
    def loud_enough(notes: list) -> list:
        if not notes:
            return []
        ref = float(np.percentile([n[3] for n in notes], 90))
        return [n for n in notes if n[3] >= ref * style.choir_min_level]

    candidates = loud_enough(vocal_notes) + loud_enough([n for n in other_notes if n[2] >= 60])
    per_step: dict[int, list] = {}
    for start, dur, pitch, vel in candidates:
        s = tmap.step(start)
        if any(line.get(s) is not None and (line[s] - pitch) % 12 == 0 for line in lines):
            continue
        per_step.setdefault(s, []).append((start, dur, pitch, vel))
    events = []
    for s, notes in per_step.items():
        taken: set[int] = set()
        for start, dur, pitch, vel in sorted(notes, key=lambda n: -n[3]):
            p = snap_pitch(pitch, key, chord_at(chords, s))
            while s in lead and p >= lead[s]:
                p -= 12
            if p % 12 in taken:
                continue
            taken.add(p % 12)
            e = max(tmap.step(start + dur), s + 1)
            events.append(_event(tmap, s, e, p, vel / 127, "choir", "flute" if p >= 66 else "harp"))
            if len(taken) == style.choir_voices:
                break
    return events


def clear_lead(harmony: list[NoteEvent], lead: dict[int, int], tmap: TempoMap) -> list[NoteEvent]:
    """Drop chord tones that reach into the lead's register (within
    LEAD_CLEARANCE semitones below it, or above it) while the lead sounds."""
    return [n for n in harmony
            if (s := tmap.step(n.start_sec)) not in lead or n.midi_pitch < lead[s] - LEAD_CLEARANCE]


def arrange_bass(bass: Path, tmap: TempoMap, key: Key, chords: list[Chord]) -> list[NoteEvent]:
    """One bass note at a time. basic-pitch handles synth bass far better than
    CREPE here; `monophonic` keeps every attack (cutting the previous note), then each note
    is put on the grid, snapped to the key or chord, and kept in bass range."""
    import pretty_midi
    lo, hi = BASS_RANGE
    raw = transcribe(bass, min_hz=pretty_midi.note_number_to_hz(lo) * 0.97,
                     max_hz=pretty_midi.note_number_to_hz(hi) * 1.03)
    events: list[NoteEvent] = []
    line = monophonic([n for n in raw if lo <= n[2] <= hi], tmap)
    for s, e, pitch, strength in retrigger(line, onset_steps(load(bass), tmap)):
        p = snap_pitch(pitch, key, chord_at(chords, s))
        while p > hi:
            p -= 12
        while p < lo:
            p += 12
        events.append(_event(tmap, s, e, p, strength, "bass"))
    return events


def voice(chord: Chord, previous: tuple[int, ...] | None) -> tuple[int, ...]:
    """Close 3-note voicing inside VOICING_RANGE nearest to the previous one."""
    lo, hi = VOICING_RANGE
    options = []
    for base in range(lo, hi + 1):
        if base % 12 not in chord.tones:
            continue
        others = sorted(
            next(p for p in range(base + 1, base + 12) if p % 12 == tone)
            for tone in chord.tones if tone != base % 12)
        v = (base, *others)
        if v[-1] <= hi:
            options.append(v)
    ref = previous or (VOICING_CENTER - 4, VOICING_CENTER, VOICING_CENTER + 3)
    return min(options, key=lambda v: sum(abs(a - b) for a, b in zip(v, ref)))


def arrange_harmony(onsets: dict[int, float], tmap: TempoMap, chords: list[Chord],
                    min_onset: float) -> list[NoteEvent]:
    """Play each chord on its first beat and on every accompaniment onset of
    at least `min_onset` strength, at 16th-note resolution (syncopated stabs
    are kept; weak ghost hits are not)."""
    events: list[NoteEvent] = []
    previous = None
    for chord in chords:
        voicing = voice(chord, previous)
        previous = voicing
        hits = {chord.start_step: 0.8}
        for s, strength in onsets.items():
            if chord.start_step <= s < chord.end_step and strength >= min_onset:
                hits[s] = max(hits.get(s, 0.0), strength)
        ordered = sorted(hits)
        for i, s in enumerate(ordered):
            end = ordered[i + 1] if i + 1 < len(ordered) else chord.end_step
            events += [_event(tmap, s, end, p, hits[s], "harmony", CHORD_INSTRUMENT) for p in voicing]
    return events


def arrange_stems(stems: dict[str, Path], mix: Path, tmap: TempoMap,
                  style: Style = CLEAN) -> Arrangement:
    """Entry point: the clean arrangement for a separated song."""
    tonal = load(stems["other"]) + load(stems["bass"])
    tonal_chroma = chroma(tonal)
    import librosa
    energy = librosa.feature.rms(y=tonal, hop_length=HOP)[0][:tonal_chroma.shape[1]]
    key = detect_key(chroma(load(mix)))
    last_step = tmap.step(len(tonal) / SR)
    chords = recognize_chords(tonal_chroma, energy, tmap, key, last_step)

    other_notes = transcribe(stems["other"])
    vocal_notes = transcribe(stems["vocals"])
    lead, counter = arrange_lead(stems["vocals"], other_notes, tmap, key, chords)
    lead_line = sounding(lead, tmap)
    choir = arrange_choir(vocal_notes, other_notes, [lead_line, sounding(counter, tmap)],
                          lead_line, tmap, key, chords, style)
    accompaniment = onset_steps(load(stems["other"]), tmap)
    harmony = clear_lead(arrange_harmony(accompaniment, tmap, chords, style.chord_min_onset),
                         lead_line, tmap)
    notes = (lead + counter + choir + harmony
             + arrange_bass(stems["bass"], tmap, key, chords)
             + extract_drums(stems["drums"]))
    return Arrangement(key, chords, notes)
