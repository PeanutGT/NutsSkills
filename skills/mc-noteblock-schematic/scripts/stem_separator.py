"""Stage 1: get audio as .wav and split it into 4 stems with Demucs.

Inputs handled here are YouTube URLs and local audio files (.wav, .mp3, ...).
MIDI files never reach this module.

Stems (Demucs `htdemucs` model) and the musical role each one feeds:
    vocals.wav -> lead melody
    other.wav  -> harmony / chords / synth / guitar
    bass.wav   -> bassline
    drums.wav  -> percussion (onset-classified, never pitch-transcribed)

With separation disabled (`--no-separate`) the full mix is returned instead,
and the extractor falls back to register-based role guessing.

Stem cache: separation is the slowest, most CPU-hungry step, so the mix and
stems of the last CACHE_KEEP inputs are kept in CACHE_DIR. Re-running the same
URL or file (to try other options) skips the download and Demucs entirely.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DEMUCS_MODEL = "htdemucs"
AUDIO_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".webm"}
STEM_NAMES = ("vocals", "other", "bass", "drums")
CACHE_DIR = Path.home() / ".cache" / "mc-noteblock-schematic" / "stems"
CACHE_KEEP = 3


class SeparationError(RuntimeError):
    """Raised when audio cannot be fetched or separated."""


@dataclass(frozen=True)
class AudioSource:
    title: str
    mix: Path                          # full mix as .wav
    stems: dict[str, Path] | None      # stem name -> .wav, None if not separated


def is_url(value: str) -> bool:
    return bool(re.match(r"^https?://", value.strip(), re.IGNORECASE))


def is_audio_file(value: str) -> bool:
    return Path(value).suffix.lower() in AUDIO_SUFFIXES


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise SeparationError(
            "ffmpeg was not found on PATH. It is needed to decode audio. Install it "
            "(Windows: `winget install Gyan.FFmpeg`, macOS: `brew install ffmpeg`, "
            "Debian/Ubuntu: `sudo apt install ffmpeg`), open a new terminal, and "
            "retry, or pass a .mid file instead."
        )


def download_wav(url: str, work_dir: Path) -> tuple[Path, str]:
    """Download the audio track of `url` as .wav. Returns (wav_path, title)."""
    require_ffmpeg()
    import yt_dlp  # lazy: MIDI-only runs do not need it

    options = {
        "format": "bestaudio/best",
        "outtmpl": str(work_dir / "audio.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}],
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:  # yt-dlp raises many different error types
        raise SeparationError(f"Download failed for {url}: {exc}") from exc
    wav = work_dir / "audio.wav"
    if not wav.exists():
        raise SeparationError("yt-dlp finished but no .wav file was produced.")
    return wav, (info or {}).get("title") or "song"


def local_audio_to_wav(path: Path, work_dir: Path) -> Path:
    if not path.exists():
        raise SeparationError(f"Input file not found: {path}")
    if path.suffix.lower() == ".wav":
        return path
    require_ffmpeg()
    wav = work_dir / "audio.wav"
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), str(wav)],
        capture_output=True, text=True,
    )
    if result.returncode != 0 or not wav.exists():
        raise SeparationError(f"ffmpeg could not decode {path.name}: {result.stderr.strip()}")
    return wav


def separate_stems(wav: Path, work_dir: Path) -> dict[str, Path]:
    """Run Demucs in a subprocess (keeps torch out of this process's memory)."""
    out_dir = work_dir / "stems"
    # --shifts 0: the default single random time shift makes output differ run
    # to run; with no shift the same song always yields the same schematic.
    command = [sys.executable, "-m", "demucs", "-n", DEMUCS_MODEL, "--shifts", "0",
               "-o", str(out_dir), str(wav)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-8:])
        raise SeparationError(f"Demucs separation failed:\n{tail}")
    stem_dir = out_dir / DEMUCS_MODEL / wav.stem
    stems = {name: stem_dir / f"{name}.wav" for name in STEM_NAMES}
    missing = [n for n, p in stems.items() if not p.exists()]
    if missing:
        raise SeparationError(f"Demucs did not produce stems: {', '.join(missing)}")
    return stems


def _cache_key(input_value: str) -> str:
    if is_url(input_value):
        ident = input_value.strip()
    else:
        path = Path(input_value).expanduser().resolve()
        stat = path.stat()
        ident = f"{path}|{stat.st_size}|{stat.st_mtime_ns}"
    return hashlib.sha1(f"{DEMUCS_MODEL}|{ident}".encode()).hexdigest()[:16]


def _load_cached(folder: Path) -> AudioSource | None:
    stems = {n: folder / f"{n}.wav" for n in STEM_NAMES}
    mix, title = folder / "mix.wav", folder / "title.txt"
    if mix.exists() and title.exists() and all(p.exists() for p in stems.values()):
        folder.touch()  # mark as recently used
        return AudioSource(title=title.read_text(encoding="utf-8"), mix=mix, stems=stems)
    return None


def _store(folder: Path, source: AudioSource) -> AudioSource:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source.mix, folder / "mix.wav")
        for name, path in (source.stems or {}).items():
            shutil.copyfile(path, folder / f"{name}.wav")
        (folder / "title.txt").write_text(source.title, encoding="utf-8")
        old = sorted((d for d in CACHE_DIR.iterdir() if d.is_dir()),
                     key=lambda d: d.stat().st_mtime, reverse=True)[CACHE_KEEP:]
        for d in old:
            shutil.rmtree(d, ignore_errors=True)
    except OSError:
        return source   # caching is optional
    return _load_cached(folder) or source


def prepare_audio(input_value: str, work_dir: Path, separate: bool = True) -> AudioSource:
    """Entry point for stage 1. `work_dir` must outlive the returned paths."""
    folder = None
    if separate:
        try:
            folder = CACHE_DIR / _cache_key(input_value)
        except OSError as exc:
            raise SeparationError(f"Input file not found: {input_value}") from exc
        cached = _load_cached(folder)
        if cached:
            print("      using cached stems (skipping download and Demucs)", flush=True)
            return cached
    if is_url(input_value):
        mix, title = download_wav(input_value, work_dir)
    else:
        path = Path(input_value).expanduser()
        mix, title = local_audio_to_wav(path, work_dir), path.stem
    stems = separate_stems(mix, work_dir) if separate else None
    source = AudioSource(title=title, mix=mix, stems=stems)
    return _store(folder, source) if folder else source
