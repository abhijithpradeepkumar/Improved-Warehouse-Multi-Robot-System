"""Colours shared by every view."""

BG, FIELD, GRID_LINE, FRAME = (10, 14, 21), (13, 19, 28), (19, 27, 38), (36, 48, 64)
SHELF, SHELF_EDGE = (30, 41, 56), (13, 19, 28)
TEXT, MUTED, CYAN, ALERT, GOOD = (240, 245, 250), (138, 153, 173), (0, 217, 255), (255, 72, 88), (80, 230, 160)
BOX, URGENT = (222, 172, 108), (255, 96, 32)
ROBOTS = [(255, 122, 144), (92, 230, 196), (180, 142, 255), (222, 230, 240), (163, 230, 80),
          (110, 196, 255), (76, 134, 255), (242, 228, 96), (0, 217, 255), (255, 172, 86)]


def robot_colour(i):
    return ROBOTS[i % len(ROBOTS)]


def mix(a, b, f):
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))


def gif_palette():
    """Every colour above plus the blends needed for smooth edges (at most 256)."""
    strong = ROBOTS + [TEXT, MUTED, CYAN, ALERT, GOOD, BOX, URGENT]
    solid = [BG, FIELD, GRID_LINE, FRAME, SHELF] + strong
    blends = [mix(FIELD, c, f) for c in strong for f in (.12, .22, .32, .42, .55, .7, .85)]
    blends += [mix(BG, c, f) for c in (TEXT, MUTED, CYAN, ALERT, GOOD) for f in (.15, .3, .5, .7, .85)]
    blends += [mix(SHELF, c, f) for c in strong for f in (.35, .7)]
    return list(dict.fromkeys(solid + blends))[:256]
