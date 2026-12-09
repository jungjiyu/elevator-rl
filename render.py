"""Render the native deck through desktop PowerPoint, then inspect its exported PDF."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from media import video_time, font, DURATION
import json
import subprocess
import imageio_ffmpeg
import pymupdf
import win32com.client
import pythoncom
import win32gui
from PIL import Image, ImageOps, ImageDraw
from pptx import Presentation

out=Path("final").resolve()
dest=out/"rendered"
dest.mkdir(exist_ok=True)
def powerpoint():
    # A desktop session can already own PowerPoint without registering it in the ROT.
    frame=win32gui.FindWindow("PPTFrameClass",None)
    if frame:
        mdi=win32gui.FindWindowEx(frame,0,"MDIClient",None)
        view=win32gui.FindWindowEx(mdi,0,"mdiClass",None) if mdi else 0
        if view:
            result=win32gui.SendMessageTimeout(view,0x003D,0,-16,2,1000)[1]
            if result:
                dispatch=pythoncom.ObjectFromLresult(result,pythoncom.IID_IDispatch,0)
                return win32com.client.Dispatch(dispatch).Application,False
    return win32com.client.DispatchEx("PowerPoint.Application"),True


app,created=powerpoint()
deck=app.Presentations.Open(str(out/"elevator-final.pptx"),ReadOnly=True,WithWindow=False)
try:
    deck.SaveAs(str(out/"presentation.pdf"),32)
finally:
    deck.Close()
    if created and app.Presentations.Count==0:
        app.Quit()
doc=pymupdf.open(out/"presentation.pdf")
prs=Presentation(out/"elevator-final.pptx")
script=(out/"script.md").read_text(encoding="utf8")
assert len(doc)==len(prs.slides)==script.count("\n## ")
with ZipFile(out/"elevator-final.pptx") as archive:
    assert any(archive.read(n)==(out/"demo.mp4").read_bytes() for n in archive.namelist() if n.endswith(".mp4"))
assert prs.slides[1]._element.xpath(".//p:video/p:cMediaNode/p:cTn/p:stCondLst/p:cond")[0].get("delay")=="0"
sheet=Image.new("RGB",(1000,((len(doc)+1)//2)*305),"#ccd4da")
for i,page in enumerate(doc):
    pdftext="".join(page.get_text().split())
    for shape in prs.slides[i].shapes:
        if shape.has_text_frame:
            for para in shape.text_frame.paragraphs:
                s="".join(para.text.split())
                assert s in pdftext,(i+1,s)
        if shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    assert "".join(cell.text.split()) in pdftext,(i+1,cell.text)
    pix=page.get_pixmap(matrix=pymupdf.Matrix(1.5,1.5))
    im=Image.frombytes("RGB",(pix.width,pix.height),pix.samples)
    im.save(dest/f"slide-{i+1:02d}.png")
    sheet.paste(ImageOps.contain(im,(490,285)),((i%2)*500,(i//2)*305))
sheet.save(dest/"overview.jpg",quality=92)
case=json.loads((out/"demo.json").read_text())
cmd=imageio_ffmpeg.get_ffmpeg_exe()
probe=subprocess.run([cmd,"-hide_banner","-i",str(out/"demo.mp4"),"-f","null","-"],capture_output=True,text=True,check=True)
# Compare actual H.264 frames at common-clock instants before and after boarding.
collage=Image.new("RGB",(1536,343),"#FFFFFF")
draw=ImageDraw.Draw(collage)
for i,t in enumerate((37,39,63)):
    raw=subprocess.run([cmd,"-loglevel","error","-ss",str(video_time(t)),"-i",str(out/"demo.mp4"),
                        "-frames:v","1","-f","image2pipe","-vcodec","png","pipe:1"],capture_output=True,check=True).stdout
    frame=Image.open(BytesIO(raw)).convert("RGB")
    assert frame.size==(1280,720)
    if t==39:
        frame.save(dest/"video-frame.jpg",quality=95)
    collage.paste(frame.resize((512,288),Image.Resampling.LANCZOS),(512*i,4))
    draw.text((512*i+15,302),["37초   두 승객 모두 4층","39초   오른쪽 승객 탑승","63초   왼쪽 승객 탑승"][i],
              font=font(23,True),fill="#22344B")
collage.save(dest/"video-comparison.jpg",quality=96)
print(probe.stderr.split("Duration:")[1].splitlines()[0])
print(len(doc),"slides rendered and text checked; movie embedded with automatic playback")
