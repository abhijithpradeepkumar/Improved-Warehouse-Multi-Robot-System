"""Multi-Agent Path Finding (MAPF).

Three planners share one low-level search (space-time A*):

  cbs          Conflict-Based Search: plan everyone alone, find a collision,
               branch on who has to give way, repeat.
  prioritized  Plan robots one by one; later robots avoid earlier ones.
  independent  No coordination at all. Only here to show why MAPF is needed.

Collisions are resolved for the next `window` steps. The simulator replans before
that window runs out, so every step a robot actually executes has been checked.
"""
import heapq
import random
from dataclasses import dataclass, field
from itertools import combinations, count


@dataclass
class Request:
    """One robot's planning problem: visit `goals` in order, starting from `start`.
    Repeating a goal makes the robot stay there for a step (loading/unloading).
    With `stay`, the robot must also end up on its last goal."""
    start: tuple
    goals: list = field(default_factory=list)
    stay: bool = False


def _remaining_costs(grid, goals):
    """remaining[k] = cost to finish once goal k has been reached."""
    remaining = [0] * len(goals)
    for k in range(len(goals) - 2, -1, -1):
        step = max(1, grid.distances(goals[k + 1])[goals[k]])
        remaining[k] = step + remaining[k + 1]
    return remaining


def space_time_astar(grid, request, vertex=frozenset(), edge=frozenset(), window=0):
    """Cheapest path that respects the constraints, or None.

    vertex holds (cell, t); edge holds (from_cell, to_cell, t) for a move made
    between t and t+1. A state is (cell, t, number of goals already reached).
    Returns (path, cost), where path[t] is the cell occupied at time t.
    """
    goals = request.goals
    remaining = _remaining_costs(grid, goals)

    def heuristic(cell, k):
        if k == len(goals):
            return grid.distances(goals[-1])[cell] if request.stay else 0
        return max(1, grid.distances(goals[k])[cell]) + remaining[k]

    start = (request.start, 0, 0)
    tie = count()
    frontier = [(heuristic(request.start, 0), 0, next(tie), 0, start)]
    parent, best = {start: None}, {start: 0}
    while frontier:
        _, _, _, g, state = heapq.heappop(frontier)
        if g > best[state]:
            continue
        cell, t, k = state
        if t >= window:  # nothing left to avoid: finish on the shortest route
            path = []
            while state is not None:
                path.append(state[0])
                state = parent[state]
            path.reverse()
            left = goals[-1:] if request.stay and k == len(goals) and cell != goals[-1] else goals[k:]
            tail = _shortest_route(grid, cell, left)
            return path + tail, g + len(tail)
        for nxt in [cell] + grid.neighbours[cell]:
            if (nxt, t + 1) in vertex or (cell, nxt, t) in edge:
                continue
            k2 = k + 1 if k < len(goals) and nxt == goals[k] else k
            # A robot with nothing left to do waits for free but pays to move.
            away = request.stay and cell != goals[-1]
            g2 = g + (1 if k < len(goals) or nxt != cell or away else 0)
            new = (nxt, t + 1, k2)
            if g2 < best.get(new, float("inf")):
                best[new], parent[new] = g2, state
                heapq.heappush(frontier, (g2 + heuristic(nxt, k2), -(t + 1), next(tie), g2, new))
    return None


def _shortest_route(grid, cell, goals):
    route = []
    for goal in goals:
        dist = grid.distances(goal)
        if cell == goal:
            route.append(cell)
        while cell != goal:
            cell = min(grid.neighbours[cell], key=lambda c: dist[c])
            route.append(cell)
    return route


def at(path, t):
    return path[t] if t < len(path) else path[-1]


def find_conflicts(paths, window):
    """All collisions in the first `window` steps, earliest first.

    ("vertex", i, j, cell, t)      both robots are in `cell` at time t
    ("edge", i, j, a, b, t)        i goes a->b while j goes b->a, from t to t+1
    """
    found = []
    for t in range(window):
        for i, j in combinations(range(len(paths)), 2):
            a, b = at(paths[i], t), at(paths[i], t + 1)
            c, d = at(paths[j], t), at(paths[j], t + 1)
            if b == d:
                found.append(("vertex", i, j, b, t + 1))
            elif a == d and b == c:
                found.append(("edge", i, j, a, b, t))
    return found


def plan_independent(grid, requests, window):
    return [space_time_astar(grid, r)[0] for r in requests]


def cbs_search(grid, requests, window, max_nodes=400):
    """Conflict-Based Search.

    Returns (paths, history), or None if `max_nodes` is not enough. history lists
    the decisions that led to the result: (conflict, robot that gives way, new paths).
    """
    tie = count()
    plans = [space_time_astar(grid, r, window=window) for r in requests]
    paths = [p for p, _ in plans]
    costs = [c for _, c in plans]
    conflicts = find_conflicts(paths, window)
    no_constraints = [(frozenset(), frozenset())] * len(requests)
    tree = [(sum(costs), len(conflicts), next(tie), paths, costs, no_constraints, conflicts, ())]
    for _ in range(max_nodes):
        if not tree:
            return None
        _, _, _, paths, costs, constraints, conflicts, history = heapq.heappop(tree)
        if not conflicts:
            return paths, history
        kind, i, j, *where = conflicts[0]
        if kind == "vertex":
            cell, t = where
            options = [(i, (cell, t)), (j, (cell, t))]
        else:
            a, b, t = where
            options = [(i, (a, b, t)), (j, (b, a, t))]
        for robot, ban in options:  # one branch per robot that could give way
            vertex, edge = constraints[robot]
            if kind == "vertex":
                vertex = vertex | {ban}
            else:
                edge = edge | {ban}
            result = space_time_astar(grid, requests[robot], vertex, edge, window)
            if result is None:
                continue
            new_paths, new_costs, new_cons = list(paths), list(costs), list(constraints)
            new_paths[robot], new_costs[robot] = result
            new_cons[robot] = (vertex, edge)
            left = find_conflicts(new_paths, window)
            decision = (conflicts[0], robot, new_paths)
            heapq.heappush(tree, (sum(new_costs), len(left), next(tie), new_paths, new_costs,
                                  new_cons, left, history + (decision,)))
    return None


def plan_cbs(grid, requests, window, max_nodes=400):
    result = cbs_search(grid, requests, window, max_nodes)
    return result[0] if result else None


def plan_prioritized(grid, requests, window, attempts=30, seed=0):
    """Plan one robot at a time. If one gets boxed in, move it to the front and
    retry. Returns None if no order works."""
    rng = random.Random(seed)
    order = list(range(len(requests)))
    for attempt in range(attempts):
        vertex, edge, paths = set(), set(), {}
        for robot in order:
            result = space_time_astar(grid, requests[robot], vertex, edge, window)
            if result is None:
                break
            path = paths[robot] = result[0]
            for t in range(window):
                vertex.add((at(path, t + 1), t + 1))
                edge.add((at(path, t + 1), at(path, t), t))  # no swapping places
        else:
            return [paths[i] for i in range(len(requests))]
        order.remove(robot)
        if attempt % 5 == 4:
            rng.shuffle(order)
        order.insert(0, robot)
    return None


def plan(name, grid, requests, window):
    """Run a planner. Returns (paths, name of the planner that produced them)."""
    if name == "independent":
        return plan_independent(grid, requests, window), name
    if name == "cbs":
        paths = plan_cbs(grid, requests, window)
        if paths:
            return paths, "cbs"
    paths = plan_prioritized(grid, requests, window)
    if paths:
        return paths, "prioritized"
    # Standing still is always collision-free, so it is the safe last resort.
    return [[r.start] for r in requests], "wait"
