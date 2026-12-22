export const themes = [
 {id:'default',name:'Compact Apple (Default)',description:'Refined system typography, soft surfaces and compact industrial layouts.',colors:['#0071e3','#f5f5f7','#ffffff']},
 {id:'classic',name:'First UI',description:'Original compact FA-IQM layout, corporate navigation and dense operational grids.',colors:['#173a50','#f4f6f8','#ffffff']},
 {id:'apple',name:'Apple Spacious',description:'Spacious layout, soft surfaces and rounded controls.',colors:['#0071e3','#f5f5f7','#ffffff']},
 {id:'true-blue',name:'True Blue',description:'JSW Steel inspired navy, corporate blue and crisp white.',colors:['#003b71','#0072bc','#ed1c24']},
 {id:'minimal',name:'Minimal',description:'Facebook inspired blue, simple cards and neutral grey.',colors:['#0866ff','#f0f2f5','#ffffff']},
 {id:'saas',name:'SaaS style',description:'Jira inspired navigation, compact surfaces and blue accents.',colors:['#0c66e4','#172b4d','#f7f8f9']},
 {id:'dark',name:'Dark',description:'Adaptive Apple-style dark surfaces, luminous accents and layered depth.',colors:['#0a84ff','#1c1c1e','#323236']},
 {id:'excited',name:'Excited',description:'A colourful market workspace with vivid signals and crisp data cards.',colors:['#00b894','#6758ed','#ffb547']},
] as const;
export type Appearance = {size:number;contrast:string;theme:string;font:string};
export const defaults:Appearance={size:100,contrast:'standard',theme:'default',font:'system'};
export function readAppearance(key:string):Appearance {
 try { const p=JSON.parse(localStorage.getItem(key)||'null')||{};
 return {size:[100,110,120,130].includes(p.size)?p.size:100,contrast:['standard','dark','darker'].includes(p.contrast)?p.contrast:'standard',theme:themes.some(t=>t.id===p.theme)?p.theme:'default',font:['system','arial','georgia'].includes(p.font)?p.font:'system'};
 } catch { return {...defaults}; }
}
export function applyAppearance(p:Appearance){
 const root=document.documentElement;
 root.dataset.appTheme=p.theme;root.dataset.readingContrast=p.contrast;root.dataset.appFont=p.font;
 root.style.setProperty('--user-font-scale',String(p.size/100));
}
// Retain the last selected appearance on the sign-in screen, including after reload.
applyAppearance(readAppearance('faiqm-appearance:last'));
