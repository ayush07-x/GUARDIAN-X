/* V32: presentation-only organization. Existing actions and API authorization remain authoritative. */
(()=>{'use strict';
const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const nav=$('.gx-nav'),buttons=all('.gx-nav button');
const definitions=[['Monitor',['live','monitor','response']],['Sites & devices',['fleet','deployment','devices','account']],['Tools & reports',['voice','ai','reports','apps']],['Administration',['admin','settings']]];
buttons.forEach(b=>{if(b.classList.contains('gx-response-nav'))b.dataset.page='response';else if(!b.dataset.page)b.dataset.page='fleet';});
definitions.forEach(([title,pages])=>{
 const group=document.createElement('div');group.className='gx-nav-group';group.setAttribute('role','group');group.setAttribute('aria-label',title);
 const label=document.createElement('span');label.className='gx-nav-label';label.textContent=title;group.append(label);
 buttons.filter(b=>pages.includes(b.dataset.page)).forEach(b=>group.append(b));nav.append(group);
});
// Resolve duplicate route highlights and preserve injected response/fleet actions.
nav.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;buttons.forEach(x=>{x.classList.toggle('selected',x===b);x.setAttribute('aria-current',x===b?'page':'false');});});
function heading(before,id,title,description){const h=document.createElement('header');h.className='gx-section-intro';h.id=id;const t=document.createElement('h2'),p=document.createElement('p');t.textContent=title;p.textContent=description;h.append(t,p);before.before(h);return h;}
heading($('.gx-server-banner'),'gxOverviewHeading','Safety overview','Connection, live readings and response status in one place.');
heading($('.gx-command-grid'),'gxOperationsHeading','Live operations','Site context, recent events and system health.');
$('.gx-summary').setAttribute('aria-label','Live safety metrics');$('.gx-command-grid').setAttribute('aria-labelledby','gxOperationsHeading');
// Put actionable response and the customer directory before the workspace launcher.
const center=$('#gxAppCenter');center.before($('#gxResponseCenter'),$('#gxFleetCenter'));
const title=center.querySelector('h3');title.replaceChildren(document.createTextNode('Workspaces'));
const subtitle=document.createElement('small');subtitle.textContent='Choose a tool to continue';title.append(subtitle);
const descriptions={deployment:'Floor plans, zones & device positions',devices:'Register and configure field devices',ai:'Models and detection configuration',voice:'Scripts, voice previews & audio packs',reports:'Incident history, evidence & PDF exports',admin:'Users, team permissions & system controls'};
center.querySelectorAll('button').forEach(b=>{b.querySelector('span').textContent=descriptions[b.dataset.page]||'Open workspace';});
// Skip to the overview using a keyboard, without exposing a second live region.
const skip=document.createElement('a');skip.className='gx-skip';skip.href='#gxOverviewHeading';skip.textContent='Skip to safety overview';document.body.prepend(skip);
$('#gxOverviewHeading').tabIndex=-1;
})();
