"""Compare the planners, or online with offline orders, on identical orders.

  python benchmark.py                     the planners
  python benchmark.py --online-offline    orders as a surprise and known in advance
"""
import argparse
from pathlib import Path

from warehouse.grid import Grid
from warehouse.simulation import Simulation

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--map", default="warehouse", choices=["warehouse", "small", "original", "depot"])
parser.add_argument("--robots", type=int, nargs="+", default=[4, 8, 12])
parser.add_argument("--seeds", type=int, default=20)
parser.add_argument("--online-offline", action="store_true")
args = parser.parse_args()

grid = Grid.load(Path(__file__).resolve().parent / "maps" / f"{args.map}.txt")


def run(robots, planner="cbs", arrival="online"):
    sims = []
    for seed in range(1, args.seeds + 1):
        sim = Simulation(grid, robots, 30, planner, seed, arrival=arrival)
        while not sim.finished and sim.time < 3000:
            sim.step()
        sims.append(sim)
    return sims


def order_time(sims, urgent):
    waits = [done - o.created for s in sims for o, done in s.delivered if o.urgent in urgent]
    return f"{sum(waits) / len(waits):.1f}" if waits else "-"


def steps(sims):
    return f"{sum(s.time for s in sims) / len(sims):.0f}"


if args.online_offline:
    print("| Robots | Orders are known | Average order time | Urgent orders | Ordinary orders | Steps to finish |")
    print("|---:|---|---:|---:|---:|---:|")
    for robots in args.robots:
        for arrival in ("online", "offline"):
            sims = run(robots, arrival=arrival)
            print(f"| {robots} | {arrival} | {order_time(sims, (True, False))} | {order_time(sims, (True,))} "
                  f"| {order_time(sims, (False,))} | {steps(sims)} |")
else:
    print("| Robots | Planner | Runs finished | Collisions per run | Steps to finish | Planning time |")
    print("|---:|---|---:|---:|---:|---:|")
    for robots in args.robots:
        for planner in ("independent", "prioritized", "cbs"):
            sims = run(robots, planner)
            times = [t for s in sims for t in s.plan_times]
            print(f"| {robots} | {planner} | {sum(s.finished for s in sims)}/{len(sims)} "
                  f"| {sum(s.collisions for s in sims) / len(sims):.1f} | {steps(sims)} "
                  f"| {1000 * sum(times) / len(times):.1f} ms |")
