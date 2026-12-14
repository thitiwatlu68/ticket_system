"""Standalone SVG overview of the implemented architecture; no external renderer required."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree

out = Path(__file__).resolve().parents[1] / 'docs' / 'task-02' / 'architecture-current.svg'
svg = Element('svg', {'xmlns':'http://www.w3.org/2000/svg','viewBox':'0 0 1240 680','role':'img','aria-labelledby':'title desc'})
SubElement(svg,'title',{'id':'title'}).text='Smart Order — Django, FastAPI, WebSocket, PostgreSQL'
SubElement(svg,'desc',{'id':'desc'}).text='Four users access one Nginx gateway. Django renders pages, FastAPI owns business data and emits WebSocket events after PostgreSQL commits.'
defs=SubElement(svg,'defs')
marker=SubElement(defs,'marker',{'id':'arrow','viewBox':'0 0 10 10','refX':'9','refY':'5','markerWidth':'7','markerHeight':'7','orient':'auto-start-reverse'})
SubElement(marker,'path',{'d':'M 0 0 L 10 5 L 0 10 z','fill':'#746a61'})
SubElement(svg,'rect',{'width':'1240','height':'680','fill':'#fffaf4'})

def text(x,y,value,size=16,weight='400',color='#302a24'):
    SubElement(svg,'text',{'x':str(x),'y':str(y),'font-family':'Noto Sans Thai, Tahoma, sans-serif','font-size':str(size),'font-weight':weight,'fill':color}).text=value

def box(x,y,w,h,title,lines,color='#ffffff'):
    SubElement(svg,'rect',{'x':str(x),'y':str(y),'width':str(w),'height':str(h),'rx':'14','fill':color,'stroke':'#ded2c5'})
    text(x+18,y+30,title,19,'700')
    for i,line in enumerate(lines):
        text(x+18,y+56+i*23,line,14,color='#645d55')

def line(points,label=None,lx=0,ly=0):
    SubElement(svg,'path',{'d':points,'fill':'none','stroke':'#746a61','stroke-width':'1.6','marker-end':'url(#arrow)'})
    if label:
        text(lx,ly,label,12,color='#645d55')

text(32,36,'Smart Order / ร้านครัวนนท์',27,'700')
text(32,61,'Implemented architecture • TASK-02 • 12 December 2026',14,color='#645d55')
actors=[('ลูกค้า','เมนู • วัตถุดิบ • ตะกร้า • บิล'),('หน้าร้าน','เปิดโต๊ะ • เสิร์ฟ • ยืนยันรับเงิน'),('ครัว','รับงาน • ทำเสร็จรายจาน • ของหมด'),('เจ้าของร้าน','ผู้ใช้ • เมนู • ค่าใช้จ่าย • รายงาน')]
for i,(name,detail) in enumerate(actors):
    y=90+i*127
    box(30,y,275,94,name,[detail])
    center=y+47
    line(f'M 305 {center} L 335 {center} L 335 326 L 375 326')
box(375,266,183,121,'Nginx gateway',['HTTP :8000','Same origin'], '#ffe6ba')
box(625,100,241,110,'Django ASGI',['Templates / Responsive UI','QR table redirect via API'])
box(625,276,241,132,'FastAPI',['REST /api/v1 • JWT / RBAC','Business transactions','WS hub: one worker'], '#e7f3e9')
box(625,486,241,103,'Static assets',['CSS • JavaScript • SVG','Local photos / Thai font'])
box(940,266,270,126,'PostgreSQL 16',['Constraints • snapshots • logs','One business database','Private Docker network'])
box(940,475,270,114,'WebSocket /ws',['front / kitchen / session:id','After commit → client refresh','No replay / no bank API'])
line('M 558 294 L 587 294 L 587 155 L 625 155','Page GET',570,133)
line('M 558 326 L 625 326','/api/v1',564,314)
line('M 558 358 L 587 358 L 587 538 L 625 538','/static',569,462)
line('M 746 210 L 746 276','Internal QR lookup',758,245)
line('M 866 327 L 940 327','SQL',885,315)
line('M 866 374 L 905 374 L 905 532 L 940 532','Emit',908,458)
text(32,649,'Current behavior is documented separately from planned payment/clear/move/merge/split workflows.',15,color='#645d55')
ElementTree(svg).write(out,encoding='utf-8',xml_declaration=True)
print('Rendered architecture-current.svg')
