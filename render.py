"""Render the native deck through desktop PowerPoint, then inspect its exported PDF."""
from pathlib import Path
import json
import subprocess
import imageio_ffmpeg
import pymupdf
import win32com.client
from PIL import Image, ImageOps, ImageDraw
from pptx import Presentation

out=Path("final").resolve()
dest=out/"rendered"
dest.mkdir(exist_ok=True)
app=win32com.client.DispatchEx("PowerPoint.Application")
deck=app.Presentations.Open(str(out/"presentation.pptx"),ReadOnly=True,WithWindow=False)
try:
    deck.SaveAs(str(out/"presentation.pdf"),32)
finally:
    deck.Close()
    if app.Presentations.Count==0:
        app.Quit()
doc=pymupdf.open(out/"presentation.pdf")
prs=Presentation(out/"presentation.pptx")
script=(out/"script.md").read_text(encoding="utf8")
assert len(doc)==len(prs.slides)==script.count("\n## ")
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
subprocess.run([cmd,"-loglevel","error","-y","-ss","4","-i",str(out/"demo.mp4"),"-frames:v","1",str(dest/"video-frame.jpg")],check=True)
print(probe.stderr.split("Duration:")[1].splitlines()[0])
print(len(doc),"slides rendered and text checked")
