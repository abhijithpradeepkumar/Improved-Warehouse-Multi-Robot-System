"""Task allocation with the Contract Net Protocol: announce, bid, award.

run_auction    online:  only the orders that have arrived, one per free robot
plan_auction   offline: the whole order list, giving every robot a queue of jobs
"""
HANDLING_STEPS = 2   # steps a robot stands still to load or unload
URGENT_WEIGHT = 5    # offline: a step of delay on an urgent order counts this much
URGENT_BONUS = 100   # online: an urgent order goes ahead of orders up to 100 steps older


def announcement_order(orders):
    """Urgent orders first, but ordinary ones move up as they wait."""
    return sorted(orders, key=lambda o: (o.created - URGENT_BONUS * o.urgent, o.id))


def run_auction(grid, free_robots, orders):
    """Every free robot bids its driving distance to the shelf; the lowest bid wins.
    Returns [(robot, order, bid)] and leaves the inputs unchanged."""
    awards, free = [], list(free_robots)
    for order in announcement_order(orders):
        if not free:
            break
        dist = grid.distances(order.access)
        winner = min(free, key=lambda r: (dist[r.cell], r.id))
        awards.append((winner, order, dist[winner.cell]))
        free.remove(winner)
    return awards


def queue_cost(grid, start, queue):
    """Total delay of a queue of jobs (urgent ones weigh more), ignoring traffic.
    `start` is (cell, time) where the robot becomes free."""
    cell, now = start
    cost = 0
    for order in queue:
        now = max(now + grid.distances(order.access)[cell], order.created)
        now += grid.distances(order.dock)[order.access] + 2 * (HANDLING_STEPS - 1)
        cell = order.dock
        cost += (now - order.created) * (URGENT_WEIGHT if order.urgent else 1)
    return cost


def plan_auction(grid, starts, orders, rounds=5):
    """Every robot bids the extra delay of fitting the order into its queue; the
    lowest bid wins. Then each order is offered again, as long as that helps.

    starts is one (cell, time) per robot. Returns one list of orders per robot."""
    queues = [[] for _ in starts]
    costs = [0] * len(starts)

    def award(order):
        bids = []
        for i, queue in enumerate(queues):
            for place in range(len(queue) + 1):
                cost = queue_cost(grid, starts[i], queue[:place] + [order] + queue[place:])
                bids.append((cost - costs[i], i, place))
        _, winner, place = min(bids)
        queues[winner].insert(place, order)
        costs[winner] = queue_cost(grid, starts[winner], queues[winner])

    for order in announcement_order(orders):
        award(order)
    for _ in range(rounds):
        before = sum(costs)
        for order in announcement_order(orders):
            owner = next(i for i, queue in enumerate(queues) if order in queue)
            queues[owner].remove(order)
            costs[owner] = queue_cost(grid, starts[owner], queues[owner])
            award(order)
        if sum(costs) >= before:
            break
    return queues
