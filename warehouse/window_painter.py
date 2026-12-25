"""Draws in a window with tkinter, which comes with Python."""
import sys

from .painter import Painter
from .theme import TEXT

FONT = {"win32": "Consolas", "darwin": "Menlo"}.get(sys.platform, "DejaVu Sans Mono")
ANCHORS = {"midleft": "w", "midright": "e", "center": "center"}


def _hex(colour):
    return "#%02x%02x%02x" % tuple(colour)


class WindowPainter(Painter):
    """Several painters can share one canvas: each has its own `left` edge."""

    def __init__(self, canvas, size, scale, left=0):
        self.canvas, self.size, self.scale, self.left = canvas, size, scale, left
        self._back, self._front = f"back{left}", f"front{left}"
        self._tag = self._back

    def _x(self, x):
        return (self.left + x) * self.scale

    def fill(self, colour):
        self.rect(colour, 0, 0, *self.size)

    def keep_background(self):
        """Everything drawn so far stays on every frame."""
        self._tag = self._front

    def new_frame(self):
        self.canvas.delete(self._front)

    def text(self, text, x, y, size=20, colour=TEXT, bold=False, anchor="midleft"):
        # A negative size means pixels, so text scales with the drawing.
        font = (FONT, -max(8, round(size * self.scale)), "bold" if bold else "normal")
        self.canvas.create_text(self._x(x), y * self.scale, text=text, fill=_hex(colour), font=font,
                                anchor=ANCHORS[anchor], tags=self._tag)

    def rect(self, colour, x, y, w, h, radius=0, width=0):
        s, line = self.scale, max(1, round(width * self.scale)) if width else 0
        x0, y0 = round(self._x(x)), round(y * s)
        x1, y1 = max(x0 + 1, round(self._x(x + w))), max(y0 + 1, round((y + h) * s))
        if line:  # keep the outline inside the box
            half = line / 2
            self.canvas.create_rectangle(x0 + half, y0 + half, x1 - half, y1 - half,
                                         outline=_hex(colour), width=line, tags=self._tag)
        else:
            self.canvas.create_rectangle(x0, y0, x1, y1, fill=_hex(colour), width=0, tags=self._tag)

    def circle(self, colour, x, y, radius, width=0):
        s, line = self.scale, max(1, round(width * self.scale)) if width else 0
        cx, cy, r = self._x(x), y * s, radius * s - line / 2
        style = {"outline": _hex(colour), "width": line} if line else {"fill": _hex(colour), "width": 0}
        self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, tags=self._tag, **style)
