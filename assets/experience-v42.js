/* V42 task directory. Existing authenticated workflows remain authoritative. */
(()=>{'use strict';
const $=id=>document.getElementById(id),el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;},icon=name=>{const i=el('img',null,'gx42-icon');i.src='assets/icons-v42/'+name+'.svg';i.alt='';return i;},button=(t,fn,cls)=>{const b=el('button',t,cls);b.type='button';b.onclick=fn;return b;};
const groups=[
['school','Schools & devices','Set up, connect and verify','home',[
 ['customer','New customer','Create a school account and link its facility.','users',true,()=>gxCustomerAdmin.open(false)],
 ['sites','Customers & sites','Find a school, its assigned nodes and service history.','home',false,()=>gxOperations.route('schools')],
 ['devices','Register devices','Assign devices to the correct customer and site.','device',true,()=>$('gxManageFleet').click()],
 ['map','Map Studio','Upload a floor plan and review its layout.','map',true,()=>gxOperations.legacyRoute('deployment')],
 ['verified','Verify device locations','Confirm the actual floor, room and device position.','checks',true,()=>gxSafety.maps()],
 ['hardware','Hardware credentials','Pair gateways and manage device connections.','device',true,()=>gxOperations.legacyRoute('devices')]]],
['response','Safety & response','Review records and coordinate staff','incidents',[
 ['incidents','Incident center','Evidence, delivery stages and acknowledgements.','incidents',false,()=>gxOperations.route('response')],
 ['readiness','School readiness','Contacts and practice drill records.','checks',false,()=>gxOperations.route('readiness')],
 ['contacts','Emergency contacts','Review recipients and escalation timing.','notifications',false,()=>gxSafety.contacts()],
 ['support','Support desk','Inspections, device issues and follow-ups.','support',false,()=>gxOperations.route('support')],
 ['voice','Voice Studio','Prepare and review school-approved audio.','voice',true,()=>gxOperations.legacyRoute('voice')]]],
['business','Accounts & service','People, plans and renewals','billing',[
 ['billing','Billing & plans','Subscriptions, renewal requests and grace periods.','billing',false,()=>gxBilling.open()],
 ['team','Users & permissions','Manage customers, team members and access.','users',true,()=>gxOperations.legacyRoute('admin')],
 ['policy','Emergency service policy','Renewal notices and a reviewed service handover.','incidents',false,()=>gxSafety.policy()]]],
['advanced','Advanced tools','Installer and administrator controls','settings',[
 ['live','Live console','Detailed sensor readings and diagnostics.','live',false,()=>gxOperations.route('live')],
 ['ai','AI configuration','Models and reviewed assistance settings.','ai',true,()=>gxOperations.legacyRoute('ai')],
 ['settings','Settings','Account and application preferences.','settings',false,()=>gxOperations.route('settings')]]]
];
const center=$('gxAppCenter');if(!center)return;center.replaceChildren();center.className='gx42-workspaces';const hero=el('header',null,'gx42-workspace-hero'),copy=el('div');copy.append(el('span','GUARDIAN X / WORKSPACE','gx42-kicker'),el('h2','Everything in its place.'),el('p','Choose the task. Get straight to work.'));hero.append(copy,icon('workspace'));center.append(hero);
const setup=el('section',null,'gx42-setup');setup.append(el('h3','Setting up a new school?'),el('p','Complete each step with the school and installer.'));const steps=el('div',null,'gx42-steps');[['1','Create account',()=>gxCustomerAdmin.open(false)],['2','Assign plan',()=>gxBilling.open()],['3','Register devices',()=>$('gxManageFleet').click()],['4','Verify locations',()=>gxSafety.maps()]].forEach(([n,t,fn])=>{const b=button('',()=>{if(currentUser?.role==='admin')fn();});b.append(el('span',n),el('b',t),el('i','↗'));steps.append(b);});setup.append(steps);center.append(setup);
const toolbar=el('div',null,'gx42-workspace-toolbar'),label=el('label','Find a workspace tool','gx42-search'),search=el('input');search.type='search';search.placeholder='Find a tool: maps, devices, billing…';search.setAttribute('aria-label','Search workspace tools');label.append(search);toolbar.append(label);const filters=el('div',null,'gx42-filters');filters.setAttribute('role','group');filters.setAttribute('aria-label','Filter workspace tools');toolbar.append(filters);center.append(toolbar);let category='all';
for(const [key,title]of [['all','All tools'],...groups.map(g=>[g[0],g[1]])]){const b=button(title,()=>{category=key;render();});b.dataset.category=key;filters.append(b);}
const result=el('p','','gx42-result-count');result.setAttribute('role','status');const body=el('div',null,'gx42-workspace-groups');center.append(result,body);
function render(){const staff=currentUser&&currentUser.role!=='customer';center.hidden=!staff;setup.hidden=currentUser?.role!=='admin';body.replaceChildren();filters.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(category===b.dataset.category)));if(!staff){result.textContent='';return;}const q=search.value.trim().toLowerCase();let count=0;
 for(const [id,name,note,glyph,tools]of groups){if(category!=='all'&&category!==id)continue;const items=tools.filter(t=>(!t[4]||currentUser.role==='admin')&&(t[1]+' '+t[2]+' '+name).toLowerCase().includes(q));if(!items.length)continue;
  const group=el('section',null,'gx42-tool-group');group.dataset.group=id;const head=el('header'),intro=el('div');intro.append(el('h3',name),el('p',note));head.append(icon(glyph),intro,el('span',String(items.length),'gx42-group-count'));group.append(head);const grid=el('div',null,'gx42-tool-grid');
  for(const [key,title,desc,type,admin,fn]of items){const b=button('',()=>{if(!currentUser||currentUser.role==='customer'||admin&&currentUser.role!=='admin')return;fn();},'gx42-tool');b.dataset.tool=key;const text=el('span',null,'gx42-tool-copy');text.append(el('strong',title),el('small',desc));b.append(icon(type),text,el('span','↗','gx42-tool-arrow'));grid.append(b);count++;}group.append(grid);body.append(group);
 }result.textContent=count+' tools'+(category==='all'?' across your workspace':' in this group');if(!count){const empty=el('div',null,'gx42-workspace-empty');empty.append(el('h3','No matching tools'),el('p','Try “map”, “device” or “billing”.'),button('Clear search',()=>{search.value='';category='all';render();}));body.append(empty);}}
function navIcons(){const map={overview:'home',schools:'device',response:'incidents',support:'support',readiness:'checks',tools:currentUser?.role==='customer'?'billing':'workspace',live:'live',settings:'settings'};document.querySelectorAll('.gx-nav [data-page]').forEach(b=>{const old=b.firstElementChild,name=map[b.dataset.page]||'workspace';if(!old||old.dataset.iconName===name)return;const n=icon(name);n.dataset.iconName=name;old.replaceWith(n);});}
search.addEventListener('input',render);const previous=applyRoleUI;applyRoleUI=function(){previous();search.value='';category='all';render();navIcons();};document.addEventListener('gx:route',e=>{navIcons();if(e.detail.view==='tools')render();});
const tools=$('gx34Tools');const hideLegacy=()=>[...tools.children].filter(n=>n.tagName==='BUTTON'&&!n.hidden).forEach(n=>n.hidden=true);hideLegacy();new MutationObserver(hideLegacy).observe(tools,{attributes:true,subtree:true,attributeFilter:['hidden']});$('gxFleetCenter').classList.add('gx42-fleet-details');render();navIcons();window.gxExperience={renderWorkspaces:render};
})();
