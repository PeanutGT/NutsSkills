"""Beat-locked timing: retime the song so every beat lands on a whole redstone tick.

Why
    A redstone tick is 0.1 s, so a beat of 0.6 s (100 BPM) is exactly 6 ticks,
    but a beat of 0.469 s (128 BPM) is 4.69 ticks. Rounding raw note times to
    the nearest tick then makes beats alternate between 4 and 5 ticks and the
    groove wobbles. Instead we:

    1. find the beat grid of the song (audio: librosa beat tracking on the
       full mix; MIDI: the file's own tempo map),
    2. pick a whole number of ticks per beat T close to the real beat length
       (preferring a T divisible by 4, so 16th notes are exact, when that
       changes the tempo by at most PREFER_EXACT_16THS),
    3. map every note to its position in beats, snap it to the 16th-note grid,
       and convert to ticks: tick = beat_position * T.

    The song then plays at exactly 600 / T BPM, with no drift between beats.

Constant vs. varying tempo
    A fine search finds the single tempo whose grid holds the most detected
    beats. If that alignment is at least CONSTANT_TEMPO_MIN_ALIGNMENT, the
    fitted constant tempo is used, which removes the tracker's frame jitter,
    frame-quantized tempo and half-beat phase jumps. Otherwise the detected beats are used as a
    piecewise map, so rubato or tempo changes still land on beats.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TICKS_PER_SECOND = 10
MIN_TICKS_PER_BEAT, MAX_TICKS_PER_BEAT = 2, 16
PREFER_EXACT_16THS = 0.05           # accept up to 5% tempo change for a T divisible by 4
TEMPO_SEARCH = 0.04                 # search +-4% around the tracker's tempo
CONSTANT_TEMPO_MIN_ALIGNMENT = 0.5  # beats this aligned to one grid = constant tempo
MIN_BEATS = 8
MIN_BEAT_TICKS = 3.5             # shorter beats are treated as double time


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


@dataclass(frozen=True)
class TempoMap:
    beats: np.ndarray        # beat times in seconds; for a constant tempo: [t0, t0 + period]
    constant: bool
    ticks_per_beat: int
    source_bpm: float
    source: str              # "audio", "midi" or "forced"

    @property
    def locked_bpm(self) -> float:
        return 60.0 * TICKS_PER_SECOND / self.ticks_per_beat

    @property
    def speed(self) -> float:
        """Playback speed relative to the original recording."""
        return self.locked_bpm / self.source_bpm

    @property
    def subdivision(self) -> int:
        """Grid steps per beat: 16th notes, or 32nds when a beat is long."""
        return 4 * max(1, math.ceil(self.ticks_per_beat / 8))

    def beat_position(self, seconds: float) -> float:
        if self.constant:
            t0, period = self.beats[0], self.beats[1] - self.beats[0]
            return (seconds - t0) / period
        beats = self.beats
        if seconds <= beats[0]:
            return (seconds - beats[0]) / (beats[1] - beats[0])
        if seconds >= beats[-1]:
            return len(beats) - 1 + (seconds - beats[-1]) / (beats[-1] - beats[-2])
        return float(np.interp(seconds, beats, np.arange(len(beats))))

    def seconds_at(self, beat_position: float) -> float:
        """Inverse of beat_position."""
        if self.constant:
            return float(self.beats[0] + beat_position * (self.beats[1] - self.beats[0]))
        beats = self.beats
        if beat_position <= 0:
            return float(beats[0] + beat_position * (beats[1] - beats[0]))
        if beat_position >= len(beats) - 1:
            return float(beats[-1] + (beat_position - len(beats) + 1) * (beats[-1] - beats[-2]))
        return float(np.interp(beat_position, np.arange(len(beats)), beats))

    def step(self, seconds: float) -> int:
        """Index of the nearest grid step (16th note) to `seconds`."""
        return round_half_up(self.beat_position(seconds) * self.subdivision)

    def step_seconds(self, step: int) -> float:
        return self.seconds_at(step / self.subdivision)

    def tick(self, seconds: float) -> int:
        return round_half_up(self.step(seconds) * self.ticks_per_beat / self.subdivision)

    def describe(self) -> str:
        if self.source == "unlocked":
            return "not locked (raw 0.1 s grid)"
        grid = "16th" if self.subdivision == 4 else "32nd"
        exact = "exact" if self.ticks_per_beat % self.subdivision == 0 else "rounded"
        return (f"{self.source_bpm:.1f} BPM -> locked {self.locked_bpm:.1f} BPM "
                f"({self.ticks_per_beat} ticks per beat, {grid}-note grid {exact}, "
                f"speed x{self.speed:.3f}, {'constant' if self.constant else 'varying'} tempo)")


def choose_ticks_per_beat(beat_seconds: float, speed: float = 1.0) -> int:
    """Whole ticks per beat closest to the real beat, favouring exact 16ths."""
    raw = beat_seconds * TICKS_PER_SECOND / speed
    candidates = range(MIN_TICKS_PER_BEAT, MAX_TICKS_PER_BEAT + 1)
    nearest = min(candidates, key=lambda t: abs(t / raw - 1))
    exact = [t for t in candidates if t % 4 == 0 and abs(t / raw - 1) <= PREFER_EXACT_16THS]
    return exact[0] if exact else nearest


def beat_alignment(beats: np.ndarray, period: float) -> complex:
    """Mean unit phasor of the beats on a grid of `period`; |value| is 1 when
    every beat sits exactly on the grid, about 0 when they are unrelated."""
    return complex(np.exp(2j * np.pi * beats / period).mean())


def fit_beats(beats: np.ndarray) -> tuple[np.ndarray, bool, float]:
    """Return (beats to use, constant?, period in seconds).

    The beat tracker's tempo is quantized to analysis frames (123.05 BPM for a
    124 BPM song), which drifts by beats over a whole song, and its phase can
    jump half a beat between sections. So the constant tempo is found by a
    fine search for the period that puts the most beats on one grid, and the
    phase is the circular mean of the beats on that grid.
    """
    rough = float(np.median(np.diff(beats)))
    periods = rough * np.linspace(1 - TEMPO_SEARCH, 1 + TEMPO_SEARCH, 4001)
    scores = [abs(beat_alignment(beats, p)) for p in periods]
    best = int(np.argmax(scores))
    period = float(periods[best])
    if scores[best] >= CONSTANT_TEMPO_MIN_ALIGNMENT:
        phase = (np.angle(beat_alignment(beats, period)) / (2 * np.pi)) * period
        t0 = beats[0] - ((beats[0] - phase + period / 2) % period - period / 2)
        return np.array([t0, t0 + period]), True, period
    return beats, False, rough


def build_map(beats: np.ndarray, source: str, speed: float = 1.0,
              ticks_per_beat: int | None = None) -> TempoMap | None:
    beats = np.unique(np.asarray(beats, dtype=float))
    if len(beats) < MIN_BEATS:
        return None
    # A beat shorter than MIN_BEAT_TICKS is double time (e.g. a MIDI file at
    # 210 BPM for a 105 BPM song): 16th notes would collapse into one tick, so
    # count every second beat instead.
    while ticks_per_beat is None and len(beats) >= 2 * MIN_BEATS and             np.median(np.diff(beats)) * TICKS_PER_SECOND / speed < MIN_BEAT_TICKS:
        beats = beats[::2]
    used, constant, period = fit_beats(beats)
    ticks = ticks_per_beat or choose_ticks_per_beat(period, speed)
    return TempoMap(beats=used, constant=constant, ticks_per_beat=ticks,
                    source_bpm=60.0 / period, source="forced" if ticks_per_beat else source)


def unlocked_map(speed: float = 1.0) -> TempoMap:
    """Grid equal to the raw 0.1 s tick grid (one 16th = one tick), used when
    no steady beat is found or with --no-tempo-lock."""
    period = 4 / TICKS_PER_SECOND * speed
    return TempoMap(beats=np.array([0.0, period]), constant=True, ticks_per_beat=4,
                    source_bpm=60.0 / period, source="unlocked")


def detect_audio_beats(wav: Path) -> np.ndarray:
    """Beat times of an audio file. Uses Beat This! (CPJKU, a transformer beat
    tracker; downloads its ~80 MB checkpoint on first use) when installed,
    otherwise librosa's dynamic-programming tracker."""
    try:
        from beat_this.inference import File2Beats
    except ImportError:
        File2Beats = None
    if File2Beats is not None:
        try:
            import os

            import resources
            resources.limit_torch(int(os.environ.get("OMP_NUM_THREADS", resources.default_threads())))
            beats, _downbeats = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)(str(wav))
            if len(beats) >= MIN_BEATS:
                return np.asarray(beats, dtype=float)
        except Exception:  # fall back to librosa on any model / download failure
            pass
    import librosa
    y, sr = librosa.load(str(wav), sr=22050, mono=True)
    _, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    return np.asarray(beats, dtype=float)


def detect_midi_beats(path: Path) -> np.ndarray:
    from midi_io import load_midi
    return np.asarray(load_midi(path).get_beats(), dtype=float)
