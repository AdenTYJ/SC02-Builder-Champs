"""Mochi's legs for Ember & Cat: simulates the game's physics and searches
for a route (A*), then returns the button presses frame by frame.

Adapted from games/Untitled-1.py (the original cat_agent.py). Gemini picks the
goal (go to the door, follow you, or wait); this works out how to get there.
"""
import heapq
import math

T, W, H = 32, 24, 28
SPEED, GRAV, JUMP, MAXF = 3.2, 0.5, -10, 12
SKIP = 3  # frames each search action is held
MAX_NODES = 20000
QUEUE_FRAMES = 2000  # send the whole plan; the game only asks again when it runs out


# ------------------------------------------------------------ physics copy
class World:
    def __init__(self, obs):
        self.g, self.open = obs["grid"], obs["gateOpen"]
        self.R, self.C = len(self.g), len(self.g[0])
        # tiles that kill the character being planned for: Cat (water) dies in lava, Ember (fire) in water
        self.hazards = tuple(obs.get("hazards") or ("L", "G"))

    def tile(self, c, r):
        if r < 0 or c < 0 or r >= self.R or c >= self.C:
            return "#"
        return self.g[r][c]

    def solid(self, c, r):
        t = self.tile(c, r)
        return t == "#" or (t == "D" and not self.open)


def resolve(w, x, y, vx, vy, axis):
    on, vy0 = False, vy
    for r in range(math.floor(y / T), math.floor((y + H - 1) / T) + 1):
        for c in range(math.floor(x / T), math.floor((x + W - 1) / T) + 1):
            if w.solid(c, r):
                if axis == "x":
                    if vx > 0: x = c * T - W
                    elif vx < 0: x = (c + 1) * T
                elif vy0 > 0:
                    y, vy, on = r * T - H, 0, True
                else:
                    y, vy = (r + 1) * T, 0
    return x, y, vy, on


def step(w, s, dx, jump):
    x, y, vy, on = s
    vx = dx * SPEED
    if jump and on:
        vy, on = JUMP, False
    vy = min(vy + GRAV, MAXF)
    x += vx
    x, _, _, _ = resolve(w, x, y, vx, vy, "x")
    y += vy
    return resolve(w, x, y, vx, vy, "y")


def cell(x, y):
    return math.floor((x + W / 2) / T), math.floor(y / T)


def deadly(w, s):
    c, r = cell(s[0], s[1] + H - 3)
    return w.tile(c, r) in w.hazards


# ------------------------------------------------------------------ planner
# Step 1: a coarse tile-level graph (walk, fall, jump) tells the search which
# way is "closer" in real route terms, so it doesn't get stuck under the door.
# Step 2: A* over the exact game physics finds the frame-by-frame inputs.
def standing(w, c, r):
    return w.tile(c, r) != "#" and w.tile(c, r) not in w.hazards and not w.solid(c, r) and w.solid(c, r + 1)


def land(w, c, r):
    """First standing cell at or below (c, r) in this column, or None."""
    while r < w.R - 1 and not w.solid(c, r):
        if standing(w, c, r):
            return (c, r)
        r += 1
    return None


def edges(w, c, r):
    out = set()
    for dc in (-1, 1):
        n = c + dc
        if not w.solid(n, r):
            t = land(w, n, r)
            if t:
                out.add(t)
    for dc in range(-4, 5):
        for dr in range(-5, 3):
            if abs(dc) > (4 if dr <= 0 else 3):
                continue
            n = (c + dc, r - dr)
            if standing(w, *n):
                out.add(n)
    return out


def route_dist(w, goals):
    cells = [(c, r) for r in range(w.R) for c in range(w.C) if standing(w, c, r)]
    rev = {}
    for u in cells:
        for v in edges(w, *u):
            rev.setdefault(v, []).append(u)
    dist, frontier = {g: 0 for g in goals}, list(goals)
    while frontier:
        nxt = []
        for v in frontier:
            for u in rev.get(v, ()):
                if u not in dist:
                    dist[u] = dist[v] + 1
                    nxt.append(u)
        frontier = nxt
    return dist


def forward_reach(w, start):
    seen, frontier = {start}, [start]
    while frontier:
        nxt = []
        for u in frontier:
            for v in edges(w, *u):
                if v not in seen:
                    seen.add(v)
                    nxt.append(v)
        frontier = nxt
    return seen


def plan(obs, target=None):
    """Frame-by-frame route for Cat to `target` ({c, r}, default: Cat's door)."""
    w = World(obs)
    cat, door = obs["cat"], target or obs["catDoor"]
    start = (cat["x"], cat["y"], cat["vy"], cat["onGround"])
    goal = (door["c"], door["r"])
    sc = land(w, *cell(start[0], start[1] + H - 1))
    dist = route_dist(w, [goal])
    if sc is not None and sc not in dist:
        # Door not reachable right now (for example a closed gate): wait at the closest reachable spot.
        reach = forward_reach(w, sc)
        goal = min(reach, key=lambda p: abs(p[0] - door["c"]) + abs(p[1] - door["r"]))
        dist = route_dist(w, [goal])
    memo = {}

    def h(s):
        c, r = cell(s[0], s[1] + H - 1)
        k = (c, r)
        if k not in memo:
            t = land(w, c, r)
            memo[k] = dist.get(t, 99) if t else 99
        return memo[k] * 10

    at_goal = lambda s: cell(s[0], s[1] + H / 2) == goal
    key = lambda s: (round(s[0] / 2), round(s[1] / 2), round(s[2]), s[3])
    tie = 0
    heap = [(h(start), 0, tie, start, [])]
    seen = {key(start)}
    best = (h(start), [])
    nodes = 0
    while heap and nodes < MAX_NODES:
        _, g, _, s, path = heapq.heappop(heap)
        nodes += 1
        if h(s) < best[0] or (h(s) == best[0] and len(path) < len(best[1])):
            best = (h(s), path)
        if at_goal(s):
            return path
        for dx in (1, -1, 0):
            for jump in ((0, 1) if s[3] else (0,)):
                n, ok = s, True
                for i in range(SKIP):
                    n = step(w, n, dx, jump and i == 0)
                    if deadly(w, n):
                        ok = False
                        break
                if not ok or key(n) in seen:
                    continue
                seen.add(key(n))
                tie += 1
                heapq.heappush(heap, (g + SKIP + h(n), g + SKIP, tie, n, path + [(dx, jump)]))
    return best[1]  # closest approach if no full route was found


def to_frames(path):
    frames = []
    for dx, jump in path:
        for i in range(SKIP):
            frames.append((int(dx < 0), int(dx > 0), int(bool(jump) and i == 0)))
    return frames[:QUEUE_FRAMES]


def gate_front(obs):
    """If the door is behind a closed gate, the spot just in front of the gate (so Mochi waits
    there, not in the other player's doorway). None when the way to the door is open."""
    if obs.get("gateOpen"):
        return None
    door, gate = obs["catDoor"], [(c, r) for r, row in enumerate(obs["grid"]) for c, t in enumerate(row) if t == "D"]
    if not gate:
        return None
    gc, rows = min(c for c, _ in gate), {r for _, r in gate}
    if door["c"] <= gc or door["r"] not in rows:
        return None
    spot = land(World(obs), gc - 1, max(rows))
    return {"c": spot[0], "r": spot[1]} if spot else None


def decide(obs, goal="door"):
    """Turn Mochi's chosen goal into button presses for the next frames.
    goal: "door" (go to Cat's door), "follow" (go to where you are), "wait" (stay),
    "plate" (stand on the gold plate to hold the gate open for you)."""
    cat = obs["cat"]
    on_plate = goal == "plate" and obs.get("plate") and \
        cell(cat["x"], cat["y"] + H - 1) == (obs["plate"]["c"], obs["plate"]["r"])
    if goal == "wait" or on_plate:
        frames = [(0, 0, 0)] * 90
    else:
        target = obs.get("plate") if goal == "plate" else gate_front(obs) if goal == "door" else None
        if goal == "follow" and obs.get("player"):
            p = obs["player"]
            w = World(obs)
            spot = land(w, *cell(p["x"], p["y"] + H - 1))
            target = {"c": spot[0], "r": spot[1]} if spot else None
        frames = to_frames(plan(obs, target)) or [(0, 0, 0)]
    # where Cat should be before each frame, so the game can spot drift and replan
    w, cat = World(obs), obs["cat"]
    st, track = (cat["x"], cat["y"], cat["vy"], cat["onGround"]), []
    for l, r, j in frames:
        track.append([round(st[0], 2), round(st[1], 2)])
        st = step(w, st, r - l, j)
    f = frames[0]
    return {"left": f[0], "right": f[1], "jump": f[2], "queue": [list(a) for a in frames], "track": track}
