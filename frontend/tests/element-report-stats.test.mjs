import test from 'node:test';
import assert from 'node:assert/strict';
import {boxStats,groupedBoxes,periodStart,supplierSeries} from '../src/elementReportStats.ts';
test('Tukey whiskers, outliers, single observation',()=>{
 const s=boxStats([1,2,3,4,100]);assert.equal(s.median,3);assert.equal(s.q1,2);assert.equal(s.q3,4);assert.equal(s.upper,4);assert.deepEqual(s.outliers,[100]);
 const one=boxStats([7]);assert.equal(one.lower,7);assert.equal(one.upper,7);assert.equal(one.sd,null);
});
test('IST date boundary and Monday weekly periods',()=>{
 assert.equal(periodStart('2026-12-06T18:30:00Z','weekly'),'2026-12-07');
 assert.equal(periodStart('2026-11-30T18:30:00Z','monthly'),'2026-12-01');
});
test('separate suppliers and exact specification versions in each period',()=>{
 const a={date:'2026-12-04T12:00:00Z',supplier:'A',supplier_id:'a',spec_id:'v1',version:'V1',lsl:'1',usl:'5',value:'3'};
 const points=[a,{...a,value:'4'},{...a,supplier:'B',supplier_id:'b'},{...a,spec_id:'v2',version:'V2',lsl:'2'},{...a,date:'2026-12-09T12:00:00Z'}];
 assert.equal(supplierSeries(points).length,2);
 assert.deepEqual(groupedBoxes(points,'weekly').map(g=>g.count),[2,1,1,1]);
 assert.deepEqual(groupedBoxes(points,'monthly').map(g=>g.count),[3,1,1]);
});

test('combined supplier means use equal weight at exact timestamps and retain raw samples',async()=>{
 const {timestampMeans}=await import('../src/elementReportStats.ts');
 const a={date:'2026-12-04T12:00:00.123456+00:00',supplier_id:'a',spec_id:'v1',version:'V1',lsl:'1',usl:'8',value:'3'};
 const b={...a,supplier_id:'b',value:'6'};
 const c={...a,value:'9',spec_id:'v2',version:'V2',lsl:'2'};
 const later={...a,date:'2026-12-04T12:00:00.123457+00:00',value:'7'};
 const points=timestampMeans([later,a,b,c]);
 assert.equal(points.length,2);
 assert.equal(points[0].value,6);
 assert.deepEqual(points[0].rows,[a,b,c]);
 assert.equal(points[0].lsl,null);
 assert.equal(points[0].usl,'8');
 assert.equal(points[0].specs.length,2);
 assert.equal(points[1].value,7);
 assert.equal(points[1].lsl,'1');
 assert.deepEqual(timestampMeans([]),[]);
});
test('missing bounds are not interpolated or averaged',async()=>{
 const {timestampMeans}=await import('../src/elementReportStats.ts');
 const a={date:'2026-12-04T12:00:00Z',supplier_id:'a',spec_id:'v1',version:'V1',lsl:'1',usl:'8',value:'3'};
 const [point]=timestampMeans([a,{...a,spec_id:'v2',version:'V2',usl:null,value:'4'}]);
 assert.equal(point.value,3.5);
 assert.equal(point.usl,null);
 assert.equal(point.lsl,'1');
 assert.equal(point.specs.length,2);
});
