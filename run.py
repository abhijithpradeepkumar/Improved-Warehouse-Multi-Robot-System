"""See what Multi-Agent Path Finding (MAPF) does.

  python run.py             the MAPF demo: plan alone, resolve conflicts, drive
  python run.py warehouse   robots that keep fetching and delivering orders
  python run.py compare     the warehouse without and with MAPF, side by side
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from warehouse.grid import Grid
from warehouse.problem import Problem
from warehouse.simulation import Simulation

ROOT = Path(__file__).resolve().parent
MAX_STEPS = 5000
DEFAULTS = {"demo": ("depot", 10, 26), "warehouse": ("warehouse", 8, 1), "compare": ("small", 6, 1)}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", nargs="?", choices=list(DEFAULTS), default="demo")
    p.add_argument("--robots", type=int, help="number of robots")
    p.add_argument("--map", help="depot, warehouse, small, original, or your own map file")
    p.add_argument("--seed", type=int, help="same seed, same run")
    p.add_argument("--orders", type=int, default=30, help="orders to deliver (warehouse, compare)")
    p.add_argument("--planner", choices=["cbs", "prioritized", "independent"], default="cbs",
                   help="planner for the warehouse mode")
    p.add_argument("--headless", action="store_true", help="no window, only print the results")
    p.add_argument("--save", metavar="FILE", help="save a .gif recording, or a .png picture (demo only)")
    p.add_argument("--start", type=int, default=0, help="first step to record (warehouse, compare)")
    p.add_argument("--steps", type=int, default=60, help="steps to record (warehouse, compare)")
    args = p.parse_args()
    name, robots, seed = DEFAULTS[args.mode]
    args.map = args.map or name
    args.robots = robots if args.robots is None else args.robots
    args.seed = seed if args.seed is None else args.seed
    return args


def load_map(name):
    path = Path(name)
    if not path.is_file():
        path = ROOT / "maps" / f"{name}.txt"
    if not path.is_file():
        raise ValueError(f"Map not found: {name}")
    return Grid.load(path)


def print_stats(stats):
    print()
    for name, value in stats.items():
        if isinstance(value, dict):
            value = ", ".join(f"{k} x{v}" for k, v in value.items())
        print(f"  {name:<30} {value}")


# --- what each mode shows ---------------------------------------------------
class DemoScene:
    size = (1600, 1000)
    keys = "N: new problem   R: replay"

    def __init__(self, args, make_painter):
        self.args, self.make_painter = args, make_painter
        self.load(args.seed)

    def load(self, seed):
        from warehouse.demo_view import DemoView
        self.problem = Problem(load_map(self.args.map), self.args.robots, seed)
        self.view, self.now = DemoView(self.problem, self.make_painter), 0.0

    def advance(self, seconds):
        self.now = min(self.now + seconds, self.view.duration)

    def draw(self):
        self.view.draw(self.now)

    def key(self, key):
        if key == "r":
            self.now = 0.0
        elif key == "n":
            self.load(self.problem.seed + 1)

    def click(self, pixel):
        pass

    def stats(self):
        return [self.problem.stats()]


class WarehouseScene:
    GAP, STEPS_PER_SECOND = 14, 4
    keys = "N: new order   P: routes"

    def __init__(self, args, make_painter):
        from warehouse.renderer import Renderer
        compare = args.mode == "compare"
        planners = ["independent", "cbs"] if compare else [args.planner]
        self.sims = [Simulation(load_map(args.map), args.robots, args.orders, p, args.seed)
                     for p in planners]
        self.views, left = [], 0
        for sim, title in zip(self.sims, ("WITHOUT MAPF", "WITH MAPF") if compare else (None,)):
            view = Renderer(sim, lambda size: make_painter(size, left), not compare, title)
            self.views.append(view)
            left += view.size[0] + self.GAP
        self.size = (left - self.GAP, max(v.size[1] for v in self.views))
        self.progress = 1.0

    @property
    def finished(self):
        return all(s.finished for s in self.sims)

    def step(self):
        for sim in self.sims:
            sim.step()

    def advance(self, seconds):
        self.progress += seconds * self.STEPS_PER_SECOND
        if self.progress >= 1:
            self.progress %= 1
            self.step()

    def draw(self):
        for view in self.views:
            view.draw(self.progress)

    def key(self, key):
        if key == "p":
            for view in self.views:
                view.show_paths = not view.show_paths
        elif key == "n":
            for sim in self.sims:
                sim.new_order()

    def click(self, pixel):
        cell = self.views[0].cell_at(pixel) if len(self.views) == 1 else None
        if cell:
            self.sims[0].new_order(cell)

    def stats(self):
        return [s.stats() for s in self.sims]


def make_scene(args, make_painter):
    return (DemoScene if args.mode == "demo" else WarehouseScene)(args, make_painter)


# --- window, recording, plain results ---------------------------------------
def run_window(args):
    try:
        import tkinter as tk
    except ImportError:
        raise ValueError("Python's tkinter is missing. On Ubuntu or Debian, run: "
                         "sudo apt install python3-tk")
    from warehouse.window_painter import WindowPainter
    if sys.platform == "win32":  # sharp drawing on high-resolution screens
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    canvas = tk.Canvas(root, highlightthickness=0, background="#0a0e15")
    canvas.pack()
    # The size is only known once the map is loaded, so measure on a hidden scene first.
    size = make_scene(args, lambda size, left=0: WindowPainter(canvas, size, 1, left)).size
    canvas.delete("all")
    scale = min(1.25, 0.85 * root.winfo_screenwidth() / size[0],
                0.8 * root.winfo_screenheight() / size[1])
    scene = make_scene(args, lambda size, left=0: WindowPainter(canvas, size, scale, left))
    canvas.config(width=round(size[0] * scale), height=round(size[1] * scale))
    root.resizable(False, False)
    root.title(f"MAPF simulator   Space: pause   Up/Down: speed   {scene.keys}   Esc: quit")
    state = {"speed": 1.0, "paused": False, "last": time.perf_counter()}

    def on_key(event):
        key = event.keysym.lower()
        if key in ("escape", "q"):
            root.destroy()
        elif key == "space":
            state["paused"] = not state["paused"]
        elif key == "up":
            state["speed"] = min(state["speed"] * 1.5, 8)
        elif key == "down":
            state["speed"] = max(state["speed"] / 1.5, 0.2)
        else:
            if key == "n" and args.mode == "demo":
                canvas.delete("all")  # the new problem draws its own background
            scene.key(key)

    def tick():
        now = time.perf_counter()
        elapsed, state["last"] = min(now - state["last"], 0.1), now
        if not state["paused"]:
            scene.advance(elapsed * state["speed"])
        scene.draw()
        root.after(16, tick)

    root.bind("<Key>", on_key)
    canvas.bind("<Button-1>", lambda e: scene.click((e.x / scale, e.y / scale)))
    root.lift()
    root.focus_force()
    tick()
    root.mainloop()
    return scene.stats()


def save(args):
    try:
        import pygame
        from PIL import Image
        from warehouse.image_painter import ImagePainter
    except ImportError as error:
        raise ValueError("Recording needs two extra libraries: python -m pip install -r "
                         f"requirements.txt\n({error})")
    from warehouse.theme import gif_palette
    target = Path(args.save)
    if target.suffix.lower() not in (".gif", ".png") or target.suffix.lower() == ".png" and args.mode != "demo":
        raise ValueError("--save needs a .gif file (or .png in demo mode)")
    scale = 1.2 if args.mode == "demo" and target.suffix.lower() == ".gif" else 2
    painters = []

    def make_painter(size, left=0):
        painters.append((left, ImagePainter(size, scale)))
        return painters[-1][1]

    scene = make_scene(args, make_painter)

    def grab(width, draw=scene.draw):
        draw()
        frame = pygame.Surface([round(v * scale) for v in scene.size])
        frame.fill((10, 14, 21))
        for left, painter in painters:
            frame.blit(painter.surface, (round(left * scale), 0))
        image = Image.frombytes("RGB", frame.get_size(), pygame.image.tobytes(frame, "RGB"))
        return image.resize((width, round(width * scene.size[1] / scene.size[0])), Image.LANCZOS)

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix.lower() == ".png":  # the finished plan, ready for a portfolio
        grab(1600, scene.view.poster).save(target)
        print(f"Saved {target}")
        return

    frame_ms, images = 80, []
    width = min(960, scene.size[0])
    if args.mode == "demo":
        while scene.now < scene.view.duration:
            images.append(grab(width))
            scene.advance(frame_ms / 1000)
    else:
        for step in range(args.start + args.steps):
            if scene.finished:
                break
            scene.step()
            if step >= args.start:
                for i in range(1, 5):
                    scene.progress = i / 4
                    images.append(grab(width))
    if not images:
        raise ValueError("Nothing to record: the simulation ended before --start")
    # One fixed palette keeps the colours exact and the file small.
    palette, colours = Image.new("P", (1, 1)), gif_palette()
    palette.putpalette([v for c in colours + [colours[0]] * (256 - len(colours)) for v in c])
    images = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in images]
    images[0].save(target, save_all=True, append_images=images[1:], duration=frame_ms, loop=0)
    print(f"Saved {target} ({len(images)} frames)")


def run_headless(args):
    if args.mode == "demo":
        return [Problem(load_map(args.map), args.robots, args.seed).stats()]
    planners = ["independent", "cbs"] if args.mode == "compare" else [args.planner]
    results = []
    for planner in planners:
        sim = Simulation(load_map(args.map), args.robots, args.orders, planner, args.seed)
        while not sim.finished and sim.time < MAX_STEPS:
            sim.step()
        results.append(sim.stats())
    return results


def main():
    args = parse_args()
    try:
        if args.save:
            return save(args)
        for stats in run_headless(args) if args.headless else run_window(args):
            print_stats(stats)
    except ValueError as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
