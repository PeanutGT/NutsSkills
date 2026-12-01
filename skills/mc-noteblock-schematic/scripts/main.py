"""CLI: YouTube URL, audio file or .mid -> note block .litematic + preview PNG.

Stages:
    1. stem_separator   download/decode audio, Demucs 4-stem split
    2. tempo + arranger beat grid, key, chords, clean lead/bass/chord parts,
                        drum onset classification (extractor.py for MIDI/raw)
    3. quantizer        beat-locked redstone tick grid + instrument routing
    4. schematic_builder  one deck per role, lockstep spines, export + verify
    5. preview_renderer   blueprint + piano-roll PNG
    6. audio_renderer     approximate listen of the build as a WAV

Examples:
    python main.py --input "https://www.youtube.com/watch?v=..."
    python main.py --input song.mid --polyphony 6
    python main.py --input song.mp3 --no-separate
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

# Allow running as `python scripts/main.py` from any working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Must happen before numpy / torch / tensorflow load, or they grab every core.
import resources  # noqa: E402

THREADS = resources.threads_from_argv(sys.argv[1:])
resources.limit_resources(THREADS)

import arranger  # noqa: E402
import extractor  # noqa: E402
import tempo  # noqa: E402
from quantizer import (DEFAULT_POLYPHONY, EXTRA_PERCUSSION, MAX_POLYPHONY,  # noqa: E402
                       TICKS_PER_SECOND, quantize)
from schematic_builder import VerificationError, build  # noqa: E402
from stem_separator import SeparationError, is_audio_file, is_url, prepare_audio  # noqa: E402

MIDI_SUFFIXES = {".mid", ".midi"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a YouTube URL, audio file or MIDI file into a Minecraft "
                    "note block .litematic plus a preview PNG.")
    parser.add_argument("--input", required=True,
                        help="YouTube URL, audio file (.wav/.mp3/...) or .mid file")
    parser.add_argument("--output", help="output .litematic path "
                        "(default: <song_name>.litematic in the current directory)")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="playback speed multiplier, e.g. 1.5 = 50%% faster (default 1.0); "
                             "with tempo lock it shifts the target before rounding to whole ticks")
    parser.add_argument("--polyphony", type=int, default=DEFAULT_POLYPHONY,
                        help=f"max simultaneous notes per tick, 1-{MAX_POLYPHONY} "
                             f"(default {DEFAULT_POLYPHONY})")
    parser.add_argument("--transpose", type=int, default=0,
                        help="semitones to shift pitched notes, e.g. -12 (default 0)")
    parser.add_argument("--no-separate", action="store_true",
                        help="skip Demucs stem separation (faster, no drum detection)")
    parser.add_argument("--threads", type=int, default=THREADS,
                        help=f"CPU threads for the heavy models (default {THREADS}, half the "
                             f"cores); the run also uses below-normal priority")
    parser.add_argument("--raw", action="store_true",
                        help="play every transcribed (or MIDI) note as is, instead of the "
                             "clean arrangement (melody line, bass line, chords)")
    parser.add_argument("--full", action="store_true",
                        help="denser arrangement: up to 3 harmony voices, weaker chord hits, "
                             "(default is the clean, recognizable version; drums are always complete)")
    parser.add_argument("--mc-assets", type=Path,
                        help="Minecraft Java 'assets' folder for the preview's note block sounds "
                             "(default: found automatically; stand-in sounds if none)")
    parser.add_argument("--lead-track", type=int,
                        help="MIDI input: track number (from the track table) to use as the melody")
    parser.add_argument("--no-emphasis", action="store_true",
                        help="one note block per note (default doubles melody, bass and kick)")
    parser.add_argument("--no-tempo-lock", action="store_true",
                        help="round raw note times to ticks instead of locking beats to whole ticks")
    parser.add_argument("--ticks-per-beat", type=int,
                        help=f"force the beat length in redstone ticks "
                             f"({tempo.MIN_TICKS_PER_BEAT}-{tempo.MAX_TICKS_PER_BEAT}; "
                             f"6 = 100 BPM, 5 = 120 BPM, 4 = 150 BPM)")
    return parser.parse_args(argv)


def resolve_output(output: str | None, song_name: str) -> Path:
    path = Path(output) if output else Path.cwd() / song_name
    if path.suffix.lower() != ".litematic":
        path = path.with_name(path.name + ".litematic")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def extract_input(args: argparse.Namespace) -> tuple[extractor.Extraction, tempo.TempoMap, str]:
    """Stages 1-2. Returns the notes, the tick grid and a one-line analysis summary."""
    value = args.input
    if not is_url(value) and Path(value).suffix.lower() in MIDI_SUFFIXES:
        path = Path(value).expanduser()
        if not path.exists():
            raise extractor.ExtractionError(f"Input file not found: {path}")
        print("[1/6] MIDI input: stem separation not needed", flush=True)
        print("[2/6] Reading MIDI tracks, roles and tempo map...", flush=True)
        tmap = make_tempo_map(args, None if args.no_tempo_lock else tempo.detect_midi_beats(path), "midi")
        if args.raw:
            return extractor.finish(path.stem, extractor.extract_midi(path), "midi-raw"), tmap, ""
        from midi_arranger import arrange_midi
        arr, tracks = arrange_midi(path, tmap, style(args), args.lead_track)
        print("      MIDI tracks (use --lead-track N to pick another melody):", flush=True)
        for t in tracks:
            print(t.row(), flush=True)
        return extractor.finish(path.stem, arr.notes, "midi"), tmap, summarize(arr)
    if not is_url(value) and not is_audio_file(value):
        raise extractor.ExtractionError(
            f"Unsupported input {value}: give a YouTube URL, an audio file or a .mid file.")

    with tempfile.TemporaryDirectory(prefix="mc_noteblock_") as tmp:
        separate = not args.no_separate
        print("[1/6] Fetching audio" + (" and separating 4 stems with Demucs "
              "(several minutes on CPU)..." if separate else " (no separation)..."), flush=True)
        audio = prepare_audio(value, Path(tmp), separate=separate)
        print("[2/6] Tracking beats...", flush=True)
        tmap = make_tempo_map(args, None if args.no_tempo_lock else tempo.detect_audio_beats(audio.mix),
                              "audio")
        if not audio.stems:
            print("      Transcribing the full mix...", flush=True)
            return extractor.finish(audio.title, extractor.extract_mix(audio.mix), "mix"), tmap, ""
        if args.raw:
            print("      Transcribing each stem note by note (--raw)...", flush=True)
            return (extractor.finish(audio.title, extractor.extract_stems(audio.stems), "stems-raw"),
                    tmap, "")
        print("      Arranging: key, chords, melody and bass lines, drums...", flush=True)
        arr = arranger.arrange_stems(audio.stems, audio.mix, tmap, style(args))
        return extractor.finish(audio.title, arr.notes, "stems"), tmap, summarize(arr)


def style(args: argparse.Namespace) -> arranger.Style:
    return arranger.FULL if args.full else arranger.CLEAN


def summarize(arr: arranger.Arrangement) -> str:
    names = [c.name for i, c in enumerate(arr.chords) if i == 0 or c.name != arr.chords[i - 1].name]
    return (f"key {arr.key} (confidence {arr.key.confidence:.2f}), "
            f"{len(names)} chord changes: " + " ".join(names[:12]) + (" ..." if len(names) > 12 else ""))


def make_tempo_map(args: argparse.Namespace, beats, source: str) -> tempo.TempoMap:
    if beats is None:
        return tempo.unlocked_map(args.speed)
    tmap = tempo.build_map(beats, source, speed=args.speed, ticks_per_beat=args.ticks_per_beat)
    if tmap is None:
        print("      note: no steady beat found; using the raw 0.1 s grid instead", flush=True)
        return tempo.unlocked_map(args.speed)
    return tmap


def print_report(extraction, song, result, preview_path, preview_size, tmap, summary,
                 audio_path, sounds: str = "") -> None:
    x, y, z = result.size
    seconds = result.duration_ticks / TICKS_PER_SECOND
    rows = [
        ("Lead melody", extraction.count("lead"), song.placed_by_role["lead"]),
        ("Counter-melody", extraction.count("counter"), song.placed_by_role["counter"]),
        ("Choir / voices", extraction.count("choir"), song.placed_by_role["choir"]),
        ("Chords / harmony", extraction.count("harmony"), song.placed_by_role["harmony"]),
        ("Bass", extraction.count("bass"), song.placed_by_role["bass"]),
        ("Kick hits", extraction.count("drum", "kick"), song.placed_drums["kick"]),
        ("Snare hits", extraction.count("drum", "snare"), song.placed_drums["snare"]),
        ("Hi-hat hits", extraction.count("drum", "hat"), song.placed_drums["hat"]),
        ("Other percussion", sum(extraction.count("drum", h) for h in EXTRA_PERCUSSION),
         sum(song.placed_drums[h] for h in EXTRA_PERCUSSION)),
    ]
    print()
    print(f"Source:          {extraction.source}")
    print(f"{'Track':<18}{'Extracted':>10}{'Placed':>8}")
    for name, found, placed in rows:
        print(f"{name:<18}{found:>10}{placed:>8}")
    print()
    print(f"Schematic:       {result.path}")
    print(f"Preview:         {preview_path}  ({preview_size[0]}x{preview_size[1]} px)")
    print(f"Listen:          {audio_path}  ({sounds or 'approximate sound of the build'})")
    print(f"Bounding box:    X={x} Y={y} Z={z}  rows: "
          + ", ".join(f"{k} {v}" for k, v in result.rows.items()))
    print("Decks:           " + ", ".join(
        f"{k} = deck {1 + v // 4} (y {v}-{v + 3})" for k, v in result.decks.items())
          + "  (spines in lockstep, stacked)")
    sx, sy, sz = result.start
    print(f"Start button:    X={sx} Y={sy} Z={sz} from the schematic corner, on the lapis "
          f"block next to the sea lantern, on top")
    print("Tempo:           " + tmap.describe())
    if summary:
        print("Analysis:        " + summary)
    print(f"Duration:        {seconds:.1f} s = {result.duration_ticks} redstone ticks "
          f"(+{result.lead_in_ticks} ticks after the button press)")
    print(f"Note blocks:     {result.note_blocks}")
    print("Instruments:     " + ", ".join(
        f"{name} {count}" for name, count in sorted(result.instrument_counts.items())))
    if song.dropped_polyphony:
        print(f"Dropped:         {song.dropped_polyphony} lower-priority notes over the polyphony cap")
    if result.dropped_overflow:
        print(f"Dropped:         {result.dropped_overflow} notes over 6 per deck on one tick")
    for warning in result.warnings:
        print(f"Warning:         {warning}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.speed <= 0:
        print("error: --speed must be greater than 0", file=sys.stderr)
        return 2
    if args.ticks_per_beat is not None and not (
            tempo.MIN_TICKS_PER_BEAT <= args.ticks_per_beat <= tempo.MAX_TICKS_PER_BEAT):
        print(f"error: --ticks-per-beat must be {tempo.MIN_TICKS_PER_BEAT}-"
              f"{tempo.MAX_TICKS_PER_BEAT}", file=sys.stderr)
        return 2
    if not 1 <= args.polyphony <= MAX_POLYPHONY:
        print(f"note: --polyphony clamped to 1-{MAX_POLYPHONY} (layout limit)", file=sys.stderr)

    try:
        extraction, tmap, summary = extract_input(args)
        print(f"      {len(extraction.notes)} events extracted", flush=True)
        print(f"[3/6] Quantizing ({tmap.describe()}) and routing instruments...", flush=True)
        song = quantize(extraction.notes, args.speed, args.polyphony, args.transpose, tempo=tmap,
                        emphasis=not args.no_emphasis)
        print("[4/6] Building and verifying the schematic...", flush=True)
        output = resolve_output(args.output, extraction.song_name)
        result = build(song, output, extraction.song_name)
        print("[5/6] Rendering the preview...", flush=True)
        from preview_renderer import render_preview  # lazy: matplotlib import is slow
        preview_path = output.with_name(output.stem + "_preview.png")
        tempo_text = (f"{tmap.locked_bpm:.0f} BPM = {tmap.ticks_per_beat} ticks/beat"
                      if tmap.source != "unlocked" else "")
        preview_size = render_preview(song, result, preview_path, extraction.song_name, tempo_text)
        print("[6/6] Rendering the listening preview...", flush=True)
        from audio_renderer import render_audio
        audio_path = output.with_name(output.stem + "_preview.wav")
        _, sounds = render_audio(song, audio_path, assets=args.mc_assets)
    except (extractor.ExtractionError, SeparationError, VerificationError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print_report(extraction, song, result, preview_path, preview_size, tmap, summary,
                 audio_path, sounds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
