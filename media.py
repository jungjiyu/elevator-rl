import gzip
import json
import subprocess
from pathlib import Path
from functools import lru_cache
import imageio_ffmpeg
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from sim import CFG

ROOT = Path("results/test")
OUT = Path("final")
NAMES = dict(uniform="균등",commute="출근형",surge="무작위 급증")
INK, BLUE, TEAL = "#18324b","#3169b1","#087a73"


@lru_cache(None)
def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/malgun"+("bd" if bold else "")+".ttf",size)


def read_trace(w, s, record):
    with gzip.open(ROOT/f"events_{w}_{s}.jsonl.gz","rt") as f:
        return next(r for r in map(json.loads,f) if r["record"]==record)


def choose():
    choice = json.loads(Path("results/validation/selection.json").read_text())["policy"]
    w = int(choice[1:])
    episodes = pd.read_csv(ROOT/"episodes.csv")
    seed = CFG["seeds"][0]
    by_record = episodes[episodes.seed==seed].pivot(index=["scene","record"], columns="policy",values="p95")
    delta = (by_record[choice]-by_record.L0)
    scene = delta.groupby(level="scene").mean().idxmin()
    subset = delta.loc[scene]
    record = int((subset-subset.mean()).abs().idxmin())
    rows = next(r["rows"] for r in json.loads((ROOT/"calls.json").read_text()) if r["record"]==record)
    traces = [read_trace(v,seed,record) for v in [0,w]]
    ids = set(traces[0]["board"]) & set(traces[1]["board"])
    pid = int(max(sorted(ids,key=int),key=lambda i: abs(traces[0]["board"][i]-traces[1]["board"][i])))
    return dict(record=record,scene=scene,seed=seed,weight=w,pid=pid,row=rows[pid],
                boards=[t["board"][str(pid)] for t in traces],drops=[t["drop"].get(str(pid)) for t in traces]), traces, rows


def render():
    OUT.mkdir(exist_ok=True)
    case,traces,rows = choose()
    pid,call,src,dst = case["row"]
    start = max(0,call-6)
    stop = max(case["boards"])+8
    case.update(start=start,stop=stop)
    (OUT/"demo.json").write_text(json.dumps(case,indent=2))
    fps = 12
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(),"-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
           "-s","1280x720","-r",str(fps),"-i","-","-c:v","libx264","-crf","19","-pix_fmt","yuv420p","-movflags","+faststart",str(OUT/"demo.mp4")]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for frame in range((stop-start)*3+fps):
            now = min(stop,start+frame/3)
            im = Image.new("RGB",(1280,720),"#f3f5f5")
            d = ImageDraw.Draw(im)
            def label(x,y,s,size=21,color=INK,b=False):
                d.text((x,y),s,font=font(size,b),fill=color)
            label(40,20,"같은 승객은 언제 탑승할까?",38,b=True)
            label(42,82,f"{NAMES[case['scene']]}  /  기록 {case['record']}   ·   학습 시드 {case['seed']}   ·   실제 시간의 4배속")
            label(1070,30,f"{now:05.1f} 초",32,TEAL,True)
            for side,tr in enumerate(traces):
                x = 32+side*625
                color = [BLUE,TEAL][side]
                d.rounded_rectangle((x,138,x+590,633),18,fill="white")
                label(x+24,153,["PPO A  ·  λ = 0",f"PPO B  ·  λ = {case['weight']}"][side],29,color,True)
                for f in range(5):
                    y = 465-f*54
                    label(x+26,y-12,f"{f+1}층",19)
                    d.line((x+84,y,x+550,y),fill="#dadfe1",width=2)
                    wait = sum(1 for p,t,origin,_ in rows if origin==f and t<=now<tr["board"].get(str(p),1e8))
                    label(x+450,y-25,f"대기 {wait}명",17)
                def pos(t,i):
                    tick = min(int(t//CFG["dt"]),len(tr["frames"])-1)
                    if t>=tr["end"]:
                        return tr["frames"][-1][i]
                    prev = tr["frames"][tick-1][i] if tick else CFG["initial"][i]
                    frac = (t%CFG["dt"])/CFG["dt"]
                    return prev+(tr["frames"][tick][i]-prev)*frac
                for i in range(2):
                    xx, yy = x+117+i*142,465-54*pos(now,i)
                    d.rounded_rectangle((xx,yy-20,xx+104,yy+17),7,fill=color)
                    label(xx+27,yy-16,f"{i+1}호",20,"white",True)
                board = case["boards"][side]
                drop = case["drops"][side]
                state = "호출 전" if now<call else "대기 중" if now<board else "하차 완료" if drop is not None and now>=drop else "탑승 중"
                label(x+25,519,f"승객 #{pid}    {src+1}층 → {dst+1}층    ·    {state}",24,color,True)
                stamp = f"{board}초" if now>=board else "—"
                label(x+25,570,f"호출 {call}초    /    탑승 {stamp}    /    대기 {max(0,min(int(now),board)-call)}초",22)
            label(42,660,"층 표시는 1–5층  ·  대기 인원은 해당 층의 양방향 합계  ·  차량 위치는 2초 간격 로그를 보간",19)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__=="__main__":
    render()
