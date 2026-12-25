"""Shows what MAPF does, in three stages: plan alone, resolve conflicts, drive."""
from .planners import at
from .problem import colliding_pairs
from .theme import (ALERT, BG, CYAN, FIELD, FRAME, GOOD, GRID_LINE, MUTED, SHELF, SHELF_EDGE,
                    TEXT, mix, robot_colour)

SIZE = (1600, 1000)
LEFT, TOP, FIELD_SIZE = 110, 120, 760
PANEL = 960
STEPS_PER_SECOND = 4.5


def segments(path):
    """The cells visited, without repeats while waiting."""
    return [c for i, c in enumerate(path) if i == 0 or c != path[i - 1]]


class DemoView:
    size = SIZE

    def __init__(self, problem, make_painter):
        self.problem, self.painter = problem, make_painter(SIZE)
        grid = problem.grid
        self.cell = FIELD_SIZE / max(grid.width, grid.height)
        # Stage 2 shows one resolved conflict after another.
        self.states = [problem.alone] + [paths for _, _, paths in problem.history]
        self.pairs = [len(colliding_pairs(p, problem.horizon)) for p in self.states]
        steps = len(problem.history)
        self.per_conflict = min(2.0, 14 / steps) if steps else 0
        self.t_check = 1.8
        self.t_resolve = 4.6
        self.t_drive = self.t_resolve + steps * self.per_conflict + 0.8
        self.t_done = self.t_drive + problem.makespan / STEPS_PER_SECOND
        self.duration = self.t_done + 3.0
        self._draw_background()

    # --- geometry ----------------------------------------------------------
    def _xy(self, cell, robot=None):
        """Centre of a cell. Routes are shifted slightly so that shared aisles stay readable."""
        n = len(self.problem.starts)
        shift = 0 if robot is None else (robot - (n - 1) / 2) * min(1.3, self.cell * 0.5 / n)
        return (LEFT + (cell[0] + 0.5) * self.cell + shift, TOP + (cell[1] + 0.5) * self.cell + shift)

    def _draw_background(self):
        p, c, grid = self.painter, self.cell, self.problem.grid
        w, h = grid.width * c, grid.height * c
        p.fill(BG)
        p.corners(50, 50, SIZE[0] - 100, SIZE[1] - 100, mix(BG, CYAN, .5))
        p.rect(FIELD, LEFT, TOP, w, h)
        for x in range(grid.width + 1):
            p.rect(GRID_LINE, LEFT + x * c, TOP, 1, h)
        for y in range(grid.height + 1):
            p.rect(GRID_LINE, LEFT, TOP + y * c, w, 1)
        for x, y in grid.shelves:
            p.rect(SHELF, LEFT + x * c, TOP + y * c, c, c)
            p.rect(SHELF_EDGE, LEFT + x * c, TOP + y * c, c, c, width=1)
        p.rect(FRAME, LEFT, TOP, w, h, width=1.5)
        for v in range(0, grid.width + 1, 8):
            p.text(str(v), LEFT + v * c, TOP - 18, 17, MUTED, anchor="center")
        for v in range(0, grid.height + 1, 8):
            p.text(str(v), LEFT - 14, TOP + v * c, 17, MUTED, anchor="midright")
        p.text("MAPF // WAREHOUSE", PANEL, 134, 28, CYAN, True)
        p.rect(FRAME, PANEL, 164, 560, 1.5)
        facts = [("Environment", f"{grid.width} × {grid.height} grid"),
                 ("Agents", f"{len(self.problem.starts)} robots"),
                 ("Obstacles", f"{self.problem.density:.0%} density"),
                 ("Planner", "CBS")]
        for i, (name, value) in enumerate(facts):
            x, y = PANEL + (i % 2) * 300, 452 + (i // 2) * 96
            p.text(name, x, y, 19, MUTED)
            p.text(value, x, y + 34, 27, TEXT, True)
        y = 872
        p.rect(CYAN, PANEL, y - 9, 18, 18)
        p.text("start", PANEL + 30, y, 19, MUTED)
        p.circle(CYAN, PANEL + 139, y, 10, 2.5)
        p.text("goal", PANEL + 160, y, 19, MUTED)
        p.rect(SHELF, PANEL + 260, y - 10, 20, 20)
        p.text("shelf", PANEL + 292, y, 19, MUTED)
        p.keep_background()

    # --- pieces ------------------------------------------------------------
    def _route(self, robot, path, colour, share=1.0, width=3.2):
        points = [self._xy(c, robot) for c in segments(path)]
        length = share * (len(points) - 1)
        whole = int(length)
        shown = points[:whole + 1]
        if whole < len(points) - 1:
            (ax, ay), (bx, by) = points[whole], points[whole + 1]
            shown.append((ax + (bx - ax) * (length - whole), ay + (by - ay) * (length - whole)))
        self.painter.line(colour, shown, width)

    def _marker(self, robot, position, size=0.92):
        x, y = self._xy(position)
        w = self.cell * size
        self.painter.rect(FIELD, x - w / 2 - 2, y - w / 2 - 2, w + 4, w + 4, 4)
        self.painter.rect(robot_colour(robot), x - w / 2, y - w / 2, w, w, 3)
        self.painter.text(str(robot), x, y, self.cell * 0.66, BG, True, "center")

    def _goal(self, robot, reached=False):
        x, y = self._xy(self.problem.goals[robot])
        self.painter.circle(FIELD, x, y, self.cell * 0.48)
        self.painter.circle(robot_colour(robot), x, y, self.cell * 0.46, 0 if reached else 2.8)

    def _conflict(self, conflict, pulse=0.0):
        kind, _, _, *where = conflict
        cell = where[0] if kind == "vertex" else tuple((a + b) / 2 for a, b in zip(*where[:2]))
        x, y = self._xy(cell)
        r = self.cell * (0.95 + 0.25 * pulse)
        self.painter.circle(ALERT, x, y, r, 4)

    def _caption(self, stage, title, lines, colour=TEXT):
        p = self.painter
        for i in range(3):
            p.rect(CYAN if i < stage else FRAME, PANEL + i * 72, 196, 60, 6, 3)
        p.text(title, PANEL, 244, 34, colour, True)
        for i, line in enumerate(lines):
            p.text(line, PANEL, 294 + i * 34, 22, mix(MUTED, TEXT, .55))

    def _numbers(self, items):
        for i, (name, value, colour) in enumerate(items):
            x = PANEL + i * 200
            self.painter.text(name, x, 690, 19, MUTED)
            self.painter.text(value, x, 746, 58, colour, True)

    # --- the film ----------------------------------------------------------
    def draw(self, now):
        """Draw the frame at `now` seconds."""
        now = max(0.0, min(now, self.duration))
        self.painter.new_frame()
        if now < self.t_resolve or not self.problem.history and now < self.t_drive:
            self._stage_alone(now)
        elif now < self.t_drive:
            self._stage_resolve(now)
        else:
            self._stage_drive((now - self.t_drive) * STEPS_PER_SECOND)

    def _stage_alone(self, now):
        share = min(1.0, now / (self.t_check - 0.3))
        share = 1 - (1 - share) ** 2
        robots = range(len(self.problem.starts))
        for r in robots:
            self._route(r, self.problem.alone[r], mix(FIELD, robot_colour(r), .8), share)
        for r in robots:
            self._goal(r)
        for r in robots:
            self._marker(r, self.problem.starts[r])
        checked = now >= self.t_check
        if checked:
            pulse = abs((now * 1.6) % 2 - 1)
            for conflict in colliding_pairs(self.problem.alone, self.problem.horizon):
                self._conflict(conflict, pulse)
        self._caption(1, "Plan each robot alone",
                      ["Every robot takes its shortest route.",
                       "Red: two robots would crash there." if checked else ""])
        count = self.pairs[0]
        if checked:
            self._numbers([("Pairs of robots that crash", str(count), ALERT if count else GOOD)])

    def _stage_resolve(self, now):
        steps = len(self.problem.history)
        position = min((now - self.t_resolve) / self.per_conflict, steps - 0.001)
        index = int(position)
        fixed = position - index >= 0.45 or now >= self.t_resolve + steps * self.per_conflict
        conflict, mover, after = self.problem.history[index]
        before = self.states[index]
        paths = after if fixed else before
        pair = conflict[1:3]
        for r in range(len(paths)):
            involved = r in pair
            colour = mix(FIELD, robot_colour(r), 1 if involved else .28)
            if not involved:
                self._route(r, paths[r], colour)
        for r in pair:
            self._route(r, paths[r], robot_colour(r), width=5 if r == mover and fixed else 3.6)
        for r in range(len(paths)):
            self._goal(r)
            self._marker(r, self.problem.starts[r])
        a, b = pair
        other = b if mover == a else a
        if not fixed:
            self._conflict(conflict, abs((now * 3) % 2 - 1))
            lines = [f"Robots {a} and {b} would crash", f"at step {conflict[-1]}."]
        else:
            same = segments(before[mover]) == segments(after[mover])
            how = "waits a moment" if same else "takes a different route"
            lines = [f"Robot {mover} {how},", f"so robot {other} can pass."]
        self._caption(2, "Resolve the conflicts", lines)
        left = self.pairs[index + 1 if fixed else index]
        self._numbers([("Decision", f"{index + 1}/{steps}", TEXT),
                       ("Pairs that crash", str(left), ALERT if left else GOOD)])

    def _stage_drive(self, step):
        problem = self.problem
        step = min(step, problem.makespan)
        t, part = int(step), step - int(step)
        part = part * part * (3 - 2 * part) * .4 + part * .6
        robots = range(len(problem.starts))
        for r in robots:
            path = problem.paths[r]
            self._route(r, path[:problem.arrivals[r] + 1], mix(FIELD, robot_colour(r), .3))
            self._route(r, path[min(t, len(path) - 1):problem.arrivals[r] + 1] or path[-1:],
                        mix(FIELD, robot_colour(r), .9))
        for r in robots:
            x, y = self._xy(problem.starts[r])
            w = self.cell * .5
            self.painter.rect(mix(FIELD, robot_colour(r), .45), x - w / 2, y - w / 2, w, w)
            self._goal(r)
        waiting = []
        for r in robots:
            a, b = at(problem.paths[r], t), at(problem.paths[r], t + 1)
            position = (a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part)
            if a == b and t < problem.arrivals[r]:
                waiting.append(r)
                x, y = self._xy(position)
                self.painter.circle(TEXT, x, y, self.cell * .95, 3)
            self._marker(r, position)
        arrived = sum(step >= a for a in problem.arrivals)
        if step >= problem.makespan:
            self._caption(3, "Everyone arrived", ["Same robots, same goals,", "and nobody crashed."], GOOD)
        else:
            line = ""
            if waiting:
                names = " and ".join(map(str, waiting))
                line = f"Robot{'s' if len(waiting) > 1 else ''} {names} waiting to let others pass."
            self._caption(3, "Drive together", ["All robots follow the shared plan.", line])
        self._numbers([("Step", f"{t}/{problem.makespan}", TEXT),
                       ("Arrived", f"{arrived}/{len(problem.starts)}", TEXT),
                       self._crashes()])

    def _crashes(self):
        """Counted on the final plan, not assumed."""
        return "Crashes", str(self.pairs[-1]), ALERT if self.pairs[-1] else GOOD

    def poster(self):
        """A still picture of the solved problem: every route, starts, goals, result."""
        problem = self.problem
        self.painter.new_frame()
        for r, path in enumerate(problem.paths):
            self._route(r, path, mix(FIELD, robot_colour(r), .9))
        for r, start in enumerate(problem.starts):
            self._goal(r)
            self._marker(r, start)
        self._caption(3, "One plan, no crashes", ["Conflict-Based Search finds a route and",
                                                  "a timing for every robot at once."])
        self._numbers([("Makespan", str(problem.makespan), TEXT),
                       ("Path cost", str(problem.path_cost), TEXT), self._crashes()])
