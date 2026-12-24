"""Printable files derived from the same authorization-scoped report snapshot."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, PageBreak
from reportlab.lib.enums import TA_RIGHT
from reportlab.graphics.shapes import Drawing, Rect, String
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

LOGO=Path(__file__).parent/'assets'/'jsw-group-logo.png'
NAVY='24456B'; BLUE='2567B4'; INK='243448'; MUTED='60758D'; BG='EDF3FA'
ORDER=('yesterday','today','mtd','ytd')
LABELS={'yesterday':'Yesterday','today':'Today','mtd':'MTD','ytd':'YTD'}
OUTCOME=[('accepted','Accepted'),('rejected','Rejected'),('deviation','Deviation'),('conditional','Conditionally accepted'),('pending','Pending')]
COLORS=['218B70','CE5360','D99840','5A89CB','97A6BA']

def hour(v):return None if v is None else round(v,1)
def percent(v):return None if v is None else v/100
def scope_text(d):
    p=d.get('locations',[])
    return '; '.join(p) if p else 'No selected authorized stores'
def header_period(d,k):
    p=d['periods'][k]
    return LABELS[k]+'\n'+p['start']+((' to '+p['end']) if p['end']!=p['start'] else '')
def summary_rows(d):
    specs=[('MID count','1 · Receipt date',lambda s:s['mid_count']),('Sampling completed','2 · Final marking',lambda s:s['total'])]
    specs += [(label,'2 · Final marking',lambda s,k=k:s[k]) for k,label in OUTCOME]
    specs += [('Average lifecycle TAT (h)','2 · Final marking',lambda s:hour(s['tat']['avg_hours'])),
              ('TAT eligible MIDs','2 · Final marking',lambda s:s['tat']['mids']),
              ('All samples in eligible chains','2 · Final marking',lambda s:s['tat']['samples'])]
    return [[label,basis,*[fn(d['periods'][k]) for k in ORDER]] for label,basis,fn in specs]
def wip_rows(d):
    total=d['wip']['total']
    rows=[[label,n,n/total if total else None] for label,n in d['wip']['buckets'].items()]
    return rows+[['Total',total,1.0 if total else None],['Unknown final evidence (excluded)',d['wip']['unknown_final_evidence'],None]]
def sampled_rows(d,k):
    rows=[[r['supplier'],r['material'],r['total'],*[r[x] for x,_ in OUTCOME]] for r in d['groups'][k]]
    st=d['periods'][k];return rows+[['Grand total','',st['total'],*[st[x] for x,_ in OUTCOME]]]
def deviation_rows(d):
    mats={}
    for k in ORDER:
        for m in d['deviations'][k]:
            z=mats.setdefault(m['material_id'],{'name':m['material'],'totals':{},'elements':{}});z['totals'][k]=(m['any_failed'],m['total'],m['any_percentage'])
            for e in m['elements']:
                q=z['elements'].setdefault(e['attribute_id'],{'code':e['code'],'name':e['name'],'periods':{}})
                q['periods'][k]=(e['failed'],e['total'],e['percentage'],e['applicable'],e['evaluated'])
    rows=[]
    for z in sorted(mats.values(),key=lambda m:m['name']):
        rows.append([z['name'],'Any element',*[v for k in ORDER for v in z['totals'].get(k,(0,0,None))]])
        for e in sorted(z['elements'].values(),key=lambda e:e['code']):
            vals=[]
            for k in ORDER:
                default=(0,z['totals'].get(k,(0,0,None))[1],None,0,0)
                vals.extend(e['periods'].get(k,default)[:3])
            rows.append([z['name'],e['code'],*vals])
    return rows
def tat_cell(v):
    if not v or v['mids']==0:return '—\n0 MID / 0 samples'
    return f"{v['avg_hours']:.1f} h\n{v['mids']} MID / {v['samples']} samples"
def tat_matrix(d,k):
    m=d['tat_matrix'][k];cells={(x['supplier_id'],x['material_id']):x for x in m['cells']}
    head=['Supplier / Material',*[a['name'] for a in m['materials']],'Weighted total']
    rows=[[s['name'],*[tat_cell(cells.get((s['id'],a['id']))) for a in m['materials']],tat_cell(s)] for s in m['suppliers']]
    rows.append(['All suppliers',*[tat_cell(a) for a in m['materials']],tat_cell(m['total'])])
    return head,rows

def tat_numeric_rows(d,k):
    matrix=d['tat_matrix'][k];ss={i['id']:i['name'] for i in matrix['suppliers']};mm={i['id']:i['name'] for i in matrix['materials']}
    rows=[[ss[c['supplier_id']],mm[c['material_id']],hour(c['avg_hours']),c['mids'],c['samples']] for c in matrix['cells']]
    return sorted(rows,key=lambda r:(r[0],r[1]))+[['All suppliers','All materials',hour(matrix['total']['avg_hours']),matrix['total']['mids'],matrix['total']['samples']]]

def sections(d,k):
    dev=deviation_rows(d)
    compact=[]
    for row in dev:
        cells=[]
        for n,total,p in zip(row[2::3],row[3::3],row[4::3]):
            cells.append(f"{n} / {total}\n{p:.1f}%" if p is not None else f"{n} / {total}\n—")
        compact.append([*row[:2],*cells])
    # For printing large matrices, split material columns across pages/slides
    # rather than shrinking to illegible text.
    matrix=d['tat_matrix'][k];th,tr=tat_matrix(d,k)
    out=[('Performance summary',['Metric','Date basis',*[header_period(d,k) for k in ORDER]],summary_rows(d)),
         ('Sampling in WIP — as of selected day',['Age bucket','Open MIDs','% of WIP'],[[r[0],r[1],f'{100*r[2]:.1f}%' if r[2] is not None else '—'] for r in wip_rows(d)]),
         (f'Supplier × material sampled — {LABELS[k]}',['Supplier','Material','Final MIDs',*[label for _,label in OUTCOME]],sampled_rows(d,k)),
         ('Element deviations — failures / final MIDs and %',['Material','Element',*[LABELS[j] for j in ORDER]],compact)]
    chunks=[list(range(i,min(i+5,len(matrix['materials'])))) for i in range(0,len(matrix['materials']),5)] or [[]]
    for idx,chunk in enumerate(chunks):
        columns=[0,*[i+1 for i in chunk],len(th)-1]
        out.append((f'Lifecycle TAT matrix — {LABELS[k]}'+(f' ({idx+1}/{len(chunks)})' if len(chunks)>1 else ''),
                    [th[i] for i in columns],[[r[i] for i in columns] for r in tr]))
    out.append(('Calculation notes and exclusions',['Metric / basis','Definition or count'],
        [[a,b] for a,b in d['methodology'].items()]+[['TAT exclusions '+LABELS[k]+' — '+a,n] for a,n in d['tat_excluded'][k].items()]))
    return out

def literal_cells(ws):
    for row in ws:
        for c in row:
            if isinstance(c.value,str):c.data_type='s'

def add_sheet(wb,name,head,rows,*,pct_cols=(),widths=None):
    ws=wb.create_sheet(name);ws.append(head)
    for r in rows:ws.append(r)
    literal_cells(ws)
    for c in ws[1]:c.fill=PatternFill('solid',fgColor=NAVY);c.font=Font(color='FFFFFF',bold=True);c.alignment=Alignment(wrap_text=True,vertical='center')
    ws.row_dimensions[1].height=30
    for i in range(1,len(head)+1):ws.column_dimensions[get_column_letter(i)].width=(widths[i-1] if widths and i<=len(widths) else 20)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if c.column in pct_cols and isinstance(c.value,(int,float)):c.number_format='0.0%'
            if isinstance(c.value,str) and '\n' in c.value:c.alignment=Alignment(wrap_text=True,vertical='center')
        if row and any(isinstance(c.value,str) and '\n' in c.value for c in row):ws.row_dimensions[row[0].row].height=29
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    ws.sheet_properties.pageSetUpPr.fitToPage=True;ws.page_setup.orientation='landscape';ws.page_setup.paperSize=ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth=1;ws.page_setup.fitToHeight=0;ws.print_title_rows='1:1';ws.print_options.horizontalCentered=True
    ws.page_margins=PageMargins(left=.25,right=.25,top=.45,bottom=.45,header=.2,footer=.2)
    ws.oddHeader.center.text='&BJSW Steel | FAiQMS Lab Performance Report'
    ws.oddFooter.center.text='Page &P of &N'
    return ws

def xlsx(d,k):
    wb=Workbook();wb.remove(wb.active)
    add_sheet(wb,'Summary',['Metric','Date basis',*[header_period(d,x) for x in ORDER]],summary_rows(d),widths=[36,23,23,23,23,23])
    add_sheet(wb,'WIP',['Age bucket','Open MIDs','% of WIP'],wip_rows(d),pct_cols=(3,),widths=[39,19,16])
    add_sheet(wb,'Supplier Material',['Supplier','Material','Final MIDs',*[v for _,v in OUTCOME]],sampled_rows(d,k),widths=[34,30,17,15,15,15,15,15,18])
    heads=['Material','Element',*[f'{LABELS[j]} {a}' for j in ORDER for a in ('failed','final MIDs','%')]]
    rows=[]
    for r in deviation_rows(d):
        row=list(r);row[4::3]=[percent(v) for v in row[4::3]];rows.append(row)
    add_sheet(wb,'Element Deviations',heads,rows,pct_cols=(5,8,11,14),widths=[30,17]+[14]*12)
    # Coverage sheet makes denominator interpretation and missing tests visible.
    coverage=[]
    for period in ORDER:
        for m in d['deviations'][period]:
            for e in m['elements']:coverage.append([LABELS[period],m['material'],e['code'],e['total'],e['applicable'],e['evaluated'],e['applicable']-e['evaluated'],e['failed'],percent(e['percentage'])])
    add_sheet(wb,'Deviation Coverage',['Period','Material','Element','All final MIDs','Applicable','Evaluated','Missing test','Failed','%'],coverage,pct_cols=(9,),widths=[15,30,15,19,15,15,15,15,15])
    th,tr=tat_matrix(d,k);add_sheet(wb,'TAT Matrix',th,tr,widths=[34]+[25]*(len(th)-1))
    add_sheet(wb,'TAT Numeric',['Supplier','Material','Avg TAT hours','Eligible MIDs','Total samples'],tat_numeric_rows(d,k),widths=[34,30,20,20,20])
    add_sheet(wb,'Receipt Completion Trend',['Date','MID receipts','Final marked MIDs'],[[r['date'],r['receipts'],r['completed']] for r in d['trend']],widths=[18,21,23])
    notes=[['Selected date (IST)',d['day']],['Snapshot UTC',d['as_of']],['YTD basis',d['year_basis']],['Detail period',LABELS[k]],['Location scope',scope_text(d)]]+list(d['methodology'].items())+[['TAT exclusion — '+x,n] for x,n in d['tat_excluded'][k].items()]
    add_sheet(wb,'Scope and methodology',['Item','Details'],notes,widths=[30,100])
    stream=BytesIO();wb.save(stream);return stream.getvalue()

def pdf(d,k):
    out=BytesIO();W,H=landscape(A4)
    doc=SimpleDocTemplate(out,pagesize=(W,H),leftMargin=28,rightMargin=28,topMargin=58,bottomMargin=33,
                          title='FAiQMS Lab Performance Report',author='JSW Steel')
    styles=getSampleStyleSheet()
    h2=ParagraphStyle('section',parent=styles['Heading2'],fontSize=15,textColor=colors.HexColor('#'+NAVY),spaceAfter=8)
    small=ParagraphStyle('small',parent=styles['Normal'],fontSize=8,leading=10,textColor=colors.HexColor('#'+INK))
    head=ParagraphStyle('th',parent=small,fontName='Helvetica-Bold',textColor=colors.white,fontSize=8)
    body=ParagraphStyle('body',parent=small,fontSize=9,leading=12)
    def pp(x,style=small):
        return Paragraph(escape('—' if x is None else str(x)).replace('\n','<br/>'),style)
    def page(canvas,_):
        canvas.setFillColor(colors.HexColor('#'+NAVY));canvas.rect(0,H-5,W,5,fill=1,stroke=0)
        if LOGO.exists():canvas.drawImage(str(LOGO),28,H-47,width=61,height=30,preserveAspectRatio=True,anchor='c')
        canvas.setFont('Helvetica-Bold',11);canvas.setFillColor(colors.HexColor('#'+NAVY));canvas.drawString(104,H-24,'FAiQMS  |  LAB PERFORMANCE REPORT')
        canvas.setFont('Helvetica',8);canvas.drawString(104,H-37,f"Reporting date (IST): {d['day']}   |   Detail: {LABELS[k]}   |   YTD: {d['year_basis'].upper()}")
        canvas.setFont('Helvetica',8);canvas.drawRightString(W-28,18,f"JSW Steel · Snapshot {d['as_of']}  |  Page {canvas.getPageNumber()}")
    story=[Paragraph('Executive brief',h2),pp('Location scope: '+scope_text(d),body),Spacer(1,7)]
    # Real summary visualization: stacked distributions with current-period counts.
    draw=Drawing(W-56,104)
    for j,k0 in enumerate(ORDER):
        s=d['periods'][k0];x=80;y=81-j*19;draw.add(String(0,y+2,LABELS[k0]+' ('+str(s['total'])+')',fontSize=9,fillColor=colors.HexColor('#'+INK)))
        total=s['total'];avail=W-56-100
        for i,(name,_) in enumerate(OUTCOME):
            width=avail*s[name]/total if total else 0
            if width:draw.add(Rect(x,y,width,11,fillColor=colors.HexColor('#'+COLORS[i]),strokeColor=None))
            x+=width
    draw.add(String(0,1,'Accepted  ·  Rejected  ·  Deviation  ·  Conditional  ·  Pending (counts in tables below)',fontSize=8,fillColor=colors.HexColor('#'+MUTED)))
    story+=[draw,Spacer(1,8)]
    for index,(title,headers,rows) in enumerate(sections(d,k)):
        if index:story.append(PageBreak())
        story.append(Paragraph(escape(title),h2))
        n=len(headers);avail=W-56
        if n==2:widths=[avail*.24,avail*.76]
        elif 'Supplier × material' in title:widths=[avail*.19,avail*.20]+[avail*.61/(n-2)]*(n-2)
        elif n==6:widths=[avail*.23,avail*.16]+[avail*.61/(n-2)]*(n-2)
        elif n==3:widths=[avail*.54,avail*.23,avail*.23]
        else:widths=[avail*.23]+[avail*.77/(n-1)]*(n-1)
        tbl=LongTable([[pp(x,head) for x in headers]]+[[pp(x) for x in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
        tbl.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#'+NAVY)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F3F6FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.25,colors.HexColor('#D9E3EE')),('BOTTOMPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5)]))
        story+=[tbl,Spacer(1,6),pp('Four terminal outcomes plus pending disposition reconcile to final-marked MIDs. Missing evidence is disclosed.')]
    doc.build(story,onFirstPage=page,onLaterPages=page)
    return out.getvalue()

def rgb(h):return RGBColor.from_string(h)
def pptx(d,k):
    prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
    def text(slide,x,y,w,h,value,size=14,bold=False,color=INK):
        shape=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=shape.text_frame;tf.clear();tf.word_wrap=True
        p=tf.paragraphs[0];p.text=str(value);p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=rgb(color);return shape
    def slide(title):
        s=prs.slides.add_slide(prs.slide_layouts[6])
        band=s.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,prs.slide_width,Inches(.08));band.fill.solid();band.fill.fore_color.rgb=rgb(NAVY);band.line.fill.background()
        if LOGO.exists():s.shapes.add_picture(str(LOGO),Inches(.35),Inches(.18),width=Inches(.75))
        text(s,1.25,.21,11.7,.55,title,22,True,NAVY)
        text(s,.35,.85,12.6,.35,f"FAiQMS · Date {d['day']} IST · Detail {LABELS[k]} · YTD {d['year_basis'].upper()}",11,False,MUTED)
        text(s,.35,7.13,12.6,.25,f"JSW Steel | {d['as_of']} | {len(prs.slides)}",9,False,MUTED)
        return s
    s=slide('Lab Performance Report · Executive overview')
    text(s,.38,1.28,12.5,.52,'Location: '+scope_text(d),12,False,MUTED)
    st=d['periods']['today']
    cards=[('MID receipts',st['mid_count']),('Sampling completed',st['total']),('WIP · prior receipts',d['wip']['total']),('Average lifecycle TAT',f"{st['tat']['avg_hours']:.1f} h" if st['tat']['avg_hours'] is not None else '—')]
    for i,(label,value) in enumerate(cards):
        x=.38+i*3.16;shape=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(1.93),Inches(3.0),Inches(1.29));shape.fill.solid();shape.fill.fore_color.rgb=rgb(BG);shape.line.color.rgb=rgb('DBE4EE')
        text(s,x+.15,2.02,2.75,.32,label,13,True,MUTED);text(s,x+.15,2.39,2.75,.64,value,28,True,NAVY)
    text(s,.4,3.48,12.2,.35,'Sampling result by final-marking period',16,True,NAVY)
    for j,p in enumerate(ORDER):
        row=d['periods'][p];y=4.0+j*.59;text(s,.42,y,1.4,.42,LABELS[p]+' ('+str(row['total'])+')',12,True)
        x=2.0
        for i,(key0,_) in enumerate(OUTCOME):
            width=10.65*row[key0]/row['total'] if row['total'] else 0
            if width>.02:
                sh=s.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(x),Inches(y+.1),Inches(width),Inches(.22));sh.fill.solid();sh.fill.fore_color.rgb=rgb(COLORS[i]);sh.line.fill.background()
            x+=width
    text(s,.42,6.46,12.5,.35,'Accepted  |  Rejected  |  Deviation  |  Conditional  |  Pending',11,False,MUTED)
    for title,heads,rows in sections(d,k):
        # Native editable tables, capped rows per slide, not screenshots.
        max_rows=8 if len(heads)==2 else 10
        for j in range(0,max(1,len(rows)),max_rows):
            subset=rows[j:j+max_rows];s=slide(title+(f' · {j//max_rows+1}' if len(rows)>max_rows else ''))
            n=len(heads);height=min(5.15,.44*(len(subset)+1) if n>2 else .62*(len(subset)+1))
            table=s.shapes.add_table(len(subset)+1,n,Inches(.35),Inches(1.36),Inches(12.63),Inches(max(.65,height))).table
            if n==2:table.columns[0].width=Inches(3.0);table.columns[1].width=Inches(9.63)
            elif 'Supplier × material' in title:
                table.columns[0].width=Inches(2.55);table.columns[1].width=Inches(2.45)
                for c in range(2,n):table.columns[c].width=Inches(7.63/(n-2))
            elif n>2:
                table.columns[0].width=Inches(2.45)
                for c in range(1,n):table.columns[c].width=Inches(10.18/(n-1))
            for ri,row in enumerate([heads]+subset):
                for ci,v in enumerate(row):
                    cell=table.cell(ri,ci);cell.margin_left=Inches(.07);cell.margin_right=Inches(.07);cell.margin_top=Inches(.025);cell.margin_bottom=Inches(.025)
                    cell.vertical_anchor=MSO_ANCHOR.MIDDLE;cell.fill.solid();cell.fill.fore_color.rgb=rgb(NAVY if ri==0 else ('F1F5FA' if ri%2==0 else 'FFFFFF'))
                    cell.text='—' if v is None else str(v);cell.text_frame.word_wrap=True
                    for p in cell.text_frame.paragraphs:
                        p.font.size=Pt(10 if n>6 else 12 if n>2 else 11);p.font.bold=ri==0;p.font.color.rgb=rgb('FFFFFF' if ri==0 else INK)
                        if ci>0 and n>2:p.alignment=PP_ALIGN.CENTER
    out=BytesIO();prs.save(out);return out.getvalue()

def export_report(d,format,k):
    fn,mime={'pdf':(pdf,'application/pdf'),'pptx':(pptx,'application/vnd.openxmlformats-officedocument.presentationml.presentation'),'xlsx':(xlsx,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}[format]
    content=fn(d,k)
    return StreamingResponse(BytesIO(content),media_type=mime,headers={'Content-Disposition':f'attachment; filename="FAiQMS-Lab-Performance-{d["day"]}.{format}"','Cache-Control':'no-store'})
