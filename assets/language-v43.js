/* Translate application labels only; preserve user entered names and content. */
(()=>{'use strict';let language='en';try{language=localStorage.getItem('gx.language')==='hi'?'hi':'en';}catch{}
const labels=window.gxHindiLabels||{},original=new WeakMap(),attrs=new WeakMap();
const t=s=>language==='hi'?(labels[s]||s):s;
function translate(){document.documentElement.lang=language;const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
while(n=walker.nextNode()){if(n.parentElement?.closest('script,style,textarea,input,[data-user-content]'))continue;let state=original.get(n);if(state&&n.nodeValue!==state.last){original.delete(n);state=null;}const raw=state?.raw??n.nodeValue,key=raw.trim();if(!(key in labels))continue;const next=raw.replace(key,t(key));if(n.nodeValue!==next)n.nodeValue=next;original.set(n,{raw,last:next});}
for(const el of document.querySelectorAll('[aria-label],[placeholder]')){if(el.closest('[data-user-content]'))continue;let state=attrs.get(el)||{};for(const key of ['aria-label','placeholder']){const val=el.getAttribute(key);if(val==null)continue;const prev=state[key],raw=prev&&prev.last===val?prev.raw:val;if(!(raw in labels))continue;const next=t(raw);if(next!==val)el.setAttribute(key,next);state[key]={raw,last:next};}attrs.set(el,state);}}
let pending=false;const schedule=()=>{if(pending)return;pending=true;queueMicrotask(()=>{pending=false;translate();});};
function set(value){language=value==='hi'?'hi':'en';try{localStorage.setItem('gx.language',language);}catch{}document.dispatchEvent(new CustomEvent('gx:language'));translate();}
function age(seconds){if(seconds<60)return language==='hi'?Math.floor(seconds)+' सेकंड पहले':Math.floor(seconds)+' seconds ago';if(seconds<3600)return language==='hi'?Math.floor(seconds/60)+' मिनट पहले':Math.floor(seconds/60)+' minutes ago';return language==='hi'?Math.floor(seconds/3600)+' घंटे पहले':Math.floor(seconds/3600)+' hours ago';}
window.gxI18n={t,set,age,translate,get language(){return language;}};
new MutationObserver(schedule).observe(document.body,{childList:true,characterData:true,subtree:true});translate();})();
