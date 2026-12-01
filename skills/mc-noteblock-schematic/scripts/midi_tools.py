"""Helpers for the "find a MIDI first" step of the skill.

    python midi_tools.py info <youtube-url>
        Title, artist/channel and duration of a video, WITHOUT downloading
        any audio. Use it to build the MIDI search query and to know how long
        the song should be.

    python midi_tools.py check <file.mid> [--expect-seconds N]
        Read a MIDI file (it is only parsed, never executed) and print its
        tracks with the role the arranger would give each one. Verdict:
            exit 0  OK    usable
            exit 1  WARN  usable, but its length differs from the recording
                          by more than 15% (often a cover, a cut or another song)
            exit 2  FAIL  unreadable, empty, or no melody-like track
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

LENGTH_TOLERANCE = 0.15


def info(url: str) -> int:
    import yt_dlp
    options = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            data = ydl.extract_info(url, download=False) or {}
    except Exception as exc:  # yt-dlp raises many error types
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({
        "title": data.get("title"),
        "track": data.get("track"),
        "artist": data.get("artist") or data.get("creator"),
        "channel": data.get("channel") or data.get("uploader"),
        "duration_seconds": data.get("duration"),
    }, ensure_ascii=False, indent=2))
    return 0


def check(path: Path, expect_seconds: float | None) -> int:
    from midi_arranger import describe_tracks
    try:
        from midi_io import load_midi
        midi = load_midi(path)
    except Exception as exc:
        print(f"FAIL: cannot read {path.name} as MIDI: {exc}")
        return 2
    length = midi.get_end_time()
    tracks = describe_tracks(midi)
    tempos = midi.get_tempo_changes()[1]
    print(f"File:     {path.name}")
    print(f"Length:   {length:.1f} s" + (f" (recording: {expect_seconds:.1f} s)" if expect_seconds else ""))
    print(f"Tempo:    {tempos[0]:.1f} BPM" + (f" ({len(tempos)} tempo changes)" if len(tempos) > 1 else "")
          if len(tempos) else "Tempo:    none")
    print("Tracks:")
    for t in tracks:
        print(t.row().replace(" -> -", ""))
    best = max((t for t in tracks if not t.is_drum), key=lambda t: t.score, default=None)
    if not tracks or sum(t.notes for t in tracks) == 0:
        print("FAIL: the file has no notes.")
        return 2
    if best is None or best.score <= 0:
        print("FAIL: no melody-like track (nothing in the melody range with enough notes).")
        return 2
    print(f"Melody:   track {best.index} ({best.name}) would be the lead")
    if expect_seconds:
        diff = abs(length - expect_seconds) / expect_seconds
        if diff > LENGTH_TOLERANCE:
            print(f"WARN: length differs from the recording by {diff:.0%}: "
                  f"maybe a cover, a short version, or a different song.")
            return 1
    print("OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_info = sub.add_parser("info", help="video title / artist / duration, no download")
    p_info.add_argument("url")
    p_check = sub.add_parser("check", help="validate a MIDI file")
    p_check.add_argument("file", type=Path)
    p_check.add_argument("--expect-seconds", type=float)
    args = parser.parse_args(argv)
    if args.cmd == "info":
        return info(args.url)
    return check(args.file, args.expect_seconds)


if __name__ == "__main__":
    sys.exit(main())
