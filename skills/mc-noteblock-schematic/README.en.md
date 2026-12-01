# mc-noteblock-schematic

Turns a song into a Minecraft note block build you can play in game (`.litematic`, placed with the Litematica mod).

- Input: a YouTube link, an audio file (`.wav`, `.mp3`, `.flac`, ...) or a MIDI file
- Output: `<song>.litematic`, a preview image `<song>_preview.png`, and a preview WAV `<song>_preview.wav` (listen before you build: it plays exactly what the build plays)

## Usage

Just ask in Claude Code, for example:

> Turn this song into a Minecraft note block build: https://www.youtube.com/watch?v=...

> Make a note block schematic from this MIDI: C:\Users\you\Downloads\song.mid

For a YouTube link, Claude **looks for a MIDI of the song first** (exact notes and a real melody track give a clearly better build) and shows up to 3 candidates to pick from. If you pick none, or nothing is found, it transcribes the recording.

## What you get

- One deck per part, stacked: drums, bass, chords, choir, counter-melody, lead
- All decks share one timeline, so every part sounds from the same column and the drums never lag
- The start is the stone button on the lapis block at the top (next to a sea lantern). Press it and walk along with the playing column: note blocks are audible within about 48 blocks
- The default is a clean, recognizable version: the melody stays clear on top and chords are simplified; every drum hit is kept

## Requirements

- Runs locally with Claude Code (or Codex), not in the Claude.ai sandbox
- Python 3.10 or 3.11 (tested on 3.11; basic-pitch does not support newer versions)
- ffmpeg for audio input (Windows: `winget install Gyan.FFmpeg`)
- The first run creates a `.venv` in the skill folder and installs about 1.5 GB of packages (torch, TensorFlow, Demucs)
- With Minecraft Java installed, the preview uses the real note block sounds (read from your own installation, never copied or redistributed)

## Common options

| Option | Effect |
|---|---|
| `--full` | Denser arrangement (more harmony and chords) |
| `--lead-track N` | MIDI: use track N as the melody |
| `--polyphony N` | Distinct notes per tick, default 12 |
| `--ticks-per-beat N` | Force the beat length in ticks (when the tempo is detected wrong) |
| `--transpose T` | Shift by T semitones |

See [SKILL.md](SKILL.md) for every option and how the pipeline works.
