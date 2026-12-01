"""Stage 5: render `<song_name>_preview.png`, a dark 2-panel engineering preview.

Top panels:   one top-down blueprint per deck (deck 1 = rhythm, deck 2 =
              melody, stacked in the build) of the actual exported layout:
              floor, spine, repeaters, dust, the START button and marker, and
              each note block coloured by its instrument base block. Z runs
              left to right, X top to bottom. The legend lists per-instrument
              block counts.
Bottom panel: arrangement piano roll of what the build plays: redstone ticks
              (and seconds) on X, sounding pitch on Y, plus dedicated Kick /
              Snare / Hi-Hat lanes, coloured by role.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: no display needed
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from PIL import Image  # noqa: E402

from quantizer import INSTRUMENTS, TICKS_PER_SECOND, QuantizedSong  # noqa: E402
from schematic_builder import BuildResult  # noqa: E402

MIN_SIZE = (1800, 1100)
FIG_INCHES, DPI = (20, 13), 100           # 2000 x 1300 px

BG, PANEL, GRID, TEXT = "#0f1117", "#171a23", "#2a2f3d", "#d8dbe3"

# Component colours (top panel).
COMPONENT_COLORS = {
    "floor": "#3b3f4a",
    "spine": "#8a8f9c",       # column / terminal / corner blocks
    "repeater": "#c0392b",
    "dust": "#ff5a4e",
    "button": "#f5d90a",
    "start marker": "#2ee86b",
}
# Note blocks are coloured after the base block that sets their instrument.
INSTRUMENT_COLORS = {
    "bass": "#b8945f",        # oak planks
    "harp": "#7a5536",        # dirt
    "pling": "#ffd75e",       # glowstone
    "guitar": "#f2f2f2",      # white wool
    "flute": "#a2aab8",       # clay
    "bell": "#f1b90e",        # gold block
    "chime": "#8fb8ff",       # packed ice
    "xylophone": "#e8dfc0",   # bone block
    "bit": "#2fd17a",         # emerald block
    "basedrum": "#6f7176",    # stone
    "snare": "#dbcf9a",       # sand
    "hat": "#9fe3e8",         # glass
}
ROLE_COLORS = {"lead": "#ff9f1c", "counter": "#f15bb5", "choir": "#fee440",
               "harmony": "#2ec4b6", "bass": "#9b5de5", "drum": "#ef476f"}
ROLE_LABELS = {"lead": "Lead melody", "counter": "Counter-melody", "choir": "Choir / stacked voices",
               "harmony": "Chords", "bass": "Bass", "drum": "Drums"}
DRUM_LANES = {"kick": "Kick", "snare": "Snare", "hat": "Hi-Hat", "perc": "Perc"}
CORE_DRUMS = {"kick", "snare", "hat"}


def _hex_rgb(color: str) -> tuple[float, float, float]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))


def blueprint_image(result: BuildResult, y_range: range) -> np.ndarray:
    """RGB grid (X rows x Z columns) of one deck, one pixel per block column."""
    size_x, _, size_z = result.size
    image = np.tile(np.array(_hex_rgb(PANEL)), (size_x, size_z, 1))
    rank = {"floor": 0, "spine": 1, "dust": 2, "repeater": 2, "start marker": 3,
            "button": 4, "note": 4}
    best = np.full((size_x, size_z), -1)

    def paint(x: int, z: int, kind: str, color: str) -> None:
        if rank[kind] >= best[x, z]:
            best[x, z] = rank[kind]
            image[x, z] = _hex_rgb(color)

    for (x, y, z), block in result.blocks.items():
        if block == "minecraft:air" or y not in y_range:
            continue
        if (x, y, z) in result.note_instruments:
            paint(x, z, "note", INSTRUMENT_COLORS[result.note_instruments[(x, y, z)]])
        elif block == "minecraft:stone_button":
            paint(x, z, "button", COMPONENT_COLORS["button"])
        elif block in ("minecraft:lapis_block", "minecraft:sea_lantern"):
            paint(x, z, "start marker", COMPONENT_COLORS["start marker"])
        elif block == "minecraft:repeater":
            paint(x, z, "repeater", COMPONENT_COLORS["repeater"])
        elif block == "minecraft:redstone_wire":
            paint(x, z, "dust", COMPONENT_COLORS["dust"])
        elif y % 4 >= 2:
            paint(x, z, "spine", COMPONENT_COLORS["spine"])
        else:
            paint(x, z, "floor", COMPONENT_COLORS["floor"])
    return image


def draw_deck(ax, result: BuildResult, label: str, base: int) -> None:
    size_x, _, size_z = result.size
    ax.imshow(blueprint_image(result, range(base, base + 4)), interpolation="nearest",
              origin="upper", extent=(0, size_z, size_x, 0))
    sx, sy, sz = result.start
    if base <= sy < base + 4:   # the button is on this deck
        ax.annotate("START (button)", xy=(sz + 0.5, sx + 0.5), xytext=(40, -40),
                    textcoords="offset points", color=COMPONENT_COLORS["button"], fontsize=11,
                    fontweight="bold", annotation_clip=False,
                    arrowprops={"arrowstyle": "->", "color": COMPONENT_COLORS["button"], "lw": 1.8})
        ax.scatter([sz + 0.5], [sx + 0.5], s=160, marker="*", c=COMPONENT_COLORS["button"],
                   edgecolors="black", linewidths=0.6, zorder=5)
    ax.set_title(f"{label}  (y {base}-{base + 3})", color=TEXT, fontsize=12, loc="left")
    ax.set_xlabel("Z (blocks, south)", color=TEXT)
    ax.set_ylabel("X (blocks, east)", color=TEXT)


def draw_blueprints(axes, fig, result: BuildResult) -> None:
    labels = {"drum": "drums", "bass": "bass", "harmony": "chords", "choir": "choir",
              "counter": "counter", "lead": "melody"}
    bases = sorted(result.decks.items(), key=lambda kv: -kv[1])     # top deck first
    for ax, (role, base) in zip(axes, bases):
        draw_deck(ax, result, f"Deck {base // 4 + 1}: {labels.get(role, role)}", base)
    for ax in axes[len(bases):]:
        ax.set_visible(False)
    size_x, size_y, size_z = result.size
    rows = next(iter(result.rows.values()), 0)
    fig.text(0.01, 0.945, f"Bounding box X={size_x} x Y={size_y} x Z={size_z}   "
             f"{result.note_blocks} note blocks   {len(result.decks)} decks in lockstep, "
             f"{rows} rows each", color=TEXT, fontsize=11)
    handles = [Patch(color=c, label=k.capitalize()) for k, c in COMPONENT_COLORS.items()]
    for name, count in sorted(result.instrument_counts.items(), key=lambda kv: -kv[1]):
        block = INSTRUMENTS[name].base_block.split(":")[1]
        handles.append(Patch(color=INSTRUMENT_COLORS[name], label=f"{name} on {block}: {count}"))
    legend = axes[-1].legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1.0),
                             fontsize=9, facecolor=PANEL, edgecolor=GRID, labelcolor=TEXT,
                             title="Blocks", title_fontproperties={"weight": "bold"})
    legend.get_title().set_color(TEXT)


def draw_piano_roll(ax, song: QuantizedSong) -> None:
    pitched = [(t, n) for t, notes in song.ticks.items() for n in notes if n.role != "drum"]
    drums = [(t, n) for t, notes in song.ticks.items() for n in notes if n.role == "drum"]
    pitches = [n.pitch for _, n in pitched] or [60]
    lane_top = min(pitches) - 4
    lane_y = {hint: lane_top - 3 * i for i, hint in enumerate(DRUM_LANES)}
    marker = max(4.0, min(40.0, 60000.0 / max(1, song.length_ticks)))

    for role in ("harmony", "choir", "bass", "counter", "lead"):
        pts = [(t, n.pitch) for t, n in pitched if n.role == role]
        if pts:
            xs, ys = zip(*pts)
            ax.scatter(xs, ys, s=marker, marker="s", c=ROLE_COLORS[role], linewidths=0,
                       label=f"{ROLE_LABELS[role]} ({len(pts)})", zorder=3 if role == "lead" else 2)
    for hint, label in DRUM_LANES.items():
        xs = [t for t, n in drums
              if n.hint == hint or (hint == "perc" and n.hint not in CORE_DRUMS)]
        ax.axhline(lane_y[hint], color=GRID, linewidth=0.6, zorder=1)
        if xs:
            ax.scatter(xs, [lane_y[hint]] * len(xs), s=marker * 1.5, marker="|",
                       c=ROLE_COLORS["drum"], linewidths=1.2, zorder=2)
    if drums:
        ax.scatter([], [], marker="|", c=ROLE_COLORS["drum"], label=f"Drums ({len(drums)})")

    ax.axhline(lane_top + 1.5, color=TEXT, linewidth=0.4, alpha=0.4)
    octave_ticks = [p for p in range(12, 128, 12) if min(pitches) - 1 <= p <= max(pitches) + 1]
    ax.set_yticks(octave_ticks + list(lane_y.values()))
    ax.set_yticklabels([f"C{p // 12 - 1}" for p in octave_ticks] + list(DRUM_LANES.values()))
    ax.set_ylim(min(lane_y.values()) - 2, max(pitches) + 2)
    ax.set_xlim(-1, song.length_ticks + 1)
    ax.set_xlabel("Redstone ticks (0.1 s)", color=TEXT)
    ax.set_ylabel("Sounding pitch / drum lane", color=TEXT)
    seconds = ax.secondary_xaxis("top", functions=(lambda t: t / TICKS_PER_SECOND,
                                                   lambda s: s * TICKS_PER_SECOND))
    seconds.set_xlabel("Seconds", color=TEXT)
    seconds.tick_params(colors=TEXT)
    ax.grid(True, color=GRID, linewidth=0.5, alpha=0.6)
    ax.set_title("Separated arrangement (what the build plays)", color=TEXT, fontsize=13, loc="left")
    legend = ax.legend(loc="upper left", bbox_to_anchor=(1.005, 1.0), fontsize=10, markerscale=2,
              facecolor=PANEL, edgecolor=GRID, labelcolor=TEXT, title="Role",
              title_fontproperties={"weight": "bold"})
    legend.get_title().set_color(TEXT)


def render_preview(song: QuantizedSong, result: BuildResult, path: Path, title: str,
                   tempo_text: str = "") -> tuple[int, int]:
    """Entry point for stage 5. Returns the PNG size in pixels."""
    fig = plt.figure(figsize=FIG_INCHES, dpi=DPI)
    n = max(1, len(result.decks))
    deck_rows = 1 if n <= 4 else 2
    cols = -(-n // deck_rows)
    ratios = [1.15] if deck_rows == 1 else [0.62, 0.62]
    grid = fig.add_gridspec(deck_rows + 1, cols, height_ratios=[*ratios, 1],
                            hspace=0.45, wspace=0.18)
    decks = [fig.add_subplot(grid[i // cols, i % cols]) for i in range(n)]
    bottom = fig.add_subplot(grid[deck_rows, :])
    fig.patch.set_facecolor(BG)
    for ax in (*decks, bottom):
        ax.set_facecolor(PANEL)
        ax.tick_params(colors=TEXT)
        for spine in ax.spines.values():
            spine.set_color(GRID)
    draw_blueprints(decks, fig, result)
    draw_piano_roll(bottom, song)
    seconds = result.duration_ticks / TICKS_PER_SECOND
    fig.suptitle(f"{title.replace('_', ' ')}   |   {seconds:.1f} s, {result.duration_ticks} ticks"
                 + (f"   |   {tempo_text}" if tempo_text else ""),
                 color=TEXT, fontsize=16, fontweight="bold", x=0.01, ha="left")
    fig.subplots_adjust(left=0.05, right=0.83, top=0.92, bottom=0.06)
    fig.savefig(path, facecolor=BG, dpi=DPI)
    plt.close(fig)

    with Image.open(path) as img:
        size = img.size
    if size[0] < MIN_SIZE[0] or size[1] < MIN_SIZE[1]:
        raise RuntimeError(f"preview is {size}, smaller than {MIN_SIZE}")
    return size
