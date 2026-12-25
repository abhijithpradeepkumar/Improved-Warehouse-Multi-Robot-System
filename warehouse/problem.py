"""A single MAPF problem: every robot has one start and one goal, all at once."""
import random
import time

from .planners import Request, at, cbs_search, find_conflicts


def colliding_pairs(paths, horizon):
    """The first collision of every pair of robots that collide."""
    first = {}
    for conflict in find_conflicts(paths, horizon):
        first.setdefault(conflict[1:3], conflict)
    return list(first.values())


class Problem:
    """A random problem, solved with CBS. Problems that need too much search are
    skipped, so `seed` can end up higher than the one asked for."""

    def __init__(self, grid, robots=10, seed=1, max_nodes=1500):
        self.grid = grid
        edge = [c for c in sorted(grid.neighbours)
                if c in grid.distances(grid.docks[0])
                and (c[0] in (0, grid.width - 1) or c[1] in (0, grid.height - 1))]
        inside = sorted({c for cells in grid.access.values() for c in cells} - set(edge))
        if not 1 <= robots <= min(len(edge), len(inside)):
            raise ValueError(f"This map fits 1 to {min(len(edge), len(inside))} robots")
        for self.seed in range(seed, seed + 50):
            rng = random.Random(self.seed)
            self.starts, self.goals = rng.sample(edge, robots), rng.sample(inside, robots)
            longest = max(grid.distances(g)[s] for s, g in zip(self.starts, self.goals))
            self.horizon = longest + 15
            requests = [Request(s, [g], stay=True) for s, g in zip(self.starts, self.goals)]
            began = time.perf_counter()
            result = cbs_search(grid, requests, self.horizon, max_nodes)
            self.runtime = time.perf_counter() - began
            if result:
                break
        else:
            raise ValueError("No solvable problem found; try fewer robots")
        self.paths, self.history = result
        self.alone = [cbs_search(grid, [r], self.horizon)[0][0] for r in requests]
        self.arrivals = [self._arrival(p, g) for p, g in zip(self.paths, self.goals)]

    def _arrival(self, path, goal):
        """The step from which the robot is on its goal for good."""
        t = self.horizon
        while t > 0 and at(path, t - 1) == goal:
            t -= 1
        return t

    @property
    def makespan(self):
        return max(self.arrivals)

    @property
    def path_cost(self):
        return sum(self.arrivals)

    @property
    def density(self):
        return len(self.grid.shelves) / (self.grid.width * self.grid.height)

    def stats(self):
        return {
            "problem seed": self.seed,
            "robots": len(self.starts),
            "grid": f"{self.grid.width} x {self.grid.height}",
            "obstacles": f"{self.density:.0%}",
            "colliding pairs without MAPF": len(colliding_pairs(self.alone, self.horizon)),
            "colliding pairs with MAPF": len(colliding_pairs(self.paths, self.horizon)),
            "conflicts resolved": len(self.history),
            "makespan (steps)": self.makespan,
            "path cost (total steps)": self.path_cost,
            "runtime (s)": round(self.runtime, 2),
        }
