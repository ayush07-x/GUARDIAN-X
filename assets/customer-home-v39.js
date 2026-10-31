/* V39: a dedicated customer home. No portfolio categories or simulated readings. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
  const button = (text, fn, cls = '') => { const b = el('button', text, cls); b.type = 'button'; b.onclick = fn; return b; };
  const svg = (tag, attrs = {}) => { const n = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.entries(attrs).forEach(([k,v]) => n.setAttribute(k, String(v))); return n; };
  const customer = () => currentUser?.role === 'customer';
  const kinds = {school:'School', office:'Office', hospital:'Hospital', coaching:'Coaching centre', commercial:'Commercial property', home:'Home', other:'Facility'};
  const metrics = [
    ['temperature','Temperature','°C','temperature_sensor_ok'], ['flame','Flame','0 / 1','flame_sensor_ok'],
    ['smoke','Smoke','index /100','smoke_sensor_ok'], ['humidity','Humidity','%RH','temperature_sensor_ok'], ['motion','Motion','0 / 1',null], ['sos','SOS button','0 / 1',null]
  ];
  const t = s => window.gxI18n?.t(s)||s;
  let receivedMono=0,ageMinute=-1;
  const snapshotNow=()=>snapshot?snapshot.server_time+Math.max(0,performance.now()-receivedMono)/1000:Date.now()/1000;
  const received=d=>d.reading_received_at?(window.gxI18n?.age(Math.max(0,snapshotNow()-d.reading_received_at))||'')+' · '+clock(d.reading_received_at):t('Not received');
  const num = n => typeof n === 'number' && Number.isFinite(n) ? Number(n.toFixed(1)).toString() : '—';
  const clock = t => t ? new Date(t * 1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'}) : 'Not received';
  const value = (key, n) => n == null ? '—' : ['flame','motion','sos'].includes(key) ? (n ? 'Detected' : 'Not detected') : num(n);
  const stateLabels = {ONLINE:'Online',OFFLINE:'Offline',NEVER_SEEN:'Awaiting connection',REVOKED:'Device disabled',ACCESS_INACTIVE:'Plan inactive'};
  const overview = $('gx34Overview');
  if (!overview) return;
  const root = el('section', null, 'gx39-home'); root.id = 'gxCustomerHome'; root.hidden = true;
  root.innerHTML = `<header class="gx39-welcome"><div class="gx39-welcome-copy"><span class="gx39-kicker" id="gx39FacilityKind">YOUR FACILITY</span><h2 id="gx39Welcome">Welcome back.</h2><p id="gx39FacilityName">Loading your facility…</p><span class="gx39-welcome-note">Your devices. Your readings. One simple view.</span><label class="gx39-facility-picker" id="gx39FacilityPicker" hidden>Facility<select id="gx39Facility" aria-label="Your assigned facility"></select></label><div class="gx39-hero-actions"><button id="gx39JumpDevices" type="button">View my devices <span aria-hidden="true">↓</span></button><button id="gx39Billing" type="button">My subscription ↗</button></div></div><div class="gx39-brand-scene" role="img" aria-label="Guardian X red and blue shield with temperature, smoke and alarm symbols"><div class="gx39-orbit"></div><div class="gx39-platform"></div><img src="assets/guardian-x-brand-v31.png" alt="" class="gx39-brand-shield"><span class="gx39-symbol gx39-symbol-heat"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M12 19V7a4 4 0 0 1 8 0v12a7 7 0 1 1-8 0Z"/><path d="M16 10v13m-1 0h2"/></svg><b>Temperature</b></span><span class="gx39-symbol gx39-symbol-smoke"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M6 21h18a5 5 0 0 0 0-10 7 7 0 0 0-13-2 6 6 0 0 0-5 12Zm3 5h14M12 30h9"/></svg><b>Smoke</b></span><span class="gx39-symbol gx39-symbol-alarm"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="m5 12 6 0 7-6v20l-7-6H5ZM23 11q5 5 0 10m4-14q9 9 0 18"/></svg><b>Local alarm</b></span><span class="gx39-brand-caption">VERIFIED DETECT GUIDE</span></div></header>
    <div id="gx39RenewalSlot"></div><div id="gx39Alert" class="gx39-alert" role="alert" hidden></div>
    <div class="gx39-summary" id="gx39Summary"></div><p id="gx39Status" class="gx39-status" role="status">Connecting to your devices…</p>
    <p class="gx40-guide">1. Choose a device below. &nbsp; 2. Tap a sensor to see its graph. &nbsp; Need help? Open Support.</p><div class="gx39-monitor-grid"><section class="gx39-panel gx39-devices"><header><div><span class="gx39-kicker">YOUR DEVICES</span><h3 id="gx39DevicesHeading" tabindex="-1">My devices</h3></div><span id="gx39DeviceCount"></span></header><label class="gx39-search"><span class="gx39-sr">Find a device</span><input id="gx39Search" type="search" placeholder="Find a device or room…"></label><div id="gx39NodeList" class="gx39-node-list"></div><div class="gx39-pagination" id="gx39Pagination"><button id="gx39Prev" type="button" aria-label="Previous devices">←</button><span id="gx39Page"></span><button id="gx39Next" type="button" aria-label="Next devices">→</button></div></section>
    <section class="gx39-panel gx39-readings" aria-labelledby="gx39NodeTitle"><header><div><span class="gx39-kicker">SELECTED DEVICE</span><h3 id="gx39NodeTitle">Select a device</h3><p id="gx39NodeMeta"></p></div><span id="gx39NodeState" class="gx39-badge"></span></header><p id="gx39ReadingState" class="gx39-reading-state"></p><div class="gx39-sensors" id="gx39Sensors" role="group" aria-label="Choose a sensor to view its readings"></div><div class="gx39-chart-heading"><div><span class="gx39-kicker">READINGS OVER TIME</span><h4 id="gx39ChartTitle">Temperature</h4></div><label>Period<select id="gx39Window"><option value="15">15 min</option><option value="60" selected>1 hour</option><option value="360">6 hours</option><option value="1440">24 hours</option></select></label></div><div class="gx39-chart-wrap"><svg id="gx39Chart" viewBox="0 0 640 190" role="img" aria-label="Selected sensor history"></svg><p id="gx39ChartEmpty"></p></div><p id="gx39ChartNote" class="gx39-note"></p><details class="gx39-table-details"><summary>View readings as a table</summary><div id="gx39Table"></div></details><div class="gx39-node-footer"><span id="gx39CameraHealth"></span><button id="gx39Support" type="button">Report a device issue ↗</button></div></section></div>
    <footer class="gx39-footer"><span>Last received values only. Cloud status does not confirm local alarm operation.</span><button id="gx39Motion" type="button" aria-pressed="false">Pause motion</button></footer>`;
  [...overview.children].forEach(n => n.classList.add('gx39-staff-overview')); overview.prepend(root);
  ['gx39NodeTitle','gx39NodeMeta','gx39FacilityName','gx39Welcome'].forEach(id=>$(id).dataset.userContent='');
  const art=el('div',null,'gx42-hero-art'),house=el('img');house.src='assets/icons-v42/home.svg';house.alt='';art.setAttribute('aria-hidden','true');art.append(house);root.querySelector('.gx39-brand-scene').replaceWith(art);
  root.querySelector('.gx40-guide').remove();root.querySelector('.gx39-monitor-grid').prepend(root.querySelector('.gx39-readings'));
  const deviceLabel=el('label','Device','gx42-device-picker'),devicePicker=el('select');devicePicker.id='gx42DeviceSelect';devicePicker.setAttribute('aria-label','Choose device for sensor readings');deviceLabel.append(devicePicker);$('gx39ReadingState').before(deviceLabel);
  const moreButton=button('More sensors +',()=>{moreSensors=!moreSensors;moreButton.setAttribute('aria-expanded',String(moreSensors));moreButton.textContent=moreSensors?'Fewer sensors −':'More sensors +';if(!moreSensors&&!['temperature','flame','smoke'].includes(metric))metric='temperature';renderNode();drawChart();},'gx42-text-button');moreButton.id='gx42MoreSensors';moreButton.setAttribute('aria-expanded','false');moreButton.setAttribute('aria-controls','gx39Sensors');$('gx39Sensors').after(moreButton);
  const chartStats=el('div',null,'gx42-chart-stats');chartStats.id='gx42ChartStats';root.querySelector('.gx39-chart-wrap').before(chartStats);$('gx39Chart').setAttribute('viewBox','0 0 640 210');
  devicePicker.onchange=()=>pickNode(devicePicker.value);let moreSensors=false;
  let epoch = 0, homeRequest = 0, trendRequest = 0, snapshot = null, trend = null, facility = '', selected = '', metric = 'temperature', page = 0, loading = false;
  const valid = (g,t) => g === epoch && t === authToken && customer();
  const visible = () => customer() && !overview.hidden && !document.hidden;
  const selectedNode = () => snapshot?.devices.find(d => d.device_id === selected);
  const scoped = () => (snapshot?.devices || []).filter(d => facility === '*' || d.building_id === facility);
  function syncMotion() {
    const reduced = document.body.classList.contains('gx-reduce-motion') || matchMedia('(prefers-reduced-motion: reduce)').matches;
    root.classList.toggle('gx39-still', reduced || !visible() || document.body.classList.contains('alert-mode') || !snapshot || snapshot.devices.some(d => d.signal_state === 'CRITICAL'));
    $('gx39Motion').textContent = reduced ? 'Resume motion' : 'Pause motion'; $('gx39Motion').setAttribute('aria-pressed', String(reduced));
  }
  function clearReadings(message) {devicePicker.replaceChildren();devicePicker.disabled=true;moreButton.hidden=true;
    $('gx39Sensors').replaceChildren(); $('gx39NodeTitle').textContent = 'Select a device'; $('gx39NodeMeta').textContent = ''; $('gx39NodeState').textContent = '';
    $('gx39ReadingState').textContent = message; $('gx39CameraHealth').textContent = ''; $('gx39Support').disabled = true;
    trend = null; drawChart();
  }
  function pickNode(key, focus = false) {
    if (!scoped().some(d => d.device_id === key)) return;
    selected = key; trendRequest++; trend = null; renderNodes(); renderNode(); drawChart(); loadTrend();
    if (focus && matchMedia('(max-width: 800px)').matches) $('gx39NodeTitle').scrollIntoView({block:'start',behavior:'auto'});
  }
  function renderNodes() {
    const q = $('gx39Search').value.trim().toLowerCase(), rows = scoped().filter(d => (d.name+' '+d.device_id).toLowerCase().includes(q));
    const active = document.activeElement?.dataset.node;devicePicker.replaceChildren();for(const d of scoped()){const o=el('option',d.name+' · '+(stateLabels[d.status]||'Unknown'));o.value=d.device_id;devicePicker.append(o);}devicePicker.value=selected;devicePicker.disabled=!scoped().length;
    page = Math.min(page, Math.max(0, Math.ceil(rows.length/6)-1)); const list = $('gx39NodeList'); list.replaceChildren();
    for (const d of rows.slice(page*6,page*6+6)) {
      const b = button('', () => pickNode(d.device_id, true), 'gx39-node'); b.dataset.node = d.device_id; b.setAttribute('aria-pressed', String(selected === d.device_id));
      const glyph = el('img',null,'gx39-node-glyph'), copy = el('span',null,'gx39-node-copy');
      glyph.src='assets/icons-v42/device.svg';glyph.alt='';
      const nameLabel=el('strong',d.name);nameLabel.dataset.userContent='';copy.append(nameLabel, el('small',d.device_id), el('small',!d.accessible ? 'Plan inactive' : !d.telemetry_live ? 'Readings unavailable' : d.sensor_fault ? 'Sensor fault reported' : 'View sensor readings'));
      const status = el('span',stateLabels[d.status]||'Unknown','gx39-badge');status.dataset.state = d.status;
      b.append(glyph,copy,status);list.append(b);
    }
    if (!rows.length) list.append(el('p',scoped().length ? 'No matching device.' : 'No devices assigned yet. Your Guardian X team will add them here.','gx39-empty'));
    $('gx39DeviceCount').textContent = scoped().length + ' total'; $('gx39Page').textContent = rows.length ? (page*6+1)+'–'+Math.min(page*6+6,rows.length)+' of '+rows.length : '0 devices';
    $('gx39Pagination').hidden = rows.length <= 6; $('gx39Prev').disabled = page===0; $('gx39Next').disabled = (page+1)*6>=rows.length;
    if (active) [...list.querySelectorAll('[data-node]')].find(b => b.dataset.node === active)?.focus({preventScroll:true});
  }
  function health(d, key) {
    if (!d.telemetry_live) return 'No fresh health report';
    if (!key || d.diagnostics[key] == null) return 'Health not reported';
    return d.diagnostics[key] ? 'Sensor reports OK' : 'Fault reported';
  }
  function renderNode() {
    const d = selectedNode(); if (!d) { clearReadings('Choose one of your devices to see its sensors.'); return; }
    $('gx39NodeTitle').textContent = d.name; $('gx39NodeMeta').textContent = d.device_id+' · '+d.site_name;
    $('gx39NodeState').textContent = stateLabels[d.status] || 'Unknown'; $('gx39NodeState').dataset.state = d.status;
    $('gx39ReadingState').textContent = !d.accessible ? 'Monitoring access is inactive. Check your subscription in Billing.' : d.telemetry_live ? 'Latest physical reading · '+clock(d.reading_received_at) : t('Data unavailable')+'. '+t('Last received')+' '+received(d)+'. '+t('Inspect connection');
    const focused = document.activeElement?.dataset.metric; $('gx39Sensors').replaceChildren();
    moreButton.hidden=false;
    for (const [key,label,unit,diagnostic] of metrics) {
      const b = button('', () => { metric=key;renderNode();drawChart(); },'gx39-sensor'); b.dataset.metric=key;b.setAttribute('aria-pressed',String(key===metric));
      const primary=['temperature','flame','smoke'].includes(key),known=d.telemetry_live&&d.readings[key]!=null&&(!diagnostic||d.diagnostics[diagnostic]!==false),icon=el('img',null,'gx42-sensor-icon');icon.src='assets/icons-v42/'+(primary?key:key==='humidity'?'temperature':key==='motion'?'device':'notifications')+'.svg';icon.alt='';
      b.append(icon,el('span',label),el('strong',known?value(key,d.readings[key]):'—'),el('small',key==='smoke'?'Signal index (0–100)':['flame','motion','sos'].includes(key)?'Detection state':unit),el('em',health(d,diagnostic)));b.hidden=!primary&&!moreSensors;b.classList.toggle('gx42-detected',key==='flame'&&known&&!!d.readings[key]);b.setAttribute('aria-label',label+': '+(known?value(key,d.readings[key])+' '+unit:'unavailable')+'. '+health(d,diagnostic)+'. Show graph.');
      const meta=d.sensors?.[key], explanation=d.telemetry_live?(meta?.interpretation?.[window.gxI18n?.language||'en']||''):t('Data unavailable. Inspect the connection. Previous readings are not current.');
      if(diagnostic)b.append(el('small',t('Not calibrated'),'gx43-calibration'),el('small',t('No verified calibration record'),'gx43-calibration-note'));
      b.append(el('small',t('Last received')+' '+received(d),'gx43-updated'),el('span',explanation,'gx43-meaning'));
      if(key==='smoke'&&known&&meta?.raw_input!=null)b.append(el('small',t('Raw input')+': '+num(meta.raw_input)));
      b.setAttribute('aria-label',t(label)+': '+(known?value(key,d.readings[key])+' '+unit:t('Data unavailable'))+'. '+t(health(d,diagnostic))+'. '+(diagnostic?t('Not calibrated')+'. ':'')+explanation);
      b.classList.toggle('gx39-fault',!!diagnostic&&d.diagnostics[diagnostic]===false);$('gx39Sensors').append(b);
    }
    if (focused) [...$('gx39Sensors').children].find(b=>b.dataset.metric===focused)?.focus({preventScroll:true});
    $('gx39CameraHealth').textContent = 'Camera · '+health(d,'camera_ok'); $('gx39Support').disabled = false;
  }
  function renderHome() {
    const beforeFacility=facility;const facilities = snapshot.facilities;
    if (!facilities.some(s=>s.building_id===facility) && facility!=='*') facility=facilities[0]?.building_id||'*';
    if (facilities.length===1) facility=facilities[0].building_id;
    const picker=$('gx39Facility');picker.replaceChildren();
    for(const s of facilities) { const o=el('option',s.name);o.value=s.building_id;picker.append(o); }
    if(facilities.length>1){const o=el('option','All my facilities');o.value='*';picker.append(o);}picker.value=facility;$('gx39FacilityPicker').hidden=facilities.length<2;
    const site=facilities.find(s=>s.building_id===facility);
    $('gx39Welcome').textContent='Welcome, '+(snapshot.customer.display_name||'back')+'.';
    $('gx39FacilityKind').textContent=site?(kinds[site.site_type]||'Facility').toUpperCase()+' / YOUR OVERVIEW':'YOUR OVERVIEW';
    $('gx39FacilityName').textContent=site?.name||(facilities.length?'Your '+facilities.length+' assigned facilities':'Your facility is not assigned yet');
    const ds=scoped(),stats=[['Total devices',ds.length,'Assigned to this view'],['Online',ds.filter(d=>d.status==='ONLINE').length,'Connection received ≤30s'],['Not connected',ds.filter(d=>['OFFLINE','NEVER_SEEN','REVOKED'].includes(d.status)).length,'Offline, waiting or disabled'],['Sensor faults',ds.filter(d=>d.sensor_fault).length,'Explicit fresh fault reports']];
    $('gx39Summary').replaceChildren();for(const [label,count,note] of stats){const card=el('div',null,'gx39-stat');card.append(el('span',label),el('strong',String(count)),el('small',note));$('gx39Summary').append(card);}
    if(!ds.some(d=>d.device_id===selected)){selected=ds[0]?.device_id||'';trendRequest++;trend=null;}
    const urgent=snapshot.devices.filter(d=>d.signal_state==='CRITICAL');$('gxOperations').classList.toggle('gx36-critical',!!urgent.length);$('gx39Alert').replaceChildren();$('gx39Alert').hidden=!urgent.length;
    if(urgent.length)$('gx39Alert').append(el('strong','Critical sensor alert'),el('span',urgent.map(d=>d.name).join(', ')),button('Open incidents',()=>gxOperations.route('response')));
    $('gx39Status').textContent='Updated '+clock(snapshot.server_time)+' · Refreshes every 10s'+(ds.some(d=>!d.accessible)?' · Some devices have inactive monitoring access':'');
    renderNodes();renderNode();syncMotion();if(beforeFacility!==facility)document.dispatchEvent(new CustomEvent('gx:facility'));
  }
  async function load() {
    if(!customer()||!authToken)return;
    const g=epoch,t=authToken,r=++homeRequest;loading=true;
    try { const data=await getJSON('/api/customer/home');if(!valid(g,t)||r!==homeRequest)return;snapshot=data;receivedMono=performance.now();renderHome();$('gxOpsSync').textContent='Snapshot · '+clock(data.server_time);await loadTrend(); }
    catch(e){if(valid(g,t)&&r===homeRequest){snapshot=null;selected='';trendRequest++;$('gxOpsSync').textContent='Connection unavailable';$('gx39Summary').replaceChildren();$('gx39NodeList').replaceChildren(el('p','Device information unavailable. Use Refresh to reconnect.','gx39-empty'));$('gx39Status').textContent='Connection unavailable · '+e.message;$('gx39Alert').replaceChildren();$('gx39Alert').hidden=true;$('gx39DeviceCount').textContent='—';$('gx39Page').textContent='';$('gx39Pagination').hidden=true;$('gx39FacilityPicker').hidden=true;$('gx39FacilityName').textContent='Facility information unavailable';clearReadings('Current readings are unavailable.');syncMotion();}}
    finally{if(g===epoch&&r===homeRequest)loading=false;}
  }
  async function loadTrend() {
    if(!customer())return;const d=selectedNode(),g=epoch,t=authToken,r=++trendRequest,key=selected,minutes=$('gx39Window').value;
    if(!d?.accessible){trend=null;drawChart();return;}
    try{const data=await getJSON('/api/operations/trends?'+new URLSearchParams({device_ids:key,minutes,points:30}));if(!valid(g,t)||r!==trendRequest||key!==selected||minutes!==$('gx39Window').value)return;trend=data;drawChart();}
    catch(e){if(valid(g,t)&&r===trendRequest){trend=null;drawChart();$('gx39ChartEmpty').textContent='History unavailable. Refresh to retry.';}}
  }
  function drawChart() {
    const chart=$('gx39Chart');chart.replaceChildren();const field=metrics.find(m=>m[0]===metric),items=trend?.series?.[0]?.items||[];
    chart.dataset.metric=metric;chartStats.replaceChildren();
    $('gx39ChartTitle').textContent=t(field[1])+' · '+field[2];$('gx39ChartNote').textContent='Peak per interval · missing readings stay as gaps.'+(trend&&(!trend.series[0]?.fresh||!selectedNode()?.telemetry_live)?' History is stale.':'');
    const points=Array.from({length:trend?.points||30},(_,bucket)=>{const row=items.find(p=>p.bucket===bucket);return {bucket,value:row?.[metric]??null};}),finite=points.filter(p=>typeof p.value==='number'&&Number.isFinite(p.value));
    $('gx39ChartEmpty').hidden=!!finite.length;$('gx39ChartEmpty').textContent=selected?'No valid physical readings in this period.':'Select a device to view its graph.';
    const title=svg('title');title.textContent=field[1]+' for '+(selectedNode()?.name||'selected node');chart.append(title);
    if(finite.length){const values=finite.map(p=>p.value);for(const [label,v]of [['Latest interval',values.at(-1)],['Lowest peak',Math.min(...values)],['Highest peak',Math.max(...values)]]){const stat=el('span');stat.append(el('small',label),el('b',value(metric,v)));chartStats.append(stat);}
    const discrete=['flame','motion','sos'].includes(metric),lo=discrete?0:Math.min(0,...finite.map(p=>p.value)),hi=discrete?1:metric==='humidity'?100:Math.max(1,...finite.map(p=>p.value))*1.12;
      const L=44,R=620,T=18,B=170,x=i=>L+i/(points.length-1)*(R-L),y=v=>B-(v-lo)/(hi-lo)*(B-T);
      for(let i=0;i<3;i++){const v=lo+(hi-lo)*i/2,yy=y(v);chart.append(svg('line',{x1:L,x2:R,y1:yy,y2:yy,class:'gx39-gridline'}));const label=svg('text',{x:L-8,y:yy+4,'text-anchor':'end'});label.textContent=discrete?(i===0?'No':i===2?'Yes':''):num(v);chart.append(label);}
      const defs=svg('defs'),grad=svg('linearGradient',{id:'gx42ChartFill',x1:'0',y1:'0',x2:'0',y2:'1'});grad.append(svg('stop',{offset:'0%','stop-color':metric==='smoke'||metric==='flame'?'#e8667a':'#609bff','stop-opacity':'.28'}),svg('stop',{offset:'100%','stop-color':'#111724','stop-opacity':'0'}));defs.append(grad);chart.append(defs);
      let run=[];const flush=()=>{if(run.length>1){const d=run.map((p,i)=>i?(discrete?'H'+x(p.bucket)+' V'+y(p.value):'L'+x(p.bucket)+' '+y(p.value)):'M'+x(p.bucket)+' '+y(p.value)).join(' ');chart.append(svg('path',{d:d+' L'+x(run.at(-1).bucket)+' '+B+' L'+x(run[0].bucket)+' '+B+' Z',fill:'url(#gx42ChartFill)',class:'gx42-chart-area'}),svg('path',{d,fill:'none',class:'gx39-chart-line'}));}run=[];};
      points.forEach(p=>{if(typeof p.value!=='number'||!Number.isFinite(p.value)){flush();return;}run.push(p);const dot=svg('circle',{cx:x(p.bucket),cy:y(p.value),r:3,class:'gx39-chart-point'}),hint=svg('title');hint.textContent=value(metric,p.value)+' '+field[2];dot.append(hint);chart.append(dot);});flush();
      for(const [xx,t,anchor] of [[L,trend.start,'start'],[R,trend.end,'end']]){const label=svg('text',{x:xx,y:201,'text-anchor':anchor});label.textContent=new Date(t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});chart.append(label);}
    }
    const table=el('table'),thead=el('thead'),hr=el('tr');hr.append(el('th','Last received in interval'),el('th',t(field[1])+' · '+field[2]));thead.append(hr);table.append(thead);const body=el('tbody');items.forEach(p=>{const tr=el('tr');tr.append(el('td',clock(p.timestamp)),el('td',value(metric,p[metric])));body.append(tr);});table.append(body);$('gx39Table').replaceChildren(table);
  }
  $('gx39Facility').onchange=()=>{facility=$('gx39Facility').value;selected='';page=0;trend=null;renderHome();drawChart();loadTrend();};
  $('gx39Search').oninput=()=>{page=0;renderNodes();};$('gx39Prev').onclick=()=>{page--;renderNodes();};$('gx39Next').onclick=()=>{page++;renderNodes();};
  $('gx39Window').onchange=()=>{trend=null;drawChart();loadTrend();};$('gx39Billing').onclick=()=>gxBilling.open();
  $('gx39JumpDevices').onclick=()=>{$('gx39DevicesHeading').focus();$('gx39DevicesHeading').scrollIntoView({block:'center',behavior:document.body.classList.contains('gx-reduce-motion')||matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});};
  $('gx39Support').onclick=()=>{const d=selectedNode();if(d)gxOperations.newTicket(currentUser.id,selected,{subject:'Device issue — '+d.name,description:d.name+' ('+d.device_id+') · '+(d.telemetry_live?'Fresh report':'Data unavailable')+'. Last received '+received(d)+'. Please inspect this device.'});};$('gx39Motion').onclick=()=>$('gxMotionToggle').click();
  const titles={overview:'Home',schools:'Sites & nodes',response:'Response center',support:'Support desk',readiness:'Site readiness',tools:'Workspaces',live:'Live console',settings:'Settings'};
  function syncRole() {
    const is=customer();document.body.classList.toggle('gx39-customer',is);root.hidden=!is;
    overview.querySelectorAll('.gx39-staff-overview').forEach(n=>{n.inert=is;});
    if(is)$('gx39RenewalSlot').append($('gx38RenewBanner'));else $('gx38Insights').querySelector('.gx38-heading').after($('gx38RenewBanner'));
    document.querySelectorAll('.gx-nav [data-page]').forEach(b=>{const k=b.dataset.page;b.hidden=is&&['schools','readiness','live'].includes(k);b.lastChild.textContent=is&&k==='overview'?'Home':is&&k==='settings'?'Settings':is&&k==='tools'?'Billing':is&&k==='response'?'Incidents':is&&k==='support'?'Support':titles[k];});
    document.querySelectorAll('.gx34-tabs [data-view]').forEach(b=>b.hidden=is);
    if(is&&!overview.hidden){$('gxWorkspaceTitle').textContent='Your facility, at a glance.';$('gxWorkspaceSubtitle').textContent='Welcome to your Guardian X dashboard.';}
    const skip=document.querySelector('.gx-skip');if(skip)skip.href=is?'#gx39DevicesHeading':'#gxOverviewHeading';
    const search=$('gxSearch');if(search){search.placeholder=is?'Find Home, Incidents, Billing or Support…':'Search workspaces, maps, devices, reports…';}
    syncMotion();
  }
  function reset() {epoch++;homeRequest++;trendRequest++;snapshot=trend=null;selected=facility='';metric='temperature';moreSensors=false;moreButton.setAttribute('aria-expanded','false');moreButton.textContent='More sensors +';page=0;loading=false;$('gx39Search').value='';$('gx39Window').value='60';$('gx39Welcome').textContent='Welcome back.';$('gx39FacilityName').textContent='Loading your facility…';$('gx39FacilityKind').textContent='YOUR FACILITY';$('gx39Facility').replaceChildren();$('gx39FacilityPicker').hidden=true;$('gx39Summary').replaceChildren();$('gx39NodeList').replaceChildren();$('gx39Alert').replaceChildren();$('gx39Alert').hidden=true;$('gx39Status').textContent='Connecting to your devices…';clearReadings('Loading your assigned nodes…');syncRole();}
  function expire(){
    if(!snapshot||!customer())return;
    let changed=false;const now=snapshotNow();
    for(const d of snapshot.devices){
      if(d.telemetry_live&&(!d.reading_received_at||now-d.reading_received_at>15)){
        d.telemetry_live=false;d.signal_state='UNKNOWN';d.sensor_fault=false;d.risk_index=d.predictive_risk=null;
        Object.keys(d.readings||{}).forEach(k=>d.readings[k]=null);Object.keys(d.diagnostics||{}).forEach(k=>d.diagnostics[k]=null);changed=true;
      }
      if(d.status==='ONLINE'&&(!d.last_seen||now-d.last_seen>30)){d.status='OFFLINE';changed=true;}
    }
    if(changed){renderHome();drawChart();}else if(ageMinute!==Math.floor(now/60))renderNode();ageMinute=Math.floor(now/60);
  }
  setInterval(expire,1000);document.addEventListener('visibilitychange',expire);
  document.addEventListener('gx:language',()=>{if(snapshot){renderHome();drawChart();}});
  window.gxCustomerHome={load,reset,pickNode,facility:()=>facility};
  const prior=applyRoleUI;applyRoleUI=function(){reset();prior();syncRole();if(customer())load();};
  document.addEventListener('gx:route',e=>{
    if(customer()&&e.detail.view==='overview'&&!document.hidden&&!document.body.classList.contains('gx-reduce-motion')&&!document.body.classList.contains('alert-mode')&&!matchMedia('(prefers-reduced-motion: reduce)').matches){root.animate?.([{opacity:.5,transform:'translateY(6px)'},{opacity:1,transform:'translateY(0)'}],{duration:220,easing:'ease-out'});}
if(customer()&&e.detail.view==='overview'){syncRole();if(!loading)load();}syncMotion();});
  new MutationObserver(syncMotion).observe(document.body,{attributes:true,attributeFilter:['class']});document.addEventListener('visibilitychange',()=>{syncMotion();if(visible()&&!loading)load();});
  matchMedia('(prefers-reduced-motion: reduce)').addEventListener?.('change',syncMotion);
  setInterval(()=>{if(visible()&&!loading)load();},10000);reset();if(customer())load();
})();
