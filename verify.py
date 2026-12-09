"""Independently reconcile final CSV metrics with passenger timestamps and car traces."""
import gzip
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sim import CFG

root=Path("results/test")
calls={r["record"]:r["rows"] for r in json.loads((root/"calls.json").read_text())}
episodes=pd.read_csv(root/"episodes.csv").set_index(["record","policy","seed"])
seen=set()
for file in root.glob("events_*.jsonl.gz"):
    _,w,s=file.name.split(".")[0].split("_")
    with gzip.open(file,"rt") as stream:
        for line in stream:
            log=json.loads(line)
            key=(log["record"],"Near" if w=="-1" else "L"+w,int(s))
            assert key not in seen
            seen.add(key)
            r=episodes.loc[key]
            rows=calls[key[0]]
            frames=np.array(log["frames"])
            positions=np.vstack([CFG["initial"],frames[:,:2]])
            steps=np.abs(np.diff(positions,axis=0))
            assert steps.max()<=1 and frames[:,6:8].max()<=CFG["capacity"]
            assert steps.sum()==r.distance and log["end"]==len(frames)*CFG["dt"]
            waits=[]
            uncensored=[]
            for pid,t,src,dst in rows:
                p=str(pid)
                b=log["board"].get(p,log["end"])
                waits.append(b-t)
                if p not in log["board"]:
                    uncensored.append(b-t)
                else:
                    car=log["car"][p]
                    assert t<=b and positions[b//CFG["dt"],car]==src
                    if p in log["drop"]:
                        end=log["drop"][p]
                        assert b<end and positions[end//CFG["dt"],car]==dst
            waits=np.sort(waits)
            n=len(waits)
            gini=np.dot(2*np.arange(1,n+1)-n-1,waits)/(n*waits.sum()) if waits.sum() else 0
            assert np.allclose([r["mean"],r.p95,r.maximum,r.gini,r.long],
                               [waits.mean(),np.percentile(waits,95),waits.max(),gini,(waits>CFG["threshold"]).sum()])
            assert (r.done,r.total,r.unboarded,r.censored_wait,r.onboard,r.cut)==(
                len(log["drop"]),len(rows),len(uncensored),sum(uncensored),len(log["board"])-len(log["drop"]),int(len(log["drop"])<n))
assert seen==set(episodes.index)
print(len(seen),"runs reconciled against passenger and movement logs")
