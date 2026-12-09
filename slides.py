"""Build the editable final presentation using only saved experimental results."""
from deck import screen_copy as copy
from io import BytesIO
from pathlib import Path
import json
import pandas as pd
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.chart.data import CategoryChartData
from pptx.oxml.xmlchemy import OxmlElement
from media import OUT, ROOT, NAMES, choose, still, read_trace, DURATION
from sim import CFG, SCENES

prs=Presentation()
prs.slide_width,prs.slide_height=Inches(13.3333), Inches(7.5)
BLUE, INK, GRAY, LIGHT, RULE, WHITE="2B50D9","131922","405068","EDF2FF","B5C4DF","FFFFFF"
notes=[]
I=Inches


def rgb(h):
    return RGBColor.from_string(h)


def shape(s,x,y,w,h,fill,kind=MSO_SHAPE.RECTANGLE):
    obj=s.shapes.add_shape(kind,I(x),I(y),I(w),I(h))
    obj.fill.solid()
    obj.fill.fore_color.rgb=rgb(fill)
    obj.line.fill.background()
    obj.shadow.inherit=False
    if kind==MSO_SHAPE.ROUNDED_RECTANGLE:
        obj.adjustments[0]=.035
    return obj


def line(s,x1,y1,x2,y2,fill=RULE,weight=1):
    obj=s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,I(x1),I(y1),I(x2),I(y2))
    obj.line.color.rgb=rgb(fill)
    obj.line.width=Pt(weight)
    obj.shadow.inherit=False
    return obj


def font(run,size,bold=False,ink=INK):
    run.font.name="맑은 고딕"
    run.font.size=Pt(size)
    run.font.bold=bold
    run.font.color.rgb=rgb(ink)
    prop=run._r.get_or_add_rPr()
    prop.set("lang","ko-KR")
    ea=OxmlElement("a:ea")
    ea.set("typeface","맑은 고딕")
    prop.append(ea)


def label(s,x,y,w,h,text,size=22,ink=INK,bold=False,align="left"):
    obj=s.shapes.add_textbox(I(x),I(y),I(w),I(h))
    tf=obj.text_frame
    tf.auto_size=MSO_AUTO_SIZE.NONE
    tf.word_wrap=False
    tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
    tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    for i,t in enumerate(str(text).split("\n")):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.alignment={"left":PP_ALIGN.LEFT,"center":PP_ALIGN.CENTER,"right":PP_ALIGN.RIGHT}[align]
        r=p.add_run()
        r.text=t
        font(r,size,bold,ink)
    return obj


def new(*,cover=False):
    s=prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb=rgb(BLUE)
    shape(s,.17,.17,12.99,7.16,WHITE,MSO_SHAPE.ROUNDED_RECTANGLE)
    if not cover:
        label(s,.6,.32,12.12,.68,copy.TITLES[len(prs.slides)-1],32,bold=True,align="center")
        line(s,.65,1.13,12.68,1.13,"8799BA",1.15)
    return s


def note(s,body):
    title=copy.TITLES[len(notes)]
    notes.append((title,body))
    s.notes_slide.notes_text_frame.text=body


def dot(s,x,y,r,color):
    return shape(s,x-r,y-r,2*r,2*r,color,MSO_SHAPE.OVAL)


def human(s,x,feet,scale=1,ink=BLUE):
    dot(s,x,feet-.40*scale,.062*scale,ink)
    shape(s,x-.083*scale,feet-.312*scale,.166*scale,.197*scale,ink,MSO_SHAPE.ROUNDED_RECTANGLE)
    for dx in [-.068,.015]:
        shape(s,x+dx*scale,feet-.15*scale,.055*scale,.15*scale,ink)


def building(s,x,y,w,h,positions,waiting,occupants=()):
    # A floor is a landing between two shafts. Draw the floor slabs only in the lobby.
    step=h/5
    centers=[x+w*.20,x+w*.8]
    cabw=w*.21
    shape(s,x,y,w,h,"F4F7FC")
    for cx in centers:
        shape(s,cx-cabw*.57,y,cabw*1.14,h,"DFE6F3")
        line(s,cx,y,cx,y+h,"ADBCD2",1.2)
    for f in range(5):
        fy=y+h-f*step
        label(s,x-.57,fy-.55,.4,.4,str(f+1),19,GRAY,True,"center")
        for a,b in [(x,centers[0]-cabw*.57),(centers[0]+cabw*.57,centers[1]-cabw*.57),(centers[1]+cabw*.57,x+w)]:
            line(s,a,fy,b,fy,"71839D",2)
    for xx in [x,x+w]:
        line(s,xx,y,xx,y+h,"71839D",2)
    line(s,x,y,x+w,y,"71839D",2)
    for i,f in enumerate(positions):
        fy=y+h-f*step
        cx=centers[i]
        shape(s,cx-cabw/2,fy-step*.80,cabw,step*.80,GRAY,MSO_SHAPE.ROUNDED_RECTANGLE)
        shape(s,cx-cabw*.43,fy-step*.60,cabw*.86,step*.53,WHITE)
        label(s,cx-.30,fy-step*.81,.60,step*.22,f"{i+1}호",11,WHITE,True,"center")
        if i in occupants:
            human(s,cx,fy-.07,step*.95,GRAY)
    for f,count in waiting.items():
        for i in range(count):
            human(s,x+w/2+(i-(count-1)/2)*w*.061,y+h-f*step-.025,step*1.17)


def table(s,headers,rows,top=1.77,height=4.68,widths=None,size=17):
    widths=widths or [11.86/len(headers)]*len(headers)
    obj=s.shapes.add_table(len(rows)+1,len(headers),I(.74),I(top),I(sum(widths)),I(height)).table
    for c,w in zip(obj.columns,widths):
        c.width=I(w)
    for i,row in enumerate([headers]+rows):
        for j,value in enumerate(row):
            cell=obj.cell(i,j)
            cell.fill.solid()
            cell.fill.fore_color.rgb=rgb(BLUE if i==0 else ("EFF3FC" if i%2 else "F9FAFD"))
            cell.vertical_anchor=MSO_ANCHOR.MIDDLE
            cell.margin_left=cell.margin_right=I(.05)
            cell.margin_top=cell.margin_bottom=0
            p=cell.text_frame.paragraphs[0]
            p.alignment=PP_ALIGN.CENTER
            r=p.add_run()
            r.text=str(value)
            font(r,size,i==0 or j==0,WHITE if i==0 else INK)


def chart(s,categories,series,kind,x,y,w,h,colors):
    data=CategoryChartData()
    data.categories=categories
    for name,values in series:
        data.add_series(name,list(values))
    c=s.shapes.add_chart(kind,I(x),I(y),I(w),I(h),data).chart
    c.has_legend=True
    c.legend.position=XL_LEGEND_POSITION.BOTTOM
    c.legend.include_in_layout=False
    c.legend.font.size=Pt(18)
    c.legend.font.name="맑은 고딕"
    for ax in (c.category_axis,c.value_axis):
        ax.tick_labels.font.size=Pt(17)
        ax.tick_labels.font.name="맑은 고딕"
        ax.tick_labels.font.color.rgb=rgb(GRAY)
        ax.format.line.color.rgb=rgb(RULE)
    c.category_axis.tick_label_position=XL_TICK_LABEL_POSITION.LOW
    c.value_axis.major_gridlines.format.line.color.rgb=rgb("DEE5F2")
    for se,col in zip(c.series,colors):
        if kind==XL_CHART_TYPE.LINE:
            se.format.line.color.rgb=rgb(col)
            se.format.line.width=Pt(3)
        else:
            se.format.fill.solid()
            se.format.fill.fore_color.rgb=rgb(col)
            se.format.line.fill.background()
    return c


def main():
    df=pd.read_csv(ROOT/"episodes.csv")
    means=df.groupby(["scene","policy"]).mean(numeric_only=True)
    records=json.loads((ROOT/"calls.json").read_text())
    delta=pd.read_csv(ROOT/"paired.csv").query("comparison=='L3-L0'")
    selected=json.loads(Path("results/validation/selection.json").read_text())["policy"]
    assert selected=="L3"
    s=new(cover=True)
    label(s,1.37,1.00,9,.50,"강화학습  ·  기말 프로젝트",22,GRAY,True)
    line(s,1.39,1.82,2.36,1.82,BLUE,5)
    label(s,1.32,2.10,11.5,.98,copy.COVER_LINES[0],54,INK,True)
    label(s,1.32,3.12,11.5,1.02,copy.COVER_LINES[1],56,BLUE,True)
    label(s,1.39,4.64,11.5,.55,copy.SUBTITLE,25)
    label(s,1.40,6.22,10,.44,"팀명 [입력]     ·     발표자 및 팀원 [입력]",17,GRAY)
    note(s,"안녕하세요. [팀명]에서 발표를 맡은 [이름]입니다. 저희 팀은 이번 학기에 엘리베이터 배차를 주제로 프로젝트를 진행했는데요. 평균 대기시간이 같더라도 어느 층에서 호출했느냐에 따라 유독 오래 기다리는 승객이 생길 수 있다는 점에 주목했습니다. 그래서 이미 오래 기다린 승객에게 더 큰 가중치를 줘서 학습시키면 실제로 그 승객들의 대기가 줄어드는지 실험해 봤습니다.")
    s=new()
    case,traces,rows=choose()
    poster=BytesIO()
    still(case,traces,rows,39).save(poster,format="PNG")
    poster.seek(0)
    movie=s.shapes.add_movie(str(OUT/"demo.mp4"),I(1.47),I(1.28),I(10.40),I(5.85),poster_frame_image=poster,mime_type="video/mp4")
    label(s,.65,7.08,12.02,.24,copy.DEMO_TIMES,12,GRAY,align="center")
    # PowerPoint starts the embedded movie when the slide appears.
    for cond in s._element.xpath(".//p:video/p:cMediaNode/p:cTn/p:stCondLst/p:cond"):
        cond.set("delay","0")
    note(s,"영상은 4층에서 3층으로 가려는 승객의 호출을 두 정책으로 각각 재생한 겁니다. 양쪽 모두 36초에 호출이 들어왔는데, 장시간 대기에 페널티를 준 B에서는 38초에 엘리베이터에 탔습니다. 기다린 시간은 2초죠. 같은 4층 승객이 기본 보상으로 학습한 A에서는 62초에야 탔으니 대기시간이 26초였습니다. 이 차이가 운행 중에 어떻게 나타나는지 보여드리려고, 탑승 시각 차이가 큰 사례를 골랐습니다.")
    s=new()
    building(s,1.38,1.85,5.48,4.69,[0,4],{3:1})
    for j,(key,msg) in enumerate(copy.RULES):
        y=2.05+j*1.43
        label(s,7.55,y,5.03,.53,key,27,BLUE,True)
        label(s,7.55,y+.63,5.03,.42,msg,17)
    note(s,"실험에는 5층 건물과 세 명씩 탈 수 있는 엘리베이터 두 대를 사용했습니다. 정책은 2초마다 각 엘리베이터의 목표층을 정하는데, 이때 몇 층에 몇 명이 얼마나 오래 기다렸는지는 알아도 그 승객들이 어디로 갈지는 모릅니다. 목적층은 승객이 탄 뒤에야 알 수 있고, 그때부터는 하차 요청을 먼저 처리합니다. 한 층을 이동하거나 문을 여닫는 데 걸리는 시간도 각각 2초로, 두 정책에 같은 운행 조건을 적용했습니다.")
    s=new()
    x0,xm,xe=2.02,6.43,10.84
    y0,ym,ya,yb=6.13,5.38,4.63,2.38
    label(s,1.04,1.47,7,.48,copy.EXPENSE+" · A(λ=0), B(λ=3)",22,GRAY)
    line(s,x0,2.10,x0,y0,GRAY,1.4)
    line(s,x0,y0,xe+.42,y0,GRAY,1.4)
    line(s,xm,2.32,xm,y0,RULE,1)
    for x,t in [(x0,"0초"),(xm,"12초"),(xe,"24초")]:
        label(s,x-.55,6.23,1.1,.43,t,20,GRAY,align="center")
    line(s,x0,y0,xm,ym,"526789",4)
    line(s,xm,ym,xe,ya,"526789",4)
    line(s,xm,ym,xe,yb,BLUE,5)
    dot(s,xm,ym,.09,BLUE)
    for x,y,txt,ink in [(xe,yb,"B   60",BLUE),(xe,ya,"A   24",GRAY)]:
        dot(s,x,y,.085,ink)
        label(s,x+.16,y-.25,1.67,.51,txt,24,ink,True)
    label(s,3.4,2.18,3.25,.62,"12초까지 A와 B의 비용 동일",23,GRAY,True)
    label(s,6.80,1.76,4.15,.62,"초과분은 B가 A의 4배",28,BLUE,True)
    note(s,"두 모델이 다르게 학습하는 지점은 대기가 12초를 넘었을 때입니다. A에서는 한 사람이 1초 더 기다리면 언제나 비용이 1만큼 늘어나는데, B에서는 처음 12초까지만 같고 그 뒤에는 1초마다 비용이 4씩 늘어납니다. 예를 들어 한 승객이 24초를 기다리면 A의 누적 비용은 24지만 B에서는 60이 됩니다. 대기 비용이 클수록 보상이 낮아지기 때문에, B는 이미 오래 기다린 승객을 계속 기다리게 했을 때 그만큼 더 큰 페널티를 받습니다.")
    s=new()
    for i,(sc,desc) in enumerate(zip(SCENES,copy.SCENARIO_LABELS)):
        x=.91+i*4.10
        label(s,x,1.66,3.34,.56,NAMES[sc],29,BLUE,True)
        label(s,x,2.32,3.8,.48,desc,20)
        row=next(r for r in records if r["scene"]==sc)
        gx=x+.44
        for f in range(5):
            yy=5.70-.48*f
            label(s,x-.02,yy-.15,.37,.28,str(f+1),14,GRAY,align="center")
            line(s,gx,yy,gx+3.04,yy,"D1DBED",1)
        used={}
        for _,t,src,_ in row["rows"]:
            key=(src,t)
            count=used.get(key,0)
            used[key]=count+1
            dot(s,gx+3.04*t/118,5.70-.48*src-.12*count,.067,BLUE)
        label(s,gx-.12,5.93,.67,.39,"0초",15,GRAY)
        label(s,gx+2.27,5.93,.96,.39,"118초",15,GRAY,align="right")
    label(s,.92,6.63,11.5,.31,copy.SCENARIO_AXES+" · 기록당 승객 24명",16,GRAY)
    note(s,"승객 수는 매번 24명으로 맞추고 어디서, 언제 호출하는지를 바꿨습니다. 균등 수요에서는 여러 층에서 고르게 호출이 들어오고, 출근형에서는 주로 1층에서 위층으로 올라갑니다. 급증 수요는 특정 층에 몰리는 게 아니라 짧은 시간에 몰리는 경우인데요. 24명 중 16명이 무작위로 정한 16초 구간에 호출하도록 했습니다. 이렇게 수요별로 평가용 기록을 30개씩 준비한 다음, 모든 정책을 동일한 승객 호출 기록으로 평가했습니다.")
    s=new()
    label(s,.95,1.43,11.6,.43,copy.P95_LABEL+"  ·  수요별 호출 기록 30개 평균(PPO는 학습 시드 3개 평균)",18,GRAY)
    c=chart(s,list(NAMES.values()),[(name,[means.loc[(sc,k),"p95"] for sc in SCENES]) for name,k in [(copy.NEAREST,"Near"),("PPO A","L0"),("PPO B","L3")]],XL_CHART_TYPE.COLUMN_CLUSTERED,.83,2.02,11.72,4.82,["99A7B9","6884C8",BLUE])
    label(s,.95,6.86,11.6,.34,copy.NEAREST_DEFINITION,15,GRAY)
    c.value_axis.minimum_scale=0
    c.value_axis.maximum_scale=100
    c.value_axis.major_unit=25
    p=c.plots[0]
    p.gap_width=72
    p.has_data_labels=True
    p.data_labels.position=XL_LABEL_POSITION.OUTSIDE_END
    p.data_labels.font.size=Pt(18)
    p.data_labels.font.bold=True
    p.data_labels.number_format="0.0"
    note(s,"오래 기다린 승객 쪽에서 어떤 차이가 났는지 보려고, 호출 기록마다 승객별 대기시간의 95백분위수, 즉 P95를 구해서 평균을 냈습니다. 끝까지 타지 못한 승객도 종료 시점까지 기다린 시간을 포함했습니다. 먼저 최근접 배차, 그러니까 호출층에서 가장 가까운 빈 엘리베이터를 보내는 방식은 세 수요 모두에서 두 PPO보다 P95가 낮았습니다. 이제 보상만 다른 A와 B를 비교해 보면, 균등 수요에서는 차이가 1초도 안 되고 출근형에서는 B가 오히려 4.4초 더 길었습니다.")
    s=new()
    for x,name,a,b,unit in [(1.0,"대기시간의 95백분위수(P95)","79.2","68.7","초"),(7.0,copy.LONG_LABEL,"11.89","11.84","명")]:
        shape(s,x,1.90,5.32,3.98,"F1F4FA",MSO_SHAPE.ROUNDED_RECTANGLE)
        label(s,x+.35,2.21,4.7,.49,name,23,bold=True)
        label(s,x+.40,3.04,1.98,.48,"PPO A",20,GRAY)
        label(s,x+2.97,3.04,1.94,.48,"PPO B",20,BLUE,True)
        label(s,x+.36,3.65,2.12,.93,a,40,GRAY,True)
        label(s,x+2.21,3.77,.67,.55,"→",29,GRAY,align="center")
        label(s,x+2.91,3.65,2.24,.93,b,40,BLUE,True)
        label(s,x+.39,5.03,4.54,.39,"기록별 P95 평균 (초)" if unit=="초" else copy.LONG_RESULT,16,GRAY)
    label(s,1.03,6.14,11.55,.49,"호출 급증 수요 · 기록당 승객 24명 · 호출 기록 30개와 학습 시드 3개의 평균",18,GRAY)
    note(s,"반대로 호출이 급증했을 때는 A의 평균 P95가 79.2초, B가 68.7초로 B에서 약 10초 줄었습니다. 그렇다고 12초 넘게 기다리는 사람이 눈에 띄게 줄었느냐 하면 그렇지는 않았습니다. 두 정책 모두 24명 중 약 12명이 기준을 넘겼고, 승객 간 대기시간 격차를 나타내는 지니계수도 B에서 조금 올랐습니다. 개별 호출 기록으로 나눠 봐도 B의 P95가 A보다 낮았던 건 30개 중 14개였습니다. 급증 수요 전체의 평균과 각각의 호출 기록을 구분해서 볼 필요가 있습니다.")
    s=new()
    tr=read_trace(3,37,202028)
    last=tr["frames"][-1]
    assert last[:2]==[0,0] and last[6:]==[0,0,5]
    building(s,1.44,1.77,6.24,4.76,last[:2],{4:5})
    label(s,8.32,2.07,4.4,.50,"시뮬레이션 종료 시각",21,GRAY)
    label(s,8.25,2.55,4.55,1.05,"480초",50,BLUE,True)
    label(s,8.32,4.14,4.48,1.24,copy.FAILURE,23,bold=True)
    label(s,8.32,6.24,4.4,.37,"PPO B · 호출 급증 기록 202028 · 학습 시드 37",14,GRAY)
    note(s,"실제로 B가 승객을 다 태우지 못한 급증 기록이 하나 있습니다. 5층에서 다섯 명이 기다리고 있었는데, 마지막 24초 동안 두 엘리베이터가 모두 비어 있으면서도 3층보다 위로 올라가지 않았습니다. 결국 480초에 평가가 끝났을 때 두 대 모두 1층에 있었고, 목적층까지 간 승객은 24명 중 19명이었습니다. 남은 다섯 명에게 기록된 건 평가가 끝날 때까지의 대기시간입니다. 그 뒤 언제 탔을지는 이 로그로 알 수 없습니다.")
    s=new()
    label(s,1.30,1.92,11.3,.59,"호출 급증 시 PPO A 대비 PPO B의 대기시간 P95",27,bold=True)
    label(s,1.21,2.66,10.9,1.41,"10.4초 감소",67,BLUE,True)
    line(s,1.35,4.52,11.9,4.52,RULE,1)
    label(s,1.35,4.89,10.9,.59,"평균 대기시간 1.38초 감소     ·     총 이동 층수 9.82층 감소",24,bold=True)
    label(s,1.35,5.84,11.05,.97,copy.CONCLUSION,19,GRAY)
    note(s,"처음에 저희가 확인하고 싶었던 건 장시간 대기에 페널티를 주는 게 실제로 도움이 되느냐는 거였습니다. 두 PPO 사이에서는 호출이 급증했을 때 효과가 있었습니다. B가 A보다 P95는 10.4초, 평균 대기시간은 1.38초 짧았고, 두 엘리베이터의 총이동량도 기록당 9.82층 줄었습니다. 다만 이걸 세 정책 전체의 순위로 보면, 평균 대기시간과 P95가 가장 짧았던 건 세 수요 모두 최근접 배차였습니다. 이번 5층 환경에서는 보상을 바꿔 급증 수요에 대한 PPO의 배차를 개선할 수 있었지만, 최근접 배차를 앞서는 데까지 이어지지는 않았습니다. 이상으로 발표를 마치겠습니다. 감사합니다.")
    appendix(df,means,delta)
    prs.save(OUT/"elevator-final.pptx")
    text="# 강화학습 최종발표 대본\n"+"".join(
        f"\n## {i}. {title}\n\n{body}\n" for i,(title,body) in enumerate(notes,1)
    )
    (OUT/"script.md").write_text(text,encoding="utf8")


def appendix(df,means,delta):
    s=new()
    table(s,["항목","공통 설정"],[
        ["신경망 구조","입력 42차원 → 공유 은닉층 128–128(ReLU) → 정책 출력 6+6개, 가치 출력 1개"],
        ["최적화","학습률 0.0003 · 할인율 γ=0.99 · GAE λ=0.95 · 보상 배율 1/50"],
        ["업데이트","환경 16개 × 128스텝 · 업데이트당 2,048스텝 · 배치 크기 64 · 4에포크"],
        ["학습량","λ=0, 1, 3 · 학습 시드 11, 23, 37 · 모델당 32,768스텝 · 총 294,912스텝"],
        ["검증과 평가","수요별 검증 기록 8개, 평가 기록 30개 · 기록당 승객 24명"],
        ["종료","훈련은 96스텝에서 종료 · 평가는 전원 하차 시 또는 480초 경과 시 종료"]],top=1.62,height=4.91,widths=[2.45,9.41])
    note(s,"보상의 차이를 비교하려고 관측 정보와 신경망 구조, 학습량은 세 조건에서 모두 같게 뒀습니다. 가중치마다 시드 세 개로 독립적으로 학습했고 모델 하나당 학습량은 32,768스텝입니다. 같은 시드끼리는 같은 호출을 경험하도록 맞췄고, 가중치를 정할 때 쓴 검증 기록과 최종 성능을 평가할 때 쓴 기록은 따로 준비했습니다.")
    s=new()
    curve=pd.DataFrame()
    for weight in CFG["lambdas"]:
        logs=[pd.read_csv(f"runs/lambda{weight}_seed{seed}/progress.csv") for seed in CFG["seeds"]]
        curve["steps"]=logs[0]["time/total_timesteps"]
        curve[f"λ={weight}"]=sum(log["rollout/ep_rew_mean"] for log in logs)/len(logs)
    curve.to_csv(OUT/"learning_curve.csv",index=False)
    label(s,1,1.46,11.6,.43,"에피소드별 누적 보상(배율 적용 전) · 학습 시드 3개 평균",18,GRAY)
    chart(s,[str(i) if i in [1,4,8,12,16] else " " for i in range(1,17)],[(f"λ = {w}",curve[f"λ={w}"]) for w in CFG["lambdas"]],XL_CHART_TYPE.LINE,.86,2.05,11.6,4.41,["768498","819DE2",BLUE])
    label(s,.95,6.51,11.5,.68,copy.CURVE_AXES,16,GRAY)
    note(s,"학습 곡선은 업데이트를 거듭하면서 에피소드의 누적 보상이 어떻게 변했는지 보여줍니다. 한 번 업데이트할 때 2,048스텝을 모았고, 보상은 학습용 배율을 적용하기 전 값으로 표시했습니다. 여기서는 같은 승객을 똑같이 기다리게 해도 가중치에 따라 보상이 달라집니다. 그래서 선의 높이로 세 모델의 순위를 매기기보다는, 실제 배차 성능을 비교할 때는 공통 지표인 대기시간을 사용했습니다.")
    s=new()
    val=pd.read_csv("results/validation/episodes.csv").groupby("policy").mean(numeric_only=True)
    table(s,["λ","검증 미탑승자 (명)","검증 P95 (초)","균등 P95","출근형 P95","급증 P95"],[
        [w,f"{val.loc['L'+str(w),'unboarded']:.2f}",f"{val.loc['L'+str(w),'p95']:.1f}"]+
        [f"{means.loc[(sc,'L'+str(w)),'p95']:.1f}" for sc in SCENES] for w in CFG["lambdas"]],top=2,height=2.72)
    label(s,.83,1.43,11.6,.37,"수요별 검증 기록 8개, 평가 기록 30개 · 학습 시드 3개 평균 · 오른쪽 세 열은 평가 P95(초)",16,GRAY)
    label(s,.89,4.94,11.52,.88,copy.WEIGHT_CHOICE,21,BLUE,True)
    label(s,.89,6.03,11.52,.47,"호출 급증 시 PPO B의 대기시간 P95 · 학습 시드 11에서 66.3초, 23에서 53.8초, 37에서 86.1초",17,GRAY)
    note(s,"모델 B의 가중치는 1과 3 중에서 골랐습니다. 저희가 먼저 본 건 검증 기록에서 끝까지 타지 못한 승객 수였는데, 기록당 평균이 가중치 1에서는 0.36명, 가중치 3에서는 0.33명이어서 3을 선택했습니다. 이렇게 가중치를 정한 뒤에도 학습 시드에 따른 차이는 남았습니다. 급증 수요에서 B의 P95는 어느 시드로 학습했느냐에 따라 53.8초에서 86.1초까지 나왔습니다.")
    s=new()
    label(s,.86,1.20,11.74,.64,copy.SUMMARY_SCOPE,16,GRAY)
    rows=[]
    for sc in SCENES:
        for k,name in [("Near",copy.NEAREST),("L0","PPO A"),("L3","PPO B")]:
            r=means.loc[(sc,k)]
            rows.append([NAMES[sc],name]+[f"{r[v]:.{n}f}" for v,n in [("mean",1),("p95",1),("maximum",1),("gini",3),("distance",1),("done",2)]])
    table(s,["수요","정책","평균 대기(초)","P95(초)","최대 대기(초)","대기 지니계수","이동(층)","완료(명)"],rows,top=1.87,height=4.92,size=15)
    note(s,"표에 있는 값은 모두 호출 기록 단위로 계산했습니다. 예를 들어 ‘최대 대기’는 모든 평가를 통틀어 가장 오래 기다린 한 사람의 시간이 아니라, 매 기록에서 가장 오래 기다린 승객의 시간을 구한 뒤 그 값들을 평균한 겁니다. 지니계수 역시 같은 기록 안의 24명을 기준으로 계산했고, 완료 인원은 엘리베이터에 탄 시점이 아니라 목적층에서 내린 시점을 기준으로 셌습니다.")
    s=new()
    def pm(q,precision=1):
        return f"{q.mean():+.{precision}f} ± {q.std():.{precision}f}"
    table(s,["수요","P95 (초)","평균 대기 (초)","총 이동 (층)","대기 12초 초과 (명)"],[
        [NAMES[sc]]+[pm(g[k],2 if k=="long" else 1) for k in ["p95","mean","distance","long"]]
        for sc in SCENES for g in [delta[delta.scene==sc]]],top=2.14,height=3.19)
    label(s,.87,1.48,11.56,.42,"수요별 호출 기록 30개 · 정책 간 차이의 평균 ± 표본 표준편차",16,GRAY)
    label(s,.87,5.55,11.56,.45,copy.PAIRED_RESULT,21,BLUE,True)
    label(s,.87,6.08,11.56,.79,copy.PAIRED_METHOD,18,GRAY)
    note(s,"이 비교에서는 같은 호출 기록을 A와 B로 운행했을 때 결과가 얼마나 달라지는지 봤습니다. 각 기록에서 정책별로 학습 시드 세 개의 평균을 낸 다음 B에서 A를 뺐기 때문에, 대기시간 차이가 음수면 B에서 덜 기다렸다는 뜻입니다. 급증 수요에서는 P95 차이가 평균 마이너스 10.4초였는데 기록 간 표준편차는 54.9초였습니다. 평균 차이 하나로 개별 기록에서 기대할 개선 폭까지 설명하기는 어렵습니다.")
    s=new()
    rows=[]
    for k,name in [("Near",copy.NEAREST),("L0","PPO A"),("L1","PPO (λ=1)"),("L3","PPO B")]:
        g=df[df.policy==k]
        rows.append([name,f"{int(g.cut.sum())} / {len(g)}",int(g.unboarded.sum()),int(g.onboard.sum()),f"{int(g.censored_wait.sum()):,}"])
    table(s,["정책","480초 도달 / 전체 (회)","미탑승자 (명)","차내 승객 (명)","미탑승자 대기시간 합 (초)"],rows,top=1.97,height=3.51,widths=[2.2,2.3,2.1,2.3,2.96],size=16)
    label(s,.9,5.93,11.55,.45,"미탑승자 대기시간　호출 시각부터 평가 종료 시각까지",19,GRAY)
    note(s,"최근접 배차는 90개 기록에서 모두 수송을 마쳤지만, B는 같은 기록을 학습 시드 세 개로 반복한 270회 가운데 20회에서 종료 상한인 480초에 도달했습니다. 그때까지 타지 못한 승객은 합계 37명이고, 이들이 호출한 뒤 평가가 끝날 때까지 기다린 시간을 더하면 14,278초입니다. 수송을 마친 승객만으로 평균을 내면 이 대기가 통째로 빠지기 때문에, 미탑승 승객도 평가에 포함했습니다.")


if __name__=="__main__":
    main()
