"""Compare the planners on identical orders. Run `python benchmark.py`."""
import argparse
from pathlib import Path

from warehouse.grid import Grid
from warehouse.simulation import Simulation

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--map", default="warehouse", choices=["warehouse", "small", "original", "depot"])
parser.add_argument("--robots", type=int, nargs="+", default=[4, 8, 12])
parser.add_argument("--seeds", type=int, default=20)
args = parser.parse_args()

grid = Grid.load(Path(__file__).resolve().parent / "maps" / f"{args.map}.txt")
print("| Robots | Planner | Runs finished | Collisions per run | Steps to finish | Planning time |")
print("|---:|---|---:|---:|---:|---:|")
for robots in args.robots:
    for planner in ("independent", "prioritized", "cbs"):
        sims = []
        for seed in range(1, args.seeds + 1):
            sim = Simulation(grid, robots, 30, planner, seed)
            while not sim.finished and sim.time < 3000:
                sim.step()
            sims.append(sim)
        done = sum(s.finished for s in sims)
        times = [t for s in sims for t in s.plan_times]
        print(f"| {robots} | {planner} | {done}/{len(sims)} "
              f"| {sum(s.collisions for s in sims) / len(sims):.1f} "
              f"| {sum(s.time for s in sims) / len(sims):.0f} "
              f"| {1000 * sum(times) / len(times):.1f} ms |")
