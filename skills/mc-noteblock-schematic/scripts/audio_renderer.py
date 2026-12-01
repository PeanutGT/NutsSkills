"""Stage 6: render `<song_name>_preview.wav`, a listen of the build before building it.

It plays exactly the notes the schematic plays, at the same redstone ticks.

Sounds
    The real note block sounds are read from the user's own Minecraft Java
    installation at render time (`.minecraft/assets`, located through the
    newest asset index). They are only read in memory for the preview,
    never copied, bundled or redistributed: they are Mojang's assets. Each
    note is played the way the game does it: sample rate x 2^((note-12)/12),
    so note 0 is half speed and note 24 double speed, and every note block is
    equally loud.

    Without a Minecraft installation (or with --mc-assets pointing nowhere),
    simple synthesized stand-ins are used instead; timing and pitch are the
    same, only the timbre differs.
"""

from __future__ import annotations

from pathlib import Path

import json
import os
import sys

import numpy as np

from quantizer import QuantizedSong

SAMPLE_RATE = 22050
TICK_SECONDS = 0.1
TAIL_SECONDS = 2.0

# note block `instrument` -> sound file under minecraft/sounds/note/
GAME_SOUNDS = {
    "harp": "harp", "bass": "bass", "basedrum": "bd", "snare": "snare", "hat": "hat",
    "pling": "pling", "guitar": "guitar", "flute": "flute", "bell": "bell",
    "chime": "icechime", "xylophone": "xylobone", "bit": "bit",
    "iron_xylophone": "iron_xylophone", "cow_bell": "cow_bell",
    "didgeridoo": "didgeridoo", "banjo": "banjo",
}


def minecraft_asset_dirs() -> list[Path]:
    """Usual places of the Minecraft Java `assets` folder (official launcher,
    Prism, Modrinth, CurseForge), first match wins."""
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    candidates = [
        appdata / ".minecraft" / "assets",
        home / "Library" / "Application Support" / "minecraft" / "assets",
        home / ".minecraft" / "assets",
        appdata / "PrismLauncher" / "assets",
        home / ".local" / "share" / "PrismLauncher" / "assets",
        appdata / "ModrinthApp" / "meta" / "assets",
        home / "curseforge" / "minecraft" / "Install" / "assets",
    ]
    return [c for c in candidates if (c / "indexes").is_dir()]


def find_game_sounds(assets: Path | None = None) -> tuple[dict[str, Path], Path | None]:
    """Instrument -> .ogg path from the newest asset index that has all of
    them on disk. Returns ({}, None) when no installation is found."""
    roots = [assets] if assets else minecraft_asset_dirs()
    for root in roots:
        indexes = sorted((root / "indexes").glob("*.json"), key=lambda p: p.stat().st_mtime,
                         reverse=True) if (root / "indexes").is_dir() else []
        for index in indexes:
            try:
                objects = json.loads(index.read_text(encoding="utf-8"))["objects"]
            except (OSError, ValueError, KeyError):
                continue
            found = {}
            for name, file in GAME_SOUNDS.items():
                entry = objects.get(f"minecraft/sounds/note/{file}.ogg")
                if entry:
                    path = root / "objects" / entry["hash"][:2] / entry["hash"]
                    if path.is_file():
                        found[name] = path
            if {"harp", "bass", "basedrum", "snare", "hat"} <= found.keys():
                return found, root
    return {}, None


def _load_ogg(path: Path) -> np.ndarray:
    import soundfile as sf
    data, rate = sf.read(str(path), dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    return _resample(mono, rate / SAMPLE_RATE)


def _resample(wave: np.ndarray, speed: float) -> np.ndarray:
    """Play `wave` `speed` times faster (pitch and length change together, as in game)."""
    n = max(1, int(len(wave) / speed))
    return np.interp(np.arange(n) * speed, np.arange(len(wave)), wave).astype(np.float32)


class GameVoices:
    """Pitched copies of the real note block sounds, made on first use."""

    def __init__(self, files: dict[str, Path]) -> None:
        self.files = files
        self.base: dict[str, np.ndarray] = {}
        self.cache: dict[tuple[str, int], np.ndarray] = {}

    def has(self, instrument: str) -> bool:
        return instrument in self.files

    def sound(self, instrument: str, note: int) -> np.ndarray:
        key = (instrument, note)
        if key not in self.cache:
            if instrument not in self.base:
                self.base[instrument] = _load_ogg(self.files[instrument])
            self.cache[key] = _resample(self.base[instrument], 2 ** ((note - 12) / 12))
        return self.cache[key]


def _hz(pitch: float) -> float:
    return 440.0 * 2 ** ((pitch - 69) / 12)


def _t(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE


def _tone(pitch: int, seconds: float, decay: float, partials: list[tuple[float, float]],
          attack: float = 0.004) -> np.ndarray:
    t = _t(seconds)
    f = _hz(pitch)
    wave = sum(a * np.sin(2 * np.pi * f * k * t) for k, a in partials)
    env = np.exp(-t / decay) * np.clip(t / attack, 0, 1)
    return wave * env


def _noise(seconds: float, decay: float, highpass: bool, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(int(seconds * SAMPLE_RATE))
    if highpass:
        n = np.diff(n, prepend=0.0)
    return n * np.exp(-_t(seconds) / decay)


def _kick(base: float = 45.0) -> np.ndarray:
    t = _t(0.25)
    freq = base + 2 * base * np.exp(-t / 0.03)
    return np.sin(2 * np.pi * np.cumsum(freq) / SAMPLE_RATE) * np.exp(-t / 0.09)


SYNTHS = {
    "harp": lambda p: _tone(p, 1.2, 0.35, [(1, 1.0), (2, 0.35), (3, 0.12)]),
    "pling": lambda p: _tone(p, 1.2, 0.4, [(1, 1.0), (2, 0.5), (4, 0.2)]),
    "guitar": lambda p: _tone(p, 0.8, 0.22, [(1, 1.0), (2, 0.6), (3, 0.4), (4, 0.2)]),
    "flute": lambda p: _tone(p, 0.9, 0.3, [(1, 1.0), (2, 0.15)], attack=0.03),
    "bell": lambda p: _tone(p, 1.6, 0.6, [(1, 1.0), (2.76, 0.4), (5.4, 0.2)]),
    "chime": lambda p: _tone(p, 1.8, 0.7, [(1, 1.0), (3.0, 0.3), (4.2, 0.2)]),
    "xylophone": lambda p: _tone(p, 0.5, 0.09, [(1, 1.0), (3.9, 0.3)]),
    "bass": lambda p: _tone(p, 0.8, 0.25, [(1, 1.0), (2, 0.45), (3, 0.15)]),
    "bit": lambda p: _tone(p, 0.6, 0.2, [(1, 1.0), (3, 0.33), (5, 0.2), (7, 0.14)]),  # square-ish
}
# Drum stand-ins by note block instrument; `note` (0-24) raises the pitch, as in
# game: toms are higher bass drums, tambourine a higher hat, crash a high snare.
DRUM_SOUNDS = {
    "basedrum": lambda note: 1.4 * _kick(45.0 * 2 ** (note / 12)),
    "snare": lambda note: 0.6 * _noise(0.18 + 0.02 * note, 0.05 + 0.01 * note, note >= 16, 1),
    "hat": lambda note: (0.35 + 0.01 * note) * _noise(0.06 + 0.004 * note, 0.015 + 0.002 * note, True, 2),
}


def render_audio(song: QuantizedSong, path: Path, roles: set[str] | None = None,
                 assets: Path | None = None) -> tuple[float, str]:
    """Write a mono 16-bit WAV of the build. Returns (length in seconds,
    description of the sounds used)."""
    import soundfile as sf

    files, root = find_game_sounds(assets)
    voices = GameVoices(files)
    length = song.length_ticks * TICK_SECONDS + TAIL_SECONDS
    out = np.zeros(int(length * SAMPLE_RATE) + 1)
    cache: dict[tuple[str, int], np.ndarray] = {}
    for tick, notes in song.ticks.items():
        start = int(tick * TICK_SECONDS * SAMPLE_RATE)
        for n in notes:
            if roles is not None and n.role not in roles:
                continue
            name = n.instrument.name
            if voices.has(name):
                base = voices.sound(name, n.note)
            else:
                key = (name, n.note if n.role == "drum" else n.pitch)
                if key not in cache:
                    cache[key] = DRUM_SOUNDS[name](n.note) if name in DRUM_SOUNDS else SYNTHS[name](n.pitch)
                base = cache[key]
            sound = base * n.copies   # every note block is equally loud in game
            end = min(len(out), start + len(sound))
            out[start:end] += sound[:end - start]
    peak = float(np.max(np.abs(out))) or 1.0
    sf.write(str(path), (out / peak * 0.9).astype(np.float32), SAMPLE_RATE, subtype="PCM_16")
    if root is None:
        return length, "stand-in sounds (no Minecraft Java installation found)"
    return length, f"real note block sounds from your Minecraft installation ({root})"
