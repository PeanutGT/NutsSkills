"""Stage 4: lay out a redstone note block player and export it as .litematic.

Layout (local coordinates, +x = east, +z = south, y = up)
---------------------------------------------------------
One deck per musical role, stacked bottom to top in DECK_ORDER:
drums, bass, chords, choir (melody harmony voices), counter-melody, lead. Each deck is DECK_HEIGHT (4) blocks; inside the
deck with base b:
    y=b+0  smooth_stone support, only under gravity blocks (sand)
    y=b+1  smooth_stone floor, or the instrument block under each note block
    y=b+2  redstone components and note blocks
    y=b+3  air above every note block (required for it to sound)
A deck's lowest blocks sit on the air layer of the deck below, so no power
crosses between decks and every note block keeps its air.

Lockstep spines (all parts sound from the same place)
    Every deck has its own spine, but all spines are built from the SAME tick
    list (the union of all roles' ticks): a deck with nothing to play on a
    tick still gets the column block, just without branches. So the spines
    are geometrically identical, stacked straight above each other, and the
    drums, bass, chords and melody that sound together are always in the same
    column, at most 20 blocks apart vertically.

Start (one button, every deck)
    The lapis start block S with the button is at the top deck's spine
    level, (0, top+2, 0), easy to reach from above, with a lapis pillar and a
    sea lantern right beside it. (Lapis, because emerald is the "bit" note
    block instrument block.) The top deck's spine reads S directly.
    A dust staircase runs down westward from S. At each lower deck's level a
    branch turns north and runs back east along z = -1 into that deck's spine
    at (1, b+2, 0), and the staircase passes a refresh repeater before going
    lower (dust only carries 15 blocks). Every repeater on the way adds a tick,
    so each deck's lead-in is shortened by exactly its feed delay, and all
    decks play their first column at the same tick.

Spine
    A line of repeaters. Every tick that plays notes is a "column": a solid
    block on the spine, strongly powered by the repeater behind it; the next
    repeater reads that block. Silences are compressed into repeater delays
    of 1-4 ticks.

Branches
    From a column block, redstone dust runs sideways (+z and -z) and ends by
    pointing into a terminal block; the terminal activates the 3 note blocks
    touching it. Columns are at least 2 blocks apart. Neighbouring columns
    alternate short (2 dust) and long (4 dust) branches, so no note block
    touches another column's terminal, and power at a terminal never drops
    below 11.

Serpentine
    After ROW_LIMIT spine blocks, the spine turns at the next silence of at
    least TURN_MIN_GAP ticks: a corner block feeds a zero-delay dust line to
    the next row, and the repeaters around the corner add up to the silence,
    so timing never changes.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from litemapy import BlockState, Region, Schematic

from quantizer import INSTRUMENTS, BlockNote, QuantizedSong

Y_SUPPORT, Y_FLOOR, Y_PARTS, Y_AIR = 0, 1, 2, 3     # offsets inside a deck
DECK_HEIGHT = 4
DECK_ORDER = ("drum", "bass", "harmony", "choir", "counter", "lead")   # bottom to top

ROW_LIMIT = 128          # spine blocks per row before looking for a turn
TURN_MIN_GAP = 2         # one approach + one departure repeater
ROW_PITCH = 14           # z distance between rows (corner dust run length)
MAX_DELAY = 4            # repeater maximum delay in redstone ticks
LEAD_IN_REPEATERS = 2    # repeaters between the button block and column 1
LEAD_IN_TICKS = 3        # minimum button press -> first column (more with many decks)
MAX_DUST_RUN = 14        # dust blocks between refresh repeaters (signal lasts 15)
NOTES_PER_COLUMN = 6     # 2 branches x 3 note blocks

FLOOR = "minecraft:smooth_stone"
SPINE_BLOCK = "minecraft:smooth_stone"
AIR = "minecraft:air"
NOTE_BLOCK = "minecraft:note_block"
BUTTON = "minecraft:stone_button"
START_BLOCK = "minecraft:lapis_block"
MARKER_BLOCK = "minecraft:lapis_block"
MARKER_TOP = "minecraft:sea_lantern"
GRAVITY_BLOCKS = {"minecraft:sand", "minecraft:red_sand", "minecraft:gravel"}
SHORT_BRANCH, LONG_BRANCH = 2, 4

Pos = tuple[int, int, int]


class VerificationError(RuntimeError):
    """Raised when the exported file does not match what was built."""


@dataclass
class BuildResult:
    path: Path
    size: tuple[int, int, int]              # (X, Y, Z) bounding box in blocks
    note_blocks: int
    duration_ticks: int                     # first note to last note
    lead_in_ticks: int                      # button press to first note
    rows: dict[str, int]                    # role -> spine row count
    decks: dict[str, int]                   # role -> deck base y
    start: Pos                              # origin-based position of the button
    instrument_counts: Counter              # instrument name -> note blocks
    blocks: dict[Pos, str]                  # origin-based position -> block id
    note_instruments: dict[Pos, str]        # note block position -> instrument
    warnings: list[str] = field(default_factory=list)
    dropped_overflow: int = 0               # notes over 6 per deck per tick


def _facing_for_output(dx: int, dz: int) -> str:
    """Repeater `facing` points to its input, i.e. opposite its output."""
    return {(1, 0): "west", (-1, 0): "east", (0, 1): "north", (0, -1): "south"}[(dx, dz)]


def _split_delay(total: int, count: int) -> list[int]:
    if not count <= total <= count * MAX_DELAY:
        raise ValueError(f"cannot split {total} ticks over {count} repeaters")
    base, extra = divmod(total, count)
    return [base + (1 if i < extra else 0) for i in range(count)]


class Layout:
    """Collects block placements in local coordinates before export."""

    def __init__(self) -> None:
        self.blocks: dict[Pos, BlockState] = {}
        self.notes: dict[Pos, str] = {}
        self.lead_in = LEAD_IN_TICKS

    def place(self, pos: Pos, state: BlockState) -> None:
        if pos in self.blocks and self.blocks[pos].id != AIR:
            raise RuntimeError(f"layout collision at {pos}")
        self.blocks[pos] = state

    def wire(self, pos: Pos, **sides: str) -> None:
        """Redstone dust at `pos` on a floor block; sides map direction -> side/up."""
        props = {d: sides.get(d, "none") for d in ("north", "south", "east", "west")}
        self.place((pos[0], pos[1] - 1, pos[2]), BlockState(FLOOR))
        self.place(pos, BlockState("minecraft:redstone_wire", power="0", **props))

    def repeater_at(self, pos: Pos, dx: int, delay: int) -> None:
        """Repeater at `pos` (on a floor block) whose output points along x by dx."""
        self.place((pos[0], pos[1] - 1, pos[2]), BlockState(FLOOR))
        self.place(pos, BlockState("minecraft:repeater", facing=_facing_for_output(dx, 0),
                                   delay=str(delay), locked="false", powered="false"))

    def deck(self, base: int) -> "Deck":
        return Deck(self, base)


class Deck:
    """Placement helpers for one deck whose support layer is at y = base."""

    def __init__(self, layout: Layout, base: int) -> None:
        self.layout, self.base = layout, base

    def put(self, x: int, dy: int, z: int, state: BlockState) -> None:
        self.layout.place((x, self.base + dy, z), state)

    def solid(self, x: int, z: int, block: str = SPINE_BLOCK) -> None:
        self.put(x, Y_FLOOR, z, BlockState(FLOOR))
        self.put(x, Y_PARTS, z, BlockState(block))

    def repeater(self, x: int, z: int, dx: int, delay: int) -> None:
        self.put(x, Y_FLOOR, z, BlockState(FLOOR))
        self.put(x, Y_PARTS, z, BlockState(
            "minecraft:repeater", facing=_facing_for_output(dx, 0), delay=str(delay),
            locked="false", powered="false",
        ))

    def dust(self, x: int, z: int, *sides: str, dy: int = Y_PARTS,
             up: tuple[str, ...] = ()) -> None:
        """Dust at height dy on a floor block; `up` sides climb onto the next block."""
        props = {d: ("up" if d in up else "side" if d in sides else "none")
                 for d in ("north", "south", "east", "west")}
        self.put(x, dy - 1, z, BlockState(FLOOR))
        self.put(x, dy, z, BlockState("minecraft:redstone_wire", power="0", **props))

    def dust_line(self, x: int, z_from: int, zdir: int, toward_x: int) -> None:
        """Zero-delay dust from beside a powered block at (x, z_from) to a new
        row ROW_PITCH away, bending at the end toward a repeater at x+toward_x."""
        for step in range(1, ROW_PITCH):
            self.dust(x, z_from + zdir * step, "north", "south")
        back = "north" if zdir == 1 else "south"
        bend = "east" if toward_x == 1 else "west"
        self.dust(x, z_from + zdir * ROW_PITCH, back, bend)

    def note_block(self, x: int, z: int, note: BlockNote) -> None:
        inst = note.instrument
        if inst.base_block in GRAVITY_BLOCKS:
            self.put(x, Y_SUPPORT, z, BlockState(FLOOR))
        self.put(x, Y_FLOOR, z, BlockState(inst.base_block))
        self.put(x, Y_PARTS, z, BlockState(
            NOTE_BLOCK, instrument=inst.name, note=str(note.note), powered="false",
        ))
        self.put(x, Y_AIR, z, BlockState(AIR))   # mandatory: air above
        self.layout.notes[(x, self.base + Y_PARTS, z)] = inst.name


class SpineWriter:
    """Walks one spine, emitting repeaters, columns and row turns."""

    def __init__(self, layout: Deck, x: int, z: int, zdir: int) -> None:
        self.layout = layout
        self.x, self.z = x, z          # next free spine position
        self.dir = 1                   # +1 east, -1 west
        self.zdir = zdir               # direction new rows are added in
        self.row_start_x = x
        self.rows = 1
        self.column_index = 0
        self.long_rows = 0

    @property
    def row_length(self) -> int:
        return abs(self.x - self.row_start_x)

    def repeaters(self, delay: int, min_count: int = 1) -> None:
        count = max(min_count, math.ceil(delay / MAX_DELAY))
        for d in _split_delay(delay, count):
            self.layout.repeater(self.x, self.z, self.dir, d)
            self.x += self.dir

    def turn(self, gap: int) -> None:
        """Spend `gap` (>= TURN_MIN_GAP) ticks of silence turning a row."""
        approach = gap // 2
        self.repeaters(approach)
        corner_x = self.x
        self.layout.solid(corner_x, self.z)
        self.layout.dust_line(corner_x, self.z, self.zdir, toward_x=-self.dir)
        self.z += self.zdir * ROW_PITCH
        self.dir = -self.dir
        self.x = corner_x + self.dir
        self.row_start_x = self.x
        self.rows += 1
        self.repeaters(gap - approach)

    def advance(self, gap: int) -> None:
        if self.row_length >= ROW_LIMIT and gap >= TURN_MIN_GAP:
            self.turn(gap)
        else:
            self.repeaters(gap)

    def column(self, notes: list[BlockNote]) -> None:
        """One tick: the column block, plus branches only if this deck plays."""
        layout, cx, z0 = self.layout, self.x, self.z
        layout.solid(cx, z0)
        branch = SHORT_BRANCH if self.column_index % 2 == 0 else LONG_BRANCH
        for side, side_notes in ((1, notes[:3]), (-1, notes[3:6])):
            if not side_notes:
                continue
            for step in range(1, branch + 1):
                layout.dust(cx, z0 + side * step, "north", "south")
            tz = z0 + side * (branch + 1)
            layout.solid(cx, tz)
            slots = [(cx, tz + side), (cx - 1, tz), (cx + 1, tz)]
            for (nx, nz), note in zip(slots, side_notes):
                layout.note_block(nx, nz, note)
        self.column_index += 1
        self.x += self.dir


def split_decks(song: QuantizedSong) -> tuple[dict[str, dict[int, list]], int]:
    """Role -> {tick: notes}. A role over 6 notes on a tick drops the rest
    (they are already lowest priority); returns the dropped count."""
    decks: dict[str, dict[int, list]] = {}
    dropped = 0
    for tick, notes in song.ticks.items():
        for role in DECK_ORDER:
            # Expand emphasis copies; originals come first, so a full column
            # loses copies before it loses distinct notes.
            mine = [n for n in notes if n.role == role]
            extra = [n for n in mine for _ in range(n.copies - 1)]
            blocks = (mine + extra)[:NOTES_PER_COLUMN]
            if blocks:
                decks.setdefault(role, {})[tick] = blocks
                dropped += max(0, len(mine) - NOTES_PER_COLUMN)
    return {r: decks[r] for r in DECK_ORDER if r in decks}, dropped


def write_spine(spine: SpineWriter, ticks: list[int], notes: dict[int, list],
                lead_in: int, lead_in_count: int) -> None:
    previous = None
    for tick in ticks:
        if previous is None:
            spine.repeaters(lead_in + tick, min_count=lead_in_count)
        else:
            spine.advance(tick - previous)
        spine.column(notes.get(tick, []))
        previous = tick


def build_start(layout: Layout, top: int) -> None:
    """Lapis start block S with the button at the top deck's spine level,
    and a lapis pillar with a sea lantern beside it (south of S)."""
    layout.deck(top).solid(0, 0, block=START_BLOCK)
    layout.place((0, top + Y_AIR, 0), BlockState(BUTTON, face="floor", facing="north",
                                                 powered="false"))
    for y in range(Y_FLOOR, top + Y_AIR):
        layout.place((0, y, 1), BlockState(MARKER_BLOCK))
    layout.place((0, top + Y_AIR, 1), BlockState(MARKER_TOP))


def build_feeds(layout: Layout, top: int, lower_bases: list[int]) -> dict[int, int]:
    """Dust staircase down westward from S, with one branch per lower deck.

    Redstone dust only carries 15 blocks, so every lower deck's level gets a
    landing: the branch turns north from the staircase, and the staircase
    itself passes one refresh repeater before it descends further. Each
    branch has a repeater right away and another every MAX_DUST_RUN blocks
    on its way back east along z = -1 into the deck's spine at (1, b+2, 0).
    Returns deck base -> feed delay in ticks (button to that spine's input).
    """
    levels = {b + Y_PARTS: b for b in lower_bases}
    lowest = min(levels)
    delays: dict[int, int] = {}
    x, y, delay = -1, top + Y_PARTS, 0
    east = "side"                         # how the current dust meets the block east of it
    while True:
        sides = {"east": east}
        at_deck = y in levels
        if at_deck:
            sides["north"] = "side"
        if y > lowest:
            sides["west"] = "side"
        layout.wire((x, y, 0), **sides)
        if at_deck:
            delays[levels[y]] = delay + _branch(layout, x, y)
        if y == lowest:
            return delays
        if at_deck:                        # landing: refresh before descending further
            layout.repeater_at((x - 1, y, 0), -1, 1)
            delay += 1
            x -= 2
            layout.wire((x, y, 0), east="side", west="side")
        x, y, east = x - 1, y - 1, "up"


def _branch(layout: Layout, x: int, y: int) -> int:
    """North from the staircase at (x, y, 0), then east along z = -1 to x = 0
    and into the spine at (1, y, 0). Returns its delay in ticks."""
    layout.wire((x, y, -1), south="side", east="side")
    delay, run = 0, MAX_DUST_RUN          # force a repeater first
    for fx in range(x + 1, 0):
        if run >= MAX_DUST_RUN:
            layout.repeater_at((fx, y, -1), 1, 1)
            delay, run = delay + 1, 0
        else:
            layout.wire((fx, y, -1), east="side", west="side")
            run += 1
    layout.wire((0, y, -1), west="side", south="side")
    layout.wire((0, y, 0), north="side", east="side")
    return delay


def lead_in_plan(feed_delays: dict[int, int], first_tick: int) -> tuple[int, int]:
    """(total lead-in ticks, repeaters per lead-in). Every deck uses the same
    number of lead-in repeaters (so spines stay geometrically identical) and
    the deck with the slowest feed still needs at least 1 tick per repeater."""
    slowest = max(feed_delays.values(), default=0)
    total = max(LEAD_IN_TICKS, slowest + LEAD_IN_REPEATERS)
    while True:
        count = max(LEAD_IN_REPEATERS, math.ceil((total + first_tick) / MAX_DELAY))
        if total - slowest + first_tick >= count:
            return total, count
        total += 1


def plan_layout(song: QuantizedSong) -> tuple[Layout, dict[str, SpineWriter], dict[str, int], int]:
    if not song.ticks:
        raise ValueError("song has no notes to build")
    by_role, dropped = split_decks(song)
    bases = {role: i * DECK_HEIGHT for i, role in enumerate(by_role)}
    top = max(bases.values())
    layout = Layout()
    build_start(layout, top)
    feeds = {top: 0}
    if len(bases) > 1:
        feeds.update(build_feeds(layout, top, [b for b in bases.values() if b != top]))

    ticks = sorted(song.ticks)
    total, count = lead_in_plan(feeds, ticks[0])
    spines: dict[str, SpineWriter] = {}
    for role, base in bases.items():
        spines[role] = SpineWriter(layout.deck(base), 1, 0, zdir=1)
        write_spine(spines[role], ticks, by_role[role], total - feeds[base], count)
    layout.lead_in = total
    return layout, spines, bases, dropped


def export(layout: Layout, path: Path, name: str) -> tuple[tuple[int, int, int], Pos]:
    xs = [p[0] for p in layout.blocks]
    zs = [p[2] for p in layout.blocks]
    origin = (min(xs), 0, min(zs))
    height = max(p[1] for p in layout.blocks) + 1
    size = (max(xs) - origin[0] + 1, height, max(zs) - origin[2] + 1)
    region = Region(0, 0, 0, *size)
    schematic = region.as_schematic(
        name=name, author="mc-noteblock-schematic",
        description="Note block song. Press the stone button on the lapis "
                    "block next to the sea lantern, on top of the build, to play.",
    )
    for (x, y, z), state in layout.blocks.items():
        region[x - origin[0], y, z - origin[2]] = state
    schematic.save(str(path))
    return size, origin


def verify(path: Path, expected_notes: int) -> None:
    """Reload the exported file and check it is a playable build."""
    schematic = Schematic.load(str(path))
    if not schematic.regions:
        raise VerificationError("exported schematic has no regions")
    base_for = {i.name: i.base_block for i in INSTRUMENTS.values()}
    found = 0
    for region in schematic.regions.values():
        if not {s.id for s in region.palette} - {AIR}:
            raise VerificationError("block palette is empty (air only)")
        for x, y, z in region.block_positions():
            state = region[x, y, z]
            if state.id != NOTE_BLOCK:
                continue
            found += 1
            if y + 1 >= region.height or region[x, y + 1, z].id != AIR:
                raise VerificationError(f"note block at {(x, y, z)} has no air above it")
            below = region[x, y - 1, z].id if y > 0 else AIR
            if below != base_for.get(state["instrument"]):
                raise VerificationError(
                    f"note block at {(x, y, z)} is {state['instrument']} but sits on {below}")
    if found != expected_notes:
        raise VerificationError(f"expected {expected_notes} note blocks, found {found}")


def build(song: QuantizedSong, path: Path, name: str) -> BuildResult:
    """Entry point for stage 4."""
    layout, spines, decks, dropped = plan_layout(song)
    size, origin = export(layout, path, name)
    verify(path, len(layout.notes))

    shift = lambda p: (p[0] - origin[0], p[1], p[2] - origin[2])  # noqa: E731
    warnings = [
        f"a spine row is over {ROW_LIMIT * 2} blocks: the music had no "
        f"rest of {TURN_MIN_GAP}+ ticks to turn at."
        for s in list(spines.values())[:1] if s.row_length > ROW_LIMIT * 2
    ]
    return BuildResult(
        path=path, size=size, note_blocks=len(layout.notes),
        duration_ticks=song.length_ticks, lead_in_ticks=layout.lead_in,
        rows={n: s.rows for n, s in spines.items()},
        decks=decks, start=shift((0, max(decks.values()) + Y_AIR, 0)),
        dropped_overflow=dropped,
        instrument_counts=Counter(layout.notes.values()),
        blocks={shift(p): s.id for p, s in layout.blocks.items()},
        note_instruments={shift(p): i for p, i in layout.notes.items()},
        warnings=warnings,
    )
