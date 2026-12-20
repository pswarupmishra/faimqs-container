"""Build the published working guide from the same content used by the app.
Run with a Python runtime containing reportlab and Pillow.
"""
import json,shutil
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Image,Table,TableStyle,PageBreak,KeepTogether
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
ROOT=Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/'frontend/src/documentation-content.json').read_text())
ASSETS=ROOT/'frontend/public/docs'
OUTPUT=ROOT/'output/pdf/FAIQMS-Working-Guide.pdf'
OUTPUT.parent.mkdir(parents=True,exist_ok=True)
NAVY=colors.HexColor('#183350');BLUE=colors.HexColor('#0071e3');MUTED=colors.HexColor('#65768b');LINE=colors.HexColor('#dde5ef')
styles=getSampleStyleSheet()
for name,size,leading,color in [('BodyText',10,15,NAVY),('Title',29,34,NAVY),('Heading1',21,26,NAVY),('Heading2',14,19,NAVY)]:
 styles[name].fontName='Helvetica-Bold' if name!='BodyText' else 'Helvetica';styles[name].fontSize=size;styles[name].leading=leading;styles[name].textColor=color
styles.add(ParagraphStyle(name='Small',fontName='Helvetica',fontSize=8,leading=11,textColor=MUTED,spaceAfter=8))
styles.add(ParagraphStyle(name='Cell',fontName='Helvetica',fontSize=8,leading=10.5,textColor=NAVY))
styles.add(ParagraphStyle(name='CellHead',fontName='Helvetica-Bold',fontSize=8,leading=10.5,textColor=colors.white))
styles.add(ParagraphStyle(name='Kicker',fontName='Helvetica-Bold',fontSize=9,leading=13,textColor=BLUE,spaceAfter=9))
W,H=A4;WIDTH=W-76
story=[]
def p(text,style='BodyText'):return Paragraph(escape(text),styles[style])
def add(text,style='BodyText'):story.append(p(text,style));story.append(Spacer(1,7))
def title(kicker,heading):add(kicker.upper(),'Kicker');add(heading,'Heading1')
def photo(filename,caption,maxheight=315):
 path=ASSETS/filename
 if not path.exists():raise FileNotFoundError(path)
 width,height=ImageReader(str(path)).getSize();scale=min(WIDTH/width,maxheight/height)
 story.append(Image(str(path),width=width*scale,height=height*scale,hAlign='LEFT'));story.append(Spacer(1,7));add(caption,'Small')
def box(text):
 table=Table([[p(text)]],colWidths=[WIDTH]);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#edf4fe')),('BOX',(0,0),(-1,-1),.6,LINE),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]));story.append(table);story.append(Spacer(1,12))
def grid(headers,rows,widths):
 breaks={'SAMPLING_IN_PROGRESS':'SAMPLING_IN_<br/>PROGRESS','SAMPLE_SENT_TO_LAB':'SAMPLE_SENT_<br/>TO_LAB','ACCEPTED_WITH_DEVIATION':'ACCEPTED_WITH_<br/>DEVIATION','CONDITIONALLY_ACCEPTED':'CONDITIONALLY_<br/>ACCEPTED'}
 values=[[p(x,'CellHead') for x in headers]]+[[Paragraph(breaks[x],styles['Cell']) if x in breaks else p(x,'Cell') for x in row] for row in rows]
 table=Table(values,colWidths=widths,repeatRows=1,hAlign='LEFT');table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f7fb')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.4,LINE),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story.append(table);story.append(Spacer(1,12))
def page():story.append(PageBreak())
def running(canvas,doc):
 canvas.saveState();canvas.setFillColor(BLUE);canvas.rect(0,H-6,W,6,fill=1,stroke=0)
 canvas.drawImage(str(ROOT/'frontend/public/jsw-group-logo.webp'),38,H-47,width=54,height=28,preserveAspectRatio=True,mask='auto')
 canvas.setFillColor(MUTED);canvas.setFont('Helvetica',8);canvas.drawRightString(W-38,H-31,'FAIQMS | OPERATIONS WORKING GUIDE')
 canvas.setStrokeColor(LINE);canvas.line(38,32,W-38,32);canvas.setFont('Helvetica',7.5);canvas.drawString(38,20,'Updated 20 December 2026 | Demonstration screenshots');canvas.drawRightString(W-38,20,f'{doc.page}');canvas.restoreState()
add('STORE / LABORATORY / QUALITY','Kicker');add('From receipt to\nfinal sample','Title');add('FAIQMS working guide','Heading2')
add('Create and track samples, submit and approve results, record the quality disposition, and close sampling with a final designation.')
box('Two independent controls: Quality disposition determines release. Mark sample as final closes sampling for the entire material identity. Neither is a substitute for the other.')
grid(['Stage','Operator objective'],[['01 Intake','Create receipt, confirm specification and submit for sampling.'],['02 Sampling','Create sample, collect, dispatch, receive and start testing.'],['03 Laboratory','Enter values, review evaluation, save and submit results.'],['04 Quality','Approve results; accept, classify deviation/conditional use or reject.'],['05 Final designation','Verify latest approved sample, mark final and check the recorded user/time.']],[95,WIDTH-95])
photo('user-batch-record.png','Current Batch Quality Record. Different demonstration receipts illustrate different workflow stages; these are not screenshots of one continuously processed batch.',220)
add('Use the application with your authorised role. Chemistry values in demo screenshots are illustrative; use the receipt\'s configured specification, never limits copied from this guide.','Small')
for index,step in enumerate(DATA['steps'],1):
 page();title(f'Working procedure {index:02d}',step['title'])
 for n,item in enumerate(step['items'],1):add(f'{n}. {item}')
 photo(step['image'],step['caption'])
 if index==2:box('Sample progression: CREATED > COLLECTED > SENT_TO_LAB > RECEIVED_AT_LAB > TESTING > RESULTS_SUBMITTED > RESULTS_APPROVED. A batch may contain multiple samples; always verify the selected sample number.')
 if index==4:box('Do not confuse approval with acceptance. Approve Lab Results makes analytical evidence ready for Quality review; the batch remains BLOCKED until an authorised acceptance disposition sets RELEASED.')
 if index==6:box('Final marking is deliberately irreversible in the normal UI. It prevents additional samples and resampling for every sequence of this material identity. It does not change the release state.')
page();title('Status reference 01','Receipt quality and workflow')
add('Receipt inspection status combines progress stages and the eventual batch decision. The release state is a separate field. Status identifiers below are stored values.','Small')
grid(['Receipt status','Meaning','Action / interpretation','Release'],DATA['receiptStatuses'],[110,174,WIDTH-352,68])
page();title('Status reference 02','Sample, result and release states')
grid(['Sample status','Meaning','Next action'],DATA['sampleStatuses'],[110,185,WIDTH-295])
add('Release state','Heading2');grid(['State','Meaning'],DATA['releaseStates'],[90,WIDTH-90])
add('Analytical evidence and final designation','Heading2');grid(['Dimension','Meaning'],DATA['resultStates'],[122,WIDTH-122])
page();title('Using the updated application','Reporting, verification and troubleshooting')
add('In-app reports: choose Plant / SMS / Store and All samples, Marked final samples, or Latest samples only. Latest report scope includes all samples on the highest receipt sequence across all dates. Final marking eligibility, by contrast, selects only the latest individual sample on that sequence.')
add('Header filters: use text, =exact or numeric comparisons such as >=100. Paged grids apply filters before pagination across loaded data; server-paged drilldowns filter the loaded page. Header filters change the grid, not the KPI cohort. Summary Excel exports the visible rows, chart values and badge columns. Superset remains independent.')
photo('user-report.png','Current FA Sample Report controls, including location, sample scope and header filtering.',180)
grid(['Message / symptom','Working response'],[['Mandatory results missing','Complete every required test while the sample is in TESTING, then submit.'],['Disposition unavailable','Confirm results are approved and the receipt is UNDER_REVIEW. Normal acceptance requires no approved failures.'],['Final button disabled','Check approval, latest sample, latest receipt sequence and whether another final flag already exists.'],['Resampling unavailable','Check completed disposition, initial sample, latest sequence, enabled configuration and absence of a final flag. ON_HOLD is not eligible.'],['Need to change a submitted result','Submitted / approved values are locked. Escalate through the authorised Quality process; preserve the original evidence.']],[128,WIDTH-128])
add('Appearance settings includes Default, True Blue, Minimal, SaaS style, Dark and Excited. Font, scale and contrast preferences apply across themes. Screenshots use the Default theme.','Small')
add('Implementation reference: current FAIQMS sample actions, result submission/approval, disposition and mark-final rules in backend/app/main.py; eligibility in backend/app/models.py. Screenshots refreshed 20 December 2026. No operational result or quality decision was changed for this guide.','Small')
doc=SimpleDocTemplate(str(OUTPUT),pagesize=A4,leftMargin=38,rightMargin=38,topMargin=65,bottomMargin=46,title='FAIQMS Working Guide - Sample to Final Disposition',author='FAIQMS',subject='Receipt, sample workflow, disposition, final marking and status definitions')
doc.build(story,onFirstPage=running,onLaterPages=running)
shutil.copy2(OUTPUT,ASSETS/'FAIQMS-Working-Guide.pdf')
md=['# FAIQMS working guide',f'Updated {DATA["updated"]}.','', 'The published PDF is available at /docs/FAIQMS-Working-Guide.pdf. Content definitions are shared with the in-app documentation.','']
for step in DATA['steps']:
 md+=['## '+step['title'],'']+[f'{i}. {text}' for i,text in enumerate(step['items'],1)]+['',f'![{step["caption"]}](../frontend/public/docs/{step["image"]})','']
for heading,key,headers in [('Receipt statuses','receiptStatuses',['Status','Meaning','Action','Release']),('Sample statuses','sampleStatuses',['Status','Meaning','Next action']),('Release states','releaseStates',['State','Meaning']),('Results and final flag','resultStates',['Dimension','Meaning'])]:
 md+=['## '+heading,'','| '+' | '.join(headers)+' |','| '+' | '.join('---' for _ in headers)+' |']+['| '+' | '.join(row)+' |' for row in DATA[key]]+['']
(ROOT/'docs/WORKING-GUIDE.md').write_text('\n'.join(md))
print(OUTPUT)
