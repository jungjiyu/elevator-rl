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


def note(s,title,seconds,cue,body):
    notes.append((seconds,title,cue,body))
    s.notes_slide.notes_text_frame.text=cue+"\n\n"+body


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
    note(s,"엘리베이터 배차의 대기시간과 공정성",22,"연구 질문을 던진 뒤 2장으로 넘긴다.","안녕하세요. 저희는 엘리베이터를 기다리는 사람 가운데, 유독 오래 기다리는 사람에게 관심을 가졌습니다. 그 사람의 대기를 배차 정책이 더 비싸게 여기도록 학습시키면 어떤 일이 생길까요? 먼저 같은 승객의 호출을 두 번 재생해 보겠습니다.")
    title="4층 승객의 26초와 2초"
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
    note(s,title,48,f"슬라이드 쇼에서 자동 재생되는 {int(DURATION)}초 영상을 본다. 멈춰 있으면 영상을 클릭한다.","가운데 시계가 36초가 되면 양쪽 4층에 파란 사람이 나타납니다. 같은 사람이 같은 시각에 누른 호출입니다. 오른쪽을 보시면 객실이 도착해서 곧바로 이 사람을 태웁니다. 이제 왼쪽을 봐 주세요. 다른 승객들은 움직이는데 이 사람은 계속 같은 자리에 서 있습니다. 왼쪽 객실에 들어간 시각은 62초입니다. 이렇게 차이가 큰 승객을 골라 보여드렸습니다. 전체 승객에게도 같은 효과가 있었는지는 뒤에서 확인하겠습니다.")
    title="5층 건물과 두 대의 엘리베이터"
    s=new()
    building(s,1.38,1.85,5.48,4.69,[0,4],{3:1})
    for j,(key,msg) in enumerate(copy.RULES):
        y=2.05+j*1.43
        label(s,7.55,y,5.03,.53,key,27,BLUE,True)
        label(s,7.55,y+.63,5.03,.42,msg,17)
    note(s,title,33,"파란 승객에서 출발해 양쪽 객실을 가리킨다.","이 건물에서 정책이 정하는 건 빈 차가 다음에 어디로 갈지입니다. 4층에 사람이 있다는 건 알지만, 그 사람이 3층으로 가고 싶다는 건 타기 전까지 모릅니다. 한 층을 가는 데 2초가 걸리고 문을 열고 닫는 데도 2초가 듭니다. 사람이 타면 하차 요청부터 처리합니다. 영상의 두 정책은 이 규칙을 똑같이 지켰습니다. 달랐던 건 기다리는 시간을 계산하는 방식입니다.")
    title="12초를 기준으로 갈리는 두 보상"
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
    note(s,title,36,"12초에서 두 선이 갈라지는 지점을 짚는다.","가로축은 한 사람이 기다린 시간입니다. 처음 12초 동안은 두 정책이 같은 비용을 매깁니다. 그다음부터 오른쪽 파란 선이 가팔라집니다. B는 그 승객이 더 기다리는 1초를 기존의 네 배로 셉니다. 이 비용에 음수를 붙인 값이 학습 보상입니다. 이렇게 오래된 호출에 더 무게를 주면 수요가 몰릴 때 도움이 될지, 서로 다른 세 상황에서 확인했습니다.")
    title="같은 24명, 서로 다른 세 호출 패턴"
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
    label(s,.92,6.63,11.5,.31,"점 하나는 승객 한 명의 호출이다. 가로축은 호출 시각(초), 세로축은 출발층이다. 수요별 승객은 24명이다.",16,GRAY)
    note(s,title,33,"왼쪽부터 각 패널에서 점이 어디에 모였는지 짚는다.","점 하나가 승객 한 명의 호출입니다. 시간은 오른쪽으로 흐르고 높이는 출발층입니다. 가운데 출근형에서는 아래쪽, 즉 1층에 점이 몰립니다. 오른쪽 급증에서는 층은 여러 곳인데 호출 시각이 한 구간에 몰립니다. 어느 정책이든 같은 점들을 같은 순서로 받습니다. 이 그림은 수요별 한 기록이고, 전체 평가는 각각 새로운 기록 서른 개로 했습니다.")
    title="세 수요에서의 긴 대기시간"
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
    note(s,title,44,"오른쪽 세 막대를 먼저 비교하고, 나머지 두 수요로 시선을 옮긴다.","P95는 한 기록에서 승객의 약 95퍼센트가 이 시간 안에 탔다는 뜻입니다. 오른쪽 급증부터 보면 B의 긴 대기가 A보다 약 10초 짧습니다. 반면 균등에선 거의 같고 출근형에선 오히려 길어집니다. 회색은 기다리는 호출에 가까운 빈 차를 보내는 단순 규칙입니다. 세 경우 모두 회색 막대가 가장 낮습니다. 그렇다면 급증에서 B가 거둔 개선을 공정성의 개선이라고도 할 수 있을까요?")
    title="덜 기다린 시간과 오래 기다린 사람 수"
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
    note(s,title,37,"왼쪽에서 오른쪽으로 시선을 옮기며 시간과 인원을 구분한다.","왼쪽은 긴 대기가 얼마나 길었는지, 오른쪽은 기준을 넘긴 사람이 몇 명인지를 보여줍니다. 급증에서 긴 대기는 짧아졌지만 열두 초를 넘긴 사람은 여전히 열두 명쯤입니다. 승객 사이 대기 격차를 보는 지니계수도 조금 올랐습니다. 급증 기록 서른 개 중 실제로 P95가 줄어든 기록은 열네 개였습니다. 평균만 보면 놓치기 쉬운 사례를 하나 더 보겠습니다.")
    title="5층에 남은 다섯 명"
    s=new()
    tr=read_trace(3,37,202028)
    last=tr["frames"][-1]
    assert last[:2]==[0,0] and last[6:]==[0,0,5]
    building(s,1.44,1.77,6.24,4.76,last[:2],{4:5})
    label(s,8.32,2.07,4.4,.50,"시뮬레이션 종료 시각",21,GRAY)
    label(s,8.25,2.55,4.55,1.05,"480초",50,BLUE,True)
    label(s,8.32,4.14,4.48,1.24,"두 호기 모두 1층에 정차\n5층 승객 5명 미탑승",23,bold=True)
    label(s,8.32,6.24,4.4,.37,"PPO B · 호출 급증 기록 202028 · 학습 시드 37",14,GRAY)
    note(s,title,38,"5층의 파란 다섯 사람과 1층의 빈 객실 두 대를 차례로 짚는다.","화면은 급증 기록 하나가 끝난 순간입니다. 위에 보이는 다섯 사람은 모두 5층에서 호출했고, 두 객실은 아래쪽 1층에서 비어 있습니다. 마지막 24초 동안 두 차는 3층보다 위로 올라가지 않았습니다. 결국 스물네 명 중 열아홉 명만 수송했습니다. 이 다섯 사람도 종료 때까지의 대기를 지표에 넣었습니다. 실제로 탔다면 대기는 더 길었을 수 있습니다.")
    title="장시간 대기 페널티의 효과와 한계"
    s=new()
    label(s,1.30,1.92,11.3,.59,"호출 급증 시 PPO A 대비 PPO B의 대기시간 P95",27,bold=True)
    label(s,1.21,2.66,10.9,1.41,"10.4초 감소",67,BLUE,True)
    line(s,1.35,4.52,11.9,4.52,RULE,1)
    label(s,1.35,4.89,10.9,.59,"평균 대기시간 1.38초 감소     ·     총 이동 층수 9.82층 감소",24,bold=True)
    label(s,1.35,5.86,11.05,.67,copy.CONCLUSION,19,GRAY)
    note(s,title,32,"큰 숫자와 마지막 한 줄을 짚고 발표를 마친다.","처음에 보신 파란 승객에게는 보상 변경이 큰 차이를 만들었습니다. 전체 기록으로 보면 이점은 급증 수요에서 나타났고, 평균 대기와 이동량도 함께 줄었습니다. 그래도 모든 수요에서 가장 짧은 대기를 보인 건 가까운 빈 차를 보내는 단순 규칙이었습니다. 이번 다섯 층 실험의 결론은, 보상의 효과를 판단할 때 긴 대기시간과 끝내 타지 못한 승객을 함께 봐야 한다는 것입니다. 감사합니다.")
    appendix(df,means,delta)
    prs.save(OUT/"elevator-final.pptx")
    seconds=sum(n[0] for n in notes[:9])
    text=f"# 강화학습 최종발표 대본\n\n본문 9장, 부록 {len(notes)-9}장. 본문 리허설 예상 {seconds//60}분 {seconds%60}초(시연 영상 포함). 부록은 질의응답용이다.\n"
    for i,(sec,title,cue,body) in enumerate(notes,1):
        text+=f"\n## {i}. {title}\n\n{'질의응답' if i>9 else '발표'} 약 {sec}초 · {cue}\n\n{body}\n"
    (OUT/"script.md").write_text(text,encoding="utf8")


def appendix(df,means,delta):
    title="부록  ·  PPO 학습과 검증 조건"
    s=new()
    table(s,["항목","공통 설정"],[
        ["신경망 구조","입력 42차원 → 공유 은닉층 128–128(ReLU) → 정책 출력 6+6개, 가치 출력 1개"],
        ["최적화","학습률 0.0003 · 할인율 γ=0.99 · GAE λ=0.95 · 보상 배율 1/50"],
        ["업데이트","환경 16개 × 128스텝 · 업데이트당 2,048스텝 · 배치 크기 64 · 4에포크"],
        ["학습량","λ=0, 1, 3 · 학습 시드 11, 23, 37 · 모델당 32,768스텝 · 총 294,912스텝"],
        ["검증과 평가","수요별 검증 기록 8개, 평가 기록 30개 · 기록당 승객 24명"],
        ["종료","훈련은 96스텝에서 종료 · 평가는 전원 하차 시 또는 480초 경과 시 종료"]],top=1.62,height=4.91,widths=[2.45,9.41])
    note(s,title,26,"학습량이나 비교 조건 질문에 사용한다.","세 보상 조건에서 관측, 신경망, 학습량을 맞췄습니다. 같은 시드끼리는 같은 수요를 경험하게 했습니다. 정책과 가치가 두 은닉층을 공유하고 마지막 출력만 갈라집니다. 검증에서 대표 가중치를 고른 뒤 새로운 기록을 열어 평가했습니다.")
    title="부록  ·  세 보상 조건의 학습 곡선"
    s=new()
    curve=pd.DataFrame()
    for weight in CFG["lambdas"]:
        logs=[pd.read_csv(f"runs/lambda{weight}_seed{seed}/progress.csv") for seed in CFG["seeds"]]
        curve["steps"]=logs[0]["time/total_timesteps"]
        curve[f"λ={weight}"]=sum(log["rollout/ep_rew_mean"] for log in logs)/len(logs)
    curve.to_csv(OUT/"learning_curve.csv",index=False)
    label(s,1,1.46,11.6,.43,"에피소드별 누적 보상(배율 적용 전) · 학습 시드 3개 평균",18,GRAY)
    chart(s,[str(i) if i in [1,4,8,12,16] else " " for i in range(1,17)],[(f"λ = {w}",curve[f"λ={w}"]) for w in CFG["lambdas"]],XL_CHART_TYPE.LINE,.86,2.05,11.6,4.41,["768498","819DE2",BLUE])
    label(s,.95,6.60,11.5,.35,"가로축은 PPO 업데이트 횟수이며 1회는 2,048스텝이다.",16,GRAY)
    note(s,title,22,"평가 막대그래프와 이 곡선의 세로축이 다르다는 점을 설명한다.","이 선들은 훈련 중에 최근 에피소드에서 받은 원보상의 평균입니다. 가중치가 클수록 같은 대기에도 큰 비용이 붙습니다. 그래서 세 선의 높이만 비교해서 어느 모델이 승객을 빨리 태웠는지 판단할 수 없습니다.")
    title="부록  ·  λ 후보와 검증 기록"
    s=new()
    val=pd.read_csv("results/validation/episodes.csv").groupby("policy").mean(numeric_only=True)
    table(s,["λ","검증 미탑승자 (명)","검증 P95 (초)","균등 P95","출근형 P95","급증 P95"],[
        [w,f"{val.loc['L'+str(w),'unboarded']:.2f}",f"{val.loc['L'+str(w),'p95']:.1f}"]+
        [f"{means.loc[(sc,'L'+str(w)),'p95']:.1f}" for sc in SCENES] for w in CFG["lambdas"]],top=2,height=2.72)
    label(s,.83,1.43,11.6,.37,"수요별 검증 기록 8개, 평가 기록 30개 · 학습 시드 3개 평균 · 오른쪽 세 열은 평가 P95(초)",16,GRAY)
    label(s,.89,5.11,11.52,.59,"양의 가중치 중 미탑승자가 가장 적은 λ=3을 선택했다. 동률이면 검증 P95를 비교한다.",21,BLUE,True)
    label(s,.89,6.03,11.52,.47,"호출 급증 시 PPO B의 대기시간 P95 · 학습 시드 11에서 66.3초, 23에서 53.8초, 37에서 86.1초",17,GRAY)
    note(s,title,26,"가운데 검증 열에서 먼저 비교한 뒤 시드별 범위를 짚는다.","양의 가중치 두 개 중 미탑승 인원이 적은 쪽을 택하기로 미리 정했습니다. 그래서 가중치 삼이 대표 B가 됐습니다. 같은 B도 학습을 다시 시작한 시드에 따라 급증에서 P95가 54초 가까이 나오기도 하고 86초를 넘기도 했습니다.")
    title="부록  ·  정책별 평가 지표"
    s=new()
    label(s,.86,1.34,11.74,.36,"수요별 호출 기록 30개 평균(PPO는 학습 시드 3개). 완료 인원은 승객 24명 중 목적층에서 하차한 인원이다.",16,GRAY)
    rows=[]
    for sc in SCENES:
        for k,name in [("Near",copy.NEAREST),("L0","PPO A"),("L3","PPO B")]:
            r=means.loc[(sc,k)]
            rows.append([NAMES[sc],name]+[f"{r[v]:.{n}f}" for v,n in [("mean",1),("p95",1),("maximum",1),("gini",3),("distance",1),("done",2)]])
    table(s,["수요","정책","평균 대기(초)","P95(초)","최대 대기(초)","대기 지니계수","이동(층)","완료(명)"],rows,top=1.87,height=4.92,size=15)
    note(s,title,23,"요청받은 수요의 세 행을 함께 보여준다.","각 셀은 승객 스물네 명이 등장하는 기록을 먼저 요약한 뒤 여러 기록에 걸쳐 평균한 값입니다. 최대 대기도 각 기록의 최댓값을 평균했습니다. 완료 열에는 목적지에서 내린 승객만 셌습니다.")
    title="부록  ·  같은 기록에서의 B와 A 차이"
    s=new()
    def pm(q,precision=1):
        return f"{q.mean():+.{precision}f} ± {q.std():.{precision}f}"
    table(s,["수요","P95 (초)","평균 대기 (초)","총 이동 (층)","대기 12초 초과 (명)"],[
        [NAMES[sc]]+[pm(g[k],2 if k=="long" else 1) for k in ["p95","mean","distance","long"]]
        for sc in SCENES for g in [delta[delta.scene==sc]]],top=2.14,height=3.19)
    label(s,.87,5.82,11.56,.79,"PPO B − PPO A · 호출 기록별 차이의 평균 ± 표본 표준편차\n수요별 호출 기록은 30개이며, 각 기록에서 학습 시드 3개의 평균을 구한 뒤 두 정책의 차이를 계산했다.",18,GRAY)
    note(s,title,22,"급증의 P95 차이와 표준편차를 가리킨다.","같은 호출 기록끼리 짝을 지어서 B에서 A의 값을 뺐습니다. 급증에서 평균 차이는 B가 유리한 쪽이지만 기록 사이의 변동이 큽니다. 모든 급증 상황에서 비슷한 차이가 난다고 보기는 어렵습니다.")
    title="부록  ·  480초에 종료된 실행"
    s=new()
    rows=[]
    for k,name in [("Near",copy.NEAREST),("L0","PPO A"),("L1","PPO (λ=1)"),("L3","PPO B")]:
        g=df[df.policy==k]
        rows.append([name,f"{int(g.cut.sum())} / {len(g)}",int(g.unboarded.sum()),int(g.onboard.sum()),f"{int(g.censored_wait.sum()):,}"])
    table(s,["정책","480초 도달 / 전체 (회)","미탑승자 (명)","차내 승객 (명)","미탑승자 대기시간 합 (초)"],rows,top=1.97,height=3.51,widths=[2.2,2.3,2.1,2.3,2.96],size=16)
    label(s,.9,5.93,11.55,.45,"미탑승 승객의 대기시간은 호출 시각부터 평가 종료 시각까지로 계산했다.",19,GRAY)
    note(s,title,22,"미탑승 인원과 누적 대기가 모두 합계라는 점을 설명한다.","가까운 호기 우선은 모든 기록의 수송을 끝냈습니다. B는 스무 번 상한에 도달해서 모두 서른일곱 명이 타지 못했습니다. 이 사람들을 제외하면 대기가 짧아 보이기 때문에, 저희는 종료할 때까지 기다린 시간을 포함했습니다.")


if __name__=="__main__":
    main()
