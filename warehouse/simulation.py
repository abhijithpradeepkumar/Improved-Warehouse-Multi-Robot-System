"""The warehouse world: orders arrive, robots win them, plan and drive."""
import random
import time
from dataclasses import dataclass, field

from .auction import run_auction
from .planners import Request, find_conflicts, plan

HANDLING_STEPS = 2  # steps a robot stands still to load or unload


@dataclass
class Order:
    id: int
    shelf: tuple    # where the box is stored
    access: tuple   # floor cell the robot stops on to take it
    dock: tuple
    priority: float  # 0 (can wait) to 1 (urgent)
    created: int


@dataclass
class Robot:
    id: int
    cell: tuple
    home: tuple
    order: Order = None
    carrying: bool = False
    stops: list = field(default_factory=list)  # goals still to reach, in order
    path: list = field(default_factory=list)   # planned cells; path[0] is current
    previous: tuple = None                     # cell one step ago, for animation
    blocked: bool = False                      # stood still although it had work

    @property
    def state(self):
        if self.order is None:
            return "idle" if self.cell == self.home else "returning"
        if self.blocked:
            return "giving way"
        return "delivering" if self.carrying else "fetching"


class Simulation:
    def __init__(self, grid, robots=8, orders=30, planner="cbs", seed=1,
                 window=10, replan_every=5):
        if not 1 <= robots <= len(grid.homes):
            raise ValueError(f"This map has parking for 1 to {len(grid.homes)} robots")
        if not 1 <= replan_every <= window:
            raise ValueError("replan_every must be between 1 and window")
        self.grid, self.planner = grid, planner
        self.window, self.replan_every = window, replan_every
        self.rng = random.Random(seed)
        # Spread the fleet over the parking spots.
        n = len(grid.homes)
        homes = [grid.homes[i * n // robots] for i in range(robots)]
        self.robots = [Robot(i, home, home, previous=home) for i, home in enumerate(homes)]
        self.orders_left = orders
        self.waiting, self.delivered = [], []
        self.time = self.next_id = self.collisions = self.distance = 0
        self.collision_cells = []  # collisions during the last step, for drawing
        self.plan_times, self.planners_used = [], {}
        self.log = []
        self._plan_age, self._needs_plan = 0, True
        for _ in range(min(robots, orders)):
            self.new_order()

    @property
    def finished(self):
        return not (self.orders_left or self.waiting or any(r.order for r in self.robots))

    def new_order(self, shelf=None):
        """Add an order for a given shelf, or for a random one."""
        if shelf is None:
            shelf = self.rng.choice(sorted(self.grid.access))
        if shelf not in self.grid.access:
            return None
        order = Order(self.next_id, shelf, self.rng.choice(self.grid.access[shelf]),
                      self.rng.choice(self.grid.docks), round(self.rng.random(), 2), self.time)
        self.next_id += 1
        self.orders_left = max(0, self.orders_left - 1)
        self.waiting.append(order)
        return order

    def step(self):
        """Advance the world by one time step."""
        if self.orders_left and self.rng.random() < 0.35:
            self.new_order()
        self._assign_orders()
        if self._needs_plan or self._plan_age >= self.replan_every:
            self._replan()

        self.collision_cells = self._count_collisions()
        for robot in self.robots:
            robot.previous = robot.cell
            handling = len(robot.stops) > 1 and robot.cell == robot.stops[0]
            if len(robot.path) > 1:
                robot.path.pop(0)
            robot.cell = robot.path[0]
            moved = robot.cell != robot.previous
            self.distance += moved
            reached = bool(robot.stops) and robot.cell == robot.stops[0]
            robot.blocked = bool(robot.order) and not (moved or reached or handling)
            if reached:
                robot.stops.pop(0)
                self._progress(robot)
        self.time += 1
        self._plan_age += 1

    def _assign_orders(self):
        free = [r for r in self.robots if r.order is None]
        for robot, order, bid in run_auction(self.grid, free, self.waiting, self.time):
            self.waiting.remove(order)
            robot.order, robot.carrying = order, False
            robot.stops = [order.access] * HANDLING_STEPS + [order.dock] * HANDLING_STEPS
            self.log.append((self.time, f"R{robot.id} wins order {order.id} (bid {bid})"))
            self._needs_plan = True

    def _progress(self, robot):
        """A stop was reached: pick up, deliver, or arrive home."""
        if robot.order is None:
            return
        if len(robot.stops) == HANDLING_STEPS:
            robot.carrying = True
        elif not robot.stops:
            self.delivered.append((robot.order, self.time + 1))
            self.log.append((self.time + 1, f"R{robot.id} delivers order {robot.order.id}"))
            robot.order, robot.carrying = None, False
            robot.stops = [robot.home]
            self._needs_plan = True

    def _replan(self):
        for robot in self.robots:  # parked robots that were nudged away go home
            if robot.order is None:
                robot.stops = [] if robot.cell == robot.home else [robot.home]
        requests = [Request(r.cell, list(r.stops)) for r in self.robots]
        started = time.perf_counter()
        paths, used = plan(self.planner, self.grid, requests, self.window)
        self.plan_times.append(time.perf_counter() - started)
        self.planners_used[used] = self.planners_used.get(used, 0) + 1
        for robot, path in zip(self.robots, paths):
            robot.path = list(path)
        self._plan_age, self._needs_plan = 0, False

    def _count_collisions(self):
        """Independent safety check on the step about to be executed."""
        hits = find_conflicts([r.path for r in self.robots], 1)
        self.collisions += len(hits)
        cells = []
        for kind, _, _, *where in hits:
            if kind == "vertex":
                cells.append(where[0])
            else:
                (ax, ay), (bx, by) = where[0], where[1]
                cells.append(((ax + bx) / 2, (ay + by) / 2))
        return cells

    def stats(self):
        waits = [done - order.created for order, done in self.delivered]
        return {
            "planner": self.planner,
            "robots": len(self.robots),
            "steps": self.time,
            "delivered": len(self.delivered),
            "collisions": self.collisions,
            "deliveries per 100 steps": round(100 * len(self.delivered) / max(1, self.time), 1),
            "average order time (steps)": round(sum(waits) / max(1, len(waits)), 1),
            "distance driven (cells)": self.distance,
            "average planning time (ms)": round(
                1000 * sum(self.plan_times) / max(1, len(self.plan_times)), 1),
            "plans produced by": self.planners_used,
        }
