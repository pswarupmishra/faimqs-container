import {lifecycleSteps} from './midDisposition';
import {jsPDF} from 'jspdf';
import {locationMetrics} from './locationMetrics';

type Panel={name:string;site:string;period:string;data?:Record<string,any>;criticality:Record<string,number>|null};
const navy='#09396a',blue='#0069ad',muted='#475e73',light='#eef4fa',red='#df2639';
const fmt=(n:number|null|undefined,unit='')=>n==null?'—':n.toLocaleString('en-IN',{maximumFractionDigits:unit?1:0})+unit;

export function overviewPdf(panels:Panel[],logo:string){
  const doc=new jsPDF({format:'a4',unit:'pt',compress:true});
  doc.setProperties({title:'JSW Steel | Executive Overview',author:'FA-IQM'});
  const generated=new Date().toLocaleString('en-GB',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'});
  // Constrain each label to its own column, including long site names and large counts.
  function text(value:string,x:number,y:number,width:number,size=9,color=navy,bold=false,right=false){
    doc.setFont('helvetica',bold?'bold':'normal').setFontSize(size).setTextColor(color);
    let line=value.replace(/\s+/g,' ').trim();
    if(doc.getTextWidth(line)>width){
      doc.setFontSize(Math.max(7,size*width/doc.getTextWidth(line)));
      if(doc.getTextWidth(line)>width){
        while(line.length&&doc.getTextWidth(line+'...')>width)line=line.slice(0,-1);
        line+='...';
      }
    }
    doc.text(line,x,y,{align:right?'right':'left'});
  }
  function box(x:number,y:number,w:number,h:number,color=light){
    if(w>0)doc.setFillColor(color).rect(x,y,w,h,'F');
  }
  function heading(title:string,y:number){
    box(30,y-9,3,10,red);
    text(title,40,y,500,11,navy,true);
  }
  panels.forEach(({name,site,data,period,criticality},page)=>{
    if(page)doc.addPage();
    const {d,dim,mr,initialCreated,pending,pendingMarking,completedLifecycle,groups,mids,final,finalSegments}=locationMetrics(data);
    const life=dim.lifecycle;
    doc.addImage(logo,'PNG',30,24,62,35,'jsw');
    text('JSW STEEL   /   INCOMING QUALITY MANAGEMENT',565,36,440,8,blue,true,true);
    text('Executive Overview',565,56,440,18,navy,true,true);
    box(30,66,535,2,blue);box(30,66,60,2,red);
    text(name,30,90,525,16,navy,true);
    text(site,30,105,530,10,muted);
    const dates=d.date_from&&d.date_to?'   |   '+d.date_from+' to '+d.date_to:'';
    text(period+dates,30,120,535,9,blue,true);
    const labels=['Original MRs','Initial samples','Pending initial','Pending final','Lifecycle complete'];
    [mr,initialCreated,pending,pendingMarking,completedLifecycle].forEach((m,i)=>{
      const x=30+i*108;
      box(x,133,103,46,i===4?navy:light);
      text(labels[i],x+7,148,90,8.6,i===4?'#ffffff':muted,true);
      text(fmt(m.value),x+7,169,90,16,i===4?'#ffffff':navy,true);
    });

    heading('Material lifecycle',201);
    if(life&&mids){
      const rows:[string,number[],string[]][]=[
        ['Sampling',[life.total-life.no_initial,life.no_initial],['Received','Blocked']],
        ['Passes',[life.single_pass,life.multi_pass],['Single','Multi']],
        ['Final marking',[mids.marked,mids.awaiting,mids.wip],['Marked','Pending','WIP']],
        ['Lifecycle',[life.finalized,life.total-life.finalized],['Completed','Pending']]
      ];
      rows.forEach(([label,values,names],i)=>{
        const y=220+i*18,total=values.reduce((a,b)=>a+b,0);
        text(label,30,y,81,9,navy,true);
        let x=115;
        values.forEach((v,j)=>{
          const w=total?156*v/total:0;
          const color=['#087e78','#3888cb','#8798ae'][j];
          box(x,y-7,w,8,color);x+=w;
          const left=284+j*95;
          box(left,y-6,5,5,color);
          text(names[j]+' '+fmt(v),left+8,y,84,8.4,muted);
        });
      });
      const deductions=lifecycleSteps(life).filter(step=>!step.total).map(step=>fmt(step.value)+' '+step.label);
      text(fmt(life.total)+' MIDs - '+deductions.join(' - ')+' = '+fmt(life.finalized)+' completed',30,292,535,8.5,muted);
    }else text('No lifecycle data for this selection.',30,228,535);
    heading('Quality disposition',316);
    const columns=[
      {name:'Single pass',counts:life?.pass_outcomes?.single_pass,total:life?.single_pass},
      {name:'Multi pass',counts:life?.pass_outcomes?.multi_pass,total:life?.multi_pass},
      {name:'Latest MID',counts:mids?.counts,total:mids?.eligible},
      {name:'Pending final',counts:mids?.pendingCounts,total:mids?.awaiting},
      {name:'Final samples',counts:final.counts,total:final.eligible}
    ];
    box(30,325,535,18,navy);
    text('Disposition',36,337,110,8.5,'#ffffff',true);
    columns.forEach((col,j)=>text(col.name,223+84*j,337,80,8.5,'#ffffff',true,true));
    [...finalSegments,{key:'WIP',label:'Work in progress',color:'#8798ae'}].forEach(({key,label,color},i)=>{
      const y=356+i*16;
      if(i%2===0)box(30,y-11,535,16,light);
      box(36,y-6,6,6,color);
      text(label,48,y,95);
      columns.forEach((col,j)=>{
        const value=i===4&&j>1?null:col.counts?.[key];
        const right=223+84*j;
        if(value&&col.total)box(right-74,y-5,35*value/col.total,4,color);
        text(fmt(value),right,y,37,9,navy,false,true);
      });
    });
    text('Total',36,438,100,9,navy,true);
    columns.forEach((col,j)=>text(fmt(col.total),223+84*j,438,80,9,navy,true,true));
    text('Latest MID includes marked and pending final MIDs. Final samples count approved, final-flagged samples on the latest receipt.',30,454,535,8,muted);
    heading('Statistical criticality',477);
    if(criticality){
      ['affected','critical','warning','watch'].forEach((key,i)=>{
        const x=30+i*135;
        box(x,485,130,22);
        text(['With deviations','Critical','Warning','Watch'][i],x+6,499,85,8.5,muted);
        text(fmt(criticality[key]??0),x+123,499,30,10,navy,true,true);
      });
    }else text('Criticality unavailable',30,499,525);
    groups.forEach((group,i)=>{
      const x=30+i%3*182,y=524+Math.floor(i/3)*123;
      box(x,y,171,18,light);
      text(group.title,x+5,y+12,160,9.5,blue,true);
      group.items.forEach((item,j)=>{
        text(item.title,x+3,y+33+j*14,112,8.4,muted);
        text(fmt(item.value,item.unit),x+168,y+33+j*14,50,8.5,navy,true,true);
      });
    });
    text('Criticality categories may overlap. Excluded from resampling rates '+fmt(d.excluded_chains||0)+'   /   Location mismatches '+fmt(dim.location_mismatches||0),30,779,535,8,muted);
    box(30,792,535,1,blue);
    text('FA-IQM   /   Generated '+generated+' IST',30,808,420,8,muted);
    text('Page '+(page+1)+' of '+panels.length,565,808,98,8,navy,true,true);
  });
  return doc;
}

export async function downloadOverview(panels:Panel[]){
  const image=new Image();
  image.src='/jsw-group-logo.webp';
  await image.decode();
  const canvas=document.createElement('canvas');
  canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;
  canvas.getContext('2d')!.drawImage(image,0,0);
  overviewPdf(panels,canvas.toDataURL('image/png')).save('JSW-Steel-Executive-Overview.pdf');
}
