import argparse
import gzip
import json
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from stable_baselines3 import PPO
from sim import CFG, SCENES, Elevator, demand, nearest, metrics
from train import SharedMLP

KEYS = list("mean p95 maximum gini distance long done total unboarded onboard censored_wait cut".split())


def inputs(split):
    n = CFG["validation_records" if split=="validation" else "evaluation_records"]
    records = []
    for j, scene in enumerate(SCENES):
        for i in range(n):
            seed = (100000 if split=="validation" else 200000)+1000*j+i
            records.append(dict(scene=scene,record=seed,rows=demand(scene,seed)))
    return records


def replay(records, model, weight, seed, path):
    envs = [Elevator(weight) for _ in records]
    obs = [e.reset(options=r)[0] for e,r in zip(envs,records)]
    rngs = [np.random.default_rng(r["record"]+700000) for r in records]
    traces = [[] for _ in records]
    active = list(range(len(envs)))
    while active:
        if model:
            with torch.no_grad():
                dist = model.policy.get_distribution(torch.as_tensor(np.stack([obs[i] for i in active])))
                probs = [d.probs.numpy() for d in dist.distribution]
        next_active = []
        for k,i in enumerate(active):
            e = envs[i]
            a = [int(np.searchsorted(np.cumsum(p[k])[:-1],rngs[i].random())) for p in probs] if model else nearest(e)
            obs[i],_,done,cut,_ = e.step(a)
            if path:
                traces[i].append([*e.floor,*e.target,*a,*map(len,e.riders),len(e.queue)])
            if not (done or cut):
                next_active.append(i)
        active = next_active
    result = []
    for i,(e,r) in enumerate(zip(envs,records)):
        row = dict(scene=r["scene"],record=r["record"],policy=f"L{weight}" if model else "Near",seed=seed,**metrics(e))
        result.append(row)
        if path:
            trace = dict(record=r["record"], frames=traces[i],board=e.board,drop=e.drop,car=e.car,end=e.t)
            path.write(json.dumps(trace,separators=(",",":"))+"\n")
    return result


def evaluate(split):
    out = Path("results")/split
    out.mkdir(parents=True,exist_ok=True)
    records = inputs(split)
    (out/"calls.json").write_text(json.dumps(records),encoding="utf8")
    result = []
    for w,s in [(-1,0)]+[(w,s) for w in CFG["lambdas"] for s in CFG["seeds"]]:
        model = PPO.load(f"runs/lambda{w}_seed{s}/ppo",device="cpu") if w>=0 else None
        if split=="test":
            with gzip.open(out/f"events_{w}_{s}.jsonl.gz","wt",encoding="utf8") as log:
                result.extend(replay(records,model,max(w,0),s,log))
        else:
            result.extend(replay(records,model,max(w,0),s,None))
    df = pd.DataFrame(result)
    df.to_csv(out/"episodes.csv",index=False)
    df.groupby(["scene","policy","seed"])[KEYS].agg(["mean","std"]).to_csv(out/"per_seed.csv")
    paired = df.groupby(["scene","record","policy"])[KEYS].mean().reset_index()
    paired.groupby(["scene","policy"])[KEYS].agg(["mean","std"]).to_csv(out/"summary.csv")
    if split=="validation":
        scores = df[df.policy.isin(["L1","L3"])].groupby("policy")[["unboarded","p95"]].mean().sort_values(["unboarded","p95"])
        choice = dict(rule=CFG["selection"],scores=scores.to_dict("index"),policy=scores.index[0])
        (out/"selection.json").write_text(json.dumps(choice,indent=2))
    else:
        choice = json.loads(Path("results/validation/selection.json").read_text())["policy"]
        deltas = []
        for a,b in [(choice,"L0"),("L0","Near"),(choice,"Near")]:
            index = ["scene","record"]
            diff = paired[paired.policy==a].set_index(index)[KEYS]-paired[paired.policy==b].set_index(index)[KEYS]
            deltas.append(diff.assign(comparison=a+"-"+b).reset_index())
        delta = pd.concat(deltas)
        delta.to_csv(out/"paired.csv",index=False)
        delta.groupby(["scene","comparison"])[KEYS].agg(["mean","std"]).to_csv(out/"paired_summary.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split",choices=["validation","test"])
    split = parser.parse_args().split
    if split=="test" and not Path("results/validation/selection.json").exists():
        parser.error("Run validation before test")
    torch.set_num_threads(1)
    evaluate(split)
