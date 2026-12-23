import {jsPDF} from 'jspdf';

type Supplier={name:string;total:number;accepted:number;deviation:number;conditional:number;rejected:number;wip:number;multi:number};
export type Review={day:string;location:string;as_of:string;live:boolean;totals:Record<string,number>;
 suppliers:Supplier[];lab:Record<string,number>;excluded:number};
const navy='#09396a',blue='#0069ad',red='#cf2439',muted='#49637c',light='#edf4fa',ink='#142f4c';
const n=(v:number)=>v.toLocaleString('en-IN');
const pct=(a:number,b:number)=>b?(100*a/b).toFixed(1)+'%':'—';
const short=(s:string,len=32)=>s.length>len?s.slice(0,len-1)+'…':s;
const rowsPerPage=17;

export async function reviewPdf(r:Review){
 const image=new Image();
 image.src='/jsw-group-logo.webp';
 await image.decode();
 const canvas=document.createElement('canvas');
 canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;
 canvas.getContext('2d')!.drawImage(image,0,0);
 const logo=canvas.toDataURL('image/png');
 const doc=new jsPDF({unit:'pt',format:'a4',compress:true});
 doc.setProperties({title:'Day in Review | '+r.day,author:'JSW Steel · FA-IQM'});
 const t=r.totals,l=r.lab,ss=r.suppliers;
 const pages=1+Math.max(1,Math.ceil(ss.length/rowsPerPage));
 const completed=t.marked_final,open=t.total-completed;
 const outcomes=['accepted','deviation','conditional','rejected','wip'] as const;
 const summary=outcomes.map(key=>ss.reduce((sum,s)=>sum+s[key],0));
 const rejected=summary[3],delta=l.closing-l.opening;
 const label=new Date(r.day+'T00:00:00Z').toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'UTC'});
 const stamp=new Date(r.as_of).toLocaleString('en-GB',{timeZone:'Asia/Kolkata',dateStyle:'medium',timeStyle:'short'})+' IST';
 function text(s:string,x:number,y:number,w:number,size=10,color=ink,bold=false,align:'left'|'right'='left'){
  doc.setFont('helvetica',bold?'bold':'normal').setFontSize(size).setTextColor(color);
  let line=s.replace(/\s+/g,' ').trim();
  if(doc.getTextWidth(line)>w){
   doc.setFontSize(Math.max(8,size*w/doc.getTextWidth(line)));
   while(line.length>1&&doc.getTextWidth(line)>w)line=line.slice(0,-2)+'…';
  }
  doc.text(line,x,y,{align});
 }
 function paragraph(s:string,y:number,width=519,x=38,size=10,color=ink){
  doc.setFont('helvetica','normal').setFontSize(size).setTextColor(color);
  doc.text(doc.splitTextToSize(s,width),x,y,{lineHeightFactor:1.32});
 }
 function rect(x:number,y:number,w:number,h:number,color:string){
  if(w>0)doc.setFillColor(color).rect(x,y,w,h,'F');
 }
 function header(page:number){
  if(page>1)doc.addPage();
  rect(0,0,595,5,navy);rect(0,0,108,5,red);
  doc.addImage(logo,'PNG',34,21,65,36,'jsw');
  text('JSW STEEL   /   INCOMING QUALITY',112,34,226,9,navy,true);
  text('DAY IN REVIEW',112,49,220,10,blue,true);
  text(label,557,34,224,10,navy,true,'right');
  text(r.live?'DAY TO DATE   /   IST':'DAILY BRIEF   /   IST',557,49,220,8,muted,true,'right');
  text(r.location,38,76,519,10,muted,true);
  rect(38,86,519,1,'#ccdbea');
  rect(38,797,519,1,'#ccdbea');
  text('FA-IQM    /    Data as of '+stamp,38,815,410,8,muted);
  text(page+'   /   '+pages,557,815,80,9,navy,true,'right');
 }
 function section(k:string,title:string,y:number){
  text(k,38,y,28,11,red,true);text(title,65,y,492,13,navy,true);
 }
 header(1);
 const movement=delta>0?'grew by '+n(delta):delta<0?'fell by '+n(-delta):'was unchanged';
 text('The lab queue '+movement+(delta?(Math.abs(delta)===1?' sample':' samples'):' at '+n(l.closing)),38,121,519,22,navy,true);
 paragraph('The lab received '+n(l.received)+' samples and approved '+n(l.approved)+'. '+n(l.closing)+' remained open at '+(r.live?'the reporting time':'day end')+', including '+n(l.over24)+' waiting at least 24 hours since lab receipt.',143);
 const tiles=[['MIDs received',n(t.total)],['Completed now',n(completed)],['Rejected MIDs',n(rejected)],['Open lab samples',n(l.closing)]];
 tiles.forEach(([key,v],i)=>{
  const x=38+131*i;
  rect(x,175,126,55,light);text(key,x+9,191,109,9,muted,true);
  text(v,x+9,219,108,21,i===2&&rejected?red:navy,true);
 });
 section('01','MID lifecycle   /   Where the day’s receipts stand now',258);
 paragraph(t.total?n(completed)+' of '+n(t.total)+' MIDs have a final sample and a terminal disposition ('+pct(completed,t.total)+'). Of '+n(open)+' open MIDs, '+n(t.no_initial)+' await sampling, '+n(t.marking_wip)+' await a disposition and '+n(t.pending_final)+' await final marking.':'No eligible original receipts were recorded for this date and location.',279);
 let offset=38;
 const colors=['#117960',blue,'#af7213',red,'#899db4'];
 summary.forEach((v,i)=>{
  const w=t.total?519*v/t.total:0;
  rect(offset,311,w,12,colors[i]);offset+=w;
  const x=38+104*i;
  rect(x,337,5,5,colors[i]);text(['Accepted','With deviation','Conditional','Rejected','WIP'][i]+'  '+n(v),x+9,343,93,8.6,ink,true);
 });
 text('Original receipt date determines the MID group. Later resampling and final decisions update its outcomes.',38,364,519,9,muted);
 section('02','Supplier performance   /   Completed MIDs only',394);
 const lead=ss[0];
 const affected=ss.filter(s=>s.rejected>0).length;
 paragraph(!completed?'No completed MIDs are available for supplier quality comparisons.':rejected?
  n(affected)+' of '+n(ss.length)+' suppliers had rejections. '+short(lead.name)+' accounted for '+n(lead.rejected)+' of '+n(rejected)+' rejected MIDs. The overall rejection rate was '+pct(rejected,completed)+' of completed MIDs.':
  'No rejections among '+n(completed)+' completed MIDs. '+n(summary[1])+' were accepted with deviation and '+n(summary[2])+' were conditionally accepted.',415);
 text(n(t.multi_pass)+' MIDs had multiple sampling passes. See the supplier breakdown on page 2.',38,450,519,9,muted);
 section('03','Lab workload   /   Samples from all receipt dates',481);
 const flow=[['Opening queue',l.opening],['Received',l.received],['Approved',l.approved],[r.live?'Current queue':'Closing queue',l.closing]] as const;
 flow.forEach(([key,v],i)=>{
  const x=38+i*136;
  rect(x,495,111,50,navy);text(key,x+9,511,95,9,'#ffffff');
  text(n(v),x+9,535,95,18,'#ffffff',true);
  if(i<3)text(['+','-','='][i],x+118,525,16,14,navy,true);
 });
 const buckets=[['Awaiting testing',l.waiting],['Testing or result entry',l.testing],['Awaiting approval',l.review]] as const;
 buckets.forEach(([key,v],i)=>{
  const y=567+i*21;
  text(key,38,y,144,10);rect(189,y-7,310,7,light);rect(189,y-7,l.closing?310*v/l.closing:0,7,blue);
  text(n(v),557,y,52,10,navy,true,'right');
 });
 text(n(l.started)+' tests started   /   '+n(l.submitted)+' samples submitted for approval   /   '+n(l.over24)+' open for 24h or more',38,631,519,9,muted);
 rect(38,653,519,120,light);rect(38,653,3,120,red);
 text('RECOMMENDED ACTIONS',53,674,470,10,navy,true);
 const largest=buckets.reduce((a,b)=>a[1]>=b[1]?a:b);
 const labAction=l.closing?
  (l.over24?'Review the '+n(l.over24)+' aged samples first. ':'')+'Prioritize '+['test starts','testing and result entry','result approvals'][buckets.indexOf(largest)]+' for the largest queue ('+n(largest[1])+').':'No open lab samples. Verify handover records before the next shift.';
 paragraph('Lab lead  /  '+labAction,694,488,53);
 const qualityAction=rejected?'Review the '+n(lead.rejected)+' rejected MIDs from '+short(lead.name)+' against their locked specifications.':t.pending_final?'Check '+n(t.pending_final)+' outstanding final markings before closing the affected MIDs.':open?'Follow up on the '+n(open)+' incomplete MIDs with the relevant workflow owners.':'No outstanding quality action identified for this receipt day.';
 paragraph('Quality lead  /  '+qualityAction,732,488,53);

 for(let page=2;page<=pages;page++){
  header(page);
  text('Supplier performance',38,121,519,21,navy,true);
  paragraph('Ranked by rejected MID count, then receipt volume. The rejection rate uses only completed MIDs. WIP includes every incomplete lifecycle.',144);
  const xs=[245,294,341,389,439,485,555];
  function row(name:string,values:string[],y:number,bold=false){
   text(name,44,y,153,9,navy,bold);
   values.forEach((v,i)=>text(v,xs[i],y,i===6?60:43,9,i===4&&!bold&&v!=='0'?red:ink,bold,'right'));
  }
  rect(38,177,519,26,light);
  row('Supplier',['MIDs','Accept','Dev.','Cond.','Reject','WIP','Reject %'],194,true);
  const entries=ss.slice((page-2)*rowsPerPage,(page-1)*rowsPerPage);
  if(!entries.length)text('No supplier receipts for this reporting day.',44,222,490,10,muted);
  entries.forEach((s,i)=>{
   const y=222+i*23;
   row(s.name,[n(s.total),...outcomes.map(k=>n(s[k])),pct(s.rejected,s.total-s.wip)],y);
   rect(38,y+7,519,.5,'#d8e2ee');
  });
  const y=225+Math.max(1,entries.length)*23;
  rect(38,y-14,519,24,light);
  row('All suppliers',[n(t.total),...summary.map(n),pct(rejected,completed)],y+2,true);
  text('Dev. = accepted with deviation. Cond. = conditionally accepted. A dash means no completed MIDs.',38,y+29,519,9,muted);
  section('04','How to read this brief',678);
  paragraph('Each original MID counts once. Quality outcomes use the latest sampled sequence and a final flag. The four outcomes plus WIP equal all eligible MIDs. '+n(r.excluded)+' MIDs were excluded for missing or inconsistent location history.',700);
  paragraph('Lab activity uses first recorded milestones per sample in IST, including resamples. Open means received but not yet approved. '+n(l.unmatched)+' samples with unmatched event history were excluded. The 24-hour flag is a review threshold, not a contractual deadline.',747);
 }
 return doc.output('blob');
}
