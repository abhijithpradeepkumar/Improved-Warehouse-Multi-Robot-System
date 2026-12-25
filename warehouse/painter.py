"""Shapes that both painters share (the live window and the recorder)."""


class Painter:
    def line(self, colour, points, width):
        """A route: straight pieces with square corners."""
        half = width / 2
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            self.rect(colour, min(ax, bx) - half, min(ay, by) - half,
                      abs(ax - bx) + width, abs(ay - by) + width)

    def corners(self, x, y, w, h, colour, length=30):
        """The four corner marks of a technical drawing."""
        for cx, dx in ((x, 1), (x + w, -1)):
            for cy, dy in ((y, 1), (y + h, -1)):
                self.line(colour, [(cx + dx * length, cy), (cx, cy), (cx, cy + dy * length)], 2)
