"""The warehouse world: orders arrive, robots win them, plan and drive.

Orders can be handled in two ways:

  online   An order is unknown until it arrives. Free robots bid for the orders
           that are there, and routes are planned a few steps ahead, again and again.
  offline  The whole order list is known before the start. One auction gives every
           robot a queue of jobs, and the timetable for the whole run is worked out
           before anyone moves. It is only redone when something unexpected happens.
"""
import copy
import random
import time
from dataclasses import dataclass, field

from .auction import HANDLING_STEPS, plan_auction, run_auction
from .planners import Request, find_conflicts, plan

ONLINE, OFFLINE = "online", "offline"
MAX_TIMETABLE = 5000


@dataclass(eq=False)
class Order:
    id: int
    shelf: tuple    # where the box is stored
    access: tuple   # floor cell the robot stops on to take it
    dock: tuple
    urgent: bool
    created: int    # the step at which it arrives and can be collected


@dataclass(eq=False)
class Robot:
    id: int
    cell: tuple
    home: tuple
    order: Order = None
    carrying: bool = False
    leaving: bool = False                      # finishes its box, parks and is removed
    queue: list = field(default_factory=list)  # offline: the jobs after this one
    stops: list = field(default_factory=list)  # goals still to reach, in order
    path: list = field(default_factory=list)   # planned cells; path[0] is current
    previous: tuple = None                     # cell one step ago, for animation
    blocked: bool = False                      # stood still although it had work

    @property
    def committed(self):
        """Loading has begun, so the order can no longer go to another robot."""
        return self.order is not None and (self.carrying or 0 < len(self.stops) < 2 * HANDLING_STEPS)

    @property
    def state(self):
        if self.order is None:
            if self.leaving:
                return "leaving"
            return "idle" if self.cell == self.home else "returning"
        if not self.stops:
            return "early" if self.cell == self.order.access else "fetching"
        if self.blocked:
            return "giving way"
        return "delivering" if self.carrying else "fetching"


class Simulation:
    def __init__(self, grid, robots=8, orders=30, planner="cbs", seed=1, window=10,
                 replan_every=5, arrival=ONLINE, urgent_share=0.2, order_rate=0.35):
        if not 1 <= robots <= len(grid.homes):
            raise ValueError(f"This map has parking for 1 to {len(grid.homes)} robots")
        if not 1 <= replan_every <= window:
            raise ValueError("replan_every must be between 1 and window")
        if arrival not in (ONLINE, OFFLINE):
            raise ValueError("arrival must be online or offline")
        if not 0 <= urgent_share <= 1 or not 0 < order_rate <= 1:
            raise ValueError("The urgent share must be 0 to 1, and the order rate above 0 and up to 1")
        self.grid, self.planner, self.arrival = grid, planner, arrival
        self.window, self.replan_every = window, replan_every
        self.urgent_share = urgent_share
        self.rng = random.Random(seed)
        # Spread the fleet over the parking spots.
        n = len(grid.homes)
        homes = [grid.homes[i * n // robots] for i in range(robots)]
        self.robots = [Robot(i, home, home, previous=home) for i, home in enumerate(homes)]
        self.time = self.next_id = self.collisions = self.distance = 0
        self.waiting, self.delivered, self.log = [], [], []
        self.collision_cells = []  # collisions during the last step, for drawing
        self.plan_times, self.planners_used = [], {}
        self._plan_age, self._needs_plan = 0, True
        self._needs_schedule, self._rehearsal = arrival == OFFLINE, False
        self._timetable = None  # offline: the planning that is still going on
        # The same seed gives the same orders at the same times in both modes.
        self.upcoming, when = [], 0
        for i in range(orders):
            if i >= robots:
                when += 1
                while self.rng.random() >= order_rate:
                    when += 1
            self.upcoming.append(self._make_order(when))
        self._receive_orders()

    @property
    def finished(self):
        return not (self.upcoming or self.waiting or any(r.order or r.queue for r in self.robots))

    @property
    def orders_open(self):
        """Orders not yet collected that the warehouse knows about."""
        known = [r.order for r in self.robots if r.order and not r.carrying]
        known += self.waiting + [o for r in self.robots for o in r.queue]
        return known + (self.upcoming if self.arrival == OFFLINE else [])

    def _make_order(self, when, shelf=None, urgent=None):
        shelf = shelf or self.rng.choice(sorted(self.grid.access))
        access, dock = self.rng.choice(self.grid.access[shelf]), self.rng.choice(self.grid.docks)
        if urgent is None:
            urgent = self.rng.random() < self.urgent_share
        self.next_id += 1
        return Order(self.next_id - 1, shelf, access, dock, urgent, when)

    # --- things a person can do while it runs -------------------------------
    def new_order(self, shelf=None, urgent=None):
        """An unexpected order, for a given shelf or for a random one."""
        if shelf is not None and shelf not in self.grid.access:
            return None
        order = self._make_order(self.time, shelf, urgent)
        self.waiting.append(order)
        self.log.append((self.time, f"new {'urgent ' * order.urgent}order {order.id}"))
        self._changed()
        return order

    def make_urgent(self, order):
        order.urgent = True
        self.log.append((self.time, f"order {order.id} is now urgent"))
        self._changed()

    def add_robot(self):
        """Put one more robot on a free parking spot. Returns None if there is none."""
        taken = {r.home for r in self.robots} | {r.cell for r in self.robots}
        free = [h for h in self.grid.homes if h not in taken]
        if not free:
            self.log.append((self.time, "no free parking spot"))
            return None
        number = min(set(range(len(self.robots) + 1)) - {r.id for r in self.robots})
        home = self.rng.choice(free)
        robot = Robot(number, home, home, path=[home], previous=home)
        self.robots.append(robot)
        self.robots.sort(key=lambda r: r.id)
        self.log.append((self.time, f"R{number} joins"))
        self._changed()
        return robot

    def remove_robot(self):
        """Send one robot away: an idle one if possible. It delivers the box it
        carries, parks, and is then taken off the floor."""
        staying = [r for r in self.robots if not r.leaving]
        if len(staying) < 2:
            return None
        robot = min(staying, key=lambda r: (r.committed, r.order is not None, -r.id))
        robot.leaving = True
        if robot.order and not robot.committed:
            self._give_back(robot)
        self.waiting += robot.queue
        robot.queue = []
        self.log.append((self.time, f"R{robot.id} is leaving"))
        self._changed()
        return robot

    def _changed(self):
        self._needs_plan = True
        self._needs_schedule = self.arrival == OFFLINE
        self._timetable = None

    # --- time ----------------------------------------------------------------
    def prepare(self, seconds=None):
        """Decide and plan whatever the next step needs. A whole timetable can take a
        while: with `seconds`, stop after about that long and return False if there
        is more to do, so that a window can keep drawing."""
        self._receive_orders()
        self._assign_orders()
        if self.arrival == ONLINE or self._rehearsal:
            if self._needs_plan or self._plan_age >= self.replan_every:
                self._replan()
        elif self._needs_plan:
            started = time.perf_counter()
            self._timetable = self._timetable or self._plan_timetable(self._ghost())
            for _ in self._timetable:
                if seconds is not None and time.perf_counter() - started > seconds:
                    return False
            self._timetable = None
        return True

    def step(self):
        """Advance the world by one time step."""
        self.prepare()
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
        self.robots = [r for r in self.robots if not (r.leaving and r.order is None and r.cell == r.home)]
        self.time += 1
        self._plan_age += 1

    def _receive_orders(self):
        while self.upcoming and self.upcoming[0].created <= self.time:
            self.waiting.append(self.upcoming.pop(0))

    def _assign_orders(self):
        if self.arrival == ONLINE:
            self._auction_now()
        else:
            if self._needs_schedule:
                self._auction_everything()
            for robot in self.robots:
                if robot.order is None and robot.queue:
                    robot.order, robot.stops = robot.queue.pop(0), []
                    self.log.append((self.time, f"R{robot.id} starts order {robot.order.id}"))
                    self._replan_needed()
        for robot in self.robots:  # a robot can be early: its order has not arrived yet
            if robot.order and not robot.stops and robot.order.created <= self.time:
                self._start(robot)

    def _start(self, robot):
        robot.carrying = False
        robot.stops = [robot.order.access] * HANDLING_STEPS + [robot.order.dock] * HANDLING_STEPS
        self._replan_needed()

    def _auction_now(self):
        """Online: the free robots bid for the orders that have arrived."""
        free = [r for r in self.robots if r.order is None and not r.leaving]
        self._award(run_auction(self.grid, free, self.waiting))
        # Nobody free for an urgent order: robots still on their way to an ordinary one bid.
        urgent = [o for o in self.waiting if o.urgent]
        if urgent:
            able = [r for r in self.robots if r.order and not r.order.urgent
                    and not r.committed and not r.leaving]
            awards = run_auction(self.grid, able, urgent)
            for robot, _, _ in awards:
                self._give_back(robot)
            self._award(awards)

    def _award(self, awards):
        for robot, order, bid in awards:
            self.waiting.remove(order)
            robot.order = order
            self._start(robot)
            self.log.append((self.time, f"R{robot.id} wins order {order.id} (bid {bid})"))

    def _give_back(self, robot):
        self.log.append((self.time, f"R{robot.id} gives up order {robot.order.id}"))
        self.waiting.append(robot.order)
        robot.order, robot.stops = None, []

    def _auction_everything(self):
        """Offline: share out every order that no robot has started to load."""
        orders, self.waiting = self.waiting + self.upcoming, []
        self.upcoming = []
        for robot in self.robots:
            orders += robot.queue
            robot.queue = []
            if robot.order and not robot.committed:
                orders.append(robot.order)
                robot.order, robot.stops = None, []
        bidders = [r for r in self.robots if not r.leaving]
        starts = []
        for r in bidders:
            cell, free_at = r.cell, self.time
            for stop in r.stops if r.order else []:
                free_at += max(1, self.grid.distances(stop)[cell])
                cell = stop
            starts.append((cell, free_at))
        for robot, queue in zip(bidders, plan_auction(self.grid, starts, orders)):
            robot.queue = queue
        self.log.append((self.time, f"auction: {len(orders)} orders shared out"))
        self._needs_schedule = False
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
            robot.stops = [] if robot.queue else [robot.home]
            self._replan_needed()

    # --- routes ----------------------------------------------------------------
    def _replan_needed(self):
        """Ordinary events are already in the offline timetable."""
        if self.arrival == ONLINE or self._rehearsal:
            self._needs_plan = True

    def _replan(self):
        """Plan the next steps of every robot."""
        requests = []
        for robot in self.robots:
            if robot.order is None:  # parked robots that were nudged away go home
                robot.stops = [] if robot.cell == robot.home else [robot.home]
            early = robot.order is not None and not robot.stops
            requests.append(Request(robot.cell, [robot.order.access], stay=True) if early
                            else Request(robot.cell, list(robot.stops)))
        started = time.perf_counter()
        paths, used = plan(self.planner, self.grid, requests, self.window)
        self.plan_times.append(time.perf_counter() - started)
        self.planners_used[used] = self.planners_used.get(used, 0) + 1
        for robot, path in zip(self.robots, paths):
            robot.path = list(path)
        self._plan_age, self._needs_plan = 0, False

    def _ghost(self):
        """A copy of the world to rehearse in."""
        ghost = copy.deepcopy(self, {id(self.grid): self.grid})
        ghost._rehearsal, ghost._needs_plan = True, True
        ghost.plan_times, ghost.planners_used = [], {}
        return ghost

    def _plan_timetable(self, ghost):
        """Offline: rehearse the rest of the run, then follow exactly that.
        Yields after every rehearsed step."""
        tracks = {r.id: [r.cell] for r in ghost.robots}
        for _ in range(MAX_TIMETABLE):
            robots = ghost.robots  # including one that parks for good in this step
            ghost.step()
            for robot in robots:
                tracks[robot.id].append(robot.cell)
            if ghost.finished and all(r.cell == r.home for r in ghost.robots):
                break
            yield
        for robot in self.robots:
            robot.path = tracks[robot.id]
            if robot.order is None:
                robot.stops = [] if robot.cell == robot.home else [robot.home]
        self.plan_times.append(sum(ghost.plan_times))
        for used, times in ghost.planners_used.items():
            self.planners_used[used] = self.planners_used.get(used, 0) + times
        self._needs_plan = False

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
        def average(urgent):
            waits = [done - o.created for o, done in self.delivered if o.urgent in urgent]
            return round(sum(waits) / len(waits), 1) if waits else "-"
        return {
            "planner": self.planner,
            "orders are known": "in advance (offline)" if self.arrival == OFFLINE
                                else "when they arrive (online)",
            "robots": len(self.robots),
            "steps": self.time,
            "delivered": len(self.delivered),
            "collisions": self.collisions,
            "deliveries per 100 steps": round(100 * len(self.delivered) / max(1, self.time), 1),
            "average order time (steps)": average((True, False)),
            "  urgent orders": average((True,)),
            "  ordinary orders": average((False,)),
            "distance driven (cells)": self.distance,
            "times planned": len(self.plan_times),
            "total planning time (ms)": round(1000 * sum(self.plan_times)),
            "plans produced by": self.planners_used,
        }
