"""Task allocation with the Contract Net Protocol (a simple auction).

1. Announce the most urgent waiting order.
2. Every free robot bids its walking distance to the shelf.
3. The lowest bid wins; repeat until robots or orders run out.
"""


def run_auction(grid, free_robots, orders, now):
    """Return [(robot, order, bid)] and leave the inputs unchanged."""
    awards, free = [], list(free_robots)
    # Waiting raises an order's urgency, so low-priority orders are not starved.
    queue = sorted(orders, key=lambda o: (-(o.priority + 0.01 * (now - o.created)), o.id))
    for order in queue:
        if not free:
            break
        dist = grid.distances(order.access)
        winner = min(free, key=lambda r: (dist[r.cell], r.id))
        awards.append((winner, order, dist[winner.cell]))
        free.remove(winner)
    return awards
