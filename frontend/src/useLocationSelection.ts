import {useCallback,useState} from 'react';

// Separate preferences for each user, API environment and page. Null means all;
// an empty array is an intentional selection of no locations.
export default function useLocationSelection(page:string,userId:string,api:string){
 const key=`faiqms.locations.v1:${api}:${userId}:${page}`;
 const [selected,setSelected]=useState<string[]|null>(()=>{
  try{
   const value=JSON.parse(localStorage.getItem(key)||'null');
   if(value===null)return null;
   if(Array.isArray(value)&&value.length<=500&&value.every(id=>typeof id==='string'&&id.length>0&&id.length<=200))return [...new Set<string>(value)];
  }catch{/* Unavailable storage or an invalid preference must not block navigation. */}
  return null;
 });
 const change=useCallback((value:string[]|null)=>{
  // Save in the event handler so immediate navigation cannot lose the selection.
  try{localStorage.setItem(key,JSON.stringify(value));}catch{/* Keep the current page usable. */}
  setSelected(value);
 },[key]);
 return [selected,change] as const;
}
