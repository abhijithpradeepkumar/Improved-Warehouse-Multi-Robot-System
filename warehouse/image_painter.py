"""Draws frames as pictures with pygame. Only needed for recording (--save)."""
from functools import lru_cache
from pathlib import Path

import pygame

from .painter import Painter
from .theme import TEXT

FONTS = Path(__file__).resolve().parent / "fonts"


@lru_cache(maxsize=64)
def font(size, bold=False):
    pygame.font.init()
    return pygame.font.Font(FONTS / f"JetBrainsMono-{'Bold' if bold else 'Medium'}.ttf", size)


@lru_cache(maxsize=1500)
def _label(text, size, colour, bold):
    return font(size, bold).render(text, True, colour)


class ImagePainter(Painter):
    """Draws in logical pixels on a picture that is `scale` times larger."""

    def __init__(self, size, scale):
        self.scale = scale
        self.surface = pygame.Surface((round(size[0] * scale), round(size[1] * scale)))
        self._background = None

    def fill(self, colour):
        self.surface.fill(colour)

    def keep_background(self):
        """Everything drawn so far stays on every frame."""
        self._background = self.surface.copy()

    def new_frame(self):
        self.surface.blit(self._background, (0, 0))

    def text(self, text, x, y, size=20, colour=TEXT, bold=False, anchor="midleft"):
        image = _label(text, round(size * self.scale), colour, bold)
        rect = image.get_rect(**{anchor: (round(x * self.scale), round(y * self.scale))})
        self.surface.blit(image, rect)

    def rect(self, colour, x, y, w, h, radius=0, width=0):
        s = self.scale
        box = pygame.Rect(round(x * s), round(y * s), round(w * s), round(h * s))
        pygame.draw.rect(self.surface, colour, box, max(1, round(width * s)) if width else 0,
                         round(radius * s))

    def circle(self, colour, x, y, radius, width=0):
        s = self.scale
        pygame.draw.circle(self.surface, colour, (x * s, y * s), radius * s,
                           max(1, round(width * s)) if width else 0)
