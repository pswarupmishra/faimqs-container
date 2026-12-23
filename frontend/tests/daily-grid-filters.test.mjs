import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';

const directory=fs.mkdtempSync(path.join(os.tmpdir(),'faiqms-daily-grid-test-'));
execFileSync(fileURLToPath(new URL('../node_modules/.bin/tsc',import.meta.url)),['--ignoreConfig','--noCheck','--module','esnext','--target','es2020','--outDir',directory,fileURLToPath(new URL('../src/dailyGridFilters.ts',import.meta.url))]);
const compiled=fs.readFileSync(path.join(directory,'dailyGridFilters.js'),'utf8');
fs.rmSync(directory,{recursive:true,force:true});
const {visibleRows,uniqueValues,sumNodeCounts,matchesCell,validRule,compareCells}=await import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'));
const rows=[
  {date:'2026-12-17',supplier:'A',material:'Ferro Silicon',counts:{total:12,initial_created:10,no_initial:2}},
  {date:'2026-12-17',supplier:'B',material:'Ferro Silicon',counts:{total:2,initial_created:0,no_initial:2}},
  {date:'2026-12-18',supplier:'A',material:'Ferro Chrome',counts:{total:4,initial_created:4,no_initial:0}},
  {date:'2026-12-19',supplier:'C',material:'Ferro Chrome',counts:{total:1,initial_created:1,no_initial:0}},
];
const columns=[...['date','supplier','material'].map(key=>({key,kind:key==='date'?'date':'text',value:r=>r[key]})),...['total','initial_created','no_initial'].map(key=>({key,kind:'number',value:r=>r.counts[key]}))];
assert.deepEqual(uniqueValues(rows,columns[3]),[1,2,4,12]);
assert.deepEqual(uniqueValues(rows,columns[0]),['2026-12-17','2026-12-18','2026-12-19']);
const selected={supplier:{type:'values',values:['A','B']},total:{type:'rule',operator:'gte',first:'3'}};
const visible=visibleRows(rows,columns,selected,{key:'total',direction:'desc'});
assert.deepEqual(visible,[rows[0],rows[2]]);
assert.deepEqual(sumNodeCounts(visible,['total','initial_created','no_initial']),{total:16,initial_created:14,no_initial:2});
assert.deepEqual(visibleRows(rows,columns,{total:{type:'values',values:[]}},null),[]);
assert.deepEqual(visibleRows(rows,columns,{no_initial:{type:'values',values:[0]}},null),[rows[2],rows[3]]);
assert.deepEqual(visibleRows(rows,columns,{date:{type:'rule',operator:'between',first:'2026-12-18',second:'2026-12-19'}},{key:'date',direction:'desc'}),[rows[3],rows[2]]);
assert.deepEqual(visibleRows(rows,columns,{}, {key:'total',direction:'asc'}).map(r=>r.counts.total),[1,2,4,12]);
assert.deepEqual(rows.map(r=>r.counts.total),[12,2,4,1]); // sorting must not mutate the source
assert(matchesCell('High Carbon Ferro Chrome','text',{type:'rule',operator:'contains',first:'carbon'}));
assert(matchesCell('Ferro Silicon','text',{type:'rule',operator:'starts',first:'ferro'}));
assert(matchesCell('Ferro Silicon','text',{type:'rule',operator:'ends',first:'silicon'}));
assert(matchesCell(0,'number',{type:'rule',operator:'eq',first:'0'}));
assert(matchesCell(2,'number',{type:'rule',operator:'between',first:'2',second:'4'}));
assert(!validRule('number','between','4','2'));assert(!validRule('number','gt',''));
assert(!validRule('date','between','2026-12-19','2026-12-17'));
assert(compareCells('2026-12-31','2027-01-01','date')<0);
assert.deepEqual(sumNodeCounts([],['total','initial_created']),{total:0,initial_created:0});
console.log('Daily grid filters: multi-column selection, numeric/date/text rules, numeric sorting, zero and empty results, filtered Sankey totals passed.');
assert(!matchesCell('N/A','number',{type:'rule',operator:'eq',first:'0'}));
assert(!matchesCell('N/A','number',{type:'rule',operator:'gt',first:'0'}));
assert(matchesCell('N/A','number',{type:'values',values:['N/A']}));
assert(compareCells(2,'N/A','number')<0);
