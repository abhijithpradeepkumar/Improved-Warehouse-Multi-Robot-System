"""The warehouse map, loaded from a plain text file.

    .  floor         #  shelf / obstacle
    D  delivery dock H  robot parking spot
"""
from collections import deque

MOVES = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Grid:
    def __init__(self, rows):
        self.width, self.height = len(rows[0]), len(rows)
        if any(len(r) != self.width for r in rows):
            raise ValueError("Every line of the map must have the same length")
        self.shelves, self.docks, self.homes, floor = [], [], [], set()
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch not in ".#DH":
                    raise ValueError(f"Unknown map symbol {ch!r} at column {x}, line {y}")
                if ch == "#":
                    self.shelves.append((x, y))
                    continue
                floor.add((x, y))
                if ch == "D":
                    self.docks.append((x, y))
                elif ch == "H":
                    self.homes.append((x, y))
        if not self.docks or not self.homes:
            raise ValueError("The map needs at least one D (dock) and one H (parking spot)")

        self.neighbours = {
            (x, y): [(x + dx, y + dy) for dx, dy in MOVES if (x + dx, y + dy) in floor]
            for x, y in floor
        }
        self._distance_cache = {}
        reachable = self.distances(self.docks[0])
        if any(c not in reachable for c in self.docks + self.homes):
            raise ValueError("Every dock and parking spot must be connected")

        # A shelf can be used if a robot can stand on plain floor next to it.
        special = set(self.docks) | set(self.homes)
        self.access = {}
        for x, y in self.shelves:
            cells = [(x + dx, y + dy) for dx, dy in MOVES]
            cells = [c for c in cells if c in reachable and c not in special]
            if cells:
                self.access[(x, y)] = cells

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls([line.strip() for line in f if line.strip()])

    def distances(self, goal):
        """True walking distance from every reachable cell to `goal` (BFS, cached)."""
        if goal not in self._distance_cache:
            dist, queue = {goal: 0}, deque([goal])
            while queue:
                cell = queue.popleft()
                for n in self.neighbours[cell]:
                    if n not in dist:
                        dist[n] = dist[cell] + 1
                        queue.append(n)
            self._distance_cache[goal] = dist
        return self._distance_cache[goal]
