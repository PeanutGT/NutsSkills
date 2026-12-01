"""Stage 2: turn stems, a full mix, or a MIDI file into role-tagged note events.

Every event carries a `role` ("lead", "harmony", "bass", "drum") and an
optional `timbre_hint` that the quantizer maps to a note block instrument.

Audio (after stem separation):
    vocals.wav -> basic-pitch, then a dominant-melody filter -> role "lead"
    other.wav  -> basic-pitch (polyphonic) -> role "harmony"; duration and
                  spectral centroid pick the timbre hint
    bass.wav   -> basic-pitch restricted to MIDI 28-55 -> role "bass"
    drums.wav  -> librosa onset detection + sub-band classifier -> role "drum"
                  (kick / snare / hat). Never pitch-transcribed.

Full mix (`--no-separate`): one basic-pitch pass; notes <= MIDI 55 become
bass, the top melodic contour becomes lead, the rest harmony. No drums.

MIDI: roles and hints come from General MIDI programs and channel 10.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import numpy as np
import pretty_midi

# Transcription clean-up (audio only).
MIN_VELOCITY = 30          # basic-pitch velocities below this are mostly noise
MIN_DURATION_S = 0.050     # shorter notes are ghost notes
LEAD_RELATIVE_FLOOR = 0.35 # lead notes quieter than 35% of the loud ones = bleed
SUSTAIN_S = 0.35           # boundary between sustained and staccato notes
HIGH_REGISTER = 79         # MIDI pitch where "sparkle" instruments take over
DARK_CENTROID_HZ = 1500.0  # below this a staccato harmony note sounds warm (guitar)
BASS_RANGE = (28, 55)

# Drum classifier bands (Hz) and thresholds.
KICK_BAND = (20.0, 130.0)
SNARE_BAND = (150.0, 2500.0)
HAT_BAND_MIN = 5000.0
DRUM_WINDOW_S = 0.06       # analysis window after each onset


class ExtractionError(RuntimeError):
    """Raised when the input cannot be turned into notes."""


@dataclass(frozen=True)
class NoteEvent:
    start_sec: float
    duration_sec: float
    midi_pitch: int            # for drums: the GM drum note (36 kick, 38 snare, 42 hat)
    velocity: int              # 1-127
    role: str                  # "lead" | "harmony" | "bass" | "drum"
    timbre_hint: str | None    # e.g. "flute", "guitar", "kick"; None = role default


@dataclass(frozen=True)
class Extraction:
    song_name: str
    notes: list[NoteEvent]
    source: str                # "midi", "stems" or "mix"

    def count(self, role: str, hint: str | None = None) -> int:
        return sum(1 for n in self.notes
                   if n.role == role and (hint is None or n.timbre_hint == hint))


def sanitize_name(name: str) -> str:
    """Make a string safe to use as a file name on every OS."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:80] or "song"


# --------------------------------------------------------------------------
# basic-pitch helpers
# --------------------------------------------------------------------------

_MODEL = None


def _basic_pitch_model():
    """Load the basic-pitch model once per process (it is slow to load)."""
    global _MODEL
    if _MODEL is None:
        try:
            from basic_pitch.inference import ICASSP_2022_MODEL_PATH, Model
        except ImportError as exc:
            raise ExtractionError(f"basic-pitch is not installed: {exc}") from exc
        _MODEL = Model(ICASSP_2022_MODEL_PATH)
    return _MODEL


def transcribe(wav: Path, min_hz: float | None = None, max_hz: float | None = None
               ) -> list[tuple[float, float, int, int]]:
    """basic-pitch transcription -> [(start, duration, pitch, velocity)]."""
    from basic_pitch.inference import predict
    try:
        _out, midi, _events = predict(
            str(wav), _basic_pitch_model(),
            minimum_frequency=min_hz, maximum_frequency=max_hz,
        )
    except Exception as exc:
        raise ExtractionError(f"basic-pitch failed on {wav.name}: {exc}") from exc
    notes = [
        (float(n.start), float(n.end - n.start), int(n.pitch), int(n.velocity))
        for inst in midi.instruments for n in inst.notes
    ]
    notes = [n for n in notes if n[3] >= MIN_VELOCITY and n[1] >= MIN_DURATION_S]
    return drop_octave_ghosts(notes)


def drop_octave_ghosts(notes: list[tuple[float, float, int, int]]
                       ) -> list[tuple[float, float, int, int]]:
    """Remove harmonics basic-pitch reports as extra notes.

    A note is a ghost when a note exactly 1 or 2 octaves lower covers most of
    its time span and is at least about as loud. On note blocks a doubled
    octave mostly adds clutter, so dropping the rare real doubling is cheap.
    """
    def is_ghost(n: tuple[float, float, int, int]) -> bool:
        start, end = n[0], n[0] + n[1]
        for m in notes:
            if n[2] - m[2] not in (12, 24) or m[3] * 1.1 < n[3]:
                continue
            overlap = min(end, m[0] + m[1]) - max(start, m[0])
            if overlap >= 0.5 * n[1]:
                return True
        return False
    return [n for n in notes if not is_ghost(n)]


def dominant_melody(notes: list[tuple[float, float, int, int]]
                    ) -> list[tuple[float, float, int, int]]:
    """Keep a monophonic lead line: the loudest note wins wherever notes overlap.

    Quiet notes (below LEAD_RELATIVE_FLOOR of the 90th-percentile velocity)
    are dropped first as bleed from other instruments.
    """
    if not notes:
        return []
    loud = float(np.percentile([n[3] for n in notes], 90))
    candidates = [n for n in notes if n[3] >= loud * LEAD_RELATIVE_FLOOR]
    accepted: list[tuple[float, float, int, int]] = []
    for note in sorted(candidates, key=lambda n: (-n[3], n[0])):
        start, end = note[0], note[0] + note[1]
        if all(end <= a[0] or start >= a[0] + a[1] for a in accepted):
            accepted.append(note)
    return sorted(accepted)


def mean_centroid(wav: Path) -> Callable[[float, float], float]:
    """Return f(start, end) -> mean spectral centroid (Hz) of `wav` in that span."""
    import librosa
    y, sr = librosa.load(str(wav), sr=22050, mono=True)
    hop = 512
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    frame_s = hop / sr

    def at(start: float, end: float) -> float:
        a = int(start / frame_s)
        b = max(a + 1, int(end / frame_s))
        span = centroid[a:b]
        return float(span.mean()) if span.size else 0.0
    return at


# --------------------------------------------------------------------------
# Role-specific extraction
# --------------------------------------------------------------------------

def lead_hint(duration: float) -> str | None:
    return "flute" if duration >= SUSTAIN_S else None


def harmony_hint(pitch: int, duration: float, centroid_hz: float) -> str:
    if duration >= SUSTAIN_S:
        return "chime" if pitch >= HIGH_REGISTER else "flute"
    if pitch >= HIGH_REGISTER:
        return "xylophone"
    return "guitar" if centroid_hz < DARK_CENTROID_HZ else "harp"


def extract_lead(wav: Path) -> list[NoteEvent]:
    return [NoteEvent(s, d, p, v, "lead", lead_hint(d))
            for s, d, p, v in dominant_melody(transcribe(wav))]


def extract_harmony(wav: Path) -> list[NoteEvent]:
    centroid = mean_centroid(wav)
    return [NoteEvent(s, d, p, v, "harmony", harmony_hint(p, d, centroid(s, s + d)))
            for s, d, p, v in transcribe(wav)]


def extract_bass(wav: Path) -> list[NoteEvent]:
    lo, hi = BASS_RANGE
    notes = transcribe(wav, min_hz=pretty_midi.note_number_to_hz(lo) * 0.97,
                       max_hz=pretty_midi.note_number_to_hz(hi) * 1.03)
    return [NoteEvent(s, d, p, v, "bass", None) for s, d, p, v in notes if lo <= p <= hi]


@dataclass(frozen=True)
class HitFeatures:
    low: float        # absolute energy per band
    mid: float
    high: float
    shares: tuple[float, float, float]   # low/mid/high share of total energy
    centroid: float   # Hz
    flatness: float   # spectral flatness of the snare band (1 = white noise)


def hit_features(window: np.ndarray, sr: int) -> HitFeatures:
    spectrum = np.abs(np.fft.rfft(window * np.hanning(window.size))) ** 2
    freqs = np.fft.rfftfreq(window.size, 1.0 / sr)
    total = float(spectrum.sum()) + 1e-12
    energy = lambda lo, hi: float(spectrum[(freqs >= lo) & (freqs < hi)].sum())  # noqa: E731
    low, mid, high = energy(*KICK_BAND), energy(*SNARE_BAND), energy(HAT_BAND_MIN, sr)
    band = spectrum[(freqs >= SNARE_BAND[0]) & (freqs < SNARE_BAND[1])] + 1e-12
    return HitFeatures(
        low, mid, high, (low / total, mid / total, high / total),
        centroid=float((freqs * spectrum).sum() / total),
        flatness=float(np.exp(np.mean(np.log(band))) / np.mean(band)),
    )


def classify_hits(features: list[HitFeatures]) -> list[list[str]]:
    """Label each transient kick / snare / hat; one hit can carry several labels.

    Each band's energy is compared with that band's loud hits across the whole
    stem (95th percentile), not only with the other bands of the same hit.
    Otherwise a hi-hat landing on a kick is drowned out by the kick's energy.
    """
    if not features:
        return []
    ref = [float(np.percentile([getattr(f, b) for f in features], 95)) + 1e-12
           for b in ("low", "mid", "high")]
    labels: list[list[str]] = []
    for f in features:
        rel_low, rel_mid, rel_high = f.low / ref[0], f.mid / ref[1], f.high / ref[2]
        share_low, share_mid, _share_high = f.shares
        hit = []
        if rel_low >= 0.3 and share_low >= 0.15:
            hit.append("kick")
        if rel_mid >= 0.3 and share_mid >= 0.15 and f.flatness >= 0.1:
            hit.append("snare")
        if rel_high >= 0.3 or f.centroid > HAT_BAND_MIN:
            hit.append("hat")
        if not hit:  # fall back to the dominant band
            hit.append(max(zip(f.shares, ("kick", "snare", "hat")))[1])
        labels.append(hit)
    return labels


def extract_drums(wav: Path) -> list[NoteEvent]:
    import librosa
    y, sr = librosa.load(str(wav), sr=44100, mono=True)
    if not np.any(y):
        return []
    # Leading silence lets onset detection see a hit at 0.0 s.
    pad = int(0.1 * sr)
    y = np.concatenate([np.zeros(pad, dtype=y.dtype), y])
    strength = librosa.onset.onset_strength(y=y, sr=sr)
    frames = librosa.onset.onset_detect(onset_envelope=strength, sr=sr, backtrack=False)
    width = int(DRUM_WINDOW_S * sr)
    starts = [int(t * sr) for t in librosa.frames_to_time(frames, sr=sr)]
    hits = [(s, f) for s, f in zip(starts, frames) if y[s:s + width].size >= 64]
    labels = classify_hits([hit_features(y[s:s + width], sr) for s, _ in hits])

    peak = float(strength.max()) or 1.0
    gm_note = {"kick": 36, "snare": 38, "hat": 42}
    events: list[NoteEvent] = []
    for (start, frame), hit_labels in zip(hits, labels):
        t = max(0.0, (start - pad) / sr)
        velocity = int(np.clip(30 + 97 * strength[frame] / peak, 1, 127))
        events += [NoteEvent(t, DRUM_WINDOW_S, gm_note[label], velocity, "drum", label)
                   for label in hit_labels]
    return events


def extract_mix(wav: Path) -> list[NoteEvent]:
    """No-separation fallback: guess roles from register and the top contour."""
    notes = transcribe(wav)
    bass = [n for n in notes if n[2] <= BASS_RANGE[1]]
    upper = [n for n in notes if n[2] > BASS_RANGE[1]]
    lead = set(dominant_melody([n for n in upper if n[2] >= 60]))
    events = [NoteEvent(s, d, p, v, "bass", None) for s, d, p, v in bass]
    for n in upper:
        s, d, p, v = n
        if n in lead:
            events.append(NoteEvent(s, d, p, v, "lead", lead_hint(d)))
        else:
            events.append(NoteEvent(s, d, p, v, "harmony", harmony_hint(p, d, 2000.0)))
    return events


# --------------------------------------------------------------------------
# MIDI input
# --------------------------------------------------------------------------

DRUM_HINTS = {35: "kick", 36: "kick", 38: "snare", 40: "snare", 42: "hat", 44: "hat", 46: "hat"}


def program_hint(program: int) -> str | None:
    if 0 <= program <= 3:
        return "harp"
    if 4 <= program <= 7:
        return "pling"
    if program in (8, 11):      # celesta, vibraphone
        return "chime"
    if program in (9, 10, 14):  # glockenspiel, music box, tubular bells
        return "bell"
    if program in (12, 13, 15): # marimba, xylophone, dulcimer
        return "xylophone"
    if 24 <= program <= 31:
        return "guitar"
    if 72 <= program <= 79:
        return "flute"
    return None


def extract_midi(path: Path) -> list[NoteEvent]:
    try:
        from midi_io import load_midi
        midi = load_midi(path)
    except Exception as exc:
        raise ExtractionError(f"Could not read MIDI file {path}: {exc}") from exc

    events: list[NoteEvent] = []
    melodic: list[pretty_midi.Instrument] = []
    for inst in midi.instruments:
        if inst.is_drum:
            for n in inst.notes:
                hint = DRUM_HINTS.get(n.pitch)
                if hint:
                    events.append(NoteEvent(n.start, n.end - n.start, n.pitch, n.velocity,
                                            "drum", hint))
        elif 32 <= inst.program <= 39:
            events += [NoteEvent(n.start, n.end - n.start, n.pitch, n.velocity, "bass", None)
                       for n in inst.notes]
        elif inst.notes:
            melodic.append(inst)

    # Lead = the highest-sounding melodic track; with a single melodic track,
    # its top contour becomes lead and the rest harmony.
    lead_inst = max(melodic, key=lambda i: np.mean([n.pitch for n in i.notes]), default=None)
    for inst in melodic:
        hint = program_hint(inst.program)
        raw = [(n.start, n.end - n.start, n.pitch, n.velocity) for n in inst.notes]
        if inst is lead_inst:
            lead = set(dominant_melody(raw)) if len(melodic) == 1 else set(raw)
        else:
            lead = set()
        for note in raw:
            s, d, p, v = note
            role = "lead" if note in lead else "harmony"
            events.append(NoteEvent(s, d, p, v, role, hint))
    return events


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def extract_stems(stems: dict[str, Path]) -> list[NoteEvent]:
    return (extract_lead(stems["vocals"]) + extract_harmony(stems["other"])
            + extract_bass(stems["bass"]) + extract_drums(stems["drums"]))


def finish(song_name: str, events: list[NoteEvent], source: str) -> Extraction:
    events = [replace(e, duration_sec=max(e.duration_sec, 0.0)) for e in events]
    events.sort(key=lambda e: (e.start_sec, e.midi_pitch))
    if not events:
        raise ExtractionError("No usable notes were found in the input.")
    return Extraction(sanitize_name(song_name), events, source)
