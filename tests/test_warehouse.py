import heapq
import random
import sys
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from warehouse.auction import run_auction  # noqa: E402
from warehouse.grid import Grid  # noqa: E402
from warehouse.planners import (Request, find_conflicts, plan_cbs,  # noqa: E402
                                plan_independent, plan_prioritized)
from warehouse.problem import Problem, colliding_pairs  # noqa: E402
from warehouse.simulation import Order, Robot, Simulation  # noqa: E402

MAPS = ["warehouse", "small", "original", "depot"]


def load(name):
    return Grid.load(ROOT / "maps" / f"{name}.txt")


@pytest.mark.parametrize("planner", ["cbs", "prioritized"])
@pytest.mark.parametrize("name", MAPS)
@pytest.mark.parametrize("seed", range(5))
def test_every_order_delivered_without_collision(name, planner, seed):
    grid = load(name)
    sim = Simulation(grid, robots=min(10, len(grid.homes)), orders=25, planner=planner, seed=seed)
    while not sim.finished and sim.time < 3000:
        before = [r.cell for r in sim.robots]
        sim.step()
        after = [r.cell for r in sim.robots]
        # Checked here from raw positions, without using the planner's own code.
        assert len(set(after)) == len(after), "two robots share a cell"
        moves = {(a, b) for a, b in zip(before, after) if a != b}
        assert not any((b, a) in moves for a, b in moves), "two robots swapped places"
        assert all(a == b or b in grid.neighbours[a] for a, b in zip(before, after))
    assert sim.finished and len(sim.delivered) == 25


def test_independent_planning_does_collide():
    sim = Simulation(load("small"), robots=6, orders=25, planner="independent", seed=1)
    while not sim.finished:
        sim.step()
    assert sim.collisions > 0


def test_head_on_robots_in_a_corridor():
    grid = Grid(["H.....D", "###.###"])  # corridor with a single passing bay
    requests = [Request((0, 0), [(6, 0)]), Request((6, 0), [(0, 0)])]
    assert find_conflicts(plan_independent(grid, requests, 15), 15)
    paths = plan_cbs(grid, requests, 15, max_nodes=5000)
    assert paths and not find_conflicts(paths, 15)
    assert (6, 0) in paths[0] and (0, 0) in paths[1]
    # The first robot in a priority order never waits, so no order works here.
    assert plan_prioritized(grid, requests, 15) is None


@pytest.mark.parametrize("seed", [1, 5, 16, 22, 26])
def test_single_problem_is_solved(seed):
    grid = load("depot")
    problem = Problem(grid, 10, seed)
    assert not colliding_pairs(problem.paths, problem.horizon)
    for path, start, goal in zip(problem.paths, problem.starts, problem.goals):
        assert path[0] == start and path[-1] == goal
        assert all(a == b or b in grid.neighbours[a] for a, b in zip(path, path[1:]))
    if problem.history:
        assert problem.history[-1][2] == problem.paths


def joint_optimum(grid, starts, goals, horizon):
    """Brute force over both robots together: the true minimum total cost."""
    start = (tuple(starts), (False, False), 0)
    frontier, best = [(0, start)], {start: 0}
    while frontier:
        g, state = heapq.heappop(frontier)
        cells, done, t = state
        if g > best[state]:
            continue
        if t >= horizon:
            if all(done):
                return g
            continue
        for a, b in product(*[[c] + grid.neighbours[c] for c in cells]):
            if a == b or (a == cells[1] and b == cells[0]):
                continue
            new, g2 = [], g
            for i, c in enumerate((a, b)):
                g2 += 0 if done[i] and c == cells[i] else 1
                new.append(done[i] or c == goals[i])
            s = ((a, b), tuple(new), t + 1)
            if g2 < best.get(s, 1e9):
                best[s] = g2
                heapq.heappush(frontier, (g2, s))
    return None


def path_cost(path, goal, horizon):
    cost, done = 0, False
    for t in range(horizon):
        a, b = path[min(t, len(path) - 1)], path[min(t + 1, len(path) - 1)]
        cost += 0 if done and a == b else 1
        done = done or b == goal
    return cost


def test_cbs_matches_brute_force_optimum():
    grid = Grid(["D..#", ".#..", "...H"])
    cells, rng, horizon = sorted(grid.neighbours), random.Random(0), 12
    for _ in range(25):
        starts, goals = rng.sample(cells, 2), rng.sample(cells, 2)
        best = joint_optimum(grid, starts, goals, horizon)
        paths = plan_cbs(grid, [Request(s, [g]) for s, g in zip(starts, goals)], horizon, 5000)
        assert paths is not None and best is not None
        assert sum(path_cost(p, g, horizon) for p, g in zip(paths, goals)) == best


def test_auction_urgent_first_and_nearest_wins():
    grid = Grid(["H.....D", ".#...#."])
    robots = [Robot(0, (0, 0), (0, 0)), Robot(1, (4, 0), (4, 0))]
    low = Order(0, (1, 1), (0, 1), (6, 0), False, 0)
    urgent = Order(1, (5, 1), (4, 1), (6, 0), True, 0)
    awards = run_auction(grid, robots, [low, urgent])
    assert [(r.id, o.id) for r, o, _ in awards] == [(1, 1), (0, 0)]


def test_same_seed_same_run():
    runs = []
    for _ in range(2):
        sim = Simulation(load("warehouse"), seed=7)
        while not sim.finished:
            sim.step()
        runs.append((sim.time, sim.distance, sim.log))
    assert runs[0] == runs[1]


def run_safely(sim, action=lambda sim: None):
    """Run to the end, checking raw positions and calling `action` before each step."""
    while not sim.finished and sim.time < 3000:
        action(sim)
        before = {r.id: r.cell for r in sim.robots}
        sim.step()
        after = {r.id: r.cell for r in sim.robots}
        assert len(set(after.values())) == len(after), "two robots share a cell"
        moves = {(before[i], after[i]) for i in after if before[i] != after[i]}
        assert not any((b, a) in moves for a, b in moves), "two robots swapped places"
        assert all(b in sim.grid.neighbours[a] for a, b in moves)
        for robot in sim.robots:  # nobody collects a box that has not arrived
            assert not (robot.committed and robot.order.created > sim.time)
    assert sim.finished
    assert sorted(o.id for o, _ in sim.delivered) == list(range(sim.next_id))


@pytest.mark.parametrize("planner", ["cbs", "prioritized"])
@pytest.mark.parametrize("name", MAPS)
@pytest.mark.parametrize("seed", range(3))
def test_offline_run_follows_one_timetable(name, planner, seed):
    grid = load(name)
    sim = Simulation(grid, min(8, len(grid.homes)), 25, planner, seed, arrival="offline")
    run_safely(sim)
    assert len(sim.plan_times) == 1, "nothing unexpected happened, so one plan is enough"


def test_same_orders_online_and_offline():
    seen = []
    for arrival in ("online", "offline"):
        sim = Simulation(load("small"), 6, 25, seed=3, arrival=arrival)
        run_safely(sim)
        seen.append(sorted((o.id, o.shelf, o.access, o.dock, o.urgent, o.created) for o, _ in sim.delivered))
    assert seen[0] == seen[1]


def test_online_does_not_know_future_orders():
    sim = Simulation(load("small"), 4, 25, seed=3)
    while not sim.finished:
        assert all(o.created <= sim.time for o in sim.orders_open)
        sim.step()


def test_knowing_the_orders_helps():
    def average(arrival):
        total = 0
        for seed in range(10):
            sim = Simulation(load("small"), 6, 30, seed=seed, arrival=arrival)
            while not sim.finished:
                sim.step()
            total += sum(done - o.created for o, done in sim.delivered)
        return total
    assert average("offline") < average("online")


@pytest.mark.parametrize("arrival", ["online", "offline"])
@pytest.mark.parametrize("name", ["warehouse", "small"])
@pytest.mark.parametrize("seed", range(3))
def test_robots_and_orders_can_change_while_running(name, arrival, seed):
    rng = random.Random(seed)

    def meddle(sim):
        if sim.time > 60 or rng.random() > 0.15:
            return
        choice = rng.randrange(4)
        if choice == 0:
            sim.add_robot()
        elif choice == 1:
            sim.remove_robot()
        elif choice == 2:
            sim.new_order(urgent=rng.random() < 0.5)
        elif sim.orders_open:
            sim.make_urgent(rng.choice(sim.orders_open))

    run_safely(Simulation(load(name), 5, 20, seed=seed, arrival=arrival), meddle)


@pytest.mark.parametrize("arrival", ["online", "offline"])
def test_fleet_size_limits(arrival):
    sim = Simulation(load("small"), 7, 10, arrival=arrival)
    assert sim.add_robot() and sim.add_robot() is None  # 8 parking spots
    for _ in range(7):
        assert sim.remove_robot()
    assert sim.remove_robot() is None  # one always stays
    run_safely(sim)
    assert len([r for r in sim.robots if not r.leaving]) == 1


def test_urgent_order_takes_over_a_robot():
    grid = Grid(["H........D", ".#.....#.."])
    sim = Simulation(grid, robots=1, orders=0)
    ordinary = sim.new_order((7, 1), urgent=False)
    sim.step()
    assert sim.robots[0].order is ordinary
    urgent = sim.new_order((1, 1), urgent=True)
    sim.step()
    assert sim.robots[0].order is urgent and sim.waiting == [ordinary]
    run_safely(sim)
    assert [o for o, _ in sim.delivered] == [urgent, ordinary]


@pytest.mark.parametrize("arrival", ["online", "offline"])
def test_urgent_orders_are_faster(arrival):
    waits = {True: [], False: []}
    for seed in range(8):
        sim = Simulation(load("small"), 5, 30, seed=seed, arrival=arrival)
        while not sim.finished:
            sim.step()
        for order, done in sim.delivered:
            waits[order.urgent].append(done - order.created)
    assert sum(waits[True]) / len(waits[True]) < 0.7 * sum(waits[False]) / len(waits[False])


def test_planning_in_small_pieces_gives_the_same_run():
    whole, pieces = (Simulation(load("small"), 6, 20, seed=2, arrival="offline") for _ in range(2))
    rounds = 0
    while not pieces.finished:
        while not pieces.prepare(seconds=0):
            rounds += 1
        pieces.step()
        whole.step()
        assert [r.cell for r in whole.robots] == [r.cell for r in pieces.robots]
    assert rounds > 10
