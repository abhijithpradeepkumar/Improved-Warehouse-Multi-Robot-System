"""Draws the continuous warehouse: orders, robots and routes."""
import math

from .theme import (ALERT, BG, BOX, CYAN, FIELD, FRAME, GOOD, GRID_LINE, MUTED, SHELF, SHELF_EDGE,
                    TEXT, URGENT, mix, robot_colour)

PANEL_WIDTH, HEADER, MARGIN = 300, 60, 16
TITLES = {"cbs": "WAREHOUSE // CBS", "prioritized": "WAREHOUSE // PRIORITIZED",
          "independent": "WAREHOUSE // NO MAPF"}


class Renderer:
    def __init__(self, sim, make_painter, panel=True, title=None, show_paths=True, score="crashes"):
        self.sim, self.panel, self.show_paths, self.score = sim, panel, show_paths, score
        self.title = title or TITLES[sim.planner]
        self.planning = False  # a timetable is being worked out
        self.buttons = []      # (x, y, w, h, action), renewed on every frame
        grid = sim.grid
        self.cell = max(16, min(28, 640 // grid.height, 900 // grid.width))
        self.map_width = grid.width * self.cell + 2 * MARGIN
        self.size = (self.map_width + (PANEL_WIDTH if panel else 0),
                     max(HEADER + grid.height * self.cell + MARGIN, 640 if panel else 0))
        self.painter = make_painter(self.size)
        self._draw_background()

    def _centre(self, cell):
        return MARGIN + (cell[0] + 0.5) * self.cell, HEADER + (cell[1] + 0.5) * self.cell

    def cell_at(self, pixel):
        """Map cell under a logical pixel, or None."""
        x, y = int((pixel[0] - MARGIN) // self.cell), int((pixel[1] - HEADER) // self.cell)
        inside = 0 <= x < self.sim.grid.width and 0 <= y < self.sim.grid.height
        return (x, y) if inside else None

    def action_at(self, pixel):
        """The button under a logical pixel, or None."""
        for x, y, w, h, action in self.buttons:
            if x <= pixel[0] <= x + w and y <= pixel[1] <= y + h:
                return action
        return None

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
        if self.panel and self.size[1] - HEADER - h > 50:
            p.text("Click a shelf to order a box from it. Click a waiting box to make it urgent.",
                   MARGIN, HEADER + h + 28, 14, MUTED)
        p.keep_background()

    def _draw_orders(self):
        p, c = self.painter, self.cell
        coming_for = {r.order.id: r.id for r in self.sim.robots if r.order}
        # Several orders can share a shelf, so draw the most important one last.
        for order in sorted(self.sim.orders_open, key=lambda o: (
                o.id in coming_for, o.created <= self.sim.time, o.urgent)):
            x, y = self._centre(order.shelf)
            colour = URGENT if order.urgent else BOX
            p.rect(SHELF, x - c * .3, y - c * .3, c * .6, c * .6)
            if order.created > self.sim.time:  # offline: known, but not there yet
                p.rect(mix(SHELF, colour, .7), x - c * .24, y - c * .24, c * .48, c * .48, 2, 1.5)
            else:
                self._draw_box(order, x, y, c * .48)
            if order.id in coming_for:
                p.circle(robot_colour(coming_for[order.id]), x, y, c * .48, 2.5)

    def _draw_box(self, order, x, y, size):
        self.painter.rect(URGENT if order.urgent else BOX, x - size / 2, y - size / 2, size, size, 2)
        if order.urgent:
            self.painter.text("!", x, y, size * .95, BG, True, "center")

    def _draw_path(self, robot, position):
        """Line along the route to the robot's next stop."""
        goal = robot.stops[0] if robot.stops else robot.order and robot.order.access
        if goal is None or goal == robot.cell:
            return
        points = [position]
        for cell in robot.path:
            points.append(cell)
            if cell == goal:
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
            p.rect(URGENT if robot.order.urgent else BOX, x - w * .3, y - w * .3, w * .6, w * .6, 2)
        p.text(str(robot.id), x, y, self.cell * .5, BG, True, "center")

    def _draw_header(self):
        p, sim, y, right = self.painter, self.sim, HEADER / 2, self.map_width - MARGIN
        p.text(self.title, MARGIN, y, 18, CYAN, True)
        if self.score == "crashes":
            p.text(f"Crashes {sim.collisions}", right, y, 17, ALERT if sim.collisions else GOOD, True, "midright")
        else:
            waits = [done - o.created for o, done in sim.delivered]
            p.text(f"Order time {sum(waits) / len(waits) if waits else 0:.0f}", right, y, 17, GOOD, True, "midright")
        p.text(f"Delivered {len(sim.delivered)}", right - (135 if self.score == "crashes" else 160), y, 17,
               TEXT, anchor="midright")
        if self.map_width > 600:  # no room for it on small maps
            p.text(f"Step {sim.time}", right - 285, y, 17, MUTED, anchor="midright")

    def _button(self, label, x, y, w, action, on=False, colour=CYAN):
        p, h = self.painter, 26
        p.rect(mix(BG, colour, .85 if on else .15), x, y - h / 2, w, h, 4)
        p.rect(colour, x, y - h / 2, w, h, 4, 1.5)
        p.text(label, x + w / 2, y, 14, BG if on else colour, True, "center")
        self.buttons.append((x, y - h / 2, w, h, action))

    def _draw_controls(self, x, right):
        p, sim, half = self.painter, self.sim, (right - x - 10) / 2
        p.text("Robots", x, 30, 17, TEXT, True)
        self._button("-", right - 110, 30, 30, "remove robot")
        p.text(str(sum(not r.leaving for r in sim.robots)), right - 55, 30, 17, TEXT, True, "center")
        self._button("+", right - 30, 30, 30, "add robot")
        offline = sim.arrival == "offline"
        self._button("Online", x, 68, half, "online", not offline)
        self._button("Offline", x + half + 10, 68, half, "offline", offline)
        p.text("Orders known in advance" if offline else "Orders are a surprise", x, 93, 13, MUTED)
        self._button("+ Order", x, 120, half, "order", colour=BOX)
        self._button("+ Urgent", x + half + 10, 120, half, "urgent order", colour=URGENT)

    def _draw_panel(self):
        p, sim, x, right = self.painter, self.sim, self.map_width + 10, self.size[0] - 20
        self._draw_controls(x, right)
        y = 158
        row = min(24, (self.size[1] - y - 120) / len(sim.robots))
        for robot in sim.robots:
            p.rect(robot_colour(robot.id), x, y - row * .33, 20, row * .66, 3)
            p.text(str(robot.id), x + 10, y, min(12, row * .6), BG, True, "center")
            p.text(robot.state, x + 32, y, min(14, row * .8), TEXT if robot.order else MUTED)
            if robot.order:
                more = f" +{len(robot.queue)}" if robot.queue else ""
                p.text(f"order {robot.order.id}{more}", right, y, min(13, row * .75),
                       URGENT if robot.order.urgent else MUTED, anchor="midright")
            y += row
        y += 10
        p.text("Orders to collect", x, y, 17, TEXT, True)
        p.text(str(len(sim.orders_open)), right, y, 17, CYAN, True, "midright")
        y += 28
        p.text("Events", x, y, 17, TEXT, True)
        y += 24
        for when, message in reversed(sim.log[-20:]):
            if y > self.size[1] - 10:
                break
            p.text(message, x, y, 13, MUTED)
            p.text(str(when), right, y, 13, MUTED, anchor="midright")
            y += 19

    def _draw_planning(self):
        x, y = self.map_width / 2, HEADER + self.sim.grid.height * self.cell / 2
        self.painter.rect(BG, x - 170, y - 28, 340, 56, 6)
        self.painter.rect(CYAN, x - 170, y - 28, 340, 56, 6, 1.5)
        self.painter.text("Planning the whole run...", x, y, 18, CYAN, True, "center")

    def draw(self, progress=1.0):
        """Draw a frame. progress 0..1 blends the previous step into this one."""
        self.painter.new_frame()
        self.buttons = []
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
        if self.planning:
            self._draw_planning()
