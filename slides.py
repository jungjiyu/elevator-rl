from pathlib import Path
import json
import pandas as pd
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.oxml.xmlchemy import OxmlElement
from media import OUT, ROOT, NAMES
from sim import CFG, SCENES

prs = Presentation()
prs.slide_width,prs.slide_height = Inches(13.3333), Inches(7.5)
navy, teal, blue, gray, pale = "15314A","007A72","376AAC","53697B","E9F2F1"
notes = []


def color(s):
    return RGBColor.from_string(s)


def paint(run,size,bold=False,ink=navy):
    run.font.name = "맑은 고딕"
    run.font.size,run.font.bold,run.font.color.rgb = Pt(size),bold,color(ink)
    prop = run._r.get_or_add_rPr()
    prop.set("lang","ko-KR")
    ea = OxmlElement("a:ea")
    ea.set("typeface","맑은 고딕")
    prop.append(ea)


def box(s,x,y,w,h,msg,size=18,bold=False,ink=navy,fill=None):
    shape = s.shapes.add_textbox(*map(Inches,(x,y,w,h)))
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left,tf.margin_right = Inches(.07), Inches(.07)
    tf.margin_top = Inches(.03)
    if fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = color(fill)
    for i,line in enumerate(msg.split("\n")):
        p = tf.paragraphs[0] if not i else tf.add_paragraph()
        run = p.add_run()
        run.text=line
        paint(run,size,bold,ink)
    return shape


def slide(section,title,sub):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    n = len(prs.slides)
    box(s,.65,.30,12,.36,section,14,True,teal)
    box(s,.62,.83,12.2,.76,title,32,True)
    box(s,.65,1.65,12,.62,sub,17,False,gray)
    box(s,.65,7.02,11,.32,"강화학습 최종발표    /    엘리베이터 배차 실험",11,False,gray)
    box(s,12,7.00,.75,.34,f"{n:02d}",12,True,teal)
    return s


def note(s,title,sec,cue,body):
    content = f"## {len(notes)+1}. {title} ({sec}초)\n\n**화면 지시**  {cue}\n\n{body}"
    notes.append((sec,content))
    s.notes_slide.notes_text_frame.text = cue+"\n\n"+body


def table(s,headers,rows,top=2.45,height=3.35,widths=None):
    tb=s.shapes.add_table(len(rows)+1,len(headers),Inches(.73),Inches(top),Inches(11.85),Inches(height)).table
    if widths:
        for c,w in zip(tb.columns,widths):
            c.width=Inches(w)
    for i,row in enumerate([headers]+rows):
        for j,val in enumerate(row):
            cell=tb.cell(i,j)
            cell.fill.solid()
            cell.fill.fore_color.rgb=color(navy if i==0 else (pale if i%2 else "F7F9FA"))
            cell.vertical_anchor=MSO_ANCHOR.MIDDLE
            p=cell.text_frame.paragraphs[0]
            p.alignment=PP_ALIGN.CENTER
            r=p.add_run()
            r.text=str(val)
            paint(r,15 if len(headers)>4 else 17,i==0 or j==0,"FFFFFF" if i==0 else navy)


def foot(s,msg):
    box(s,.73,6.31,11.9,.6,msg,14,False,gray)


def chart(s,cats,series,kind,x,y,w,h,legend=True):
    data=CategoryChartData()
    data.categories=cats
    for name,vals in series:
        data.add_series(name,list(vals))
    c=s.shapes.add_chart(kind,*map(Inches,(x,y,w,h)),data).chart
    c.has_legend=legend
    if legend:
        c.legend.position=XL_LEGEND_POSITION.BOTTOM
        c.legend.include_in_layout=False
        c.legend.font.size=Pt(13)
    for ax in (c.category_axis,c.value_axis):
        ax.tick_labels.font.size=Pt(12)
        ax.tick_labels.font.name="맑은 고딕"
    for se,col in zip(c.series,["8495A5",blue,teal]):
        if kind==XL_CHART_TYPE.LINE:
            se.format.line.color.rgb=color(col)
            se.format.line.width=Pt(2.75)
        else:
            se.format.fill.solid()
            se.format.fill.fore_color.rgb=color(col)
    return c


def main():
    episodes=pd.read_csv(ROOT/"episodes.csv")
    means=episodes.groupby(["scene","policy"]).mean(numeric_only=True)
    diff=pd.read_csv(ROOT/"paired.csv").query("comparison=='L3-L0'").groupby("scene")
    case=json.loads((OUT/"demo.json").read_text())
    s=slide("연구 질문  /  효율과 장시간 대기","장기 대기 페널티는 급증 수요에서 P95를 줄였다",
            "5층 건물에서 같은 승객 24명의 호출을 재생해 두 PPO와 가까운 호기 우선 배차를 비교했다.")
    box(s,.8,2.65,6.6,1.20,"79.2 → 68.7초",46,True,teal)
    box(s,.85,4.04,6.2,1.2,"무작위 급증의 기록별 P95 평균\nPPO A (λ=0) → PPO B (λ=3)",20)
    box(s,7.45,2.83,5,2.5,"균등·출근형에서는 P95 증가\n\n가까운 호기 우선은 세 수요 모두에서 평균·P95·이동량이 가장 작았다.",21)
    foot(s,"과목명 [강화학습]     팀명 [입력]     발표자·팀원 [입력]     |     수요별 30기록, PPO별 학습 시드 3개")
    note(s,"연구 질문과 답",35,"왼쪽의 두 P95 수치를 가리킨다.","승객 스물네 명 중 오래 기다린 쪽을 보면 배차 정책의 차이가 드러납니다. 중간발표에서 저희는 장기 대기에 비용을 더하면 이 승객들의 대기가 줄어드는지 물었습니다. 급증 수요에서 P95는 79.2초에서 68.7초로 줄었습니다. 반면 균등 수요와 출근형에서는 늘었습니다. 어떤 배차 조건에서 나온 수치인지 먼저 보여드리겠습니다.")
    s=slide("환경  /  관측과 행동","2초마다 두 호기의 목표층을 고른다","5층 · 2대 · 정원 각 3명 · 시작 위치 1층과 5층")
    table(s,["결정 과정","시뮬레이터 규칙"],[
        ["관측 42개","호기별 층·방향·목표·인원·하차 요청·운행 상태, 층·방향별 대기 수와 최장 대기"],
        ["호기별 행동 6개","목표층 1–5층 또는 유지. 두 호기의 행동을 함께 선택"],
        ["이동과 승하차","한 층 이동 2초, 문 개폐 2초. 목표층에서 하차 후 선착순 탑승"],
        ["탑승객 우선","차내 요청 중 가장 가까운 층을 먼저 방문. 같은 층에서는 1호기부터 탑승 처리"]],height=3.55,widths=[2.3,9.55])
    foot(s,"정책은 호출 전 미래 수요와 대기 승객의 개별 목적층을 볼 수 없다. 층 번호는 발표에서 1–5층으로 표시한다.")
    note(s,"운행 환경",37,"표의 관측과 탑승객 우선 행을 가리킨다.","빈 차는 두 초마다 새 목표를 고르거나 기존 목표를 유지합니다. 현재 층의 대기 인원과 방향, 가장 오래 기다린 시간은 볼 수 있지만 탑승 전에는 승객의 개별 목적층을 모릅니다. 일단 승객이 타면 하차 요청을 보존하고 가장 가까운 목적층을 우선합니다. 두 차가 같은 층에 서도 같은 승객이 중복 탑승하지 않습니다. 이 제약은 다음 세 정책이 공유합니다.")
    s=slide("배차 정책  /  목적함수","12초를 넘겨 더 기다린 시간에 비용을 붙였다","대기는 호출부터 탑승까지, 수송 완료는 목적층 하차 시점으로 정의했다.")
    table(s,["정책","한 구간의 결정 또는 비용"],[
        ["Nearest-car","기존 픽업 배정을 유지하고, 오래된 미배정 호출층부터 가장 가까운 빈 호기 배정"],
        ["PPO A  ·  λ=0","승하차 직후 남은 대기 인원 × 2초"],
        ["PPO B  ·  λ=1 또는 3","A 비용 + λ × 해당 구간에서 기준 12초를 넘어 기다린 승객·초"]],height=2.9,widths=[3,8.85])
    box(s,.78,5.62,11.6,.64,"예  /  한 사람이 12초부터 14초까지 기다리면 A 비용은 2, λ=3의 B 비용은 8이다.",18,True,teal)
    foot(s,"보상 = −비용. 학습은 공통으로 보상을 50으로 나누고 γ=0.99를 적용했다. 평가에는 비할인 대기 초를 사용했다.")
    note(s,"기준선과 보상",37,"12초부터 14초까지의 사례를 짚는다.","가까운 호기 우선 정책은 호출을 맡은 차가 있으면 그 배정을 유지합니다. PPO A는 대기열에 남은 사람마다 매 구간의 경과 시간만큼 비용을 냅니다. B는 이미 열두 초를 넘긴 부분에 가중치를 더합니다. 예를 들어 열두 초부터 십사 초까지 한 사람이 기다리면 A 비용은 이, 가중치 삼인 B 비용은 팔입니다. 이 보상을 제외한 조건을 맞춰 학습했습니다.")
    s=slide("학습과 검증  /  실험 설계","9개 PPO를 각각 32,768스텝 학습했다","왼쪽은 훈련 중 에피소드 보상 추이로, 각 λ의 학습 시드 3개를 평균했다.")
    series=[]
    for w in CFG["lambdas"]:
        logs=[pd.read_csv(f"runs/lambda{w}_seed{seed}/progress.csv") for seed in CFG["seeds"]]
        series.append((f"λ={w}",sum(l["rollout/ep_rew_mean"] for l in logs)/3))
    curve=pd.DataFrame(dict(series),index=logs[0].index)
    curve.insert(0,"steps",logs[0]["time/total_timesteps"])
    curve.to_csv(OUT/"learning_curve.csv",index=False)
    chart(s,[str(i) if i%4==0 or i==1 else " " for i in range(1,17)],series,XL_CHART_TYPE.LINE,.68,2.45,6.85,3.46)
    box(s,.85,5.92,6.8,.35,"가로  업데이트(회, 1회=2,048스텝)    세로  원보상 합",13)
    box(s,7.72,2.49,4.85,3.6,"공통 MLP 128–128 · ReLU\n정책 출력 6+6개, 가치 출력 1개\n\n균등 / 출근형 / 무작위 급증\n모두 기록당 24명, 호출은 0–118초\n\n검증 각 8기록 → λ 선택\n최종 평가 각 30개 새 기록",18)
    foot(s,"학습률 3×10⁻⁴ · 배치 64 · rollout 16환경×128 · 업데이트당 4 epoch. λ에 따라 원보상 단위 비용이 달라진다.")
    note(s,"실험 설계와 검증",48,"왼쪽 곡선의 가로축과 오른쪽 검증·평가 분리를 가리킨다.","각 가중치에서 세 번 독립적으로 학습했습니다. 상태를 공통 은닉층 두 개에 통과시킨 후 두 차의 행동 분포와 상태 가치를 출력합니다. 왼쪽은 학습 중 보상이고 가중치마다 비용이 달라서 선의 높이로 배차 성능을 비교할 수 없습니다. 균등 수요는 층을 고르게 뽑고, 출근형은 호출의 약 팔십 퍼센트를 일층 출발로 만들었습니다. 급증은 스물네 명 중 열여섯 명을 무작위로 뽑은 열여섯 초 구간에 모았습니다. 검증 기록으로 가중치를 정한 뒤 세 정책에 같은 평가 호출을 재생했습니다.")
    s=slide("최종 평가  /  긴 대기","급증에서 B의 P95는 10.4초 줄었다","세로축은 기록별 대기시간 95백분위(초). 낮을수록 긴 대기가 짧다.")
    c=chart(s,list(NAMES.values()),[(lab,[means.loc[(sc,k),"p95"] for sc in SCENES]) for k,lab in [("Near","Nearest-car"),("L0","PPO A"),("L3","PPO B")]],XL_CHART_TYPE.COLUMN_CLUSTERED,.72,2.35,11.8,3.70)
    plot=c.plots[0]
    plot.has_data_labels=True
    plot.data_labels.number_format="0.0"
    plot.data_labels.position=XL_LABEL_POSITION.OUTSIDE_END
    plot.data_labels.font.size=Pt(14)
    c.value_axis.maximum_scale=100
    foot(s,"막대는 수요별 30기록 평균. PPO는 동일 기록의 학습 시드 3개를 먼저 평균했다. 기록 간 차이의 표준편차는 다음 장에 표시했다.")
    note(s,"수요별 P95",36,"회색 기준선과 급증의 파랑·초록 막대를 가리킨다.","회색은 가까운 호기 우선, 파랑은 A, 초록은 B입니다. 급증에서는 B가 A보다 10.4초 짧습니다. 출근형에서는 오히려 43.2초에서 47.6초로 늘었고 균등에서는 차이가 1초 미만입니다. 가까운 호기 우선은 가장 어려운 급증에서도 26.8초였습니다. 평균과 이동량도 같은 방향이었는지 이어서 보겠습니다.")
    s=slide("대응 비교  /  B에서 A를 뺀 값","급증에서는 평균 대기와 이동량도 함께 줄었다","각 기록에서 두 정책의 차이를 계산했다. 음수는 B에서 감소했다는 뜻이다.")
    def pm(series):
        places=2 if series.name=="long" else 1
        return f"{series.mean():+.{places}f} ± {series.std():.{places}f}"
    table(s,["수요","Δ P95 (초)","Δ 평균 (초)","Δ 이동 (층)","Δ 12초 초과 (명)"],[
        [NAMES[sc]]+[pm(diff.get_group(sc)[k]) for k in ["p95","mean","distance","long"]] for sc in SCENES],height=2.85)
    box(s,.8,5.6,11.8,.6,"급증의 12초 초과 승객 수는 11.89명에서 11.84명으로 거의 같았다.",19,True,teal)
    foot(s,"수요별 30개 대응 차이의 평균 ± 표본 표준편차. PPO는 기록별 시드 3개 평균. 12초 초과 인원은 기록당 24명 기준.")
    note(s,"효율과 장기 대기",43,"급증 행을 따라 P95, 평균 대기, 이동량을 짚는다.","급증에서는 평균도 약 1.4초 줄고 이동량도 약 9.8층 줄었습니다. 예상했던 평균 대기나 이동량의 대가는 여기서는 관찰되지 않았습니다. 다만 열두 초를 넘긴 인원은 거의 같습니다. 더하기 빼기 기호 뒤는 기록 간 표준편차입니다. 실제로 B의 P95가 짧아진 급증 기록은 서른 개 중 열네 개였습니다. 다음 장에서 가장 오래 기다린 승객과 전체 승객의 격차도 보겠습니다.")
    s=slide("승객 분포  /  무작위 급증","B의 최대 대기는 줄고 Gini는 소폭 올랐다","최대 대기는 기록에서 가장 오래 기다린 승객 한 명을, Gini는 24명 전체의 상대적인 대기 격차를 본다.")
    table(s,["정책","평균 대기 (초)","최대 대기 (초)","Gini (0–1)","이동 (층)","완료 (명/24명)"],[
        [label]+[f"{means.loc[('surge',k),v]:.{precision}f}" for v,precision in [("mean",1),("maximum",1),("gini",3),("distance",1),("done",2)]]
        for k,label in [("Near","Nearest-car"),("L0","PPO A"),("L3","PPO B")]],height=2.85)
    box(s,.8,5.55,11.7,.65,"한 번의 긴 대기가 짧아져도 전체 승객 사이의 상대 격차가 작아진다고 단정하기 어렵다.",17,True,teal)
    foot(s,"급증 수요 30기록 평균. PPO는 기록별 학습 시드 3개 평균. 미탑승자는 종료까지의 관측 대기를 사용했다.")
    note(s,"급증에서의 분포와 완료",32,"최대 대기 열과 Gini 열을 차례로 가리킨다.","급증 기록에서 가장 오래 기다린 사람의 대기는 A의 약 백십육 초에서 B의 약 백구 초로 줄었습니다. 반면 스물네 명 사이의 상대적인 격차를 보여주는 지니계수는 조금 올랐습니다. 장기 대기 비용은 기준을 넘긴 시간에 붙고, 승객들 사이의 격차를 직접 줄이는 항은 없기 때문입니다. 따라서 P95 하나로 공정성이 전반적으로 좋아졌다고 말하기 어렵습니다. 가중치를 다르게 주었을 때도 살펴보겠습니다.")
    s=slide("민감도  /  λ 선택","검증에서 선택한 λ=3의 효과는 수요에 따라 달랐다","검증 우선순위는 기록당 미탑승 인원, 동률이면 P95였다. 최종 평가 전에 λ=3을 확정했다.")
    val=pd.read_csv("results/validation/episodes.csv")
    table(s,["λ","검증 미탑승 (명)","검증 P95 (초)","평가 균등 P95","평가 출근 P95","평가 급증 P95"],[
        [w,f"{val[val.policy==f'L{w}'].unboarded.mean():.2f}",f"{val[val.policy==f'L{w}'].p95.mean():.1f}"]+[f"{means.loc[(sc,'L'+str(w)),'p95']:.1f}" for sc in SCENES] for w in CFG["lambdas"]],height=2.8)
    box(s,.8,5.54,12,.7,"급증 B의 시드별 P95    66.3초  /  53.8초  /  86.1초",21,True,teal)
    foot(s,"검증 3수요×8기록, 평가 수요별 30기록. 표의 PPO 수치는 각 3시드 평균, 평가 P95 단위는 초. 후보는 양의 λ 두 개.")
    note(s,"가중치와 시드",38,"검증 미탑승 열과 급증 시드별 수치를 가리킨다.","검증에서는 양의 가중치 후보 일과 삼 중에서 기록당 미탑승자가 더 적은 삼을 선택했습니다. 급증 평가에서 가중치 일의 P95는 80초로 A보다 조금 길었습니다. 가중치를 키울 때 성능이 일정하게 변한다고 보기는 어렵습니다. 선택한 B도 급증에서 학습 시드에 따라 53.8초부터 86.1초까지 차이가 났습니다. 이제 같은 호출의 실제 운행 장면을 보겠습니다.")
    s=slide("동일 기록 재생  /  demo.mp4","같은 4층 승객의 대기는 26초와 2초였다","무작위 급증 · 기록 202019 · 학습 시드 11 · 승객 #8 · 4층에서 3층으로 이동")
    table(s,["정책","호출","탑승","하차","대기"],[["PPO A","36초","62초","66초","26초"],["PPO B","36초","38초","42초","2초"]],height=2.45)
    link=box(s,.78,5.37,6,.67,"▶  동일 호출 2D 영상 재생",23,True,teal)
    link.click_action.hyperlink.address="demo.mp4"
    foot(s,"시뮬레이션 30–70초 구간을 4배속으로 재생한다. 같은 폴더의 demo.mp4를 별도로 열 수 있다.")
    note(s,"같은 승객 시연",40,"표를 짚은 뒤 demo.mp4를 재생한다(11초). 영상 종료 후 다음 문장을 이어 읽는다.","영상의 양쪽 시계와 호출은 같습니다. 승객 팔 번은 삼십육 초에 사층에서 삼층으로 가려고 호출합니다. 왼쪽 A는 육십이 초에 태우고 오른쪽 B는 삼십팔 초에 태웁니다. 이 승객에서는 스물네 초 차이가 납니다. 같은 기록에서 탑승 시각 차이가 큰 승객을 골랐으므로 이 장면을 전체 평균으로 해석할 수는 없습니다. 다음에는 B가 놓친 승객을 보겠습니다.")
    s=slide("예외 분석  /  수송 완료","급증 기록 하나에서 B는 5층 승객 5명을 남겼다","기록 202028 · 학습 시드 37 · 480초 종료 · 수송 완료 19/24명")
    table(s,["평가 전체","상한 도달 / 실행","미탑승 합계","차내 잔류","미탑승 누적 대기"],[
        [lab,f"{int(g.cut.sum())} / {len(g)}",f"{int(g.unboarded.sum())}명",f"{int(g.onboard.sum())}명",f"{int(g.censored_wait.sum()):,}초"] for k,lab in [("Near","Nearest-car"),("L0","PPO A"),("L3","PPO B")] for g in [episodes[episodes.policy==k]]],height=2.55)
    box(s,.8,5.24,12,.8,"마지막 24초 동안 두 차는 비어 있었고 1–3층에 머물렀다. 5층의 대기열은 5명 그대로였다.",17,True,teal)
    foot(s,"상한에 걸린 실행도 포함했다. 미탑승 대기는 종료 시점까지 누적한 하한이다. 합계는 시드별 반복을 포함한다.")
    note(s,"실패 로그와 집계",43,"마지막 24초의 운행 설명과 미탑승 누적 대기 열을 가리킨다.","급증에서 평균적으로 나아진 B도 특정 기록에서는 다섯 명을 끝까지 태우지 못했습니다. 승객 로그를 보면 다섯 명 모두 오층에서 기다렸습니다. 마지막 스물네 초에 두 차는 비어 있으면서 일층부터 삼층까지만 움직였습니다. 로그로 확인되는 원인은 그 시간에 차가 호출층에 도착하지 않은 것입니다. 왜 신경망이 이런 행동을 골랐는지는 추가 실험이 필요합니다. 전체 비교에는 이 승객들도 종료 시점까지의 대기시간으로 포함했습니다. 이 한계를 염두에 두고 결론을 말씀드리겠습니다.")
    s=slide("결론  /  적용 범위","급증의 긴 대기는 완화됐지만 기준선이 앞섰다","평균, P95, 기준 초과 인원, 수송 완료를 함께 봐야 보상 변경의 효과를 설명할 수 있다.")
    box(s,.82,2.63,3.18,2.55,"26.8초",35,True,teal)
    box(s,.85,3.62,3.25,1.65,"급증 Nearest-car P95\n90기록 모두 수송 완료",17)
    box(s,4.48,2.63,3.35,1.1,"−10.4초",35,True,blue)
    box(s,4.51,3.62,3.52,1.7,"급증 B−A P95\n12초 초과 인원은 비슷",17)
    box(s,8.41,2.63,3.48,1.1,"20 / 270",35,True)
    box(s,8.44,3.62,3.65,1.7,"B의 종료 상한 도달 실행\n남은 승객의 대기는 하한",17)
    foot(s,"5층·2대, 고정 수요량과 T=12초, 학습 시드 3개에서의 결과다. 임계시간·학습량·수요량 변화는 후속 검증 대상이다.")
    note(s,"결론과 한계",32,"세 숫자를 왼쪽부터 가리키며 마무리한다.","이 환경에서 가장 짧은 대기와 가장 적은 이동량을 기록한 정책은 가까운 호기 우선이었습니다. PPO끼리 비교하면 급증 수요에서 장기 대기 페널티가 P95를 낮췄지만 기준 초과 인원은 비슷했고 일부 실행은 수송을 마치지 못했습니다. 다섯 층, 스물네 명, 열두 초 임계값과 이번 학습량에서 얻은 결론입니다. 다른 수요 강도와 더 긴 학습에서도 같은 경향이 유지되는지가 다음 질문입니다. 감사합니다.")
    prs.save(OUT/"presentation.pptx")
    total=sum(n for n,_ in notes)
    (OUT/"script.md").write_text(f"# 엘리베이터 배차 최종발표 대본\n\n총 {len(notes)}장 · 발표시간 미지정 · 리허설 예상 {total//60}분 {total%60}초(영상 포함)\n\n"+"\n\n".join(t for _,t in notes)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
