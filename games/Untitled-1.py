"""Cat agent server for ember-and-cat.html (standard library only).

Run:   python cat_agent.py            (listens on http://localhost:8000/act)
Then in the game choose "My model (HTTP)" and enter http://localhost:8000/act

The game POSTs an observation as JSON and expects back:
  {"left":0|1, "right":0|1, "jump":0|1, "queue":[[left,right,jump], ...]}
`queue` is optional: one entry per upcoming frame, so Cat keeps moving smoothly
between requests.

Two ways to play:
  1. Planner (default): simulates the game's physics and searches for a path to
     Cat's door. It works on any level that uses the same tile letters.
  2. Your own model: write model_decide() below and set USE_MODEL = True.
"""
import heapq, json, math
from http.server import BaseHTTPRequestHandler, HTTPServer

USE_MODEL = False
T, W, H = 32, 24, 28
SPEED, GRAV, JUMP, MAXF = 3.2, 0.5, -10, 12
SKIP = 3          # frames each search action is held
MAX_NODES = 20000
QUEUE_FRAMES = 2000   # send the whole plan; the game only asks again when it runs out


# ---------------------------------------------------------------- your model
def model_decide(obs):
    """Replace this with your trained Cat model.
    obs['cat'], obs['player'] : x, y, w, h, vx, vy, onGround
    obs['catDoor'], obs['plate'] : {c, r} tile coordinates
    obs['grid'] : list of strings, tile size obs['tile']
    obs['gateOpen'] : bool
    Return (left, right, jump) as 0/1 values, or a list of such tuples (one per frame)."""
    raise NotImplementedError("Load your model and return an action here")


# ------------------------------------------------------------ physics copy
class World:
    def __init__(self, obs):
        self.g, self.open = obs["grid"], obs["gateOpen"]
        self.R, self.C = len(self.g), len(self.g[0])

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


def deadly(w, s):  # Cat is the water character: lava and goo kill it
    c, r = cell(s[0], s[1] + H - 3)
    return w.tile(c, r) in ("L", "G")


# ------------------------------------------------------------------ planner
# Step 1: a coarse tile-level graph (walk, fall, jump) tells the search which
# way is "closer" in real route terms, so it doesn't get stuck under the door.
# Step 2: A* over the exact game physics finds the frame-by-frame inputs.
def standing(w, c, r):
    return w.tile(c, r) not in ("#", "L", "G") and not w.solid(c, r) and w.solid(c, r + 1)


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


def plan(obs):
    w = World(obs)
    cat, door = obs["cat"], obs["catDoor"]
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


def decide(obs):
    if USE_MODEL:
        out = model_decide(obs)
        frames = out if isinstance(out, list) else [out]
    else:
        frames = to_frames(plan(obs)) or [(0, 0, 0)]
    f = frames[0]
    return {"left": f[0], "right": f[1], "jump": f[2], "queue": [list(a) for a in frames]}


# --------------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        obs = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps(decide(obs)).encode()
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("Cat agent listening on http://localhost:8000/act")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()