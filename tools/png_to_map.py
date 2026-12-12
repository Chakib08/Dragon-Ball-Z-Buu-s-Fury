#!/usr/bin/env python3
"""Turn a PNG picture of a map into a map the game can play on.

The picture (any size, drawn or taken from a game) becomes a Tiled map like
the game's own (Graphics/maps/*.tmx): 16 x 16 tiles, identical ones kept
once in a tileset, and an object layer with what the game needs:

    collision boxes    where feet cannot go (see below), and a border
    spawn_world        where the player starts (feet)
    spawn_rival        where the other player starts online (feet)
    vegeta_path_0..3   the enemies' patrol: four points with free ground
                       between them

Where characters cannot walk comes from one or more of these:

    --mask mask.png         a copy of the picture where you painted the
                            blocked places (any colour but white; transparent
                            and white are free): the most precise
    --block-colour R,G,B    places of that colour in the picture (repeat it
                            for several colours; --tolerance sets how close)
    --water                 blue water, found by its colour
    --walkable-colour R,G,B the opposite: only places of these colours are
                            free (grass, paths...), everything else blocked
    --walk-area X0,Y0,X1,Y1 only inside these rectangles (repeat it) can
                            characters walk: a stadium's ring, not its stands
    --block-area X0,Y0,X1,Y1 never walkable (repeat it): a house, a statue
    --free-area X0,Y0,X1,Y1  always walkable (repeat it): a bridge over water,
                            ground of an odd colour

--crop X,Y,W,H cuts one area out of a bigger picture (a rip holding a whole
location); --drop-seams removes the lines rippers draw between the screens
they stitched (rows and columns of their mint background colours);
--thumbnail writes a small picture of the map (map screens).

The things standing on the ground (trees, houses, rocks: what the colours
block, and the areas blocked by hand), away from the map's edges, are also
cut out of the picture into <name>_over.png, with an "overhead" object for
each piece in the map: the game draws them over whoever stands behind them
(their base, the piece's bottom, is lower than his feet). A tree (at most
OVERHEAD_TREE_WIDTH wide, OVERHEAD_TREE_HEIGHT tall or more) only blocks at
its foot: one walks behind its top.

A grid cell (--cell pixels) is blocked when at least --threshold of it is.
Check the result with --preview: the picture with the blocked places in red,
the spawn in green and the patrol in yellow.

Examples
    python3 tools/png_to_map.py arena.png arena --water --preview arena_check.png
    python3 tools/png_to_map.py arena.png arena --mask arena_mask.png
    python3 tools/png_to_map.py arena.png arena --walkable-colour 104,176,72 --walkable-colour 216,184,128

Then fight on it: set "arena": "arena" in Config/config.json (the map is
written to Graphics/maps/arena.tmx, with arena.tsx and arena_tiles.png).
"""

import argparse
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from build_collisions import merge_cells  # noqa: E402

MAP_DIR = os.path.join(ROOT, "Graphics", "maps")
TILESET_COLUMNS = 32
# Room a character needs around a spawn or patrol point, in pixels
FREE_RADIUS = 12
# The NPC sprites the patrol points are placed for (see NPC.position_at)
MAP_SPRITE_SIZE = 32
# Share of a cell an object must cover to stand there (see overhead_pieces)
OBJECT_THRESHOLD = 0.25
# Pieces of the objects drawn over the characters: a wider one is cut in
# strips this wide (each its own base: a long diagonal cliff)
OVERHEAD_STRIP = 32
# Smaller things (8 px cells) are not drawn over anyone: flowers, pebbles
OVERHEAD_MIN_CELLS = 4
# A tree: an object at most this wide and this tall or more blocks only at
# its foot, its last OVERHEAD_FOOT pixels
OVERHEAD_TREE_WIDTH = 96
OVERHEAD_TREE_HEIGHT = 32
OVERHEAD_FOOT = 16
# A tree's foot is where its columns reach the lowest this far around (trees
# grown into one another: each its own foot)
TREE_FOOT_SPAN = 24
# Share of a tree's pixels that are leaves (green)
TREE_LEAVES = 0.5
# Blocked cells (by colour) a thing needs to stand (not lie flat on the ground)
STANDING_CELLS = 2
# ...and that share of its cells (a thin line on the ground has few)
STANDING_SHARE = 0.3
# A prop's foot that blocks (see props_pieces)
PROP_FOOT = 6


def parse_colour(text):
    try:
        parts = [int(part) for part in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r}: a colour is R,G,B (0-255)")
    if len(parts) != 3 or not all(0 <= part <= 255 for part in parts):
        raise argparse.ArgumentTypeError(f"{text!r}: a colour is R,G,B (0-255)")
    return tuple(parts)


def parse_box(text):
    try:
        parts = [int(part) for part in text.split(",")]
    except ValueError:
        parts = []
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(f"{text!r}: four numbers separated by commas")
    return tuple(parts)


SEAM_COLOURS = {(71, 255, 187), (52, 188, 136), (46, 165, 121)}


def seam_lines(picture):
    """(columns, rows) of the picture that are seam lines: at least 90% of
    their pixels in the rippers' mint colours."""
    width, height = picture.get_size()

    def is_seam(pixels):
        return sum(1 for colour in pixels if tuple(colour)[:3] in SEAM_COLOURS) >= 0.9 * len(pixels)

    step = 2
    columns = [x for x in range(width) if is_seam([picture.get_at((x, y)) for y in range(0, height, step)])]
    rows = [y for y in range(height) if is_seam([picture.get_at((x, y)) for x in range(0, width, step)])]
    return columns, rows


def without_lines(picture, columns, rows):
    """The picture with those columns and rows taken out."""
    keep_x = [x for x in range(picture.get_width()) if x not in set(columns)]
    keep_y = [y for y in range(picture.get_height()) if y not in set(rows)]
    narrow = pygame.Surface((len(keep_x), picture.get_height()), pygame.SRCALPHA)
    for new, old in enumerate(keep_x):
        narrow.blit(picture, (new, 0), (old, 0, 1, picture.get_height()))
    result = pygame.Surface((len(keep_x), len(keep_y)), pygame.SRCALPHA)
    for new, old in enumerate(keep_y):
        result.blit(narrow, (0, new), (0, old, len(keep_x), 1))
    return result


def parse_point(text):
    try:
        x, y = (int(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r}: a point is X,Y (map pixels)")
    return x, y


# ---- Tiles ------------------------------------------------------------------------
def padded(picture, tile):
    """The picture grown to whole tiles (its edge colour fills the rest)."""
    width = -(-picture.get_width() // tile) * tile
    height = -(-picture.get_height() // tile) * tile
    if (width, height) == picture.get_size():
        return picture
    grown = pygame.Surface((width, height), pygame.SRCALPHA)
    grown.fill(picture.get_at((picture.get_width() - 1, picture.get_height() - 1)))
    grown.blit(picture, (0, 0))
    return grown


def cut_tiles(picture, tile):
    """(unique tiles, grid of tile numbers from 0) of the picture."""
    columns, rows = picture.get_width() // tile, picture.get_height() // tile
    unique, index, grid = [], {}, []
    for row in range(rows):
        line = []
        for column in range(columns):
            piece = picture.subsurface((column * tile, row * tile, tile, tile))
            key = pygame.image.tostring(piece, "RGBA")
            if key not in index:
                index[key] = len(unique)
                unique.append(piece.copy())
            line.append(index[key])
        grid.append(line)
    return unique, grid


def tileset_image(tiles, tile):
    columns = min(TILESET_COLUMNS, len(tiles))
    rows = -(-len(tiles) // columns)
    image = pygame.Surface((columns * tile, rows * tile), pygame.SRCALPHA)
    for number, piece in enumerate(tiles):
        image.blit(piece, ((number % columns) * tile, (number // columns) * tile))
    return image, columns


# ---- Where feet may go ------------------------------------------------------------------
def blocked_pixels(picture, mask=None, block_colours=(), walkable_colours=(), water=False, tolerance=24,
                   walk_areas=(), block_areas=(), free_areas=()):
    """A function telling if the pixel at (x, y) is blocked. walk_areas:
    (x0, y0, x1, y1) rectangles, in the map's pixels, outside which
    everything is blocked."""
    limit = tolerance * tolerance

    def near(colour, colours):
        return any((colour[0] - c[0]) ** 2 + (colour[1] - c[1]) ** 2 + (colour[2] - c[2]) ** 2 <= limit
                   for c in colours)

    def inside(x, y, areas):
        return any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in areas)

    def is_blocked(x, y):
        if walk_areas and not inside(x, y, walk_areas):
            return True
        if inside(x, y, block_areas):
            return True
        if inside(x, y, free_areas):
            return False
        if mask is not None:
            if x < mask.get_width() and y < mask.get_height():
                r, g, b, a = mask.get_at((x, y))
                if a > 0 and (r, g, b) != (255, 255, 255) and min(r, g, b) < 245:
                    return True
        if not (block_colours or walkable_colours or water):
            return False
        r, g, b, _ = picture.get_at((x, y))
        colour = (r, g, b)
        if block_colours and near(colour, block_colours):
            return True
        if water and b > r + 40 and b > g + 10 and b > 120:
            return True
        if walkable_colours and not near(colour, walkable_colours):
            return True
        return False

    return is_blocked


def without_specks(grid, hard, min_island):
    """grid without its blocked islands under min_island cells (a tree's top
    on a thin trunk, a pebble, a speck of a colour): those found by their
    colour only, away from the map's edges. hard: the cells blocked by the
    areas given (always kept)."""
    rows, columns = len(grid), len(grid[0]) if grid else 0
    seen = [[False] * columns for _ in range(rows)]
    result = [list(line) for line in grid]
    for row in range(rows):
        for column in range(columns):
            if not grid[row][column] or seen[row][column]:
                continue
            island, stack, keep = [], [(row, column)], False
            seen[row][column] = True
            while stack:
                r, c = stack.pop()
                island.append((r, c))
                if hard[r][c] or r in (0, rows - 1) or c in (0, columns - 1):
                    keep = True
                for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                    if 0 <= nr < rows and 0 <= nc < columns and grid[nr][nc] and not seen[nr][nc]:
                        seen[nr][nc] = True
                        stack.append((nr, nc))
            if not keep and len(island) < min_island:
                for r, c in island:
                    result[r][c] = False
    return result


def object_pixels(picture, block_colours=(), walkable_colours=(), tolerance=24, walk_areas=(), block_areas=()):
    """A function telling if the pixel at (x, y) is something standing on
    the ground (a tree, a house): blocked by its colour (not a background
    nor water colour), or in an area blocked by hand."""
    limit = tolerance * tolerance

    def near(colour, colours):
        return any((colour[0] - c[0]) ** 2 + (colour[1] - c[1]) ** 2 + (colour[2] - c[2]) ** 2 <= limit
                   for c in colours)

    def inside(x, y, areas):
        return any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in areas)

    def is_object(x, y):
        if walk_areas and not inside(x, y, walk_areas):
            return False
        if inside(x, y, block_areas):
            return True
        if not walkable_colours:
            return False
        r, g, b, a = picture.get_at((x, y))
        colour = (r, g, b)
        return a > 0 and not near(colour, walkable_colours) and not near(colour, block_colours)

    return is_object


def components(grid):
    """The groups of touching True cells: lists of (row, column)."""
    rows, columns = len(grid), len(grid[0]) if grid else 0
    seen = [[False] * columns for _ in range(rows)]
    found = []
    for row in range(rows):
        for column in range(columns):
            if not grid[row][column] or seen[row][column]:
                continue
            group, stack = [], [(row, column)]
            seen[row][column] = True
            while stack:
                r, c = stack.pop()
                group.append((r, c))
                for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                    if 0 <= nr < rows and 0 <= nc < columns and grid[nr][nc] and not seen[nr][nc]:
                        seen[nr][nc] = True
                        stack.append((nr, nc))
            found.append(group)
    return found


def is_leaf(colour):
    """A green of leaves (any palette): green well above red and blue."""
    r, g, b = colour[0], colour[1], colour[2]
    return g >= r + 24 and g >= b + 24


def props_pieces(picture, props, cell, size):
    """props: (x0, y0, x1, y1) rectangles around thin things standing on the
    ground in the ground's colours (Namek's trees: a pole and its top). Each
    is drawn over who stands behind it (its pixels unlike the rectangle's
    edge, the ground around it); its foot (PROP_FOOT pixels at its bottom,
    where it is drawn) blocks, and nothing else of it. Returns (pieces,
    overlay pixels, foot cells, the cells of the rest)."""
    pieces, pixels, feet, tops = [], [], set(), set()
    bounds = pygame.Rect(0, 0, *size)
    for x0, y0, x1, y1 in props:
        rect = pygame.Rect(x0, y0, x1 - x0, y1 - y0).clip(bounds)
        if not rect.width or not rect.height:
            continue
        ring = {tuple(picture.get_at((x, y)))[:3] for x in range(rect.left, rect.right)
                for y in (rect.top, rect.bottom - 1)}
        ring |= {tuple(picture.get_at((x, y)))[:3] for y in range(rect.top, rect.bottom)
                 for x in (rect.left, rect.right - 1)}
        drawn = [(x, y) for x in range(rect.left + 1, rect.right - 1) for y in range(rect.top + 1, rect.bottom - 1)
                 if tuple(picture.get_at((x, y)))[:3] not in ring]
        if not drawn:
            continue
        pixels += drawn
        foot = max(y for _, y in drawn)
        pieces.append(pygame.Rect(rect.left, rect.top, rect.width, foot + 1 - rect.top))
        for x, y in drawn:
            if y > foot - PROP_FOOT:
                feet.add((y // cell, x // cell))
            else:
                tops.add((y // cell, x // cell))
    return pieces, pixels, feet, tops - feet


def overhead_pieces(picture, is_object, size, cell, outside, blocked):
    """The things standing on the ground, away from the edges (and from
    what lies outside the walk areas): (pieces, overlay, objects). A thing
    stands if it is a tree, or if its colours already block some of it
    (blocked: the grid found by colour); a flat one (a dirt patch's edge,
    flowers) is neither drawn over anyone nor blocks. pieces: rectangles of
    the overlay (each drawn over whoever stands above its bottom); overlay:
    the picture's pixels of those things, the rest transparent; objects:
    (cells, bottom, tree) of each."""
    grid = blocked_grid(size, is_object, cell, OBJECT_THRESHOLD)
    rows, columns = len(grid), len(grid[0]) if grid else 0
    overlay = pygame.Surface(size, pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 0))
    pieces, objects = [], []
    for group in components(grid):
        edge = any(r in (0, rows - 1) or c in (0, columns - 1) or any(
            0 <= nr < rows and 0 <= nc < columns and outside[nr][nc]
            for nr, nc in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1))) for r, c in group)
        if edge or len(group) < OVERHEAD_MIN_CELLS:
            continue  # (a flower, a pebble: nobody hides behind it)
        left = min(c for _, c in group) * cell
        right = (max(c for _, c in group) + 1) * cell
        top = min(r for r, _ in group) * cell
        bottom = (max(r for r, _ in group) + 1) * cell
        drawn = [(x, y) for r, c in group for y in range(r * cell, r * cell + cell)
                 for x in range(c * cell, c * cell + cell) if is_object(x, y)]
        if not drawn:
            continue
        green = sum(1 for x, y in drawn if is_leaf(picture.get_at((x, y))))
        # A tree: leaves (mostly green), not too wide, tall: one walks behind
        # its top. Anything else (a house, a cliff, a rock, a wall) blocks
        # wholly
        # (a row of trees grown into one another, too: each of them stands
        # on its own foot, see tree_feet)
        tree = bottom - top >= OVERHEAD_TREE_HEIGHT and green >= TREE_LEAVES * len(drawn)
        walls = sum(1 for r, c in group if blocked[r][c])
        if not tree and (walls < STANDING_CELLS or walls < STANDING_SHARE * len(group)):
            continue  # flat: on the ground (a pebble border, a dirt patch's edge)
        for x, y in drawn:
            overlay.set_at((x, y), picture.get_at((x, y)))
        strip = OVERHEAD_STRIP if right - left > OVERHEAD_TREE_WIDTH else right - left
        for x0 in range(left, right, strip):
            cells = [(r, c) for r, c in group if x0 <= c * cell < x0 + strip]
            if cells:
                y0 = min(r for r, _ in cells) * cell
                pieces.append(pygame.Rect(x0, y0, min(strip, right - x0), (max(r for r, _ in cells) + 1) * cell - y0))
        objects.append((set(group), bottom, tree))
    return pieces, overlay, objects


def tree_feet_of(cells, cell):
    """The cells of a tree (or of trees grown into one another) that block:
    its feet, the last OVERHEAD_FOOT pixels of the columns that reach the
    lowest around them (TREE_FOOT_SPAN on each side: under a round top,
    the columns nearer its trunk hang lower). The leaves' edges, higher, do not: one walks under them. A row
    of trees has a foot under each of them, none between."""
    key = id(cells)
    cached = _feet_cache.get(key)
    if cached is not None and cached[0] is cells:
        return cached[1]
    bottoms = {}
    for r, c in cells:
        bottoms[c] = max(bottoms.get(c, r), r)
    span = max(1, TREE_FOOT_SPAN // cell)
    feet = set()
    for r, c in cells:
        lowest = max(bottoms[other] for other in range(c - span, c + span + 1) if other in bottoms)
        column_bottom = (bottoms[c] + 1) * cell
        if column_bottom > (lowest + 1) * cell - OVERHEAD_FOOT and (r + 1) * cell > column_bottom - OVERHEAD_FOOT:
            feet.add((r, c))
    _feet_cache.clear()
    _feet_cache[key] = (cells, feet)
    return feet


_feet_cache = {}


def blocked_grid(size, is_blocked, cell, threshold):
    columns, rows = size[0] // cell, size[1] // cell
    step = max(1, cell // 4)
    samples = [(dx, dy) for dx in range(step // 2, cell, step) for dy in range(step // 2, cell, step)]
    grid = []
    for row in range(rows):
        line = []
        for column in range(columns):
            hits = sum(1 for dx, dy in samples if is_blocked(column * cell + dx, row * cell + dy))
            line.append(hits >= threshold * len(samples))
        grid.append(line)
    return grid


def is_free(grid, cell, x, y, radius=FREE_RADIUS):
    """Room for a character's feet around (x, y)."""
    rows, columns = len(grid), len(grid[0]) if grid else 0
    for dy in range(-radius, radius + 1, max(1, cell // 2)):
        for dx in range(-radius, radius + 1, max(1, cell // 2)):
            column, row = int((x + dx) // cell), int((y + dy) // cell)
            if not (0 <= row < rows and 0 <= column < columns) or grid[row][column]:
                return False
    return True


def nearest_free(grid, cell, x, y, size):
    """The free spot closest to (x, y), or None on a fully blocked map."""
    for radius in range(0, max(size), cell):
        for angle in range(0, 360, 15 if radius else 360):
            px = x + radius * math.cos(math.radians(angle))
            py = y + radius * math.sin(math.radians(angle))
            if 0 <= px < size[0] and 0 <= py < size[1] and is_free(grid, cell, px, py):
                return round(px), round(py)
    return None


def line_is_free(grid, cell, a, b):
    steps = max(1, int(math.dist(a, b) // (cell / 2)))
    return all(is_free(grid, cell, a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps, 6)
               for i in range(steps + 1))


def patrol_points(grid, cell, size, centre):
    """Four free points around centre, walkable from one to the next (the
    enemies walk straight between them); smaller squares if needed."""
    for radius in (min(size) * 0.18, min(size) * 0.12, min(size) * 0.07, 24):
        for turn in range(0, 90, 15):
            points = []
            for corner in range(4):
                angle = math.radians(turn + corner * 90 + 45)
                points.append(nearest_free(grid, cell, centre[0] + radius * math.cos(angle),
                                           centre[1] + radius * math.sin(angle), size))
            if None in points:
                continue
            if all(line_is_free(grid, cell, points[i], points[(i + 1) % 4]) for i in range(4)):
                return points
    spot = nearest_free(grid, cell, *centre, size)
    return [spot] * 4 if spot else None


# ---- Writing -------------------------------------------------------------------------------
def tmx_text(name, size_tiles, tile, grid, objects, next_id):
    columns, rows = size_tiles
    csv = ",\n".join(",".join(str(number + 1) for number in line) for line in grid)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<map version="1.10" tiledversion="1.10.1" orientation="orthogonal" renderorder="right-down" '
        f'width="{columns}" height="{rows}" tilewidth="{tile}" tileheight="{tile}" infinite="0" '
        f'nextlayerid="3" nextobjectid="{next_id}">',
        f' <tileset firstgid="1" source="{name}.tsx"/>',
        f' <layer id="1" name="Tile Layer 1" width="{columns}" height="{rows}">',
        '  <data encoding="csv">',
        csv,
        '</data>',
        ' </layer>',
        ' <objectgroup id="2" name="Object">',
        *objects,
        ' </objectgroup>',
        '</map>',
        '',
    ]
    return "\n".join(lines)


def tsx_text(name, tile, count, columns, image_size):
    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<tileset version="1.10" tiledversion="1.10.1" name="{name}" tilewidth="{tile}" tileheight="{tile}" '
        f'tilecount="{count}" columns="{columns}">',
        f' <image source="{name}_tiles.png" width="{image_size[0]}" height="{image_size[1]}"/>',
        '</tileset>',
        '',
    ])


def save_preview(path, picture, collisions, spawn, patrol):
    preview = picture.copy()
    shade = pygame.Surface(preview.get_size(), pygame.SRCALPHA)
    for x, y, w, h in collisions:
        pygame.draw.rect(shade, (230, 30, 30, 120), (x, y, w, h))
    preview.blit(shade, (0, 0))
    if patrol:
        pygame.draw.lines(preview, (255, 220, 40), True, patrol, 2)
        for point in patrol:
            pygame.draw.circle(preview, (255, 220, 40), point, 5)
    pygame.draw.circle(preview, (40, 230, 60), spawn, 7)
    pygame.image.save(preview, path)


def convert(picture_path, name, out_dir=MAP_DIR, tile=16, cell=8, threshold=0.5, mask_path=None,
            block_colours=(), walkable_colours=(), water=False, tolerance=24, spawn=None,
            preview=None, force=False, crop=None, walk_areas=(), thumbnail=None, thumbnail_size=(240, 160),
            block_areas=(), free_areas=(), patrol_centre=None, drop_seams=False,
            fill=None, min_island=0, props=()):
    """Write <out_dir>/<name>.tmx, .tsx and _tiles.png; returns a summary."""
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"{name!r}: use letters, digits, - and _ for the map's name")
    tmx_path = os.path.join(out_dir, f"{name}.tmx")
    if os.path.exists(tmx_path) and not force:
        raise FileExistsError(f"{tmx_path} exists (use --force to replace it)")
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    original = pygame.image.load(picture_path).convert_alpha()
    if fill:
        # The ripper's background seen inside the crop, painted over:
        # (its colour, the one to put there)
        pixels = pygame.PixelArray(original)
        pixels.replace(tuple(fill[0]), tuple(fill[1]))
        pixels.close()
    if crop:
        # One area of a bigger picture; the walk areas are given in the
        # big picture's pixels too
        x, y, w, h = crop
        original = original.subsurface(pygame.Rect(x, y, w, h).clip(original.get_rect())).copy()
        shift = lambda areas: [(x0 - x, y0 - y, x1 - x, y1 - y) for x0, y0, x1, y1 in areas]
        walk_areas, block_areas, free_areas = shift(walk_areas), shift(block_areas), shift(free_areas)
        props = shift(props)
    if drop_seams:
        columns, rows = seam_lines(original)
        if columns or rows:
            original = without_lines(original, columns, rows)
            # What was given on the picture moves with the lines taken out
            fix_x = lambda value: value - sum(1 for column in columns if column < value)
            fix_y = lambda value: value - sum(1 for row in rows if row < value)
            fix = lambda areas: [(fix_x(x0), fix_y(y0), fix_x(x1), fix_y(y1)) for x0, y0, x1, y1 in areas]
            walk_areas, block_areas, free_areas = fix(walk_areas), fix(block_areas), fix(free_areas)
            props = fix(props)
            spawn = (fix_x(spawn[0]), fix_y(spawn[1])) if spawn else None
            patrol_centre = (fix_x(patrol_centre[0]), fix_y(patrol_centre[1])) if patrol_centre else None
    picture = padded(original, tile)
    size = picture.get_size()
    mask = pygame.image.load(mask_path).convert_alpha() if mask_path else None
    if mask is not None and crop:
        mask = mask.subsurface(pygame.Rect(crop).clip(mask.get_rect())).copy()

    tiles, grid = cut_tiles(picture, tile)
    sheet, columns = tileset_image(tiles, tile)

    is_blocked = blocked_pixels(picture, mask, block_colours, walkable_colours, water, tolerance, walk_areas,
                                block_areas, free_areas)
    blocked = blocked_grid(size, is_blocked, cell, threshold)
    by_areas = blocked_pixels(picture, None, (), (), False, tolerance, walk_areas, block_areas, ())
    hard = blocked_grid(size, by_areas, cell, threshold)
    # What stands on the ground, drawn over whoever is behind it
    outside = blocked_grid(size, blocked_pixels(picture, None, (), (), False, tolerance, walk_areas, (), ()),
                           cell, threshold) if walk_areas else [[False] * (size[0] // cell)] * (size[1] // cell)
    is_object = object_pixels(picture, block_colours, walkable_colours, tolerance, walk_areas, block_areas)
    pieces, overlay, trees = overhead_pieces(picture, is_object, size, cell, outside, blocked)
    # A tree only blocks at its foot, however thin (a trunk, a cactus): one
    # walks behind its top. What is blocked by hand stays so
    tree_feet = set()
    for cells, bottom, tree in trees:
        if not tree:
            continue
        for r, c in cells:
            if (r, c) in tree_feet_of(cells, cell):
                tree_feet.add((r, c))
            elif not hard[r][c]:
                blocked[r][c] = False
    if min_island:
        blocked = without_specks(blocked, hard, min_island)
    for r, c in tree_feet:
        blocked[r][c] = True
    # Thin things in the ground's colours (Namek's trees): drawn over who is
    # behind them, their foot blocks
    prop_rects, prop_pixels, feet, tops = props_pieces(picture, props, cell, size)
    for x, y in prop_pixels:
        overlay.set_at((x, y), picture.get_at((x, y)))
    pieces += prop_rects
    for r, c in tops:
        if 0 <= r < len(blocked) and 0 <= c < len(blocked[0]) and not hard[r][c]:
            blocked[r][c] = False
    for r, c in feet:
        if 0 <= r < len(blocked) and 0 <= c < len(blocked[0]):
            blocked[r][c] = True
    collisions = merge_cells(blocked, size[0] // cell, size[1] // cell, cell)
    border = [(-16, -16, size[0] + 32, 16), (-16, size[1], size[0] + 32, 16),
              (-16, 0, 16, size[1]), (size[0], 0, 16, size[1])]

    # The player on the left, the enemies' patrol towards the right
    wanted = spawn or (size[0] // 3, size[1] // 2)
    start = nearest_free(blocked, cell, wanted[0], wanted[1], size)
    if start is None:
        raise ValueError("nowhere to stand: the whole map is blocked (check the mask or colours)")
    centre = patrol_centre or (size[0] * 2 // 3, size[1] // 2)
    patrol = patrol_points(blocked, cell, size, centre) or [start] * 4
    # The other player online: across from the player
    rival = nearest_free(blocked, cell, size[0] * 2 // 3, wanted[1], size) or start

    objects, next_id = [], 1
    for x, y, w, h in pieces:
        objects.append(f'  <object id="{next_id}" name="overhead" type="overhead" '
                       f'x="{x}" y="{y}" width="{w}" height="{h}"/>')
        next_id += 1
    for rect_name, rects in (("auto_wall", collisions), ("auto_border", border)):
        for x, y, w, h in rects:
            objects.append(f'  <object id="{next_id}" name="{rect_name}" type="collision" '
                           f'x="{x}" y="{y}" width="{w}" height="{h}"/>')
            next_id += 1
    objects.append(f'  <object id="{next_id}" name="spawn_world" x="{start[0]}" y="{start[1]}">\n'
                   '   <point/>\n  </object>')
    next_id += 1
    objects.append(f'  <object id="{next_id}" name="spawn_rival" x="{rival[0]}" y="{rival[1]}">\n'
                   '   <point/>\n  </object>')
    next_id += 1
    for index, (x, y) in enumerate(patrol):
        # Top-left of a 32 px sprite whose feet stand on the point
        objects.append(f'  <object id="{next_id}" name="vegeta_path_{index}" '
                       f'x="{x - MAP_SPRITE_SIZE // 2}" y="{y - MAP_SPRITE_SIZE}" width="16" height="16"/>')
        next_id += 1

    os.makedirs(out_dir, exist_ok=True)
    pygame.image.save(sheet, os.path.join(out_dir, f"{name}_tiles.png"))
    over_path = os.path.join(out_dir, f"{name}_over.png")
    if pieces:
        pygame.image.save(overlay, over_path)
    elif os.path.exists(over_path):
        os.remove(over_path)
    with open(os.path.join(out_dir, f"{name}.tsx"), "w", encoding="utf-8") as file:
        file.write(tsx_text(name, tile, len(tiles), columns, sheet.get_size()))
    with open(tmx_path, "w", encoding="utf-8") as file:
        file.write(tmx_text(name, (size[0] // tile, size[1] // tile), tile, grid, objects, next_id))
    if preview:
        save_preview(preview, picture, collisions, start, patrol)
    if thumbnail:
        ratio = min(thumbnail_size[0] / size[0], thumbnail_size[1] / size[1])
        small = pygame.transform.smoothscale(picture.convert(), (max(1, round(size[0] * ratio)),
                                                                 max(1, round(size[1] * ratio))))
        pygame.image.save(small, thumbnail)
    return {"map": tmx_path, "size": size, "tiles": len(tiles), "collisions": len(collisions),
            "spawn": start, "patrol": patrol, "overhead": len(pieces)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("picture", help="the PNG picture of the map")
    parser.add_argument("name", help="the map's name (Graphics/maps/<name>.tmx)")
    parser.add_argument("--mask", help="PNG where the blocked places are painted (white or transparent: free)")
    parser.add_argument("--block-colour", type=parse_colour, action="append", default=[], metavar="R,G,B")
    parser.add_argument("--walkable-colour", type=parse_colour, action="append", default=[], metavar="R,G,B")
    parser.add_argument("--water", action="store_true", help="block blue water")
    parser.add_argument("--walk-area", type=parse_box, action="append", default=[], metavar="X0,Y0,X1,Y1",
                        help="only inside these rectangles can characters walk")
    parser.add_argument("--block-area", type=parse_box, action="append", default=[], metavar="X0,Y0,X1,Y1",
                        help="never walkable")
    parser.add_argument("--free-area", type=parse_box, action="append", default=[], metavar="X0,Y0,X1,Y1",
                        help="always walkable")
    parser.add_argument("--crop", type=parse_box, metavar="X,Y,W,H", help="use only this area of the picture")
    parser.add_argument("--thumbnail", help="also save a small picture of the map")
    parser.add_argument("--tolerance", type=int, default=24, help="how close a colour must be (default 24)")
    parser.add_argument("--cell", type=int, default=8, help="collision grid, in pixels (default 8)")
    parser.add_argument("--threshold", type=float, default=0.5,
                        help="share of a cell that must be blocked to block it (default 0.5)")
    parser.add_argument("--tile", type=int, default=16, help="tile size (default 16, like the game's maps)")
    parser.add_argument("--spawn", type=parse_point, metavar="X,Y", help="where the player starts")
    parser.add_argument("--out-dir", default=MAP_DIR, help="where to write the map (default Graphics/maps)")
    parser.add_argument("--preview", help="also save this PNG: the collisions in red, the spawn and patrol")
    parser.add_argument("--force", action="store_true", help="replace a map of that name")
    args = parser.parse_args()
    try:
        summary = convert(args.picture, args.name, args.out_dir, args.tile, args.cell, args.threshold,
                          args.mask, args.block_colour, args.walkable_colour, args.water, args.tolerance,
                          args.spawn, args.preview, args.force, args.crop, args.walk_area, args.thumbnail,
                          block_areas=args.block_area, free_areas=args.free_area)
    except (OSError, ValueError, pygame.error) as error:
        sys.exit(f"error: {error}")
    print(f"{summary['map']}: {summary['size'][0]}x{summary['size'][1]} px, {summary['tiles']} unique tiles, "
          f"{summary['collisions']} collision boxes, spawn at {summary['spawn']}")
    print(f'Fight on it: set "arena": "{args.name}" in Config/config.json')


if __name__ == "__main__":
    main()
