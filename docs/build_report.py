"""Generate the draft PDF; only docs tooling requires reportlab."""
from pathlib import Path
import os
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit
from reportlab.lib.pagesizes import A4

ROOT=Path(__file__).resolve().parent
font_dir=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
regular=font_dir/"arial.ttf"
bold=font_dir/"arialbd.ttf"
if not regular.exists():
    regular=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    bold=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
pdfmetrics.registerFont(TTFont("Body",str(regular)))
pdfmetrics.registerFont(TTFont("Bold",str(bold)))
W,H=A4
navy=HexColor("#10243A"); teal=HexColor("#097D76"); gray=HexColor("#466073"); light=HexColor("#E9F3F2")
c=canvas.Canvas(str(ROOT/"TRACE_Lite_draft.pdf"),pagesize=A4)
c.setTitle("TRACE Lite | Balakailar | Черновик отчёта")
pages=(ROOT/"REPORT_DRAFT.md").read_text(encoding="utf-8-sig").split("---PAGE---")
def block(text,y,font,size,leading,color,max_width=W-100):
    c.setFont(font,size); c.setFillColor(color)
    lines=simpleSplit(text,font,size,max_width)
    for line in lines:
        if y<64: raise ValueError("Text overflows page")
        c.drawString(50,y,line); y-=leading
    return y
for number,page in enumerate(pages,1):
    c.setFillColor(navy); c.rect(0,H-91,W,91,fill=1,stroke=0)
    c.setFillColor(HexColor("#6BE5D4")); c.rect(50,H-78,52,3,fill=1,stroke=0)
    c.setFont("Bold",10); c.setFillColor(white); c.drawString(50,H-27,"QUATATHON 2027  /  BALAKAILAR")
    c.setFont("Body",9); c.drawRightString(W-50,H-27,"TRACE LITE • ЧЕРНОВИК")
    y=H-56
    lines=[x.strip() for x in page.strip().splitlines() if x.strip()]
    heading=lines.pop(0).lstrip("# ")
    c.setFont("Bold",23); c.drawString(50,y,heading)
    y=H-119
    for text in lines:
        if text.startswith("### "):
            y-=11; y=block(text[4:],y,"Bold",12.5,17,teal); y-=5
        elif text.startswith("## "):
            y=block(text[3:],y,"Bold",14,19,navy); y-=5
        else:
            # wrap with comfortable margins; a light divider for statistics
            if " | " in text and ("операций" in text or "высокий" in text):
                line_count=len(simpleSplit(text,"Bold",10.4,W-100))
                height=15*line_count+9
                c.setFillColor(light); c.roundRect(46,y+8-height,W-92,height,5,fill=1,stroke=0)
                y=block(text,y,"Bold",10.4,15,navy); y-=11
            else:
                y=block(text,y,"Body",10.6,15.3,navy); y-=4
    if number==3 and y>235:
        import math
        y-=12
        c.setFont("Bold",11); c.setFillColor(teal); c.drawString(50,y,"Схема замкнутого потока")
        top=y-37; bottom=top-79
        nodes=[(147,top,"ACC0188"),(449,top,"ACC0007"),(449,bottom,"ACC0018"),(147,bottom,"ACC0005")]
        amounts=["214 000","211 900","209 800","207 700"]
        for i,(x1,y1,_) in enumerate(nodes):
            x2,y2,_=nodes[(i+1)%4]; dx=x2-x1; dy=y2-y1; d=math.hypot(dx,dy); ux=dx/d; uy=dy/d
            offset1=58 if dx else 15; offset2=offset1+3
            sx,sy=x1+ux*offset1,y1+uy*offset1; ex,ey=x2-ux*offset2,y2-uy*offset2
            c.setStrokeColor(teal); c.setFillColor(teal); c.setLineWidth(1.5); c.line(sx,sy,ex,ey)
            path=c.beginPath(); path.moveTo(ex,ey); path.lineTo(ex-ux*7-uy*4,ey-uy*7+ux*4); path.lineTo(ex-ux*7+uy*4,ey-uy*7-ux*4); path.close(); c.drawPath(path,fill=1,stroke=0)
            c.setFont("Body",9);c.setFillColor(navy)
            if dx: c.drawCentredString((x1+x2)/2,(y1+y2)/2+7,amounts[i]+" ₸")
            else: c.drawString(x1+9,(y1+y2)/2,amounts[i]+" ₸")
        for x,ypos,label in nodes:
            c.setStrokeColor(teal);c.setFillColor(light);c.roundRect(x-55,ypos-13,110,26,6,fill=1,stroke=1)
            c.setFillColor(navy);c.setFont("Bold",10);c.drawCentredString(x,ypos-3.5,label)
    c.setStrokeColor(HexColor("#D8E3E5")); c.line(50,49,W-50,49)
    c.setFont("Body",9); c.setFillColor(gray); c.drawString(50,32,"Синтетические данные • Приоритет проверки, не обвинение")
    c.drawRightString(W-50,32,f"{number} / {len(pages)}")
    c.showPage()
c.save()
print(f"Generated {len(pages)} pages")

