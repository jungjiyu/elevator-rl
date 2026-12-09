"""Generate an offline HTML presentation and print it to PDF with Chromium."""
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
POLICIES = {"Near":"가까운 호기 우선", "L0":"PPO A", "L3":"PPO B"}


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
    g+=text(585,91,"이후 1초당 4배",31,BLUE,700)
    return svg(1136,396,g,"12초까지 같은 누적 비용, 24초에 A 24와 B 60")


def demand_plots(records):
    chunks=[]
    for scene,explanation in zip(SCENES,["출발층이 여러 층에 분산","출발층이 1층에 집중","호출 시각이 한 구간에 집중"]):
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
    return svg(1136,415,g,"수요별 P95, 회색 가까운 호기 우선과 두 파란 PPO 비교")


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
    entries=re.findall(r'^## (\d+)\. (.+)\n\n([^\n]+)\n\n([^\n]+)',script,re.M)
    titles=[r[1].replace("부록  ·  ","부록 · ") for r in entries]
    notes=[r[3] for r in entries]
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
          '<h1>엘리베이터 배차의<br><em>대기시간과 공정성</em></h1>'
          '<p class="cover-question">장시간 대기 페널티를 더하면<br>누가 덜 기다릴까?</p></div>'
          '<p class="cover-credits">팀명 [입력]　 ·　 발표자 및 팀원 [입력]</p>',"cover",False)
    print_panels=''
    for side,(policy,board) in enumerate(zip(("PPO A","PPO B"),case["boards"])):
        wait=board-case["row"][1]
        status=["4층에서 대기 중","4층 객실에 탑승"][side]
        print_panels+=f'<article><h3>{policy}</h3><img src="{cropped_frame(side)}" alt="{status}"><strong><em>{wait}</em>초 대기</strong><p>36초 호출　→　{board}초 탑승</p></article>'
    slide('<div class="movie-box screen-only"><video controls playsinline muted preload="auto" poster="data:image/jpeg;base64,'+
          encoded((OUT/"rendered/video-frame.jpg").read_bytes())+'"><source type="video/mp4" src="data:video/mp4;base64,'+
          encoded((OUT/"demo.mp4").read_bytes())+'"></video></div><div class="print-only"><div class="print-case">'+print_panels+
          '</div>'+foot('같은 시각 39초의 4층 단면　·　승객 #8　·　급증 기록 202019, 시드 11')+'</div>',"movie")
    slide('<div class="grid2"><figure class="diagram">'+elevation([0,4],{3:1})+'</figure><div class="rules">'
          '<div><h3>2초마다 배차</h3><p>각 호기의 목표층 선택 또는 유지</p></div>'
          '<div class="rule-line"><h3>객실 정원 3명</h3><p>탑승 후에는 하차 요청 우선</p></div>'
          '<div class="rule-line"><h3>탑승 전 목적층 비공개</h3><p>층별 대기 인원과 대기시간을 관측</p></div></div></div>')
    slide(meta("한 승객의 누적 대기 비용")+reward()+foot("A는 모든 대기 1초에 같은 비용을 부과한다. B는 12초를 넘긴 구간에 가중치 λ=3을 더한다."))
    slide(demand_plots(json.loads((RESULTS/"calls.json").read_text()))+foot("점 하나는 승객 한 명의 호출. 가로는 호출 시각, 세로는 출발층. 수요별 실제 기록 한 개씩 표시."))
    slide('<div class="charthead">'+meta("기록별 대기시간 P95 (초)")+legend(POLICIES.values())+'</div>'+results_chart(means)+foot("수요별 30기록의 평균. PPO는 같은 기록에서 학습 시드 3개를 먼저 평균."))
    def pair(title,a,b,unit,caption):
        return f'<article><h3>{title}</h3><div class="pair"><div><span>PPO A</span><b>{a}<small>{unit}</small></b></div><i>→</i><div><span>PPO B</span><b><em>{b}</em><small>{unit}</small></b></div></div><p>{caption}</p></article>'
    slide('<div class="compare">'+pair('대기시간 P95','79.2','68.7','초','긴 대기시간은 약 10초 짧아졌다.')+pair('12초 초과 승객','11.89','11.84','명','기준을 넘긴 사람은 여전히 약 12명이다.')+'</div>'+foot("무작위 급증 · 기록당 24명 · 30기록 평균, PPO 3시드"))
    slide('<div class="grid2"><figure class="diagram">'+elevation([0,0],{4:5})+'</figure><div><p class="meta">평가 종료 시각</p><p class="large"><em>480</em><small>초</small></p><p class="facts">두 객실은 1층에 정차.<br>5층 승객 5명은 여전히 대기 중.</p></div></div>'+foot("PPO B · 무작위 급증 · 기록 202028, 시드 37 · 24명 중 19명 수송 완료"))
    slide('<div class="conclusion"><div class="bluebox"><p>무작위 급증의 P95</p><div class="hero">−10.4<small>초</small></div></div><div class="rules"><p>평균 대기　<strong>−1.38초</strong></p><p>총이동량　<strong>−9.82층</strong></p><p class="meta">PPO B에서 PPO A를 뺀 기록별 평균 차이</p></div></div><p class="result-line">세 수요 모두 평균 대기와 P95가 가장 짧은 정책은 <em>가까운 호기 우선</em>이었다.</p>')
    slide(table(["항목","공통 설정"],[["관측과 출력","42차원 → 공유 MLP 128–128 (ReLU) → 정책 6+6, 가치 1"],["최적화","학습률 0.0003 · γ 0.99 · GAE λ 0.95 · 보상 배율 1/50"],["업데이트","16환경 × 128스텝 = rollout 2,048 · batch 64 · 4 epoch"],["학습량","λ 0·1·3 × 시드 11·23·37 × 32,768스텝 = 294,912스텝"],["검증과 평가","수요별 검증 8기록, 평가 30기록 · 기록당 승객 24명"],["종료 조건","훈련 96스텝 · 평가 전원 하차 또는 480초"]],"settings"),"appendix")
    slide('<div class="charthead">'+meta("에피소드 원보상 합 · 세 학습 시드 평균")+legend(["λ = 0","λ = 1","λ = 3"])+'</div>'+learning_curve()+foot("가로축은 PPO 업데이트 횟수. 1회는 2,048스텝. 보상 비용의 척도는 λ에 따라 달라진다."),"appendix")
    val=pd.read_csv(BASE/"results/validation/episodes.csv").groupby("policy").mean(numeric_only=True)
    slide(meta("검증은 수요별 8기록, 평가는 수요별 30기록 · PPO 3시드")+
          table(["λ","검증 미탑승 (명)","검증 P95 (초)","균등 P95 (초)","출근형 P95 (초)","급증 P95 (초)"],[
          [w,f"{val.loc[k,'unboarded']:.2f}",f"{val.loc[k,'p95']:.1f}"]+[f"{means.loc[(sc,k),'p95']:.1f}" for sc in SCENES]
          for w,k in [(0,"L0"),(1,"L1"),(3,"L3")]])+'<p class="comment">양의 후보 중 검증 미탑승 인원이 가장 적은 <em>λ=3</em>을 선택했다.</p>'+foot("급증 B의 시드별 평가 P95　·　11번 66.3초　/　23번 53.8초　/　37번 86.1초"),"appendix")
    rows=[]
    for sc in SCENES:
        for k,label in POLICIES.items():
            r=means.loc[(sc,k)]
            rows.append([SCENES[sc],label]+[f"{r[v]:.{p}f}" for v,p in [("mean",1),("p95",1),("maximum",1),("gini",3),("distance",1),("done",2)]])
    slide(meta("수요별 30기록 평균 · PPO 3시드 · 대기는 초, 이동은 층, 완료는 24명 중 인원")+
          table(["수요","정책","평균","P95","최대","Gini","이동","완료"],rows,"dense"),"appendix")
    delta=pd.read_csv(RESULTS/"paired.csv").query("comparison=='L3-L0'")
    rows=[]
    for sc,name in SCENES.items():
        d=delta[delta.scene==sc]
        row=[name]
        for k in ["p95","mean","distance","long"]:
            prec=2 if k=="long" else 1
            row.append(f"{d[k].mean():+.{prec}f} ± {d[k].std():.{prec}f}")
        rows.append(row)
    slide(meta("B − A · 기록별 차이의 평균 ± 기록 간 표본 표준편차")+
          table(["수요","P95 (초)","평균 대기 (초)","총이동 (층)","12초 초과 (명)"],rows)+
          '<p class="comment">급증 30기록 중 B의 P95가 짧아진 기록은 <em>14개</em>였다.</p>'+foot("같은 기록에서 PPO 학습 시드 3개를 먼저 평균한 뒤 정책 간 차이를 계산했다."),"appendix")
    rows=[]
    for k,label in [("Near","가까운 호기 우선"),("L0","PPO A"),("L1","PPO λ=1"),("L3","PPO B")]:
        g=df[df.policy==k]
        rows.append([label,f"{int(g.cut.sum())} / {len(g)}",int(g.unboarded.sum()),int(g.onboard.sum()),f"{int(g.censored_wait.sum()):,}"])
    slide(table(["정책","상한 도달 / 실행","미탑승 (명)","차내 잔류 (명)","미탑승 누적 대기 (초)"],rows)+foot("미탑승 승객의 대기는 종료 시각까지 관측된 값으로 집계했다."),"appendix")
    assert len(pages)==len(notes)==15
    template=(BASE/"deck/layout.html").read_text(encoding="utf8")
    for token,value in {"FONT":encoded((FONT/"WantedSansVariable.woff2").read_bytes()),"LICENSE":(FONT/"OFL.txt").read_text(encoding="utf8"),"SLIDES":"\n".join(pages),"NOTES":json.dumps(notes,ensure_ascii=False)}.items():
        template=template.replace(f"@@{token}@@",value)
    target=OUT/"elevator.html"
    target.write_text(template,encoding="utf8")
    return target,titles


def export(target,titles):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        page=browser.new_page(viewport={"width":1280,"height":720},offline=True)
        page.goto(target.as_uri())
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
    preview=Image.new("RGB",(1200,5*239),"#d8e1ed")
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
    export(*build())
