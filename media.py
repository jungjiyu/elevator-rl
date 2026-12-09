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


PAPER, WALL, SHAFT = "#FFFFFF", "#203247", "#E4EAF4"
HOT, RIM, CROWD = "#145BEE", "#103984", "#596C77"
FPS = 24
# Slow down near the two boarding events. Both buildings use exactly the same clock.
SEGMENTS = [(30, 36, 3), (36, 42, 1), (42, 60, 3), (60, 66, 1), (66, 70, 2)]
DURATION = sum((end-start)/speed for start,end,speed in SEGMENTS)+1


def video_time(t):
    elapsed = 0
    for start,end,speed in SEGMENTS:
        if t <= end:
            return elapsed+(t-start)/speed
        elapsed += (end-start)/speed
    return elapsed


def clock_time(seconds):
    for start,end,speed in SEGMENTS:
        duration = (end-start)/speed
        if seconds < duration:
            return start+seconds*speed
        seconds -= duration
    return SEGMENTS[-1][1]


def person(d, x, feet, scale, featured):
    def bounds(left, top, right, bottom):
        return (x+left*scale, feet+top*scale, x+right*scale, feet+bottom*scale)
    fill = HOT if featured else CROWD
    if featured:
        # A bright halo keeps the same passenger visible in a queue and behind a cabin frame.
        d.ellipse(bounds(-18,-46,18,-10),fill="#C8E0FF",outline=RIM,width=2)
    d.ellipse(bounds(-6,-39,6,-27),fill=fill)
    d.rounded_rectangle(bounds(-9,-26,9,-10),radius=4*scale,fill=fill)
    for dx in (-6,2):
        d.rounded_rectangle(bounds(dx,-14,dx+4,0),radius=2*scale,fill=fill)


def floor_y(f):
    return 591-91*f


def car_position(trace,t,car):
    if t>=trace["end"]:
        return trace["frames"][-1][car]
    tick=int(t//CFG["dt"])
    prev=trace["frames"][tick-1][car] if tick else CFG["initial"][car]
    return prev+(trace["frames"][tick][car]-prev)*(t/CFG["dt"]-tick)


def building(d,x,trace,rows,case,t):
    def label(xy,txt,size,fill=WALL,bold=False,anchor="la"):
        d.text(xy,txt,font=font(size,bold),fill=fill,anchor=anchor)
    shafts = [x+136,x+452]
    left,right=x+46,x+543
    d.rectangle((left,145,right,598),fill="#FFFFFF",outline=WALL,width=4)
    for cx in shafts:
        d.rectangle((cx-55,148,cx+55,593),fill=SHAFT)
        d.line((cx,148,cx,591),fill="#A1B0B5",width=2)
    for f in range(5):
        y=floor_y(f)
        label((x+30,y-25),f"{f+1}",28,WALL,True,"mm")
        for start,end in [(left,shafts[0]-55),(shafts[0]+55,shafts[1]-55),(shafts[1]+55,right)]:
            d.rectangle((start,y,end,y+5),fill=WALL)
    car_y = [floor_y(car_position(trace,t,i)) for i in (0,1)]
    for i,(cx,y) in enumerate(zip(shafts,car_y)):
        d.rounded_rectangle((cx-51,y-71,cx+51,y),radius=6,fill=WALL)
        d.rectangle((cx-44,y-53,cx+44,y-5),fill="#F6FAFA")
        label((cx,y-63),f"{i+1}호",14,"white",True,"mm")
    # Each person walks into the cabin during its logged two-second door dwell.
    people=[]
    for pid,call,src,dst in rows:
        p=str(pid)
        board=trace["board"].get(p,1e8)
        drop=trace["drop"].get(p,1e8)
        if t<call or t>=drop+1.4:
            continue
        featured=pid==case["pid"]
        waiting=[r[0] for r in rows if r[2]==src and r[1]<=min(t,board-.001)<trace["board"].get(str(r[0]),1e8)]
        if pid in waiting:
            rank=waiting.index(pid)
        else:
            rank=0
        columns=(215,241,264,313,336,360)
        lobby_x=x+287 if featured else x+columns[rank%len(columns)]
        back_row=0 if featured else rank//len(columns)
        size=1.17 if featured else .76
        if t<board:
            xx,yy=lobby_x,floor_y(src)-2-18*back_row
        else:
            car=trace["car"][p]
            occupants=sorted(int(q) for q,b in trace["board"].items()
                             if trace["car"][q]==car and b<=min(t,drop-.001)<trace["drop"].get(q,1e8))
            slot=occupants.index(pid) if pid in occupants else 0
            cabin_x=shafts[car]+(slot-1)*24
            xx,yy=cabin_x,car_y[car]-5
            if t < board+1.0:
                u=t-board
                xx=lobby_x+(cabin_x-lobby_x)*u
            if t>=drop:
                u=(t-drop)/1.4
                xx=cabin_x+(x+295-cabin_x)*u
                yy=floor_y(dst)-4
        people.append((featured,xx,yy,size))
    for featured,xx,yy,size in sorted(people):
        person(d,xx,yy,size,featured)


def still(case,traces,rows,t):
    im=Image.new("RGB",(1280,720),PAPER)
    d=ImageDraw.Draw(im)
    d.line((56,125,1224,125),fill="#B5C4DF",width=2)
    d.text((62,23),"PPO A",font=font(40,True),fill="#405880")
    d.text((67,81),"기본 대기 비용",font=font(23),fill=CROWD)
    d.text((1213,23),"PPO B",font=font(40,True),fill="#2B50D9",anchor="ra")
    d.text((1210,81),"장시간 대기 비용 추가",font=font(23),fill=CROWD,anchor="ra")
    d.text((640,49),f"{int(t):02d}초",font=font(60,True),fill=WALL,anchor="mm")
    d.text((640,100),"공통 시계",font=font(18),fill=CROWD,anchor="mm")
    d.line((640,146,640,656),fill="#CBD3D4",width=2)
    for side,trace in enumerate(traces):
        x=41+side*625
        building(d,x,trace,rows,case,t)
        call=case["row"][1]
        board=case["boards"][side]
        wait=max(0,min(int(t),board)-call)
        d.text((x+48,612),f"대기  {wait}초",font=font(34,True),fill=WALL)
        stamps=f"호출 {call}초" if t>=call else "호출 전"
        if t>=board:
            stamps+=f"   탑승 {board}초"
        d.text((x+540,628),stamps,font=font(20),fill=CROWD,anchor="ra")
    d.text((89,687),"●  4층에서 3층으로 가는 승객",font=font(18,True),fill=RIM,anchor="lm")
    d.text((1206,687),f"기록 {case['record']}  ·  학습 시드 {case['seed']}",font=font(15),fill=CROWD,anchor="rm")
    return im


def render():
    OUT.mkdir(exist_ok=True)
    case,traces,rows=choose()
    assert case["boards"]==[62,38] and case["row"][1]==36
    case.update(start=30,stop=70)
    (OUT/"demo.json").write_text(json.dumps(case,indent=2))
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),"-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
         "-s","1280x720","-r",str(FPS),"-i","-","-c:v","libx264","-crf","17","-pix_fmt","yuv420p",
         "-movflags","+faststart",str(OUT/"demo.mp4")]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for frame in range(int(FPS*DURATION)):
            proc.stdin.write(still(case,traces,rows,clock_time(frame/FPS)).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__=="__main__":
    render()
