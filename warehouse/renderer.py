"""Draws the continuous warehouse: orders, robots and routes."""
import math

from .theme import (ALERT, BG, BOX, CYAN, FIELD, FRAME, GOOD, GRID_LINE, MUTED, SHELF, SHELF_EDGE,
                    TEXT, mix, robot_colour)

PANEL_WIDTH, HEADER, MARGIN = 300, 60, 16
TITLES = {"cbs": "WAREHOUSE // CBS", "prioritized": "WAREHOUSE // PRIORITIZED",
          "independent": "WAREHOUSE // NO MAPF"}


class Renderer:
    def __init__(self, sim, make_painter, panel=True, title=None, show_paths=True):
        self.sim, self.panel, self.show_paths = sim, panel, show_paths
        self.title = title or TITLES[sim.planner]
        grid = sim.grid
        self.cell = max(16, min(28, 640 // grid.height, 900 // grid.width))
        self.map_width = grid.width * self.cell + 2 * MARGIN
        self.size = (self.map_width + (PANEL_WIDTH if panel else 0),
                     max(HEADER + grid.height * self.cell + MARGIN, 520 if panel else 0))
        self.painter = make_painter(self.size)
        self._draw_background()

    def _centre(self, cell):
        return MARGIN + (cell[0] + 0.5) * self.cell, HEADER + (cell[1] + 0.5) * self.cell

    def cell_at(self, pixel):
        """Map cell under a logical pixel, or None."""
        x, y = int((pixel[0] - MARGIN) // self.cell), int((pixel[1] - HEADER) // self.cell)
        inside = 0 <= x < self.sim.grid.width and 0 <= y < self.sim.grid.height
        return (x, y) if inside else None

    def _draw_background(self):
        p, c, grid = self.painter, self.cell, self.sim.grid
        w, h = grid.width * c, grid.height * c
        p.fill(BG)
        p.rect(FIELD, MARGIN, HEADER, w, h)
        for x in range(grid.width + 1):
            p.rect(GRID_LINE, MARGIN + x * c, HEADER, 1, h)
        for y in range(grid.height + 1):
            p.rect(GRID_LINE, MARGIN, HEADER + y * c, w, 1)
        for x, y in grid.shelves:
            p.rect(SHELF, MARGIN + x * c, HEADER + y * c, c, c)
            p.rect(SHELF_EDGE, MARGIN + x * c, HEADER + y * c, c, c, width=1)
        for x, y in grid.homes:
            p.rect(FRAME, MARGIN + x * c + 4, HEADER + y * c + 4, c - 8, c - 8, 3, 1.5)
        for i, cell in enumerate(grid.docks):
            x, y = self._centre(cell)
            p.rect(mix(FIELD, CYAN, .22), x - c / 2 + 1, y - c / 2 + 1, c - 2, c - 2, 3)
            p.rect(CYAN, x - c / 2 + 1, y - c / 2 + 1, c - 2, c - 2, 3, 1.5)
            p.text(f"D{i + 1}", x, y, c * 0.46, CYAN, True, "center")
        p.rect(FRAME, MARGIN, HEADER, w, h, width=1.5)
        p.keep_background()

    def _draw_orders(self):
        p, c = self.painter, self.cell
        waiting = [(o.shelf, None) for o in self.sim.waiting]
        fetching = [(r.order.shelf, r.id) for r in self.sim.robots if r.order and not r.carrying]
        for shelf, robot in waiting + fetching:
            x, y = self._centre(shelf)
            p.rect(BOX, x - c * .24, y - c * .24, c * .48, c * .48, 2)
            if robot is not None:
                p.circle(robot_colour(robot), x, y, c * .48, 2.5)

    def _draw_path(self, robot, position):
        """Line along the route to the robot's next stop."""
        if not robot.stops:
            return
        points = [position]
        for cell in robot.path:
            points.append(cell)
            if cell == robot.stops[0]:
                break
        shift = (robot.id - (len(self.sim.robots) - 1) / 2) * min(1.3, self.cell * .5 / len(self.sim.robots))
        line = [tuple(v + shift for v in self._centre(cell)) for cell in points]
        self.painter.line(mix(FIELD, robot_colour(robot.id), .75), line, 2.6)

    def _draw_robot(self, robot, position):
        p, w = self.painter, self.cell * .86
        x, y = self._centre(position)
        p.rect(FIELD, x - w / 2 - 2, y - w / 2 - 2, w + 4, w + 4, 5)
        p.rect(robot_colour(robot.id), x - w / 2, y - w / 2, w, w, 4)
        if robot.carrying:
            p.rect(BG, x - w * .36, y - w * .36, w * .72, w * .72, 3)
            p.rect(BOX, x - w * .3, y - w * .3, w * .6, w * .6, 2)
        p.text(str(robot.id), x, y, self.cell * .5, BG, True, "center")

    def _draw_header(self):
        p, sim, y, right = self.painter, self.sim, HEADER / 2, self.map_width - MARGIN
        p.text(self.title, MARGIN, y, 18, CYAN, True)
        p.text(f"Crashes {sim.collisions}", right, y, 17, ALERT if sim.collisions else GOOD, True, "midright")
        p.text(f"Delivered {len(sim.delivered)}", right - 135, y, 17, TEXT, anchor="midright")
        if self.map_width > 600:  # no room for it on small maps
            p.text(f"Step {sim.time}", right - 285, y, 17, MUTED, anchor="midright")

    def _draw_panel(self):
        p, sim, x, right = self.painter, self.sim, self.map_width + 10, self.size[0] - 20
        y = HEADER / 2
        p.text("Robots", x, y, 17, TEXT, True)
        y += 30
        row = min(24, (self.size[1] - 210) / len(sim.robots))
        for robot in sim.robots:
            p.rect(robot_colour(robot.id), x, y - 8, 20, 16, 3)
            p.text(str(robot.id), x + 10, y, 12, BG, True, "center")
            p.text(robot.state, x + 32, y, 14, TEXT if robot.order else MUTED)
            if robot.order:
                p.text(f"order {robot.order.id}", right, y, 13, MUTED, anchor="midright")
            y += row
        y += 14
        p.text("Orders waiting", x, y, 17, TEXT, True)
        p.text(str(len(sim.waiting) + sim.orders_left), right, y, 17, CYAN, True, "midright")
        y += 32
        p.text("Events", x, y, 17, TEXT, True)
        y += 26
        for when, message in reversed(sim.log[-12:]):
            if y > self.size[1] - 14:
                break
            p.text(message, x, y, 13, MUTED)
            p.text(str(when), right, y, 13, MUTED, anchor="midright")
            y += 20

    def draw(self, progress=1.0):
        """Draw a frame. progress 0..1 blends the previous step into this one."""
        self.painter.new_frame()
        eased = progress * progress * (3 - 2 * progress) * 0.4 + progress * 0.6
        spots = {r.id: tuple(a + (b - a) * eased for a, b in zip(r.previous, r.cell))
                 for r in self.sim.robots}
        self._draw_orders()
        if self.show_paths:
            for robot in self.sim.robots:
                self._draw_path(robot, spots[robot.id])
        for robot in self.sim.robots:
            self._draw_robot(robot, spots[robot.id])
        for cell in self.sim.collision_cells:
            x, y = self._centre(cell)
            self.painter.circle(ALERT, x, y, self.cell * (.8 + .15 * math.sin(progress * math.pi)), 3)
        self._draw_header()
        if self.panel:
            self._draw_panel()
