"""Stage 3: quantize role-tagged notes onto the redstone grid and pick blocks.

Grid: 1 redstone tick = 100 ms (10 per second). With a TempoMap (default) each
note is snapped to the song's beat grid and every beat is a whole number of
ticks (see tempo.py); without one, raw times are scaled by --speed and rounded.

Routing (base block goes directly under the note block). Each instrument
plays 25 semitones starting at its own lowest pitch, so `note = pitch - low`
after folding the pitch by octaves into that instrument's range:

    instrument  block          range (MIDI)    used for
    bass        oak_planks     F#1-F#3 30-54   role bass
    harp        dirt           F#3-F#5 54-78   harmony default, piano
    pling       glowstone      F#3-F#5 54-78   lead default, electric piano
    guitar      white_wool     F#2-F#4 42-66   warm staccato harmony, GM guitars
    flute       clay           F#4-F#6 66-90   sustained lead/harmony, GM pipes
    bell        gold_block     F#5-F#7 78-102  high lead, glockenspiel
    chime       packed_ice     F#5-F#7 78-102  high sustained harmony
    xylophone   bone_block     F#5-F#7 78-102  high staccato harmony
    bit         emerald_block  F#3-F#5 54-78   counter-melody (synth hook under vocals)
    basedrum    stone          note 0          kick
    snare       sand           note 8          snare / clap
    hat         glass          note 12         hi-hat / cymbal
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from extractor import HIGH_REGISTER, NoteEvent
from tempo import TempoMap

TICKS_PER_SECOND = 10
DEFAULT_POLYPHONY = 12
MAX_POLYPHONY = 24
ROLES = ("lead", "counter", "choir", "harmony", "bass", "drum")
# Most distinct notes a role may keep on one tick (the rest is lowest priority).
DECK_CAPACITY = 6       # note blocks per part per tick (schematic_builder.NOTES_PER_COLUMN)
ROLE_CAPS = {"lead": 1, "counter": 1, "choir": 3, "bass": 2}

# Emphasis: several identical note blocks on one tick sound louder than one.
# The melody is tripled and the bass and kick doubled, so the melody is never
# buried under chords and harmony voices.
EMPHASIS = {"lead": 3, "bass": 2, "kick": 2}


@dataclass(frozen=True)
class Instrument:
    name: str          # note block `instrument` property
    base_block: str    # block placed under the note block
    low_pitch: int     # MIDI pitch at note=0 (unused for drums)


INSTRUMENTS = {i.name: i for i in (
    Instrument("bass", "minecraft:oak_planks", 30),
    Instrument("harp", "minecraft:dirt", 54),
    Instrument("pling", "minecraft:glowstone", 54),
    Instrument("guitar", "minecraft:white_wool", 42),
    Instrument("flute", "minecraft:clay", 66),
    Instrument("bell", "minecraft:gold_block", 78),
    Instrument("chime", "minecraft:packed_ice", 78),
    Instrument("xylophone", "minecraft:bone_block", 78),
    Instrument("bit", "minecraft:emerald_block", 54),
    Instrument("basedrum", "minecraft:stone", 0),
    Instrument("snare", "minecraft:sand", 0),
    Instrument("hat", "minecraft:glass", 0),
)}
# Drum voice -> (instrument, note). Extra MIDI percussion reuses the three drum
# sounds at other pitches, so it never merges with the core kit on a tick.
DRUMS = {"kick": ("basedrum", 0), "snare": ("snare", 8), "hat": ("hat", 12),
         "tom_low": ("basedrum", 7), "tom_high": ("basedrum", 14),
         "tambourine": ("hat", 20), "crash": ("snare", 20)}
EXTRA_PERCUSSION = ("tom_low", "tom_high", "tambourine", "crash")
PITCHED_HINTS = {"harp", "pling", "guitar", "flute", "bell", "chime", "xylophone", "bit"}


@dataclass(frozen=True)
class BlockNote:
    instrument: Instrument
    note: int          # click count 0-24
    velocity: int
    role: str
    pitch: int         # sounding MIDI pitch (drums: GM drum note), for the preview
    hint: str | None
    copies: int = 1    # identical note blocks fired together (louder)


@dataclass
class QuantizedSong:
    ticks: dict[int, list[BlockNote]]          # tick (0 = first note) -> notes
    dropped_polyphony: int = 0
    placed_by_role: Counter = field(default_factory=Counter)
    placed_by_instrument: Counter = field(default_factory=Counter)
    placed_drums: Counter = field(default_factory=Counter)   # kick/snare/hat

    @property
    def length_ticks(self) -> int:
        return max(self.ticks) if self.ticks else 0

    @property
    def note_count(self) -> int:
        return sum(len(v) for v in self.ticks.values())


def fold(pitch: int, low: int) -> int:
    while pitch < low:
        pitch += 12
    while pitch > low + 24:
        pitch -= 12
    return pitch


def route(event: NoteEvent, transpose: int) -> BlockNote | None:
    if event.role == "drum":
        if event.timbre_hint not in DRUMS:
            return None
        name, note = DRUMS[event.timbre_hint]
        return BlockNote(INSTRUMENTS[name], note, event.velocity, "drum",
                         event.midi_pitch, event.timbre_hint)

    pitch = event.midi_pitch + transpose
    if event.role == "bass":
        name = "bass"
    elif event.timbre_hint in PITCHED_HINTS:
        name = event.timbre_hint
    elif event.role == "lead":
        name = "bell" if pitch >= HIGH_REGISTER else "pling"
    else:
        name = "chime" if pitch >= HIGH_REGISTER else "harp"
    instrument = INSTRUMENTS[name]
    pitch = fold(pitch, instrument.low_pitch)
    return BlockNote(instrument, pitch - instrument.low_pitch, event.velocity,
                     event.role, pitch, event.timbre_hint)


def prioritize(notes: list[BlockNote]) -> list[BlockNote]:
    """Order one tick's notes: drums, lead, bass root, counter-melody,
    chords, harmony voices, then anything over a role's cap."""
    by_vel = lambda n: -n.velocity  # noqa: E731
    groups = {r: sorted((n for n in notes if n.role == r),
                        key=(lambda n: n.pitch) if r == "bass" else by_vel) for r in ROLES}
    order = ("drum", "lead", "bass", "counter", "harmony", "choir")
    head = [n for r in order for n in groups[r][:ROLE_CAPS.get(r, 99)]]
    tail = [n for r in ("lead", "bass") for n in groups[r][ROLE_CAPS[r]:]]
    return head + tail


def fit_copies(notes: list[BlockNote]) -> list[BlockNote]:
    """Each part has one deck column of DECK_CAPACITY note blocks per tick.
    When a part's emphasis copies would overflow it, take copies away (the
    most-copied note first); distinct notes are never removed here."""
    out = list(notes)
    for role in {n.role for n in out}:
        idx = [i for i, n in enumerate(out) if n.role == role]
        while sum(out[i].copies for i in idx) > DECK_CAPACITY:
            i = max(idx, key=lambda k: out[k].copies)
            if out[i].copies == 1:
                break
            out[i] = replace(out[i], copies=out[i].copies - 1)
    return out


def quantize(notes: list[NoteEvent], speed: float = 1.0,
             polyphony: int = DEFAULT_POLYPHONY, transpose: int = 0,
             tempo: TempoMap | None = None, emphasis: bool = True) -> QuantizedSong:
    """Entry point for stage 3."""
    if speed <= 0:
        raise ValueError("speed must be positive")
    polyphony = max(1, min(polyphony, MAX_POLYPHONY))

    # Identical (instrument, note) pairs on one tick are merged: two such
    # blocks would sound like one.
    buckets: dict[int, dict[tuple[str, int], BlockNote]] = defaultdict(dict)
    for event in notes:
        routed = route(event, transpose)
        if routed is None:
            continue
        if tempo is not None:
            tick = tempo.tick(event.start_sec)
        else:
            tick = round(event.start_sec * TICKS_PER_SECOND / speed)
        key = (routed.instrument.name, routed.note)
        if key not in buckets[tick] or routed.velocity > buckets[tick][key].velocity:
            buckets[tick][key] = routed

    song = QuantizedSong(ticks={})
    first = min(buckets) if buckets else 0
    for tick in sorted(buckets):
        ranked = prioritize(list(buckets[tick].values()))
        kept = ranked[:polyphony]
        song.dropped_polyphony += len(buckets[tick]) - len(kept)
        for n in kept:
            song.placed_by_role[n.role] += 1
            song.placed_by_instrument[n.instrument.name] += 1
            if n.role == "drum":
                song.placed_drums[n.hint] += 1
        if emphasis:
            kept = fit_copies([replace(n, copies=EMPHASIS.get(n.hint if n.role == "drum" else n.role, 1))
                               for n in kept])
        song.ticks[tick - first] = kept
    return song
