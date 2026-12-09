import json
from pathlib import Path
import gymnasium as gym
import numpy as np

CFG = json.loads(Path(__file__).with_name("config.json").read_text())
SCENES = ("uniform", "commute", "surge")


def demand(scene, seed, cfg=CFG):
    rng = np.random.default_rng(seed)
    n, horizon = cfg["calls"], cfg["arrival_ticks"]
    ticks = rng.integers(horizon, size=n)
    if scene == "surge":
        start = rng.integers(horizon - 8)
        ticks[:2*n//3] = start + rng.integers(8, size=2*n//3)
    rows = []
    for pid, tick in enumerate(sorted(ticks)):
        src = int(rng.integers(5))
        dst = (src + int(rng.integers(1, 5))) % 5
        if scene == "commute" and rng.random() < .8:
            src, dst = 0, int(rng.integers(1, 5))
        rows.append((pid, int(tick)*cfg["dt"], src, dst))
    return rows


class Elevator(gym.Env):
    def __init__(self, weight=0, cfg=None, training=False):
        self.cfg = dict(CFG if cfg is None else cfg)
        self.weight, self.training = weight, training
        self.action_space = gym.spaces.MultiDiscrete([6, 6])
        self.observation_space = gym.spaces.Box(0, 1, (42,), np.float32)
        dt = self.cfg["dt"]
        assert all(self.cfg[k] >= dt and self.cfg[k] % dt == 0 for k in ("travel", "doors"))

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options is not None and "rows" in options:
            self.rows = options["rows"]
        else:
            self.rows = demand(self.np_random.choice(SCENES), self.np_random.integers(2**31), self.cfg)
        self.t = self.cursor = self.distance = 0
        self.floor = self.cfg["initial"][:]
        self.target = self.floor[:]
        self.direction = [0, 0]
        self.busy = [0, 0]
        self.next_floor = self.floor[:]
        self.riders = [[], []]
        self.queue, self.board, self.drop, self.car = [], {}, {}, {}
        self.arrive()
        return self.obs(), {}

    def arrive(self):
        while self.cursor < len(self.rows) and self.rows[self.cursor][1] == self.t:
            self.queue.append(self.cursor)
            self.cursor += 1

    def obs(self):
        x = []
        cap = self.cfg["capacity"]
        for i in range(2):
            dests = {self.rows[p][3] for p in self.riders[i]}
            x.extend([self.floor[i]/4, (1+self.direction[i])/2, len(self.riders[i])/cap,
                      self.target[i]/4, self.busy[i]/max(self.cfg["travel"], self.cfg["doors"]),
                      float(self.floor[i] != self.next_floor[i])])
            x.extend(float(f in dests) for f in range(5))
        counts, ages = [0]*10, [0]*10
        for p in self.queue:
            _, call, src, dst = self.rows[p]
            k = 2*src + int(dst > src)
            counts[k] += 1
            ages[k] = max(ages[k], self.t-call)
        for k in range(10):
            x.extend([min(1, counts[k]/self.cfg["calls"]), min(1, ages[k]/(self.cfg["dt"]*self.cfg["limit_ticks"]))])
        return np.array(x, np.float32)

    def step(self, action):
        dt, cap = self.cfg["dt"], self.cfg["capacity"]
        for i, act in enumerate(action):
            if act < 5:
                self.target[i] = int(act)
            if self.busy[i]:
                continue
            f, riders = self.floor[i], self.riders[i]
            if riders:
                dests = {self.rows[p][3] for p in riders}
                self.target[i] = min(dests, key=lambda d: (abs(d-f), d))
            goal = self.target[i]
            self.direction[i] = int(goal > f) - int(goal < f)
            if f != goal:
                self.next_floor[i] = f + self.direction[i]
                self.busy[i] = self.cfg["travel"]
            else:
                leaving = [p for p in riders if self.rows[p][3] == f]
                for p in leaving:
                    riders.remove(p)
                    self.drop[p] = self.t
                entering = [p for p in self.queue if self.rows[p][2] == f][:cap-len(riders)]
                for p in entering:
                    self.queue.remove(p)
                    riders.append(p)
                    self.board[p], self.car[p] = self.t, i
                if leaving or entering:
                    self.busy[i] = self.cfg["doors"]
        excess = sum(max(0, min(dt, self.t+dt-self.rows[p][1]-self.cfg["threshold"])) for p in self.queue)
        reward = -len(self.queue)*dt - self.weight*excess
        for i in range(2):
            self.busy[i] = max(0, self.busy[i]-dt)
            if not self.busy[i]:
                self.distance += abs(self.next_floor[i]-self.floor[i])
                self.floor[i] = self.next_floor[i]
        self.t += dt
        self.arrive()
        done = len(self.drop) == len(self.rows)
        # Fixed training horizon pairs the same successive demand records across rewards.
        if self.training:
            done = False
        limit = 96 if self.training else self.cfg["limit_ticks"]
        return self.obs(), reward, done, self.t >= limit*dt and not done, {}


def nearest(e):
    action = [5, 5]
    free = [i for i in range(2) if not e.riders[i]]
    pending = list(dict.fromkeys(e.rows[p][2] for p in e.queue))
    # Retain distinct existing pickup assignments before dispatching idle cars.
    for i in free[:]:
        if e.target[i] in pending:
            pending.remove(e.target[i])
            free.remove(i)
    for f in pending:
        if free:
            i = min(free, key=lambda j: (abs(e.floor[j]-f), j))
            action[i] = f
            free.remove(i)
    for i in free:
        action[i] = e.floor[i]
    return action


def metrics(e):
    waits = np.array([e.board.get(p, e.t)-row[1] for p, row in enumerate(e.rows) if row[1] <= e.t])
    gini = np.abs(waits[:, None]-waits).sum()/(2*len(waits)*waits.sum()) if waits.sum() else 0
    return dict(mean=waits.mean() if waits.size else 0, p95=np.percentile(waits,95) if waits.size else 0,
                maximum=waits.max() if waits.size else 0, gini=gini, distance=e.distance,
                long=int((waits>e.cfg["threshold"]).sum()), done=len(e.drop), total=len(e.rows),
                unboarded=len(e.queue), onboard=sum(map(len,e.riders)), censored_wait=sum(e.t-e.rows[p][1] for p in e.queue),
                cut=int(len(e.drop)!=len(e.rows)))
