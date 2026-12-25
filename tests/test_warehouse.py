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
    low = Order(0, (1, 1), (0, 1), (6, 0), 0.1, 0)
    urgent = Order(1, (5, 1), (4, 1), (6, 0), 0.9, 0)
    awards = run_auction(grid, robots, [low, urgent], now=0)
    assert [(r.id, o.id) for r, o, _ in awards] == [(1, 1), (0, 0)]


def test_same_seed_same_run():
    runs = []
    for _ in range(2):
        sim = Simulation(load("warehouse"), seed=7)
        while not sim.finished:
            sim.step()
        runs.append((sim.time, sim.distance, sim.log))
    assert runs[0] == runs[1]
