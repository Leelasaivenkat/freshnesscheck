"""Optional Pillow visual, generated entirely from the actual report JSON (no fabricated values)."""
import json,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
src=Path(sys.argv[1] if len(sys.argv)>1 else 'docs/demo-report.json');out=Path(sys.argv[2] if len(sys.argv)>2 else 'docs/overview.png');r=json.loads(src.read_text())
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def ft(n,b=False):return ImageFont.truetype(BOLD if b else FONT,n)
im=Image.new('RGB',(1600,1010),'#0b1726');d=ImageDraw.Draw(im)
def tx(x,y,v,n=26,c='#e9f4f7',b=False):d.text((x,y),str(v),font=ft(n,b),fill=c)
def panel(x,y,w,h,fill='#13283a',edge='#284b60'):d.rounded_rectangle((x,y,x+w,y+h),radius=18,fill=fill,outline=edge,width=2)
def line(x,y,x2,y2):d.line((x,y,x2,y2),fill='#29485b',width=2)
colors={'accepted':'#62ddba','disagreement':'#f4a39a','insufficient':'#edbc72'}
tx(48,30,'DATA QUALITY GATE  /  OFFLINE SYNTHETIC DEMO',20,'#6de0c5',True);tx(48,68,'FreshnessCheck',60,b=True);tx(48,145,'Freshness, agreement and traceable evidence — before a value reaches a dashboard.',25,'#9db8c9');tx(48,189,'DECISION CLOCK  '+r['as_of'],18,'#b6cbd8',True)
for i,k in enumerate(('accepted','disagreement','insufficient','input_rows')):
 x=48+380*i;panel(x,235,350,124);tx(x+20,249,k.replace('_',' ').upper(),18,colors.get(k,'#92b5ce'),True);tx(x+20,282,r['summary'][k],51,b=True)
panel(48,391,1504,532);tx(70,407,'Reconciliation queue',27,b=True);tx(70,447,'Only decisions passing configured freshness + agreement checks expose a median.',20,'#a8bfce')
cols=[70,355,627,825,1110];headers=['EXPECTED FACT','STATUS','FRESH SOURCES','DERIVED VALUE','WHY']
for x,h in zip(cols,headers):tx(x,492,h,17,'#88a9ba',True)
line(70,524,1532,524)
for i,f in enumerate(r['facts']):
 y=538+i*60;status=f['status'];d.rounded_rectangle((59,y-2,1541,y+54),radius=8,fill='#102334' if i%2==0 else '#152a3c');tx(cols[0],y+5,f['entity'],23,b=True);tx(cols[0]+104,y+8,f['metric'].replace('_',' '),17,'#a9bfcc');tx(cols[1],y+7,status.upper(),19,colors[status],True);tx(cols[2],y+4,f"{f['fresh_source_count']} / {f['min_sources']}",25,b=True);val=f['consensus_median'];tx(cols[3],y+6,(val+' '+f['unit']) if val is not None else 'WITHHELD',21,colors[status],True)
 if status=='accepted':why=f"Spread {f['spread']} ≤ {f['tolerance']}"
 elif status=='disagreement':why=f"Spread {f['spread']} > {f['tolerance']}"
 else:why='Not enough comparable sources'
 tx(cols[4],y+9,why,18,'#bccfda')
tx(48,945,'Illustrative service-plan data only. Median ≠ a live quote. Full source hashes and row decisions in JSON.',18,'#91adbe');im.save(out)
