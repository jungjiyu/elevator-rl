"""Generate an offline HTML presentation and print it to PDF with Chromium."""
from deck import screen_copy as copy
import argparse
import base64
import html
import json
import re
from io import BytesIO
from pathlib import Path

import pandas as pd
import pymupdf
from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent
OUT = BASE / "final"
RESULTS = BASE / "results/test"
FONT = BASE / "deck/fonts"
BLUE, INK, MID, GRID = "#2454dc", "#15223b", "#516077", "#d8e1ed"
COLORS = ["#a2afbf", "#7896d5", BLUE]
SCENES = {"uniform":"균등", "commute":"출근형", "surge":"무작위 급증"}
POLICIES = {"Near":copy.NEAREST, "L0":"PPO A", "L3":"PPO B"}


def screen_lines(value):
    return "<br>".join(html.escape(line) for line in value.splitlines())


def encoded(raw):
    return base64.b64encode(raw).decode("ascii")


def svg(w,h,content,description):
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(description)}">{content}</svg>'


def line(x,y,a,b,color=GRID,width=1,dashed=False):
    dash=' stroke-dasharray="6 6"' if dashed else ''
    return f'<line x1="{x}" y1="{y}" x2="{a}" y2="{b}" stroke="{color}" stroke-width="{width}"{dash}/>'


def rect(x,y,w,h,color,r=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>'


def circle(x,y,r,color):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>'


def text(x,y,label,size=22,color=INK,weight=540,align="start"):
    return f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" style="fill:{color};font-weight:{weight}">{html.escape(str(label))}</text>'


def person(x,base,height=47,color=BLUE):
    return (f'<g transform="translate({x} {base}) scale({height/47})">'
            +circle(0,-39,6,color)+rect(-8,-30,16,20,color,5)
            +rect(-7,-15,5.5,15,color,2)+rect(1.5,-15,5.5,15,color,2)+'</g>')


def cover_art():
    g=''
    for x in (52,237):
        g+=rect(x,0,137,720,"#1c48c9")+line(x+68,0,x+68,720,"#789afb",2)
    for floor,y in zip(range(5,0,-1),(99,226,353,480,607)):
        g+=line(0,y,440,y,"#7599ff",1)
        g+=text(418,y-11,f"{floor}F",17,"#c8d9ff",560,"end")
    for x,y in [(64,113),(250,494)]:
        g+=rect(x,y,112,113,"#d7e4ff",8)+rect(x+7,y+9,98,96,"#5b83ed",4)
        g+=line(x+56,y+11,x+56,y+102,"#d7e4ff",2)
        g+=rect(x+38,y-13,36,6,"#c7dbff",3)
    return svg(440,720,g,"두 개의 승강로와 서로 다른 층에 있는 객실")


def elevation(floors,people):
    w,h=580,432
    g=rect(61,21,488,386,"#ffffff",8)
    for x in (105,422):
        g+=rect(x,22,88,384,"#e3ebf8")+line(x+44,22,x+44,405,"#9fb2d1",2)
    for f in range(5):
        y=405-f*77
        g+=text(43,y-16,f"{f+1}F",20,MID,630,"end")
        for a,b in [(61,105),(193,422),(510,549)]:
            g+=line(a,y,b,y,"#8fa0ba",2)
    for x in (61,549):
        g+=line(x,20,x,405,"#8fa0ba",2)
    g+=line(61,20,549,20,"#8fa0ba",2)
    for i,f in enumerate(floors):
        x=(110,427)[i]; y=405-f*77
        g+=rect(x,y-63,78,63,"#314867",5)+rect(x+5,y-45,68,39,"#f7faff",2)
        g+=text(x+39,y-49,f"{i+1}호",13,"#fff",630,"middle")
    for f,n in people.items():
        for j in range(n):
            g+=person(308+(j-(n-1)/2)*34,403-f*77)
    return svg(w,h,g,"5층 건물의 대기 승객과 두 객실 위치")


def reward():
    g=''
    px=lambda t:87+t*37
    py=lambda v:337-v*4.1
    for t in [0,12,24]:
        g+=text(px(t),380,f"{t}초",25,MID,580,"middle")
    for v in [0,24,60]:
        g+=line(87,py(v),1002,py(v))+text(64,py(v)+7,str(v),20,MID,530,"end")
    g+=line(px(12),49,px(12),338,"#a2afc4",2,True)
    g+=line(px(0),py(0),px(24),py(24),"#8294af",6)
    g+=line(px(12),py(12),px(24),py(60),BLUE,7)
    for t,v,c in [(12,12,BLUE),(24,24,"#8294af"),(24,60,BLUE)]:
        g+=circle(px(t),py(v),7,c)
    g+=text(1010,py(60)+8,"B   60",26,BLUE,720)+text(1010,py(24)+8,"A   24",26,MID,700)
    g+=text(525,70,"12초 초과 시 B의 초당 비용은 A의 4배",31,BLUE,700)
    return svg(1136,396,g,"12초까지 같은 누적 비용, 24초에 A 24와 B 60")


def demand_plots(records):
    chunks=[]
    for scene,explanation in zip(SCENES,copy.SCENARIO_LABELS):
        rows=next(r["rows"] for r in records if r["scene"]==scene)
        g=''; used={}
        for f in range(5):
            y=195-f*36
            g+=line(38,y,292,y)+text(25,y+5,f+1,15,MID,560,"end")
        for _,t,f,_ in rows:
            offset=used.get((t,f),0)
            used[t,f]=offset+1
            g+=circle(38+254*t/118,195-f*36-9*offset,4.6,BLUE)
        g+=text(38,225,"0초",16,MID)+text(292,225,"118초",16,MID,540,"end")
        chunks.append(f'<article><h3>{SCENES[scene]}</h3><p>{explanation}</p>{svg(310,238,g,explanation)}</article>')
    return '<div class="scenarios">'+''.join(chunks)+'</div>'


def results_chart(means):
    g=''; baseline=348; scale=3.08
    for t in (0,25,50,75,100):
        y=baseline-scale*t
        g+=line(70,y,1110,y)+text(53,y+7,t,20,MID,550,"end")
    for j,sc in enumerate(SCENES):
        cx=247+343*j
        for i,(policy,col) in enumerate(zip(POLICIES,COLORS)):
            value=means.loc[(sc,policy),"p95"]
            x=cx-102+i*69; height=value*scale
            g+=rect(x,baseline-height,61,height,col,3)
            g+=text(x+30,baseline-height-11,f"{value:.1f}",24,BLUE if i==2 else INK,720,"middle")
        g+=text(cx,395,SCENES[sc],24,INK,660,"middle")
    return svg(1136,415,g,"수요 유형별 대기시간 P95. 최근접 배차, PPO A, PPO B 순서.")


def table(headers,rows,cls=""):
    def row(vals,tag):
        return "<tr>"+"".join(f"<{tag}>{html.escape(str(v))}</{tag}>" for v in vals)+"</tr>"
    return f'<table class="{cls}"><thead>{row(headers,"th")}</thead><tbody>'+''.join(row(r,"td") for r in rows)+'</tbody></table>'


def learning_curve():
    df=pd.read_csv(OUT/"learning_curve.csv")
    g=''
    for v in range(0,-3501,-500):
        y=33-v*.08
        g+=line(88,y,1090,y)+text(72,y+6,f"{v:,}",17,MID,530,"end")
    for i,w in enumerate((0,1,3)):
        pts=[(88+1002*j/(len(df)-1),33-v*.08) for j,v in enumerate(df[f"λ={w}"])]
        g+='<polyline points="'+' '.join(f"{x:.1f},{y:.1f}" for x,y in pts)+f'" fill="none" stroke="{COLORS[i]}" stroke-width="5"/>'
    for j in (1,4,8,12,16):
        g+=text(88+1002*(j-1)/15,351,j,19,MID,560,"middle")
    return svg(1136,370,g,"학습 원보상의 시드 평균 추이")


def legend(names):
    return '<div class="legend">'+''.join(f'<span><i class="key" style="background:{c}"></i>{n}</span>' for n,c in zip(names,COLORS))+'</div>'


def cropped_frame(side):
    # The matched decoded 39-second frame shows A on the landing and B inside car 2.
    with Image.open(OUT/"rendered/video-frame.jpg") as frame:
        left=side*625+47
        crop=frame.crop((left,213,left+548,398))
        raw=BytesIO()
        crop.save(raw,format="PNG")
    return "data:image/png;base64,"+encoded(raw.getvalue())


def build():
    script=(OUT/"script.md").read_text(encoding="utf8")
    sections=re.split(r'^## \d+\. ',script,flags=re.M)[1:]
    titles=copy.TITLES
    notes=[]
    for title,section in zip(titles,sections,strict=True):
        heading,body=section.strip().split("\n\n",1)
        assert heading==title and body.strip()
        notes.append(body.strip())
    pages=[]
    def slide(body,kind="",title=True):
        heading=f'<header><h2>{titles[len(pages)]}</h2></header>' if title else ''
        pages.append(f'<section aria-label="{titles[len(pages)]}" class="slide {kind}">{heading}{body}</section>')
    def foot(msg):
        return '<p class="foot">'+msg+'</p>'
    def meta(msg):
        return '<p class="meta">'+msg+'</p>'

    df=pd.read_csv(RESULTS/"episodes.csv")
    means=df.groupby(["scene","policy"]).mean(numeric_only=True)
    case=json.loads((OUT/"demo.json").read_text())
    slide('<div class="cover-art">'+cover_art()+'</div><div class="cover-info"><p>강화학습 기말 프로젝트</p>'
          f'<h1>{copy.COVER_LINES[0]}<br><em>{copy.COVER_LINES[1]}</em></h1>'
          f'<p class="cover-question">{copy.SUBTITLE}</p></div>'
          f'<p class="cover-credits">{copy.COVER_CREDITS}</p>',"cover",False)
    print_panels=''
    for side,(policy,board) in enumerate(zip(("PPO A","PPO B"),case["boards"])):
        wait=board-case["row"][1]
        status=["4층에서 대기 중","4층 객실에 탑승"][side]
        print_panels+=f'<article><h3>{policy}</h3><img src="{cropped_frame(side)}" alt="{status}"><strong>대기시간 <em>{wait}</em>초</strong><p>호출 시각 36초　→　탑승 시각 {board}초</p></article>'
    slide('<div class="movie-box screen-only"><video controls playsinline muted preload="auto" poster="data:image/jpeg;base64,'+
          encoded((OUT/"rendered/video-frame.jpg").read_bytes())+'"><source type="video/mp4" src="data:video/mp4;base64,'+
          encoded((OUT/"demo.mp4").read_bytes())+'"></video></div><p class="meta screen-only" style="position:absolute;bottom:5px;left:0;right:0;text-align:center">'+copy.DEMO_TIMES+'</p><div class="print-only"><div class="print-case">'+print_panels+
          '</div>'+foot('4층 승강장 · 시뮬레이션 시각 39초　·　승객 8번, 호출 급증 기록 202019, 학습 시드 11')+'</div>',"movie")
    slide('<div class="grid2"><figure class="diagram">'+elevation([0,4],{3:1})+'</figure><div class="rules">'
          +''.join(f'<div class="{"" if i==0 else "rule-line"}"><h3>{key}</h3><p>{msg}</p></div>'
                   for i,(key,msg) in enumerate(copy.RULES))+'</div></div>')
    slide(meta(copy.EXPENSE)+reward()+foot("기본 대기 비용　승객당 초당 1 · 12초 초과분의 추가 가중치　PPO A는 λ=0, PPO B는 λ=3"))
    slide(demand_plots(json.loads((RESULTS/"calls.json").read_text()))+foot(copy.SCENARIO_AXES+" · 수요별 호출 기록 1개, 기록당 승객 24명"))
    slide('<div class="charthead">'+meta(copy.P95_LABEL)+legend(POLICIES.values())+'</div>'+results_chart(means)+foot(copy.NEAREST_DEFINITION+" · 수요별 호출 기록 30개 평균 (PPO는 기록별 학습 시드 3개 평균)"))
    def pair(title,a,b,unit,caption):
        return f'<article><h3>{title}</h3><div class="pair"><div><span>PPO A</span><b>{a}<small>{unit}</small></b></div><i>→</i><div><span>PPO B</span><b><em>{b}</em><small>{unit}</small></b></div></div><p>{caption}</p></article>'
    slide('<div class="compare">'+pair('대기시간의 95백분위수(P95)','79.2','68.7','초','PPO A 대비 PPO B의 P95 약 10초 감소')+pair(copy.LONG_LABEL,'11.89','11.84','명',copy.LONG_RESULT)+'</div>'+foot("호출 급증 수요 · 기록당 승객 24명 · 호출 기록 30개와 학습 시드 3개의 평균"))
    slide('<div class="grid2"><figure class="diagram">'+elevation([0,0],{4:5})+'</figure><div><p class="meta">평가 종료 시각</p><p class="large"><em>480</em><small>초</small></p><p class="facts">'+screen_lines(copy.FAILURE)+'</p></div></div>'+foot("PPO B · 호출 급증 기록 202028, 학습 시드 37 · 승객 24명 중 19명이 목적층에서 하차"))
    slide('<div class="conclusion"><div class="bluebox"><p>호출 급증 시 대기시간 P95</p><div class="hero">−10.4<small>초</small></div></div><div class="rules"><p>평균 대기시간　<strong>−1.38초</strong></p><p>총 이동 층수　<strong>−9.82층</strong></p><p class="meta">호출 기록별 차이(PPO B − PPO A)의 평균</p></div></div><p class="result-line">'+screen_lines(copy.CONCLUSION).replace(copy.NEAREST, '<em>'+copy.NEAREST+'</em>')+'</p>')
    slide(table(["항목","공통 설정"],[["신경망 구조","입력 42차원 → 공유 은닉층 128–128(ReLU) → 정책 출력 6+6개, 가치 출력 1개"],["최적화","학습률 0.0003 · 할인율 γ=0.99 · GAE λ=0.95 · 학습 보상은 원래 보상의 1/50"],["업데이트","환경 16개 × 128스텝 · 업데이트당 2,048스텝 · 배치 크기 64 · 4에포크"],["학습량","λ=0, 1, 3 · 학습 시드 11, 23, 37 · 모델당 32,768스텝 · 총 294,912스텝"],["검증과 평가","수요별 호출 기록 수는 검증용 8개, 평가용 30개 · 기록당 승객 24명"],["종료 조건","훈련은 96스텝에서 종료 · 평가는 전원 하차 시 또는 480초 경과 시 종료"]],"settings"),"appendix")
    slide('<div class="charthead">'+meta("에피소드별 누적 보상(배율 적용 전) · 학습 시드 3개 평균")+legend(["λ = 0","λ = 1","λ = 3"])+'</div>'+learning_curve()+foot(screen_lines(copy.CURVE_AXES)),"appendix")
    val=pd.read_csv(BASE/"results/validation/episodes.csv").groupby("policy").mean(numeric_only=True)
    slide(meta("수요별 검증 기록 8개, 평가 기록 30개 · 학습 시드 3개 평균 · 오른쪽 세 열은 평가 대기시간 P95")+
          table(["λ","검증 미탑승자 (명)","검증 P95 (초)","균등 P95 (초)","출근형 P95 (초)","급증 P95 (초)"],[
          [w,f"{val.loc[k,'unboarded']:.2f}",f"{val.loc[k,'p95']:.1f}"]+[f"{means.loc[(sc,k),'p95']:.1f}" for sc in SCENES]
          for w,k in [(0,"L0"),(1,"L1"),(3,"L3")]])+'<p class="comment">'+screen_lines(copy.WEIGHT_CHOICE).replace('λ = 3','<em>λ = 3</em>')+'</p>'+foot("호출 급증 시 PPO B의 대기시간 P95　·　학습 시드 11에서 66.3초, 23에서 53.8초, 37에서 86.1초"),"appendix")
    rows=[]
    for sc in SCENES:
        for k,label in POLICIES.items():
            r=means.loc[(sc,k)]
            rows.append([SCENES[sc],label]+[f"{r[v]:.{p}f}" for v,p in [("mean",1),("p95",1),("maximum",1),("gini",3),("distance",1),("done",2)]])
    slide(meta(screen_lines(copy.SUMMARY_SCOPE))+
          table(["수요","정책","평균 대기(초)","P95(초)","최대 대기(초)","대기시간 지니계수","이동(층)","완료(명)"],rows,"dense"),"appendix")
    delta=pd.read_csv(RESULTS/"paired.csv").query("comparison=='L3-L0'")
    rows=[]
    for sc,name in SCENES.items():
        d=delta[delta.scene==sc]
        row=[name]
        for k in ["p95","mean","distance","long"]:
            prec=2 if k=="long" else 1
            row.append(f"{d[k].mean():+.{prec}f} ± {d[k].std():.{prec}f}")
        rows.append(row)
    slide(meta("PPO B − PPO A · 호출 기록별 차이의 평균 ± 표본 표준편차")+
          table(["수요","P95 (초)","평균 대기 (초)","총 이동 층수 (층)","대기 12초 초과 (명)"],rows)+
          '<p class="comment">'+screen_lines(copy.PAIRED_RESULT).replace('14건','<em>14건</em>')+'</p>'+foot(screen_lines(copy.PAIRED_METHOD)),"appendix")
    rows=[]
    for k,label in [("Near",copy.NEAREST),("L0","PPO A"),("L1","PPO (λ=1)"),("L3","PPO B")]:
        g=df[df.policy==k]
        rows.append([label,f"{int(g.cut.sum())} / {len(g)}",int(g.unboarded.sum()),int(g.onboard.sum()),f"{int(g.censored_wait.sum()):,}"])
    slide(table(["정책","480초 도달 / 전체 실행 (회)","미탑승자 (명)","차내 승객 (명)","미탑승자 대기시간 합 (초)"],rows)+foot("전체 평가 실행 합계 · 미탑승자 대기시간은 호출 시각부터 평가 종료 시각까지"),"appendix")
    assert len(pages)==len(notes)==15
    template=(BASE/"deck/layout.html").read_text(encoding="utf8")
    for token,value in {"FONT":encoded((FONT/"WantedSansVariable.woff2").read_bytes()),"LICENSE":(FONT/"OFL.txt").read_text(encoding="utf8"),"SLIDES":"\n".join(pages),"NOTES":json.dumps(notes,ensure_ascii=False)}.items():
        template=template.replace(f"@@{token}@@",value)
    target=OUT/"elevator.html"
    target.write_text(template,encoding="utf8")
    return target,titles


def export(target):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        page=browser.new_page(viewport={"width":1280,"height":720},offline=True)
        page.goto(target.as_uri())
        titles=page.locator("section.slide").evaluate_all("slides => slides.map(s => s.getAttribute('aria-label'))")
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.fonts.check('700 32px Wanted','대기시간')")
        client=page.context.new_cdp_session(page)
        client.send("DOM.enable")
        client.send("CSS.enable")
        root=client.send("DOM.getDocument")["root"]["nodeId"]
        title=client.send("DOM.querySelector",{"nodeId":root,"selector":"h1"})["nodeId"]
        used_fonts=client.send("CSS.getPlatformFontsForNode",{"nodeId":title})["fonts"]
        assert any(f["isCustomFont"] and "Wanted" in f["familyName"] for f in used_fonts),used_fonts
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.querySelector('video').currentTime > 0.15")
        page.keyboard.press("n")
        assert page.locator("#note").is_visible()
        page.keyboard.press("n")
        page.keyboard.press("End")
        assert page.locator(".current h2").inner_text()==titles[-1]
        page.emulate_media(media="print")
        page.pdf(path=str(OUT/"elevator.pdf"),prefer_css_page_size=True,print_background=True,display_header_footer=False)
        browser.close()
    doc=pymupdf.open(OUT/"elevator.pdf")
    assert len(doc)==len(titles)
    preview=Image.new("RGB",(1200,((len(doc)+2)//3)*239),"#d8e1ed")
    for i,page in enumerate(doc):
        words="".join(page.get_text().split())
        assert "".join(titles[i].split()) in words,(i+1,words[:140])
        # Chrome can embed variable font glyph outlines as unnamed Type 3 fonts.
        fonts=page.get_fonts()
        assert fonts and all(
            "/CharProcs" in doc.xref_object(f[0]) if f[2]=="Type3" else bool(doc.extract_font(f[0])[3])
            for f in fonts
        ),i+1
        assert abs(page.rect.width/page.rect.height-16/9)<.001
        pix=page.get_pixmap(matrix=pymupdf.Matrix(.41,.41))
        preview.paste(ImageOps.contain(Image.frombytes("RGB",(pix.width,pix.height),pix.samples),(394,222)),((i%3)*400+3,(i//3)*239+7))
    preview.save(OUT/"html-preview.jpg",quality=94)
    print(f"{len(doc)} HTML slides printed, Korean font embedded; offline video, keyboard and notes verified.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf-only",action="store_true",help="Print the existing final/elevator.html, including manually added slides.")
    args=parser.parse_args()
    target=OUT/"elevator.html" if args.pdf_only else build()[0]
    export(target)
