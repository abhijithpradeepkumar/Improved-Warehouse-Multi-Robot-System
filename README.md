# Improved Warehouse Multi-Robot System

How do many robots share one warehouse without crashing? This 2D simulator shows how **Multi-Agent Path Finding (MAPF)** solves that, step by step.

![Ten robots planned alone, their conflicts resolved, then driving together](docs/mapf_demo.gif)

**What you are watching:** ten robots must cross a 32×32 warehouse at the same time.

1. **Plan each robot alone.** Every robot takes its shortest route. Red circles mark where two robots would crash.
2. **Resolve the conflicts.** For each crash, one robot waits or takes a different route.
3. **Drive together.** Everyone reaches their goal and nobody crashes.

A numbered square is a robot at its start, the ring in the same colour is its goal, and the grey blocks are shelves.

## Run it

You only need [Python 3.10 or newer](https://www.python.org/downloads/). There is nothing else to install.

**1. Get the code**

```bash
git clone https://github.com/abhijithpradeepkumar/Improved-Warehouse-Multi-Robot-System.git
cd Improved-Warehouse-Multi-Robot-System
```

**2. Start the simulation**

```bash
python run.py
```

A window opens and plays the demo above. On some Mac and Linux systems the command is `python3` instead of `python`. On Ubuntu or Debian, first run `sudo apt install python3-tk`, which adds Python's window support.

No Git? Use the green **Code** button on this page, choose **Download ZIP**, and open a terminal in the extracted folder.

### Four things to see

| Command | What it shows |
|---|---|
| `python run.py` | The MAPF demo: plan alone, resolve conflicts, drive |
| `python run.py warehouse` | A working warehouse where new orders keep arriving |
| `python run.py compare` | The same warehouse without and with MAPF, side by side |
| `python run.py online-offline` | The same orders as a surprise and known in advance, side by side |

### Controls

The warehouse view has buttons for the main ones.

| Key or click | Action |
|---|---|
| `Space` | Pause or continue |
| `Up` / `Down` | Faster or slower |
| `+` / `-` | Add or remove a robot, while it runs |
| `N` | New problem (demo), or add an order |
| `U` | Add an urgent order |
| `O` | Switch between online and offline orders (warehouse, compare) |
| Click a shelf | Order a box from that shelf (warehouse) |
| Click a waiting box | Make that order urgent (warehouse) |
| `R` | Replay (demo) |
| `P` | Show or hide the routes (all but the demo) |
| `Esc` | Quit and print the results |

### Things to try

```bash
python run.py --robots 15                  # a harder MAPF problem
python run.py --seed 5                     # a different one
python run.py warehouse --robots 14        # a busier warehouse
python run.py warehouse --offline          # all orders known in advance
python run.py warehouse --urgent 0.5       # half of the orders are urgent
python run.py warehouse --rate 0.1         # orders arrive more slowly
python run.py warehouse --map original     # the 32x32 map from the first version
python run.py --headless                   # no window, just the results
```

To record a GIF or a picture, install the two libraries that need it, then use `--save`:

```bash
python -m pip install -r requirements.txt
python run.py --save my_run.gif
```

`python run.py --help` lists every option.

## What is MAPF?

**Multi-Agent Path Finding (MAPF)** is the problem of finding a route for every robot in a group so that each one reaches its goal and no two robots collide.

Finding a route for *one* robot is easy: a shortest-path algorithm such as A\* does it. With many robots, the shortest routes cross. Two things can go wrong:

![Vertex conflict, edge conflict, and a resolved conflict](docs/conflicts.svg)

So a MAPF planner has to decide not only **where** each robot goes, but **when** it is in each cell.

## Why is it needed?

Here are the same warehouse, the same robots and the same orders, planned in two ways. Red circles mark crashes.

![Left: robots planned separately collide. Right: MAPF avoids every collision](docs/comparison.gif)

On the left, each robot takes its own shortest route and ignores the others. On the right, MAPF plans them together.

Average of 20 runs with 30 orders each on the main map:

| Robots | Planning | Collisions per run | Steps to finish |
|---:|---|---:|---:|
| 4 | No coordination | 31.6 | 348 |
| 4 | **MAPF (CBS)** | **0** | 349 |
| 8 | No coordination | 82.7 | 184 |
| 8 | **MAPF (CBS)** | **0** | 187 |
| 12 | No coordination | 122.5 | 132 |
| 12 | **MAPF (CBS)** | **0** | 137 |

Collisions climb quickly as robots are added, and avoiding all of them costs only about 4% more time, even with 12 robots. In this simulation colliding robots pass through each other; real ones would be damaged or stuck, so the "no coordination" times are better than reality.

Run `python benchmark.py` to reproduce these numbers.

## MAPF in a working warehouse

Real warehouses never stop, so the planner has to keep going too. In this mode, orders keep arriving and robots bring boxes from the shelves to the docks.

![Eight robots fetching boxes and delivering them to docks](docs/warehouse.gif)

- **Numbered squares** are robots. One with a box inside is carrying an order.
- **Tan boxes** are orders waiting on a shelf. A coloured ring shows which robot is coming.
- **Orange boxes with a !** are urgent orders.
- **Empty box outlines** are orders that are known but have not arrived yet (offline only).
- **D1 to D4** are delivery docks, where boxes are dropped off.
- **Outlined squares on the right** are parking spots.

## Online and offline orders

A warehouse may learn about each order only when it comes in, or it may have the whole list beforehand. The simulator can do both, with the same orders at the same times:

![Left: orders are a surprise. Right: the whole list is known in advance](docs/online_offline.gif)

| | Online: orders are a surprise | Offline: orders are known in advance |
|---|---|---|
| **Auction (CNP)** | Each time a robot is free, it bids for the orders that have arrived | One auction before the start gives every robot a queue of jobs |
| **Routes (CBS)** | Planned a few steps ahead, again and again | The timetable for the whole run is worked out before anyone moves |
| **Before an order arrives** | Nobody knows about it | Its robot can already drive to the shelf and wait there |
| **Something unexpected** | Part of normal operation | The auction and the timetable are redone from that moment |

Average of 20 runs with 30 orders each on the main map. Order time is counted from an order's arrival to its delivery, in steps:

| Robots | Orders | Order time | Urgent orders | Ordinary orders | Steps to finish |
|---:|---|---:|---:|---:|---:|
| 4 | Online | 147.4 | 39.5 | 172.7 | 349 |
| 4 | **Offline** | **124.5** | 32.5 | 146.1 | 327 |
| 8 | Online | 73.8 | 36.6 | 82.6 | 187 |
| 8 | **Offline** | **67.5** | 30.2 | 76.3 | 176 |
| 12 | Online | 57.2 | 37.1 | 62.2 | 137 |
| 12 | **Offline** | **54.2** | 32.4 | 59.7 | 131 |

Knowing the orders helps most when robots are scarce. The price is planning time: with 12 robots, the timetable can take a few seconds, and every surprise means working it out again.

Run `python benchmark.py --online-offline` to reproduce these numbers.

### Urgent orders

About 1 in 5 orders is urgent, and you can make any waiting order urgent by clicking it.

- **Online:** urgent orders are announced first. If no robot is free, robots still on their way to an ordinary order bid too, and the winner gives its old order back. An ordinary order that has waited 100 steps longer goes ahead of an urgent one, so nothing waits forever.
- **Offline:** a step of delay on an urgent order counts five times as much in the bids, so it ends up early in a queue.

Priority decides who is served first. It does not give a robot right of way: CBS still picks the cheapest way to avoid a collision.

## How it works

```mermaid
flowchart LR
    A[Orders arrive] --> B[Auction<br/>who takes it?]
    B --> C[MAPF planner<br/>which way, and when?]
    C --> D[Robots drive<br/>up to 5 steps]
    D --> C
    D -->|robot is free again| B
```

This is the online loop. Offline, the same steps are rehearsed for the whole run before the start.

1. **Auction (Contract Net Protocol).** Urgent orders are announced first, then the oldest. Every free robot bids its driving distance to the shelf, and the lowest bid wins.
2. **Path planning (Conflict-Based Search, CBS).** Plan every robot alone. If two collide, try both options, "robot A gives way" and "robot B gives way", and keep the cheaper one. Repeat until no collision is left.
3. **Drive and replan.** Collisions are resolved for the next 10 steps. The fleet replans after 5 steps at most, or as soon as an order is assigned or delivered.

Each single route comes from A\* searching in space *and* time, so waiting is a valid move.

### Choosing a planner

| `--planner` | Idea | Good to know |
|---|---|---|
| `cbs` (default) | Resolve collisions one by one, cheapest fix first | Lowest total cost within the 10-step window, but slower with many robots |
| `prioritized` | Plan robots in order; later ones avoid earlier ones | Very fast, routes can be slightly longer |
| `independent` | No coordination | Collides; only for comparison |

If CBS takes too long on a crowded step, the simulator uses prioritized planning for that step. If that fails too, the robots wait for a moment, which is always safe. The results list how often each was used.

### Limits

The offline timetable is good but not the best possible one: the auction ignores traffic, and CBS resolves collisions 10 steps at a time along the timetable.

Robots move one cell per step and turn instantly, and every robot follows its plan perfectly. Real robots would also need handling for delays and for acceleration.

## Make your own map

Maps are text files. Draw one, then run `python run.py warehouse --map my_map.txt --robots 2`.

```text
..........H
D.####.##.H
..####.##..
D..........
```

`.` floor, `#` shelf, `D` delivery dock, `H` robot parking spot. You need at least one parking spot per robot.

## Project structure

```text
run.py                    start here: window, recording, results
benchmark.py              compares the planners, and online with offline
maps/                     depot (demo), warehouse, small, original
warehouse/
  grid.py                 loads a map and measures distances
  planners.py             space-time A*, CBS, prioritized planning
  problem.py              one MAPF problem, solved with CBS (demo)
  auction.py              decides which robot takes which order
  simulation.py           orders, robots and time, online and offline
  demo_view.py            draws the demo
  renderer.py             draws the warehouse
  window_painter.py       draws in the live window (tkinter)
  image_painter.py        draws recordings (pygame)
  painter.py, theme.py    shared shapes and colours
tests/                    run with: pip install pytest, then python -m pytest
```

## What changed from the first version

The first version had the auction, CBS and the 32x32 map, but no way to see the robots. This version keeps those ideas and adds:

- the live 2D simulation, with a step-by-step MAPF demo, recording and a side-by-side comparison
- a complete job for each robot: fetch, load, deliver, unload, take the next order
- one command to start with nothing to install, instead of several scripts with paths fixed to one computer
- a working prioritized planner (the old one stopped with an error)
- goals that are always reachable (about 1 in 5 used to land inside an obstacle)
- online and offline orders, each with its own way of using the auction and CBS
- urgent orders, and robots that can be added or removed while it runs
- automated tests, including a check of CBS against a brute-force search

## References

- G. Sharon, R. Stern, A. Felner, N. Sturtevant, *Conflict-based search for optimal multi-agent pathfinding*, Artificial Intelligence, 2015
- J. Li et al., *Lifelong Multi-Agent Path Finding in Large-Scale Warehouses*, AAAI, 2021 (plan in windows, replan often)
- R. G. Smith, *The Contract Net Protocol*, IEEE Transactions on Computers, 1980
- [atb033/multi_agent_path_planning](https://github.com/atb033/multi_agent_path_planning), an open-source collection with a similar CBS implementation

The lettering in recordings is [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono), under the SIL Open Font License (see `warehouse/fonts/OFL.txt`).
