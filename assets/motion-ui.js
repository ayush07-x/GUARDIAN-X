/* V33 progressive motion: data and emergency states are never delayed. */
(()=>{'use strict';
const reduced=()=>document.body.classList.contains('gx41-emergency')||document.body.classList.contains('alert-mode')||document.body.classList.contains('gx-reduce-motion')||matchMedia('(prefers-reduced-motion: reduce)').matches;
const animations=new Set();
function animate(node,frames,options){if(reduced()||!node.animate||document.hidden)return;const a=node.animate(frames,options);animations.add(a);a.onfinish=a.oncancel=()=>animations.delete(a);}
const cards=[...document.querySelectorAll('.gx-launch-grid button,.sensor-card')];
if('IntersectionObserver' in window){const observer=new IntersectionObserver(entries=>{let order=0;for(const entry of entries){if(!entry.isIntersecting)continue;observer.unobserve(entry.target);animate(entry.target,[{opacity:.7,transform:'translateY(12px) scale(.985)'},{opacity:1,transform:'none'}],{duration:350,delay:Math.min(order++*40,160),easing:'cubic-bezier(.2,.8,.2,1)'});}}, {threshold:.15});cards.forEach(c=>observer.observe(c));}
// Tilt is limited to workspace launchers, fine pointers and users who allow motion.
document.querySelectorAll('.gx-launch-grid button').forEach(card=>{
 card.addEventListener('pointermove',event=>{if(reduced()||event.pointerType!=='mouse')return;const b=card.getBoundingClientRect();card.style.setProperty('--gx-ry',`${((event.clientX-b.left)/b.width-.5)*4}deg`);card.style.setProperty('--gx-rx',`${(.5-(event.clientY-b.top)/b.height)*4}deg`);});
 card.addEventListener('pointerleave',()=>{card.style.removeProperty('--gx-rx');card.style.removeProperty('--gx-ry');});
});
// Animate changed labels, never interpolate or invent intermediate safety readings.
for(const id of ['gxRisk','gxEvent','gxTelemetry','gxDevices']){const node=document.getElementById(id);if(!node)continue;let text=node.textContent;new MutationObserver(()=>{if(text===node.textContent)return;text=node.textContent;animate(node,[{backgroundColor:'#24618488'},{backgroundColor:'transparent'}],{duration:420,easing:'ease-out'});}).observe(node,{childList:true,characterData:true,subtree:true});}
function stop(){if(reduced()||document.hidden){for(const a of [...animations])a.cancel();cards.forEach(c=>{c.style.removeProperty('--gx-rx');c.style.removeProperty('--gx-ry');});}}
new MutationObserver(stop).observe(document.body,{attributes:true,attributeFilter:['class']});
matchMedia('(prefers-reduced-motion: reduce)').addEventListener?.('change',stop);document.addEventListener('visibilitychange',stop);
})();
