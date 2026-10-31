function resolveApiBase(){
  const raw=(localStorage.getItem("gx_api_base")||"").trim().replace(/\/$/,"");
  const saved=raw.replace(/\/api$/i,"");
  if(saved) return saved;
  if(location.protocol==="file:") return "http://127.0.0.1:8000";
  return "";
}
const API_BASE = resolveApiBase();
const AUTH_CLIENT_VERSION = "24";
let authToken = localStorage.getItem("gx_auth_token") || "";
let currentUser = null;
let loginMode = localStorage.getItem("gx_login_mode") || "customer";
const savedAuthVersion = localStorage.getItem("gx_auth_client_version") || "";
if(savedAuthVersion !== AUTH_CLIENT_VERSION){
  authToken = "";
  localStorage.removeItem("gx_auth_token");
  localStorage.removeItem("gx_user");
  localStorage.setItem("gx_auth_client_version", AUTH_CLIENT_VERSION);
}else{
  try{ currentUser = JSON.parse(localStorage.getItem("gx_user") || "null"); }catch{ currentUser = null; localStorage.removeItem("gx_user"); }
}
const nativeFetch = window.fetch.bind(window);
window.fetch = (input, init={}) => {
  const url = typeof input === "string" ? input : input?.url || "";
  const apiPrefix = `${API_BASE}/api/`;
  const sameOriginApi = url.startsWith("/api/") || url.startsWith(apiPrefix);
  if(sameOriginApi && authToken){
    const headers = new Headers(init.headers || {});
    headers.set("Authorization", `Bearer ${authToken}`);
    init={...init,headers};
  }
  return nativeFetch(input,init);
};
const $ = (id) => document.getElementById(id);

let lastSensor = null;
let activity = [];
let trendSamples = [];
let escalationLevel = 1;

const clamp = (n, min=0, max=100) => Math.max(min, Math.min(max, Number(n) || 0));

function nowText(){return new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",second:"2-digit"});}
function setText(id,value){const el=$(id);if(el)el.textContent=value??"--";}
function escapeHtml(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"}[c]));}
function addActivity(text,danger=false){activity.unshift({text,danger,time:nowText()});activity=activity.slice(0,18);renderActivity();}
function renderActivity(){const box=$("activityList");if(!activity.length){box.innerHTML='<div class="empty-activity">Waiting for sensor activity…</div>';return;}box.innerHTML=activity.map(a=>`<div class="activity-item ${a.danger?"danger":""}"><i></i><b>${escapeHtml(a.text)}</b><time>${a.time}</time></div>`).join("");}
function clearActivity(){activity=[];renderActivity();}
function normalizeBool(v){if(typeof v==="boolean")return v;if(typeof v==="number")return v!==0;if(typeof v==="string")return ["true","yes","detected","on","1","active"].includes(v.toLowerCase());return false;}
function smokePercent(data){if(data?.smoke!==undefined&&data?.smoke!==null){const n=Number(data.smoke);return clamp(n);}const raw=Number(data?.smoke_raw??0);return clamp(raw>100?raw/4095*100:raw);}
function flameDetected(data){if(data?.flame!==undefined&&data?.flame!==null)return normalizeBool(data.flame);const raw=Number(data?.flame_raw??0);return raw>0&&raw<1200;}
function tempScore(t){return clamp((Number(t)-25)*2.5);}

// Transparent weighted sensor-fusion engine. The backend can provide its own score; this is the local fallback.
function localRisk(data){
  const smoke=smokePercent(data), temp=tempScore(data.temperature), flame=flameDetected(data)?100:0;
  const motion=normalizeBool(data.motion)?35:0, sos=normalizeBool(data.emergency_button??data.sos??data.manual_sos)?100:0;
  const cameraFire=normalizeBool(data.camera_fire), cameraSmoke=normalizeBool(data.camera_smoke);
  const camera=cameraFire?100:(cameraSmoke?60:0);
  let score=smoke*.28+temp*.20+flame*.22+motion*.08+sos*.12+camera*.10;
  if(flame)score+=12;if(sos)score+=18;if(smoke>=70&&Number(data.temperature)>=40)score+=12;if(cameraFire&&smoke>=30)score+=10;
  return Math.round(clamp(score));
}

function predictiveRisk(data,current){
  const t=Date.now();trendSamples.push({t,smoke:smokePercent(data),temp:Number(data.temperature)||0});
  trendSamples=trendSamples.filter(x=>t-x.t<60000).slice(-12);
  if(trendSamples.length<2)return {score:Math.round(current),label:"STABLE",note:"Building trend baseline"};
  const first=trendSamples[0],last=trendSamples[trendSamples.length-1];
  const ds=last.smoke-first.smoke,dt=last.temp-first.temp;
  const predicted=clamp(current+Math.max(0,ds)*.35+Math.max(0,dt)*2);
  const label=ds>8||dt>3?"RISING":ds<-5&&dt<0?"FALLING":"STABLE";
  const note=label==="RISING"?"Rapidly rising risk indicators":label==="FALLING"?"Risk indicators are falling":"No rapid trend detected";
  return {score:Math.round(predicted),label,note};
}

function deriveState(data){
  const risk=Math.round(data.risk_score??localRisk(data));
  const predictive=Math.round(data.predictive_risk??predictiveRisk(data,risk).score);
  const sos=normalizeBool(data.emergency_button??data.sos??data.manual_sos);
  const flame=flameDetected(data), smoke=smokePercent(data), temp=Number(data.temperature)||0;
  if(sos)return {level:"danger",title:"MANUAL SOS ACTIVATED",message:"Emergency button input is active. Verify the monitored area and follow the emergency procedure.",action:"RESPOND + ESCALATE",risk:Math.max(risk,90),predictive};
  if(risk>=75||flame)return {level:"danger",title:"FIRE SENSOR ALERT",message:"Multiple safety inputs indicate an elevated fire condition. Follow the approved facility emergency procedure and contact authorised staff.",action:"REVIEW ALERT",risk:Math.max(risk,75),predictive};
  if(risk>=45||predictive>=55||smoke>=45||temp>=40)return {level:"warning",title:"ELEVATED FIRE RISK",message:"Sensor fusion or a rising trend requires verification and closer monitoring.",action:"VERIFY + MONITOR",risk,predictive};
  return {level:"safe",title:"SYSTEM NORMAL",message:"No immediate hazard indicated by the current sensor values.",action:"MONITORING",risk,predictive};
}

function renderFusion(fusion){
  const values=fusion||{};
  const keys=["smoke","temperature","flame","motion","manual","camera"];
  if(!keys.some(k=>values[k]!==undefined&&values[k]!==null)){ $("fusionBars").innerHTML='<div class="empty-activity">Waiting for live sensor evidence…</div>'; setText("fusionTotal","--"); return; }
  const labels=[["Smoke",values.smoke],["Temperature",values.temperature],["Flame",values.flame],["PIR Motion",values.motion],["Manual SOS",values.manual],["Camera",values.camera]];
  $("fusionBars").innerHTML=labels.map(([name,v])=>`<div class="fusion-row"><span>${name}</span><div class="bar"><i style="width:${clamp(v)}%"></i></div><b>${Math.round(clamp(v))}%</b></div>`).join("");
  const max=Math.round(Math.max(0,...labels.map(x=>Number(x[1])||0)));
  setText("fusionTotal",`${max}%`);
}

function renderSensor(data){
  lastSensor=data||{};
  const live=Boolean(data?.telemetry_live) && data?.status!=="WAITING_FOR_TELEMETRY" && data?.status!=="NO_SITE_ASSIGNED";
  if(!live){
    setText("temp","--");setText("humidity","--");setText("smoke","--");setText("flame","--");setText("motion","--");setText("sos","--");setText("device","WAITING FOR DEVICE");setText("time",data?.timestamp?new Date(Number(data.timestamp)*1000).toLocaleTimeString():"--");
    setText("score","--");setText("predictiveRisk","--");setText("event",data?.status==="NO_SITE_ASSIGNED"?"NO SITE ASSIGNED":"WAITING FOR LIVE TELEMETRY");setText("message",data?.status==="NO_SITE_ASSIGNED"?"No active site/device is assigned to this account.":"The server is reachable, but no live telemetry has been received in the last 15 seconds.");setText("action",data?.status==="NO_SITE_ASSIGNED"?"CONTACT ADMIN":"WAIT FOR DEVICE TELEMETRY");
    setText("eventLog","NO LIVE EVENT");setText("actionLog",data?.status==="NO_SITE_ASSIGNED"?"ASSIGN SITE / DEVICE":"WAIT FOR TELEMETRY");setText("trend","WAITING");setText("trendNote","Waiting for live sensor stream");setText("edgeDecision","WAITING");setText("edgeStatus","LOCAL");setText("fusionStatus","WAITING");setText("camera","STANDBY");
    ["smokeCard","flameCard","sosCard"].forEach(id=>$(id)?.classList.remove("danger-live"));
    document.body.classList.remove("alert-mode","safe-mode");
    setText("alertTitle",data?.status==="NO_SITE_ASSIGNED"?"NO SITE ASSIGNED":"WAITING FOR LIVE TELEMETRY");setText("alertText",data?.status==="NO_SITE_ASSIGNED"?"Ask the administrator to assign an active site and device.":"Backend connection is available; waiting for the physical GUARDIAN-X telemetry stream.");setText("alertAction",data?.status==="NO_SITE_ASSIGNED"?"ASSIGN SITE":"WAITING");
    $("topStatusDot").style.background="var(--amber)";$("topStatusDot").style.boxShadow="0 0 12px var(--amber)";setText("topStatus",data?.status==="NO_SITE_ASSIGNED"?"SITE NOT ASSIGNED":"SERVER ONLINE · WAITING");
    // GSM availability is read from a physical gateway report, never inferred from risk state.setText("appAlert","READY");setText("appAlertMessage","App notification channel available.");
    setText("dataSource",data?.data_source||"NONE");setText("telemetryAge",data?.telemetry_age_seconds!=null?`${data.telemetry_age_seconds}s`:"--");setText("heroMode",data?.status==="NO_SITE_ASSIGNED"?"ACCOUNT SCOPE":"LOCAL-FIRST");
    const liveBadge=document.querySelector('.live-badge');if(liveBadge){liveBadge.classList.remove('simulation');liveBadge.innerHTML='<i></i> WAITING';}
    renderFusion({});
    return;
  }
  const state=deriveState(data);
  const local=localRisk(data);
  const source=String(data.data_source||"DEVICE").toUpperCase();
  setText("dataSource",source); setText("telemetryAge",data.telemetry_age_seconds!=null?`${data.telemetry_age_seconds}s`:"<2s");
  setText("heroMode",source==="DEMO"?"SIMULATION":source==="GATEWAY"?"LOCAL GATEWAY":"LIVE DEVICE");
  const modeEl=$("heroMode");if(modeEl){modeEl.classList.toggle("simulation",source==="DEMO");modeEl.classList.toggle("gateway",source==="GATEWAY");modeEl.classList.toggle("device",source==="DEVICE");}
  const liveBadge=document.querySelector('.live-badge');if(liveBadge){liveBadge.classList.toggle('simulation',source==="DEMO");liveBadge.innerHTML=source==="DEMO"?'<i></i> SIMULATION':'<i></i> LIVE STREAM';}
  const trend=data.predictive_risk!==undefined?{score:Number(data.predictive_risk),label:Number(data.predictive_risk)>Number(data.risk_score||local)+5?"RISING":"STABLE",note:data.trend_note||"Server predictive engine"}:predictiveRisk(data,local);

  setText("temp",data.temperature_sensor_ok===false?"FAULT":data.temperature??data.temp);setText("humidity",data.temperature_sensor_ok===false?"FAULT":data.humidity);setText("smoke",`${Math.round(smokePercent(data))}%`);
  setText("flame",flameDetected(data)?"DETECTED":"NOT DETECTED");setText("motion",normalizeBool(data.motion)?"DETECTED":"NOT DETECTED");
  setText("sos",normalizeBool(data.emergency_button??data.sos??data.manual_sos)?"ACTIVE":"STANDBY");
  setText("device",data.device_id??data.device??"GUARDIAN-X NODE");setText("time",data.timestamp?new Date(Number(data.timestamp)*1000).toLocaleTimeString():nowText());
  setText("score",`${state.risk}%`);setText("predictiveRisk",`${state.predictive}%`);setText("event",state.title);setText("message",state.message);setText("action",state.action);
  setText("eventLog",state.title);setText("actionLog",state.action);setText("trend",trend.label);setText("trendNote",trend.note);setText("edgeDecision",state.level.toUpperCase());
  setText("edgeStatus","LOCAL");setText("fusionStatus","ACTIVE");
  const camera=normalizeBool(data.camera_fire)?"FIRE VERIFIED":normalizeBool(data.camera_smoke)?"SMOKE VERIFIED":data.camera_fire===false||data.camera_smoke===false?"CLEAR":"STANDBY";setText("camera",camera);

  $("smokeCard").classList.toggle("danger-live",smokePercent(data)>=70);$("flameCard").classList.toggle("danger-live",flameDetected(data));$("sosCard").classList.toggle("danger-live",normalizeBool(data.emergency_button??data.sos??data.manual_sos));
  document.body.classList.toggle("alert-mode",state.level==="danger");document.body.classList.toggle("safe-mode",state.level==="safe");
  setText("alertTitle",state.title);setText("alertText",state.message);setText("alertAction",state.action);
  const color=state.level==="danger"?"var(--red)":state.level==="warning"?"var(--amber)":"var(--green)";$("topStatusDot").style.background=color;$("topStatusDot").style.boxShadow=`0 0 12px ${color}`;setText("topStatus",state.level==="danger"?"EMERGENCY STATE":state.level==="warning"?"ELEVATED RISK":"LIVE TELEMETRY");
  // Risk score does not imply a call was made; refreshGsmStatus() displays physical evidence.
  setText("appAlert","READY");setText("appAlertMessage","Incidents and camera evidence appear in Guardian X app.");
  renderFusion(data.fusion||{smoke:smokePercent(data),temperature:tempScore(data.temperature),flame:flameDetected(data)?100:0,motion:normalizeBool(data.motion)?35:0,manual:normalizeBool(data.emergency_button??data.sos)?100:0,camera:normalizeBool(data.camera_fire)?100:0});
  updateEvacuation();
  if(state.level==="danger")setText("reportPreview",`Critical incident · ${state.risk}% risk · ${state.title}`);
}

function showAuthGate(){const g=$("authGate");if(g)g.classList.remove("hidden");document.body.classList.add("auth-locked");}
function hideAuthGate(){const g=$("authGate");if(g)g.classList.add("hidden");document.body.classList.remove("auth-locked");}
function setLoginMode(mode){
  loginMode=mode==='admin'?'admin':'customer';
  localStorage.setItem('gx_login_mode',loginMode);
  document.querySelectorAll('.auth-mode').forEach(b=>b.classList.toggle('active',b.dataset.mode===loginMode));
  setText('authTitle',loginMode==='admin'?'GUARDIAN-X STAFF COMMAND':'GUARDIAN-X CUSTOMER PORTAL');
  setText('authDescription',loginMode==='admin'?'Admin and Team members sign in here. Admins receive full business/system control; Team members receive operational monitoring access.':'Customers sign in here to monitor only their assigned sites, devices, incidents and subscription status.');
  const email=$('webLoginEmail'); if(email) email.placeholder=loginMode==='admin'?'Admin / Team Login ID':'Customer Login ID';
}
function applyRoleUI(){
  const admin=currentUser?.role==='admin';
  const staff=admin||currentUser?.role==='operator';
  const customer=currentUser?.role==='customer';
  document.querySelectorAll('.admin-only').forEach(el=>el.classList.toggle('hidden',!admin));
  document.querySelectorAll('.staff-only').forEach(el=>el.classList.toggle('hidden',!staff));
  document.querySelectorAll('.customer-only').forEach(el=>el.classList.toggle('hidden',!customer));
  document.querySelectorAll('.menu-admin-only').forEach(el=>el.classList.toggle('hidden',!admin));
  const pill=$('webUserPill');
  if(pill)pill.textContent=currentUser?`${currentUser.display_name||currentUser.login_id||currentUser.email} · ${admin?'ADMIN':currentUser.role==='operator'?'TEAM':'CUSTOMER'}`:'SIGNED OUT';
  if(admin)loadAdminOverview();
  setLoginMode(loginMode);
}
function scrollToAdminCenter(){if(currentUser?.role!=='admin')return;$('settingsDrawer')?.classList.add('open');$('settingsBackdrop')?.classList.remove('hidden');const el=document.querySelector('.admin-center-card');if(el)setTimeout(()=>el.scrollIntoView({behavior:(document.body.classList.contains('gx-reduce-motion')?'auto':'smooth'),block:'start'}),80);}
async function webLogin(){
  const identifier=$("webLoginEmail")?.value.trim();
  const password=$("webLoginPassword")?.value||"";
  const msg=$("webLoginMessage");
  const button=document.querySelector('.auth-card .primary-settings-btn');
  if(!identifier||!password){if(msg)msg.textContent="Enter your GUARDIAN-X Login ID and password.";return;}
  if(button)button.disabled=true;
  try{
    const r=await nativeFetch(API_BASE+"/api/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({identifier,password})});
    const d=await r.json();
    if(!r.ok)throw new Error(d.detail||"Sign-in failed");
    if(!d.token)throw new Error("Server returned no sign-in token.");
    if(loginMode==="admin"&&!(["admin","operator"].includes(d.user?.role)))throw new Error("This account belongs to the Customer portal. Use CUSTOMER LOGIN.");
    if(loginMode==="customer"&&d.user?.role!=="customer")throw new Error("Admin/Team accounts must use ADMIN / TEAM LOGIN.");

    // Verify the exact token before changing the UI. This prevents the classic
    // login → dashboard → 401 → login loop when an old/stale session exists.
    const me=await nativeFetch(API_BASE+"/api/auth/me",{method:"GET",headers:{Authorization:`Bearer ${d.token}`}});
    const meBody=await me.json().catch(()=>({}));
    if(!me.ok)throw new Error(meBody.detail||"The server rejected the new sign-in session. Restart the current GUARDIAN-X backend and try again.");

    authToken=d.token;
    currentUser=meBody.user||d.user;
    localStorage.setItem("gx_auth_token",authToken);
    localStorage.setItem("gx_user",JSON.stringify(currentUser));
    localStorage.setItem("gx_auth_client_version",AUTH_CLIENT_VERSION);
    setLoginMessage("");
    hideAuthGate();
    applyRoleUI();
    await boot();
  }catch(e){
    authToken="";
    currentUser=null;
    localStorage.removeItem("gx_auth_token");
    localStorage.removeItem("gx_user");
    showAuthGate();
    if(msg)msg.textContent=(e instanceof TypeError||String(e.message||e).toLowerCase().includes("failed to fetch"))?`SERVER CONNECTION FAILED — ${API_BASE||location.origin}. Start the GUARDIAN-X backend on port 8000, then reload.`:(e.message||"Sign-in failed");
  }finally{if(button)button.disabled=false;}
}
function webLogout(){if(sensorTimer){clearInterval(sensorTimer);sensorTimer=null;}if(healthTimer){clearInterval(healthTimer);healthTimer=null;}lastSensor=null;activity=[];trendSamples=[];authToken='';currentUser=null;localStorage.removeItem('gx_auth_token');localStorage.removeItem('gx_user');latestIncidentId='';if(latestIncidentPhotoUrl){URL.revokeObjectURL(latestIncidentPhotoUrl);latestIncidentPhotoUrl='';}const photo=$('incidentPhoto');if(photo){photo.hidden=true;photo.removeAttribute('src');}setText('reportPreview','Sign in to view reports.');showAuthGate();applyRoleUI();}
let authInitPromise=null;
async function initWebAuth(){
  if(authInitPromise)return authInitPromise;
  authInitPromise=(async()=>{
    setLoginMode(loginMode);
    if(!authToken){showAuthGate();return;}
    try{
      const d=await getJSON('/api/auth/me');
      currentUser=d.user;
      localStorage.setItem('gx_user',JSON.stringify(currentUser));
      hideAuthGate();
      applyRoleUI();
      await boot();
    }catch(e){
      authToken='';currentUser=null;
      localStorage.removeItem('gx_auth_token');localStorage.removeItem('gx_user');
      showAuthGate();setLoginMessage('SESSION EXPIRED OR INVALID — please sign in again.');
    }
  })();
  try{return await authInitPromise;}finally{authInitPromise=null;}
}
async function loadAdminOverview(){
  if(currentUser?.role!=='admin')return;
  try{
    const d=await getJSON('/api/admin/overview'); const sum=d.summary||{};
    setText('adminUsersCount',sum.total_users||0);setText('adminTeamCount',sum.team_members||sum.operators||0);setText('adminCustomersCount',sum.customers||0);setText('adminSubsCount',sum.active_assignments||0);setText('adminNoPlanCount',sum.users_without_active_subscription||0);setText('adminExpiringCount',sum.expiring_30_days||0);setText('adminRecoveryCount',sum.open_password_reset_requests||0);setText('adminAnnualValue',`₹${Number(sum.active_paid_annual_value||0).toLocaleString('en-IN')}`);
    const p=$('adminOverviewPanel'); if(!p)return;
    const users=(d.users||[]).filter(u=>u.role==='customer'); const admins=(d.users||[]).filter(u=>u.role!=='customer'); const packages=d.packages||[];
    p.innerHTML=`<div class="admin-summary-line"><b>ACCOUNT OVERVIEW</b><span>${sum.active_users||0} active · ${sum.inactive_users||0} disabled · ${sum.customers||0} customers · ${sum.team_members||sum.operators||0} team members · ${sum.admins||0} admins</span></div>`
      +`<div class="admin-section-label">CUSTOMER MANAGEMENT</div>`
      +(users.map(u=>{const sub=u.subscription; const expiry=sub?.expires_at?new Date(Number(sub.expires_at)*1000).toLocaleDateString('en-IN'):'—'; const devices=(u.devices||[]).map(x=>x.device_id).filter(Boolean).join(', ')||'No device assigned'; const subtxt=sub?`${escapeHtml(sub.package_name)} · ${u.subscription_status}${Number(sub.price_yearly||0)>0?' · SEE BILLING':''}`:'NO SUBSCRIPTION'; const badge=u.subscription_status==='ACTIVE'?'ok':'warn'; return `<div class="admin-user-card"><div class="admin-user-main"><div class="admin-user-heading"><b>${escapeHtml(u.display_name||u.email)}</b><span class="role">CUSTOMER</span></div><small>Login ID <b>${escapeHtml(u.customer_login_id||String(u.id))}</b> · Account #${u.id}${u.email&& !String(u.email).endsWith('@local.guardianx')?` · ${escapeHtml(u.email)}`:''}</small><small>Devices: ${escapeHtml(devices)} · Sites: ${u.site_count||0}</small></div><div class="admin-user-details"><span class="sub-status ${badge}">${subtxt}</span><span class="admin-expiry">Expiry: ${expiry}</span><span class="account-state ${u.active?'active':'disabled'}">${u.active?'ACTIVE':'DISABLED'}</span></div><div class="admin-user-actions"><button class="mini-admin-btn primary" onclick="manageCustomer(${u.id})">MANAGE USER</button><button class="mini-admin-btn" onclick="manageSubscription(${u.id})">SUBSCRIPTION</button>${sub&&Number(sub.price_yearly||0)>0?`<button class="mini-admin-btn renew" onclick="renewCustomerInline(${u.id})">RENEW PLAN</button>`:`<button class="mini-admin-btn" onclick="assignCustomerInline(${u.id})">ASSIGN PLAN</button>`}<button class="mini-admin-btn" onclick="forceLogoutCustomer(${u.id})">SIGN OUT</button><button class="mini-admin-btn danger" onclick="removeCustomer(${u.id},${u.active?1:0})">${u.active?'REMOVE ACCESS':'RESTORE'}</button></div></div>`;}).join('')||'<div class="empty-activity">No customer accounts yet.</div>')
      +`<div class="admin-section-label">ADMIN / TEAM ACCOUNTS</div>`
      +(admins.map(u=>`<div class="admin-user admin-user-compact"><div><b>${escapeHtml(u.display_name||u.email)}</b><small>${escapeHtml(u.email)} · ID ${u.id}</small></div><div class="admin-row-meta"><span class="role">${escapeHtml((u.role||'').toUpperCase())}</span><span>${u.active?'ACTIVE':'DISABLED'}</span></div></div>`).join('')||'<div class="empty-activity">No additional staff accounts.</div>')
      +`<div class="admin-section-label">SUBSCRIPTION PACKAGES</div>`
      +(packages.map(x=>`<div class="admin-user admin-user-compact"><div><b>${escapeHtml(x.name)}</b><small>${escapeHtml(x.description||'')}</small></div><div class="admin-row-meta"><span class="sub-status ${Number(x.price_yearly||0)>0?'ok':'warn'}">₹${Number(x.price_yearly||0).toLocaleString('en-IN')}/${x.duration_months?`${x.duration_months} months`:'custom term'}</span></div></div>`).join('')||'None');
  }catch(e){const p=$('adminOverviewPanel');if(p)p.textContent=`Admin data unavailable: ${e.message}`;}
}
async function manageCustomer(userId){
  if(currentUser?.role!=="admin")return;
  try{
    const d=await getJSON('/api/admin/overview');
    const u=(d.users||[]).find(x=>Number(x.id)===Number(userId));
    if(!u){alert('Customer not found.');return;}
    const sub=u.subscription;
    const expiry=sub?.expires_at?new Date(Number(sub.expires_at)*1000).toLocaleDateString('en-IN'):'—';
    const devices=(u.devices||[]).map(x=>`${x.device_id} · ${x.name||''}`).join('\n')||'No assigned device';
    alert(`CUSTOMER DETAILS\n\nName: ${u.display_name}\nEmail: ${u.email}\nCustomer ID: ${u.id}\nStatus: ${u.active?'ACTIVE':'DISABLED'}\n\nPlan: ${sub?.package_name||'NONE'}\nBilling: ${sub&&Number(sub.price_yearly||0)>0?'SEE BILLING':'—'}\nExpiry: ${expiry}\n\nDevices:\n${devices}\n\nUse the action buttons on this customer row for RENEW PLAN, SIGN OUT, REMOVE ACCESS or ASSIGN PLAN.`);
  }catch(e){alert(e.message);}
}
function manageSubscription(){window.gxBilling?.open();}
function renewCustomerInline(){window.gxBilling?.open();}
function assignCustomerInline(){window.gxBilling?.open();}
async function forceLogoutCustomer(userId){if(currentUser?.role!=='admin')return;if(!confirm('Sign out this customer from all active web/app sessions?'))return;try{await getJSON(`/api/admin/users/${encodeURIComponent(userId)}/force-logout`,{method:'POST'});alert('All sessions revoked.');await loadAdminOverview();}catch(e){alert(e.message);}}
async function removeCustomer(userId,active){if(currentUser?.role!=='admin')return;if(active){if(!confirm('Remove this customer from GUARDIAN-X? The account will be permanently deleted along with its subscriptions, recovery requests and device ownership.'))return;try{await getJSON(`/api/admin/users/${encodeURIComponent(userId)}`,{method:'DELETE'});alert('Customer account removed.');await loadAdminOverview();}catch(e){alert(e.message);}}else{try{await getJSON(`/api/admin/users/${encodeURIComponent(userId)}/active`,{method:'POST',body:JSON.stringify({active:true})});alert('Customer account restored.');await loadAdminOverview();}catch(e){alert(e.message);}}}

function switchAdminTab(tab){document.querySelectorAll('.admin-tab').forEach(b=>b.classList.toggle('active',b.dataset.adminTab===tab));document.querySelectorAll('.admin-control-group[data-admin-panel]').forEach(p=>p.classList.toggle('hidden',p.dataset.adminPanel!==tab));}
function setLoginMessage(message){const el=$('webLoginMessage');if(el)el.textContent=message;}
function openAdminUserDialog(){window.gxCustomerAdmin?.open(false);}
async function openTeamMemberDialog(){if(currentUser?.role!=="admin")return;const name=prompt("Team member name:");if(!name)return;const suggested=name.trim().toUpperCase().replace(/[^A-Z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,24)||'TEAM';const loginId=prompt("Team Login ID:",suggested);if(!loginId)return;const password=prompt("Temporary password (8+ characters):");if(!password)return;const email=prompt("Contact email (optional):","")||"";try{const r=await getJSON('/api/admin/team',{method:'POST',body:JSON.stringify({login_id:loginId,display_name:name,password,contact_email:email})});alert(`TEAM MEMBER CREATED\n\nName: ${r.display_name}\nLogin ID: ${r.login_id}\nPassword: ${password}\n\nUse ADMIN / TEAM LOGIN. Team accounts receive monitoring and billing access; account administration remains Admin-only.`);loadAdminOverview();}catch(e){alert(e.message);}}
async function manageTeamRole(){if(currentUser?.role!=="admin")return;const id=prompt("User ID:");if(!id)return;const role=prompt("Role: admin / operator(team) / customer","operator");if(!role)return;const active=(prompt("Account active? type YES or NO","YES")||"YES").toUpperCase()!=="NO";try{await getJSON(`/api/admin/users/${encodeURIComponent(id)}/role`,{method:"POST",body:JSON.stringify({role,active})});alert(`Access updated · ${role.toUpperCase()} · ${active?'ACTIVE':'DISABLED'}.`);loadAdminOverview();}catch(e){alert(e.message);}}
function assignSubscriptionFromWeb(){window.gxBilling?.open();}
function renewAnnualSubscriptionFromWeb(){window.gxBilling?.open();}
async function renameDeviceFromWeb(){const id=$("renameDeviceId")?.value.trim();const name=$("renameDeviceName")?.value.trim();if(!id||!name){alert("Enter device ID and new name.");return;}try{const d=await getJSON(`/api/devices/${encodeURIComponent(id)}/rename`,{method:"POST",body:JSON.stringify({name})});addActivity(`Device renamed: ${d.device_id} → ${d.name}`);alert("Device name saved.");}catch(e){alert(e.message);}}
async function resetCustomerPassword(){if(currentUser?.role!=="admin")return;const id=prompt("User ID:");if(!id)return;const pw=prompt("New password (minimum 8 characters):");if(!pw)return;try{await getJSON(`/api/admin/users/${encodeURIComponent(id)}/password`,{method:"POST",body:JSON.stringify({password:pw})});alert("Password reset and account enabled.");loadAdminOverview();}catch(e){alert(e.message);}}
function openRecoveryDialog(){const d=$('recoveryDialog');if(!d)return;d.classList.remove('hidden');d.setAttribute('aria-hidden','false');const m=$('recoveryMessage');if(m)m.textContent='An administrator can verify the account and reset the password from the Admin Control Center.';}
function closeRecoveryDialog(){const d=$('recoveryDialog');if(!d)return;d.classList.add('hidden');d.setAttribute('aria-hidden','true');}
async function submitRecoveryRequest(){const msg=$('recoveryMessage');const body={email:'',customer_id:$('recoveryCustomerId')?.value.trim()||'',display_name:$('recoveryName')?.value.trim()||'',site_name:$('recoverySite')?.value.trim()||''};if(!body.email&&!body.customer_id&&!body.display_name){if(msg)msg.textContent='Enter your Customer Login ID, or enough account details for administrator verification.';return;}try{const r=await nativeFetch(API_BASE+'/api/auth/password-reset-request',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Recovery request failed');if(msg)msg.textContent=d.message||'Recovery request recorded.';}catch(e){if(msg)msg.textContent=e.message;}}
async function openChangePasswordDialog(){if(!currentUser)return;const current=prompt('Current password:');if(!current)return;const next=prompt('New password (minimum 8 characters):');if(!next)return;try{await getJSON('/api/auth/change-password',{method:'POST',body:JSON.stringify({current_password:current,new_password:next})});alert('Password changed successfully.');}catch(e){alert(e.message);}}
async function showPasswordResetRequests(){if(currentUser?.role!=="admin")return;try{const d=await getJSON('/api/admin/password-reset-requests?limit=40');const items=d.items||[];if(!items.length){alert('No open recovery requests.');return;}const lines=items.map(x=>`#${x.id} · User ${x.user_id??'UNRESOLVED'} · ${x.user_email||x.identifier||'no email'} · ${x.display_name||''} · ${x.site_name||''}`);const pick=prompt('OPEN PASSWORD RECOVERY REQUESTS:\n\n'+lines.join('\n')+'\n\nEnter request ID to complete, or Cancel:');if(!pick)return;const selected=items.find(x=>String(x.id)===String(pick).trim());if(!selected){alert('Request not found.');return;}const pw=prompt('Set temporary/new password (8+ characters):');if(!pw)return;const uid=selected.user_id??prompt('Verified Customer/User ID:');const body={password:pw};if(uid)body.user_id=Number(uid);await getJSON(`/api/admin/password-reset-requests/${encodeURIComponent(pick)}/complete`,{method:'POST',body:JSON.stringify(body)});alert('Recovery request completed and access enabled.');loadAdminOverview();}catch(e){alert(e.message);}}

async function createBuildingFromWeb(){if(currentUser?.role!=="admin")return;const name=prompt("Site / building name:");if(!name)return;const site=prompt("Site type (school, hospital, office, coaching, commercial, home, other):","other");if(site===null)return;try{const d=await getJSON('/api/admin/buildings',{method:'POST',body:JSON.stringify({name,site_type:site})});alert(`Created ${d.building_id} as DRAFT.`);loadAdminOverview();loadBuildingList();}catch(e){alert(e.message);}}
async function showAdminAudit(){if(currentUser?.role!=="admin")return;try{const d=await getJSON('/api/admin/audit?limit=40');const lines=(d.items||[]).map(x=>`${new Date(Number(x.created_at)*1000).toLocaleString()} · ${x.action} · ${x.actor_email||'system'} · ${x.target_type||''} ${x.target_id||''}`).join('\n');alert(lines||'No audit events yet.');}catch(e){alert(e.message);}}
async function openDeviceRegistry(){if(currentUser?.role!=="admin")return;try{const d=await getJSON('/api/devices/registry');const lines=(d.items||[]).map(x=>`${x.device_id} · ${x.name} · owner ${x.owner_user_id??'unassigned'}`).join('\n');alert(lines||'No device registry entries yet.');}catch(e){alert(e.message);}}
async function assignDeviceOwnerFromWeb(){if(currentUser?.role!=="admin")return;const deviceId=prompt("Device ID to assign:");if(!deviceId)return;const userIdText=prompt("Customer User ID (leave blank to unassign):","");const user_id=userIdText&&userIdText.trim()?Number(userIdText):null;try{await getJSON(`/api/admin/devices/${encodeURIComponent(deviceId.trim())}/owner`,{method:'PUT',body:JSON.stringify({user_id})});alert(user_id===null?'Device ownership cleared.':'Device assigned to customer.');openDeviceRegistry();}catch(e){alert(e.message);}}
function createSubscriptionPackageFromWeb(){window.gxBilling?.open();}


async function deploymentFetch(url,options={}){
  const headers=new Headers(options.headers||{});
  if(authToken)headers.set("Authorization",`Bearer ${authToken}`);
  // A FormData upload must not manually set Content-Type (boundary is browser-generated).
  return nativeFetch(url,{...options,headers});
}

async function getJSON(url,options={}){
  const requestSession=authToken;
  let response;
  try{
    const headers=new Headers(options.headers||{});
    headers.set("Content-Type","application/json");
    if(authToken)headers.set("Authorization",`Bearer ${authToken}`);
    response=await nativeFetch(API_BASE+url,{...options,headers});
  }catch(e){throw new Error(`NETWORK ERROR — ${API_BASE||location.origin}. Check that the current GUARDIAN-X server is running and serving this website.`);}
  const raw=await response.text(); let body=null; try{body=raw?JSON.parse(raw):null;}catch{}
  if(requestSession!==authToken)throw new Error("Session changed; discarded previous account response");
  if(!response.ok){
    if(response.status===401){
      webLogout();
      throw new Error(body?.detail||'SIGN-IN REQUIRED');
    }
    if(response.status===403)throw new Error(body?.detail||'ACCESS DENIED');
    if(response.status===404&&url.includes('/api/system/contract'))throw new Error('BACKEND VERSION MISMATCH — this website needs the current GUARDIAN-X server package.');
    throw new Error(body?.detail||`${response.status} ${response.statusText}`);
  }
  return body;
}

async function fetchHealth(){try{const d=await getJSON("/health");setText("backend",`${String(d.status||"ONLINE").toUpperCase()} · ${d.build||"CURRENT"}`);$("healthDot").style.background="var(--green)";$("healthDot").style.boxShadow="0 0 10px var(--green)";return true}catch{setText("backend","OFFLINE");$("healthDot").style.background="var(--red)";$("healthDot").style.boxShadow="0 0 10px var(--red)";return false;}}

async function verifyBackendContract(){try{const d=await getJSON("/api/system/contract");const current=Number(d.frontend_contract||0)===26;setText("backend",current?`${d.build} · READY`:`${d.build||'UNKNOWN'} · MISMATCH`);return current;}catch(e){setText("backend",e.message.includes('VERSION MISMATCH')?"BACKEND UPDATE REQUIRED":"CONTRACT CHECK FAILED");return false;}}

async function fetchSensor(){try{const d=await getJSON("/sensor");const payload=d.data||d.sensor||d;renderSensor(payload);const source=String(payload?.data_source||"NONE").toUpperCase();setText("streamStatus",payload?.telemetry_live?(source==="DEMO"?"SIMULATION ACTIVE":"RECEIVING LIVE DATA"):"WAITING FOR TELEMETRY");setText("dataSource",source);setText("telemetryAge",payload?.telemetry_age_seconds!=null?`${payload.telemetry_age_seconds}s`:"--");await fetchHealthExtras();return true;}catch(e){setText("streamStatus",e.message.includes('SIGN-IN')?"SIGN-IN REQUIRED":"NO CONNECTION");setText("dataSource","UNAVAILABLE");return false;}}

async function fetchHealthExtras(){
  try{
    const d=await getJSON("/api/sensor-health");
    const vals=Object.entries(d.sensors||{});
    if(d.status==='WAITING_FOR_TELEMETRY'||!vals.length){
      setText("sensorHealth","WAITING");setText("healthPercent","--");
      const list=$("sensorHealthList");if(list)list.innerHTML='<div class="empty-activity">Waiting for live sensor telemetry…</div>';
    }else{
      const good=vals.filter(([,v])=>v).length;const pct=Math.round(good/vals.length*100);
      setText("sensorHealth",`${pct}%`);setText("healthPercent",`${pct}%`);
      const optional=Object.entries(d.optional_channels||{});
      const list=$("sensorHealthList");if(list)list.innerHTML=vals.map(([n,v])=>`<div class="health-item ${v?"":"bad"}"><span>${escapeHtml(n)}</span><b>${v?"OK":"CHECK"}</b></div>`).join("")+optional.map(([n,v])=>`<div class="health-item ${v?"":"optional"}"><span>${escapeHtml(n)} <small>optional</small></span><b>${v?"READY":"NOT VERIFIED"}</b></div>`).join("");
    }
  }catch{setText("sensorHealth","UNAVAILABLE");setText("healthPercent","--");}
  try{const d=await getJSON("/api/incidents?limit=100");setText("incidentCount",d.items?.length??0);if(d.items?.length)refreshLatestIncidentEvidence();}catch{}
  try{const d=await getJSON("/api/devices");const items=d.items||[];setText("nodeCount",items.length);$("nodeList").innerHTML=items.length?items.map(n=>`<div class="node-item"><b>${escapeHtml(n.device_id)}</b><span>${escapeHtml(String(n.status||"UNKNOWN"))}${n.risk_score!=null?` · ${Math.round(Number(n.risk_score)||0)}% risk`:''}</span></div>`).join(""):'<div class="empty-activity">No live nodes received yet.</div>';}catch{setText("nodeCount",0);}
  try{const d=await getJSON("/api/gateway/status?stale_after=30");const items=d.items||[];const offline=items.filter(x=>x.status==='OFFLINE').length;setText("gatewayStatus",items.length?(offline?`${offline} OFFLINE`:`${items.length} ONLINE`):"WAITING");}catch{setText("gatewayStatus","UNAVAILABLE");}
}

async function scenario(name){const danger=["fire","panic","flame"].includes(name);addActivity(`Demo request: ${name.toUpperCase()}`,danger);try{const d=await getJSON(`/api/demo/${encodeURIComponent(name)}`,{method:"POST",body:"{}"});renderSensor(d.data||d.sensor||d);addActivity(`Scenario ${name.toUpperCase()} applied`,danger);return;}catch{}try{const d=await getJSON(`/demo_scenario?scenario=${encodeURIComponent(name)}`,{method:"POST"});renderSensor(d.data||d.sensor||d);addActivity(`Scenario ${name.toUpperCase()} applied`,danger);}catch(err){addActivity(`Backend rejected ${name.toUpperCase()} demo request`,true);console.error(err);}}

async function refreshDemoStreamStatus(){if(!(["admin","operator"].includes(currentUser?.role)))return;try{const d=await getJSON('/api/demo/status');const badge=$("demoStreamBadge");if(badge){const on=!!d.demo?.enabled;badge.textContent=on?`${String(d.demo?.scenario||'safe').toUpperCase()} · ON`:'OFF';badge.classList.toggle('on',on);}}catch{}}
async function startDemoStream(name){if(!(["admin","operator"].includes(currentUser?.role)))return;try{const d=await getJSON(`/api/demo/stream/${encodeURIComponent(name)}/start`,{method:'POST',body:'{}'});addActivity(`SIMULATION STARTED · ${name.toUpperCase()}`,name==='fire'||name==='panic');await refreshDemoStreamStatus();await fetchSensor();}catch(e){alert(`Could not start demo stream: ${e.message}`);}}
async function stopDemoStream(){if(!(["admin","operator"].includes(currentUser?.role)))return;try{await getJSON('/api/demo/stream/stop',{method:'POST',body:'{}'});addActivity('SIMULATION STOPPED');await refreshDemoStreamStatus();}catch(e){alert(`Could not stop demo stream: ${e.message}`);}}
async function runSystemDiagnostics(){try{const d=await getJSON('/api/system/diagnostics');const out=$("diagnosticSummary");if(out)out.textContent=`${d.build} · DB ${d.database} · Auth ${d.auth_mode} · Source ${d.data_source} · Telemetry ${d.telemetry_live?'LIVE':'WAITING'}${d.telemetry_age_seconds!=null?` (${d.telemetry_age_seconds}s)`:''} · Gateway key ${d.gateway_key_configured?'SET':'NOT SET'} · App feed READY · AI ${d.gemini?.configured?'CONFIGURED':'OPTIONAL / LOCAL FALLBACK'}`;if(currentUser?.role==='admin')await refreshDemoStreamStatus();}catch(e){const out=$("diagnosticSummary");if(out)out.textContent='Diagnostics failed: '+e.message;}}

async function refreshGsmStatus(){
  try{
    const d=await getJSON('/api/gsm/status');
    const items=(d.items||[]).filter(x=>x.connection==='REPORTED');
    const latest=items[0];
    if(!latest){
      setText('gsmLiveBadge','NO LIVE MODEM');setText('gsmSim','NOT VERIFIED');
      setText('gsmNetwork','NOT VERIFIED');setText('gsmSignal','--');setText('gsmAction','NONE');
      setText('gsmStatusDetail',(d.items||[]).length?'Last gateway GSM report is stale. Check gateway power / ESP-NOW / Wi-Fi.':'No physical GSM report yet. Configure SIM800L + GATEWAY_INGEST_KEY and flash the gateway.');
      setText('sms','NOT VERIFIED');setText('smsMessage','No authenticated, live SIM800L report.');return;
    }
    const sim=latest.sim_ready===true?'READY':latest.sim_ready===false?'NOT READY':'UNKNOWN';
    const network=latest.network_registered===true?'REGISTERED':latest.network_registered===false?'NOT REGISTERED':'UNKNOWN';
    const csq=latest.signal_rssi==null||latest.signal_rssi===99?'UNKNOWN':String(latest.signal_rssi)+'/31';
    setText('gsmLiveBadge',latest.state||'REPORTED');setText('gsmSim',sim);setText('gsmNetwork',network);
    setText('gsmSignal',csq);setText('gsmAction',latest.last_action||'NONE');
    const when=latest.last_alert_at?new Date(Number(latest.last_alert_at)*1000).toLocaleString():'Never';
    setText('gsmStatusDetail',`Gateway ${latest.gateway_id} / Device ${latest.device_id} · Last attempt: ${when} · Result: ${latest.last_result||'NONE'}${latest.last_error?' · Error: '+latest.last_error:''} · Updated ${Math.round(latest.age_seconds)}s ago. Calling status is NOT proof of answer.`);
    setText('sms',network==='REGISTERED'&&sim==='READY'?'MODEM READY':'GSM CHECK');
    setText('smsMessage',`${latest.last_action||'NONE'} · ${latest.last_result||'NONE'}; call/SMS delivery unconfirmed.`);
  }catch(e){
    setText('gsmLiveBadge','UNAVAILABLE');setText('sms','UNAVAILABLE');
    setText('gsmStatusDetail','GSM status unavailable: '+(e?.message||'server error'));
  }
}

async function updateEvacuation(){try{const id=selectedBuildingId||currentBuilding();const url=id?`/api/evacuation?building_id=${encodeURIComponent(id)}`:"/api/evacuation";const d=await getJSON(url);setText("routeBadge",d.recommended_route||"VERIFY");setText("blockedExit",d.blocked_exit||"NONE");setText("recommendedRoute",d.recommended_route||"VERIFY");setText("routeMessage",d.voice_message||"Follow the approved building evacuation procedure.");}catch{setText("routeBadge","VERIFY");setText("blockedExit","NONE");setText("recommendedRoute","UNAVAILABLE");setText("routeMessage","Follow the approved building evacuation procedure.");}}

async function escalateNext(){const level=Math.min(3,escalationLevel+1);try{await getJSON(`/api/escalation?level=${level}`,{method:"POST"});escalationLevel=level;document.querySelectorAll(".esc").forEach((el,i)=>el.classList.toggle("active",i<level));const role=["","SITE LEAD","SECURITY TEAM","SITE ADMIN"][level];setText("escalationText",`Level ${level}: ${role} escalation recorded. No call or notification delivery is confirmed by this action.`);addActivity(`Escalation recorded → Level ${level} ${role}`,true);}catch(e){setText('escalationText','Escalation was not recorded: '+e.message);}}


let latestIncidentId="";let latestIncidentPhotoUrl="";
async function refreshLatestIncidentEvidence(){
  const session=authToken;
  try{
    const d=await getJSON('/api/incidents?limit=1');const inc=d.items?.[0];latestIncidentId=inc?.incident_id||"";
    const img=$('incidentPhoto'),ph=$('incidentPhotoPlaceholder'),badge=$('incidentPhotoBadge'),meta=$('incidentPhotoMeta');
    if(latestIncidentPhotoUrl){URL.revokeObjectURL(latestIncidentPhotoUrl);latestIncidentPhotoUrl="";}
    if(!inc){if(img)img.hidden=true;if(ph){ph.hidden=false;ph.textContent='No incident recorded yet.';}if(badge)badge.textContent='NO INCIDENT';if(meta)meta.textContent='Waiting for an incident.';return;}
    setText('reportPreview',`${inc.incident_id} · ${inc.status} · Risk ${Math.round(Number(inc.risk_score)||0)}% · ${inc.event||'Incident'}`);
    const media=inc.media?.[0];if(!media){if(img)img.hidden=true;if(ph){ph.hidden=false;ph.textContent='NO CAMERA ACCESS · No physical ESP32-CAM photograph was uploaded for this incident. Simulation photos are labelled DEMO.';}if(badge){badge.textContent='NO CAMERA ACCESS';badge.classList.remove('online','simulation');}if(meta)meta.textContent=`${inc.incident_id} · ${new Date(Number(inc.timestamp)*1000).toLocaleString()}`;return;}
    const r=await nativeFetch(API_BASE+`/api/incidents/${encodeURIComponent(inc.incident_id)}/media/${media.id}`,{headers:{Authorization:`Bearer ${authToken}`}});if(!r.ok)throw new Error(await r.text());const blob=await r.blob();if(session!==authToken)return;latestIncidentPhotoUrl=URL.createObjectURL(blob);
    if(img){img.src=latestIncidentPhotoUrl;img.hidden=false;}if(ph)ph.hidden=true;if(badge){const simulated=media.source==='DEMO_SIMULATION';badge.textContent=simulated?'DEMO · NO CAMERA ACCESS':String(media.source||'CAMERA').replaceAll('_',' ');badge.classList.toggle('online',!simulated);badge.classList.toggle('simulation',simulated);}
    if(meta)meta.textContent=`${inc.incident_id} · ${new Date(Number(media.captured_at)*1000).toLocaleString()} · ${media.source==='DEMO_SIMULATION'?'SIMULATION · NO PHYSICAL CAMERA':(media.source||'ESP32-CAM')}`;
    setText('appAlert','PHOTO');setText('appAlertMessage','Camera evidence attached to incident.');
  }catch(e){if(session!==authToken)return;const img=$('incidentPhoto'),ph=$('incidentPhotoPlaceholder');if(img)img.hidden=true;if(ph){ph.hidden=false;ph.textContent='Evidence unavailable: '+e.message;}setText('incidentPhotoBadge','ERROR');}
}
async function downloadSelectedIncidentPDF(){if(!latestIncidentId)await refreshLatestIncidentEvidence();if(!latestIncidentId){alert('No incident available yet.');return;}try{const r=await nativeFetch(API_BASE+`/api/incidents/${encodeURIComponent(latestIncidentId)}/pdf`,{headers:{Authorization:`Bearer ${authToken}`}});if(!r.ok)throw new Error(await r.text());const blob=await r.blob();const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`${latestIncidentId}_GUARDIAN-X_Report.pdf`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}catch(e){alert('PDF generation failed: '+e.message);}}
async function generateReport(){try{const d=await getJSON("/api/report/latest");const id=d.incident_id||`GX-${Date.now()}`;setText("reportPreview",`${id} · ${d.status||"REPORT"} · Risk ${d.risk_score??0}% · ${d.event||"Incident"}`);addActivity(`Incident report prepared: ${id}`,true);}catch(e){setText("reportPreview","Report endpoint unavailable.");addActivity("Incident report unavailable",true);}}
async function downloadReportPDF(){try{const r=await nativeFetch(API_BASE+"/api/report/latest/pdf",{headers:{Authorization:`Bearer ${authToken}`}});if(!r.ok)throw new Error(await r.text());const blob=await r.blob();const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=`GUARDIAN-X_Incident_Report.pdf`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);addActivity("Premium GUARDIAN-X PDF generated",true);}catch(e){addActivity("Premium PDF generation failed",true);console.error(e);}}
async function loadHistory(){try{const d=await getJSON("/api/history?limit=8");(d.items||[]).slice(0,8).forEach(x=>addActivity(`${x.event||x.status} · ${Math.round(x.risk_score||0)}% risk`,Number(x.risk_score||0)>=75));}catch{addActivity("Event history requires the upgraded FastAPI backend",true);}}

function updateClock(){const t=nowText();setText("clock",t);setText("footerTime",t);}

let clockTimer=null,sensorTimer=null,healthTimer=null;
async function boot(){updateClock();if(!clockTimer)clockTimer=setInterval(updateClock,1000);applyRoleUI();try{if(currentUser?.role==='admin')await loadBuildingList();}catch(e){}if(currentUser?.role==='admin')loadAISettings();const online=await fetchHealth();const contract=online?await verifyBackendContract():false;await fetchSensor();await runSystemDiagnostics();if(currentUser?.role==='admin')await refreshDemoStreamStatus();if(online)refreshGsmStatus();if(online&&contract)addActivity("GUARDIAN-X V39 customer home server connected");else if(online)addActivity("Server reachable, but this website is not paired with the current API contract",true);else addActivity("Backend unavailable",true);if(!sensorTimer)sensorTimer=setInterval(fetchSensor,2500);if(!healthTimer)healthTimer=setInterval(async()=>{const ok=await fetchHealth();if(ok){await verifyBackendContract();await runSystemDiagnostics();await refreshGsmStatus();}},10000);}

// ---------------- Deployment Engine UI ----------------
let selectedBuildingId = "";
let deploymentConfig = null;
let deploymentVersion = null;
let dragState = null;
function deployStatus(msg, bad=false){ const el=$("deploymentStatus"); if(el){el.textContent=msg;el.classList.toggle("bad",bad);} }
async function loadBuildingList(){
  try{
    const d=await getJSON("/api/deployment/buildings");
    const sel=$("buildingSelect");
    sel.innerHTML='<option value="">Select existing building</option>'+(d.items||[]).map(b=>`<option value="${escapeHtml(b.building_id)}">${escapeHtml(b.name)} · ${escapeHtml(b.site_type)} · ${escapeHtml(b.status)}</option>`).join("");
    if(selectedBuildingId) sel.value=selectedBuildingId;
  }catch(e){deployStatus("Deployment engine unavailable — start the upgraded FastAPI backend.",true);}
}
function currentBuilding(){ selectedBuildingId=$("buildingSelect")?.value||selectedBuildingId; return selectedBuildingId; }
async function createBuilding(){
  const name=$("buildingName")?.value.trim(); const type=$("buildingType")?.value||"other";
  if(!name){deployStatus("Enter a building name first.",true);return;}
  const fd=new FormData(); fd.append("name",name); fd.append("site_type",type);
  try{const r=await deploymentFetch(API_BASE+"/api/deployment/buildings",{method:"POST",body:fd});if(!r.ok)throw new Error(`${r.status}`);const d=await r.json();selectedBuildingId=d.building_id;await loadBuildingList();$("buildingSelect").value=selectedBuildingId;renderBuildingConfig(d.config);deployStatus(`Created ${name}. Now upload the floor plan.`);addActivity(`Deployment project created: ${name}`);}catch(e){deployStatus("Could not create building.",true);}
}
async function uploadBuildingMap(){
  const id=currentBuilding(), file=$("mapFile")?.files?.[0]; if(!id){deployStatus("Select or create a building before uploading the map.",true);return;} if(!file)return;
  const fd=new FormData(); fd.append("file",file); deployStatus("Uploading floor plan…");
  try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/upload-map`,{method:"POST",body:fd});if(!r.ok)throw new Error(await r.text());await loadBuildingConfig();deployStatus(`Uploaded ${file.name}. Local reader is ready — AI is optional.`);addActivity(`Floor plan uploaded: ${file.name}`);openMapEditor();}
  catch(e){deployStatus("Map upload failed. Check file type/size and backend status.",true);}
}
async function analyzeBuilding(){
  const id=currentBuilding(); if(!id){deployStatus("Select a building first.",true);return;}
  const mode=$("analysisMode")?.value||"smart"; const useAI=mode!=="local";
  deployStatus(useAI?"Running local map reader + Gemini vision assist…":"Running offline map reader: OCR + geometry + topology draft…");
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/analyze?use_ai=${useAI}`,{method:"POST",body:""});renderBuildingConfig(d.config);loadVoicePackStatus();deployStatus(`Analysis complete · ${d.ai_used?"Gemini 3.8 Flash + local fallback":"LOCAL OCR + GEOMETRY"}. Human review required before publish.`);addActivity(`Building map analyzed: ${id}`,false);await openMapEditor();}
  catch(e){deployStatus("Analysis failed. Check the uploaded floor plan and backend logs.",true);console.error(e);}
}
async function loadBuildingConfig(){
  const id=currentBuilding(); if(!id){deployStatus("Select a building first.",true);return;}
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}`);deploymentConfig=d.config||{};deploymentVersion=d.version;renderBuildingConfig(deploymentConfig);deployStatus(`${d.name} · version ${d.version} · ${d.status}`);return d;}catch(e){deployStatus("Could not load building configuration.",true);}
}
function renderBuildingConfig(config){ deploymentConfig=config||{}; $("buildingConfigPreview").textContent=JSON.stringify(deploymentConfig,null,2); }
$("buildingSelect")?.addEventListener("change",()=>{selectedBuildingId=$("buildingSelect").value;if(selectedBuildingId)loadBuildingConfig();});

function openMapEditor(){
  const id=currentBuilding(); if(!id){deployStatus("Select a building first.",true);return;}
  $("mapEditor")?.classList.remove("hidden");
  loadMapEditor();
}
async function loadMapEditor(){
  const id=currentBuilding(); if(!id)return;
  try{
    const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}`); deploymentConfig=d.config||{}; deploymentVersion=d.version; renderBuildingConfig(deploymentConfig);
    const pages=Number(deploymentConfig?.map?.pages||1); const pageSel=$("editorPage"); if(pageSel){pageSel.innerHTML=Array.from({length:Math.max(1,pages)},(_,i)=>`<option value="${i+1}">FLOOR ${i+1}</option>`).join("");}
    await loadAuthenticatedMapPreview(id);
  }catch(e){deployStatus("Map editor could not load the building.",true);}
}
function selectedEditorPage(){return Number($("editorPage")?.value||1);}
async function loadAuthenticatedMapPreview(id){const img=$("mapPreview");if(!img||!id)return;try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/map-preview?page=${selectedEditorPage()}&t=${Date.now()}`);if(!r.ok)throw new Error(await r.text());const blob=await r.blob();if(img.dataset.objectUrl)URL.revokeObjectURL(img.dataset.objectUrl);const u=URL.createObjectURL(blob);img.dataset.objectUrl=u;img.src=u;img.onload=()=>{$("mapEmpty")?.classList.add("hidden");renderMapOverlay();};}catch(e){$("mapEmpty")?.classList.remove("hidden");deployStatus(`Map preview unavailable: ${e.message}`,true);}}
async function changeEditorPage(){const id=currentBuilding();if(!id)return;await loadAuthenticatedMapPreview(id);}
function entityPosition(e){return e?.position||{x:.5,y:.5,page:1};}
function renderMapOverlay(){
  const overlay=$("mapOverlay"); if(!overlay||!deploymentConfig)return;
  overlay.innerHTML="";
  const groups=[
    ["rooms","room-label"],["corridors","corridor-label"],["stairs","stair-label"],["lifts","lift-label"],["exits","exit-label"]
  ];
  const page=selectedEditorPage();
  groups.forEach(([key,cls])=>(deploymentConfig[key]||[]).filter(e=>Number(entityPosition(e).page||e.page||1)===page).forEach(e=>{
    const p=entityPosition(e); const el=document.createElement("div"); el.className=`map-entity ${cls}`;el.textContent=e.name||e.id;el.style.left=`${clamp(Number(p.x)*100,1,99)}%`;el.style.top=`${clamp(Number(p.y)*100,1,99)}%`;el.title=`${e.id} · ${e.name||""}`;overlay.appendChild(el);
  }));
  (deploymentConfig.map?.survey_targets||[]).filter(e=>Number(e.page||1)===page).forEach((target,index)=>{
    const p=target.position||{};const el=document.createElement("div");el.className="gx-survey-target";
    el.textContent=target.priority==="HIGH"?"!":"?";
    el.style.left=`${clamp(Number(p.x)*100,1,99)}%`;el.style.top=`${clamp(Number(p.y)*100,1,99)}%`;
    el.title=`SURVEY ONLY · ${target.target_name||''} · Text label center, not an installed device`;
    overlay.appendChild(el);
  });
  (deploymentConfig.devices||[]).forEach((node,index)=>{
    const p=entityPosition(node); if(Number(p.page||1)!==page)return; const el=document.createElement("div");el.className="gx-node";el.dataset.index=index;el.innerHTML=`<span>GX</span><b>${escapeHtml(node.device_id||`GX-N${index+1}`)}</b>`;el.style.left=`${clamp(Number(p.x)*100,1,99)}%`;el.style.top=`${clamp(Number(p.y)*100,1,99)}%`;el.title="Drag to place GUARDIAN-X node";el.addEventListener("pointerdown",startNodeDrag);overlay.appendChild(el);
  });
  if(!(deploymentConfig.devices||[]).length && !(deploymentConfig.map?.survey_targets||[]).length){const hint=document.createElement("div");hint.className="map-editor-hint";hint.textContent="Click ＋ NODE to add a GUARDIAN-X device, then drag it to its deployment position.";overlay.appendChild(hint);}
}
function startNodeDrag(ev){
  ev.preventDefault(); const el=ev.currentTarget; const index=Number(el.dataset.index); dragState={index}; $("editorSelection").textContent=`Moving ${(deploymentConfig.devices[index]||{}).device_id||"NODE"}`; document.body.classList.add("dragging-node");
  window.addEventListener("pointermove",moveNodeDrag); window.addEventListener("pointerup",endNodeDrag,{once:true});
}
function moveNodeDrag(ev){
  if(!dragState)return; const stage=$("mapStage");const rect=stage.getBoundingClientRect();const x=clamp((ev.clientX-rect.left)/rect.width,0.01,.99);const y=clamp((ev.clientY-rect.top)/rect.height,0.01,.99);const node=deploymentConfig.devices[dragState.index];if(!node)return;node.position={...(node.position||{}),x,y,page:selectedEditorPage()};const el=$("mapOverlay")?.querySelector(`.gx-node[data-index="${dragState.index}"]`);if(el){el.style.left=`${x*100}%`;el.style.top=`${y*100}%`;}$("editorSaveState").textContent="UNSAVED";}
function endNodeDrag(){window.removeEventListener("pointermove",moveNodeDrag);dragState=null;document.body.classList.remove("dragging-node");}
async function addDeploymentNode(){
  const id=currentBuilding();if(!id){deployStatus("Create/select a building first.",true);return;}
  const num=(deploymentConfig?.devices||[]).length+1;const deviceId=`GX-N${String(num).padStart(2,"0")}`;
  try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/device`,{method:"POST",headers:{"Content-Type":"application/json",...(deploymentVersion!=null?{"X-Guardian-Expected-Version":String(deploymentVersion)}:{})},body:JSON.stringify({device_id:deviceId,name:deviceId,x:.5,y:.5,page:selectedEditorPage()})});if(!r.ok)throw new Error(await r.text());const d=await r.json();deploymentConfig=d.config;deploymentVersion=d.version;renderBuildingConfig(deploymentConfig);renderMapOverlay();$("editorSaveState").textContent="UNSAVED";$("editorSelection").textContent=`${deviceId} added — drag it into position`;}catch(e){deployStatus("Could not add node.",true);}}
async function saveMapLayout(){
  const id=currentBuilding();if(!id||!deploymentConfig)return;$("editorSaveState").textContent="SAVING…";
  try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/layout`,{method:"POST",headers:{"Content-Type":"application/json",...(deploymentVersion!=null?{"X-Guardian-Expected-Version":String(deploymentVersion)}:{})},body:JSON.stringify({devices:deploymentConfig.devices||[]})});if(!r.ok)throw new Error(await r.text());const d=await r.json();deploymentConfig=d.config;deploymentVersion=d.version;renderBuildingConfig(deploymentConfig);$("editorSaveState").textContent="SAVED";deployStatus("Node positions saved as a DRAFT configuration.");addActivity("GUARDIAN-X node layout saved");}catch(e){$("editorSaveState").textContent="SAVE FAILED";deployStatus("Could not save node layout.",true);}}
async function getNodeRecommendations(){
  const id=currentBuilding(); if(!id){deployStatus("Select a building first.",true);return;}
  const panel=$("nodeRecommendationPanel"); panel?.classList.remove("hidden"); panel.textContent="Calculating conservative placement recommendations…";
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/node-recommendations`);const r=d.recommendations||{};
    const notes=(r.warnings||[]).map(w=>`<li>${escapeHtml(w)}</li>`).join("");
    const entries=r.recommended||[];const pages=[...new Set(entries.map(x=>Number(x.page)||1))].sort((a,b)=>a-b);
    const targets=pages.map(page=>{const pageItems=entries.filter(x=>(Number(x.page)||1)===page);
      const html=pageItems.map(x=>`<div class="gx-recommendation"><b>${escapeHtml(x.priority)} · ${escapeHtml(x.target_name)}</b><small>Confidence: ${Math.round((x.confidence||0)*100)}% · ${escapeHtml(x.source||'UNVERIFIED')}</small><div>${escapeHtml(x.reason||'')}</div><small><b>Field note:</b> ${escapeHtml(x.installation_note||'')}</small></div>`).join("");
      return `<details class="gx-recommend-floor" ${page===pages[0]?'open':''}><summary>Floor plan page ${page} · ${pageItems.length} survey targets</summary>${html}</details>`;
    }).join("");
    panel.innerHTML=`<b>INDIAN BUILDING · SITE-SURVEY RECOMMENDATIONS</b><p class="gx-recommend-summary">${escapeHtml(r.disclaimer||'')}</p><small>${escapeHtml(r.count_meaning||'')}</small><p><b>High-priority review:</b> ${r.count_estimate?.minimum??0} · <b>Total proposed survey targets:</b> ${r.count_estimate?.recommended??0}</p><div class="gx-review-warnings"><b>Required checks</b><ul>${notes}</ul></div>${targets||'<p>No reliable targets; annotate rooms and exits manually.</p>'}`;
    deployStatus("Site-survey notes generated; marker coordinates are not installation positions.");}

  catch(e){panel.textContent=`Recommendation failed: ${e.message}`;deployStatus("Node recommendation failed.",true);}
}
async function autoPlaceNodes(){
  const id=currentBuilding();if(!id||!deploymentConfig)return;
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/node-recommendations`);
    const targets=d.recommendations?.recommended||[];
    if(!targets.length){deployStatus("No readable survey targets. Annotate the drawing manually.",true);return;}
    deploymentConfig.map=deploymentConfig.map||{};
    deploymentConfig.map.survey_targets=targets.map(x=>({target_id:x.target_id,target_name:x.target_name,page:x.page,position:x.position,priority:x.priority,status:"UNVERIFIED_SURVEY_ONLY"}));
    const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/config`,{method:"PUT",headers:{"Content-Type":"application/json",...(deploymentVersion!=null?{"X-Guardian-Expected-Version":String(deploymentVersion)}:{})},body:JSON.stringify(deploymentConfig)});
    if(!r.ok)throw new Error(await r.text());const saved=await r.json();deploymentConfig=saved.config;deploymentVersion=saved.version;
    renderMapOverlay();renderBuildingConfig(deploymentConfig);
    $("editorSaveState").textContent="SURVEY SAVED";
    deployStatus(`Saved ${targets.length} REVIEW MARKERS at label centres, NOT physical device placements. No devices were auto-installed or counted.`);
  }catch(e){deployStatus(`Could not mark review points: ${e.message}`,true);}
}

async function verifyDeploymentRoutes(){
  const id=currentBuilding(); if(!id||!deploymentConfig){deployStatus("Select a building first.",true);return;}
  deploymentConfig.deployment=deploymentConfig.deployment||{};deploymentConfig.deployment.human_verified_routes=true;deploymentConfig.deployment.route_verified_at=Date.now();
  try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/config`,{method:"PUT",headers:{"Content-Type":"application/json",...(deploymentVersion!=null?{"X-Guardian-Expected-Version":String(deploymentVersion)}:{})},body:JSON.stringify(deploymentConfig)});if(!r.ok)throw new Error(await r.text());const d=await r.json();deploymentConfig=d.config;deploymentVersion=d.version;renderBuildingConfig(deploymentConfig);deployStatus("Routes marked HUMAN VERIFIED. Still complete hardware commissioning before pilot deployment.");}catch(e){deployStatus(`Could not save route verification: ${e.message}`,true);}
}
async function loadDeploymentReadiness(){
  const id=currentBuilding();if(!id){deployStatus("Select a building first.",true);return;}
  const panel=$("deploymentReadinessPanel");panel?.classList.remove("hidden");panel.textContent="Running deployment readiness check…";
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/readiness`);panel.innerHTML=`<b>${escapeHtml(d.status)}</b><br>`+(d.checks||[]).map(x=>`<div>${x.ok?'✓':'✕'} <b>${escapeHtml(x.name)}</b> — ${escapeHtml(x.detail)}</div>`).join("");}catch(e){panel.textContent=`Readiness check failed: ${e.message}`;}
}

// ---------------- Three-dot dashboard menu ----------------
function showMenuSection(group){
  const drawer=$('settingsDrawer');
  if(group==='gsm')refreshGsmStatus();
  if(group==='ai'){
    drawer?.classList.add('open');$('settingsBackdrop')?.classList.remove('hidden');loadAISettings();return;
  }
  document.querySelectorAll('.menu-panel').forEach(el=>el.classList.add('menu-hidden'));
  document.querySelectorAll('.menu-extra').forEach(el=>el.classList.add('menu-hidden'));
  if(group!=='live'){
    document.querySelectorAll(`.menu-panel[data-menu-group="${group}"]`).forEach(el=>el.classList.remove('menu-hidden'));
    if(group==='diagnostics')document.querySelectorAll('.menu-extra').forEach(el=>el.classList.remove('menu-hidden'));
  }
  closeSettingsDrawer();
  if(group!=='live'){
    const first=document.querySelector(`.menu-panel[data-menu-group="${group}"]`);
    if(first)setTimeout(()=>first.scrollIntoView({behavior:(document.body.classList.contains('gx-reduce-motion')?'auto':'smooth'),block:'start'}),60);
  }else{window.scrollTo({top:0,behavior:(document.body.classList.contains('gx-reduce-motion')?'auto':'smooth')});}
}

async function saveCommissioning(){
  const id=currentBuilding(); if(!id||!deploymentConfig){setCommissioningStatus('Select a building first.','bad');return;}
  const approved=$('commApprovedBy')?.value.trim();
  if(!approved){setCommissioningStatus('Enter the responsible person / installer name before saving.','bad');return;}
  deploymentConfig.deployment=deploymentConfig.deployment||{};
  deploymentConfig.deployment.detector_interface_verified=!!$('commDetector')?.checked;
  deploymentConfig.deployment.power_verified=!!$('commPower')?.checked;
  deploymentConfig.deployment.offline_test_verified=!!$('commOffline')?.checked;
  deploymentConfig.deployment.audio_verified=!!$('commAudio')?.checked;
  deploymentConfig.deployment.gsm_verified=!!$('commGsm')?.checked;
  deploymentConfig.deployment.node_coverage_verified=!!$('commNodes')?.checked;
  deploymentConfig.deployment.approved_by=approved;
  deploymentConfig.deployment.commissioned_at=Date.now();
  try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/config`,{method:'PUT',headers:{'Content-Type':'application/json',...(deploymentVersion!=null?{'X-Guardian-Expected-Version':String(deploymentVersion)}:{})},body:JSON.stringify(deploymentConfig)});if(!r.ok)throw new Error(await r.text());const d=await r.json();deploymentConfig=d.config;deploymentVersion=d.version;renderBuildingConfig(deploymentConfig);setCommissioningStatus('Commissioning record saved as DRAFT. Publish remains blocked until every required check passes.','ok');await loadDeploymentReadiness();}catch(e){setCommissioningStatus(`Could not save commissioning: ${e.message}`,'bad');}
}
function setCommissioningStatus(msg,kind=''){const el=$('commissioningStatus');if(el){el.textContent=msg;el.className=`settings-message ${kind}`;}}
async function runCommissioningChecklist(){
  const id=currentBuilding();if(!id){setCommissioningStatus('Select a building first.','bad');return;}
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/readiness`);const dep=d.checks||[];const names=new Set(dep.filter(x=>x.ok).map(x=>x.name));
    if($('commDetector'))$('commDetector').checked=names.has('Approved fire detector interface');
    if($('commPower'))$('commPower').checked=names.has('Power / backup verified');
    if($('commOffline'))$('commOffline').checked=names.has('Offline/emergency test completed');
    if($('commAudio'))$('commAudio').checked=names.has('Audio coverage verified');
    if($('commGsm'))$('commGsm').checked=names.has('GSM escalation verified');
    if($('commNodes'))$('commNodes').checked=names.has('Node coverage / heartbeat verified');
    if($('commApprovedBy')&&deploymentConfig?.deployment?.approved_by)$('commApprovedBy').value=deploymentConfig.deployment.approved_by;
    setCommissioningStatus(`${d.status} · ${dep.filter(x=>x.ok).length}/${dep.length} checks passed. Review the actual site before marking anything verified.` ,d.ready?'ok':'bad');
  }catch(e){setCommissioningStatus(`Commissioning check failed: ${e.message}`,'bad');}
}


// ---------------- AI Control Center v3 ----------------
function toggleSettingsDrawer(){
  const drawer=$('settingsDrawer'), backdrop=$('settingsBackdrop');
  if(!drawer)return;
  const opening=!drawer.classList.contains('open');
  drawer.classList.toggle('open',opening);
  backdrop?.classList.toggle('hidden',!opening);
  if(opening){loadAISettings();document.querySelector('#settingsDrawer .settings-close')?.focus({preventScroll:true});}
}
function closeSettingsDrawer(){
  $('settingsDrawer')?.classList.remove('open');
  $('settingsBackdrop')?.classList.add('hidden');
}
function settingsMessage(msg,bad=false){const el=$('aiSettingsMessage');if(el){el.textContent=msg;el.classList.toggle('bad',bad);el.classList.toggle('ok',!bad);}}
const gxDocumentedFreeModels=new Set(['gemini-3.8-flash','gemini-3.5-flash-lite','gemini-2.5-flash','gemini-2.5-flash-lite']);
function ensureModelOption(sel,value,label){if(!sel||!value)return; if(![...sel.options].some(o=>o.value===value)){const o=document.createElement('option');o.value=value;o.textContent=label||value;sel.appendChild(o);}}
function showGeminiModelPolicy(){
 const model=$('geminiModel')?.value||'';const fallback=$('geminiFallbackModel')?.value||'';
 const free=!!$('geminiFreePreference')?.checked;const unknown=!!$('geminiAllowUnverified')?.checked;
 const safe=gxDocumentedFreeModels.has(model)&&gxDocumentedFreeModels.has(fallback);
 const el=$('geminiModelPolicy');if(!el)return;
 el.textContent=free&&!unknown&&!safe?'This selection is not on the documented free-tier reference list. Save will require opt-in or a listed model.':
    model==='gemini-flash-latest'?'AUTO alias can change to a new model and may change its pricing/behavior. Use explicit stable model for predictable limits.':
    `Primary: ${model||'none'} · Fallback: ${fallback||'none'} · Model availability and free quotas require Google AI Studio verification.`;
 el.classList.toggle('gx-ai-warning',free&&!unknown&&!safe);
}
function updateAIStatusUI(s){
  if(!s)return;
  const configured=!!s.configured;
  const provider=s.provider||'gemini';
  if($('aiProvider'))$('aiProvider').value=provider;
  if($('openaiModel'))$('openaiModel').value=s.openai_model||'gpt-4.1-mini';
  updateProviderHelp();
  const badge=$('aiConfigBadge');
  if(badge){badge.textContent=configured?`${provider.toUpperCase()} CONFIGURED`:'LOCAL FALLBACK';badge.classList.toggle('online',configured);}
  setText('apiKeyState',configured?(s.api_key_masked||'Stored in backend'):'Not configured — local AI fallback active');
  setText('aiLiveStatus',configured?'CONFIGURED':'LOCAL FALLBACK');
  setText('aiLiveModel',s.model||'--');
  setText('aiUsage',`${s.calls_today||0} / ${s.daily_local_budget||4} local requests`);
  const model=$('geminiModel'),fallback=$('geminiFallbackModel'),thinking=$('geminiThinking'),limit=$('geminiDailyLimit');
  ensureModelOption(model,s.model);if(model)model.value=s.model||'gemini-3.8-flash';
  ensureModelOption(fallback,s.fallback_model);if(fallback)fallback.value=s.fallback_model||'gemini-3.5-flash-lite';
  if(thinking)thinking.value=s.thinking_level||'low';if(limit)limit.value=s.daily_local_budget||4;
  if($('geminiFreePreference'))$('geminiFreePreference').checked=s.free_tier_preferred!==false;
  if($('geminiAllowUnverified'))$('geminiAllowUnverified').checked=!!s.allow_unverified_models;
  if($('geminiEnableExplanation'))$('geminiEnableExplanation').checked=s.enable_explanations!==false;
  if($('geminiEnableMaps'))$('geminiEnableMaps').checked=!!s.enable_map_ai;
  if($('geminiAnalysisInstructions'))$('geminiAnalysisInstructions').value=s.analysis_instructions||'';
  if($('geminiMapInstructions'))$('geminiMapInstructions').value=s.map_instructions||'';
  showGeminiModelPolicy();
}

async function loadAISettings(){if(currentUser?.role!=="admin")return;
  try{const s=await getJSON('/api/ai/status');updateAIStatusUI(s);}
  catch(e){settingsMessage('AI settings endpoint unavailable. Start the FastAPI backend.',true);}
}
async function saveAISettings(clear=false){
  if(currentUser?.role!=='admin')return;
  const payload={
    provider:$('aiProvider')?.value||'gemini',
    openai_api_key:$('openaiApiKey')?.value.trim()||null,
    openai_model:$('openaiModel')?.value.trim()||'gpt-4.1-mini',
    api_key:clear?null:($('geminiApiKey')?.value.trim()||null),
    model:$('geminiModel')?.value||'gemini-3.8-flash',
    fallback_model:$('geminiFallbackModel')?.value||'gemini-3.5-flash-lite',
    thinking_level:$('geminiThinking')?.value||'low',
    daily_limit:Number($('geminiDailyLimit')?.value||4),
    free_tier_preferred:!!$('geminiFreePreference')?.checked,
    allow_unverified_models:!!$('geminiAllowUnverified')?.checked,
    enable_explanations:!!$('geminiEnableExplanation')?.checked,
    enable_map_ai:!!$('geminiEnableMaps')?.checked,
    analysis_instructions:$('geminiAnalysisInstructions')?.value||'',
    map_instructions:$('geminiMapInstructions')?.value||'',
    clear_api_key:clear
  };
  settingsMessage('Saving AI configuration…');
  try{const d=await getJSON('/api/ai/config',{method:'POST',body:JSON.stringify(payload)});if(d.ok){if($('geminiApiKey'))$('geminiApiKey').value='';if($('openaiApiKey'))$('openaiApiKey').value='';updateAIStatusUI(d.status);settingsMessage('Saved. New model and preferences apply to subsequent AI analysis requests.',false);addActivity('Gemini AI preferences updated');}else throw new Error(d.message||'Save failed');}
  catch(e){settingsMessage(`Could not save configuration: ${e.message}`,true);}
}

function clearGeminiKey(){if(confirm('Clear the stored Gemini API key? GUARDIAN-X will continue in local fallback mode.'))saveAISettings(true);}
function toggleApiKeyVisibility(){const input=$('geminiApiKey'),btn=document.querySelector('.icon-btn');if(!input)return;const show=input.type==='password';input.type=show?'text':'password';if(btn)btn.textContent=show?'HIDE':'SHOW';}
function applyCustomGeminiModel(){
  const id=($('geminiCustomModel')?.value||'').trim();
  if(!/^gemini-[a-zA-Z0-9._:-]{1,90}$/.test(id)){settingsMessage('Enter a valid Gemini model ID, e.g. gemini-3.8-flash.',true);return;}
  const sel=$('geminiModel');ensureModelOption(sel,id,id+' · custom ID');if(sel)sel.value=id;
  showGeminiModelPolicy();settingsMessage('Model selected in this form. Press SAVE CONFIGURATION to activate.');
}
function mergeDiscoveredModels(models){
  const selects=[$('geminiModel'),$('geminiFallbackModel')].filter(Boolean);
  const current=selects.map(s=>s.value);
  selects.forEach((sel,si)=>{
    (models||[]).forEach(m=>{const name=m.name||m; if(!name)return;
      const free=!!m.free_tier_documented;
      ensureModelOption(sel,name,`${m.display_name||name} · ${name}${free?' · free-tier listed':' · verify pricing'}`);
    });
    if(current[si])sel.value=current[si];
  });showGeminiModelPolicy();
}
async function refreshGeminiModels(){
  if(currentUser?.role!=='admin')return;
  settingsMessage('Refreshing Google Gemini model catalog…');
  try{const d=await getJSON('/api/ai/models');
    if(!d.configured){settingsMessage('Save your Gemini API key above, then click REFRESH LIVE GEMINI MODELS.',true);return;}
    if(d.error){settingsMessage(`Catalog unavailable: ${d.error}`,true);return;}
    mergeDiscoveredModels(d.models||[]);
    settingsMessage(`${(d.models||[]).length} supported models discovered. Select any listed ID, verify free-tier access in AI Studio, and Save.`,false);
  }catch(e){settingsMessage(`Could not refresh models: ${e.message}`,true);}
}

async function testGeminiConnection(){
  if(!$('geminiApiKey')?.value.trim() && $('apiKeyState')?.textContent?.startsWith('Not configured')){settingsMessage('Gemini is optional. Add an API key above to test it; GUARDIAN-X local safety mode remains active.',false);return;}
  settingsMessage('Testing Gemini API key and reading the current model catalog…');
  try{const d=await getJSON('/api/ai/test-key',{method:'POST',body:'{}'});if(d.ok){mergeDiscoveredModels(d.models||[]);settingsMessage(d.message,false);await loadAISettings();}else settingsMessage(d.message||'Gemini API check failed.',true);}
  catch(e){settingsMessage(`API test failed: ${e.message}`,true);}
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeSettingsDrawer();});

// ---------------- Voice Evacuation Pack ----------------
function setVoicePackStatus(msg, kind=''){const el=$('voicePackStatus');if(el){el.textContent=msg;el.className=`voice-pack-status ${kind}`;}}
async function loadVoicePackStatus(){
  const id=currentBuilding(); if(!id)return;
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/voice-pack/status`);const badge=$('voicePackBadge');if(badge){badge.textContent=d.configured?'PACK READY':'NOT GENERATED';badge.classList.toggle('online',!!d.configured);}const dl=$('voiceDownload');if(dl){dl.classList.toggle('hidden',!d.download_available);}if(d.configured)setVoicePackStatus(`Ready · ${Object.keys(d.profiles||{}).length} voice profile(s) · ${d.model||'Gemini TTS'}. Review the generated scripts before loading the SD card.`);}
  catch(e){/* building may not have a voice pack yet */}
}
async function previewVoicePackScripts(){
 const id=currentBuilding();if(!id){setVoicePackStatus('Select a building first.','bad');return;}
 try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/voice-pack/preview?language=${encodeURIComponent($('voiceLanguage')?.value||'en')}`);
 const el=$('voiceScriptPreview');if(el){el.textContent=(d.scripts||[]).map((x,i)=>`${i+1}. ${x.id} [${x.filename}]\n${x.text}`).join('\n\n');el.classList.remove('hidden');}
 setVoicePackStatus(`Previewed ${(d.scripts||[]).length} draft announcements. Verify exits, route names and language before audio generation.`,'warn');
 }catch(e){setVoicePackStatus('Voice preview failed: '+e.message,'bad');}
}
async function generateVoicePack(){
  const id=currentBuilding(); if(!id){setVoicePackStatus('Create or select a building first.','bad');return;}
  if(!deploymentConfig?.exits?.length){setVoicePackStatus('No exit points detected. Add/verify exits in the map configuration first.','bad');return;}
  const voices=[];if($('voiceMale')?.checked)voices.push('male');if($('voiceFemale')?.checked)voices.push('female');if(!voices.length){setVoicePackStatus('Select at least one voice profile.','bad');return;}
  const language=$('voiceLanguage')?.value||'en';setVoicePackStatus('Generating generic emergency announcements… Review approved scripts before using them in an occupied building.','warn');
  try{const d=await getJSON(`/api/deployment/buildings/${encodeURIComponent(id)}/voice-pack`,{method:'POST',body:JSON.stringify({voices,language,tts_model:$('voiceTtsModel')?.value||'gemini-3.8-flash-lite-tts'})});const dl=$('voiceDownload');if(dl){dl.classList.remove('hidden');}const badge=$('voicePackBadge');if(badge){badge.textContent='PACK READY';badge.classList.add('online');}if(!d.complete){if(!d.generated){if(dl)dl.classList.add('hidden');if(badge){badge.textContent='GENERATION FAILED';badge.classList.remove('online');}}setVoicePackStatus(`Generated ${d.generated}/${d.scripts*voices.length} assets; NOT ready for installation. ${d.errors?.[0]?.error||'Review errors'}`,'bad');}else{setVoicePackStatus(`Generated ${d.generated} audio assets for ${d.profiles?.length||voices.length} profile(s). Download the ZIP and load one profile's MP3 folder onto the DFPlayer SD card.`,'ok');addActivity(`Voice evacuation pack generated for ${id}`);}}
  catch(e){setVoicePackStatus(`Voice pack generation failed: ${e.message}`,'bad');}
}
async function downloadVoicePack(){const id=currentBuilding();if(!id){setVoicePackStatus('Select a building first.','bad');return;}try{const r=await deploymentFetch(API_BASE+`/api/deployment/buildings/${encodeURIComponent(id)}/voice-pack/download`);if(!r.ok)throw new Error(await r.text());const blob=await r.blob();const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`GUARDIAN-X_${id}_Voice_Pack.zip`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}catch(e){setVoicePackStatus(`Download failed: ${e.message}`,'bad');}}

async function loadVoiceTTSModels(){if(currentUser?.role!=="admin")return;
  const sel=$('voiceTtsModel'); if(!sel)return;
  try{const d=await getJSON('/api/ai/tts-models');(d.models||[]).forEach(m=>{if(![...sel.options].some(o=>o.value===m.name)){const o=document.createElement('option');o.value=m.name;o.textContent=`${m.display_name||m.name} · ${m.name}`;sel.appendChild(o);}});}
  catch(e){/* keep current default */}
}
loadVoiceTTSModels();


// V24: customer-initiated Bot pairing and admin-owned ESP32 provisioning.
function updateProviderHelp(){
  const provider=$('aiProvider')?.value||'gemini';
  document.querySelectorAll('.gx-provider-gemini').forEach(el=>el.classList.toggle('hidden',provider!=='gemini'));
  document.querySelectorAll('.gx-provider-openai').forEach(el=>el.classList.toggle('hidden',provider!=='openai'));
  document.querySelectorAll('.gx-model-discovery').forEach(el=>el.classList.toggle('hidden',provider!=='gemini'));
  setText('providerHelp',provider==='local'?'Cloud explanations are disabled. Deterministic safety sensor fusion stays active.':`Provider ${provider.toUpperCase()} is used only for optional explanations; real-time decisions and notifications never wait for it.`);
}
async function testAIProviderConnection(){
  if(currentUser?.role!=='admin')return;
  settingsMessage('Checking selected provider model/account…');
  try{const d=await getJSON('/api/ai/test-provider',{method:'POST',body:'{}'});settingsMessage(d.message||'Test completed',!d.ok);}
  catch(e){settingsMessage('Provider check failed: '+e.message,true);}
}
async function clearOpenAIKey(){
  if(currentUser?.role!=='admin'||!confirm('Clear the OpenAI API key stored in Guardian X?'))return;
  try{const d=await getJSON('/api/ai/config',{method:'POST',body:JSON.stringify({provider:$('aiProvider')?.value||'local',clear_openai_api_key:true,model:$('geminiModel')?.value||'gemini-3.8-flash',fallback_model:$('geminiFallbackModel')?.value||'gemini-3.5-flash-lite',openai_model:$('openaiModel')?.value||'gpt-4.1-mini'})});updateAIStatusUI(d.status);settingsMessage('OpenAI key cleared.');}catch(e){settingsMessage(e.message,true);}
}






// V24.2 customer-owned bots: encrypted per-customer SQLite, no shared token in browser.










function hardwareMessage(value,bad=false){const el=$('hardwareSetupMessage');if(el){el.textContent=value;el.classList.toggle('bad',bad);}}
async function provisionHardwareFromWeb(){
  if(currentUser?.role!=='admin')return;
  const building_id=$('hwBuildingId')?.value.trim()||'';
  const device_id=$('hwDeviceId')?.value.trim().toUpperCase()||'';
  const customerId=$('hwCustomerId')?.value.trim()||'';
  if(!building_id||!device_id){hardwareMessage('Enter a valid Site ID and physical Device ID.',true);return;}
  const body={building_id,device_id,name:$('hwDeviceName')?.value.trim()||device_id,customer_user_id:customerId?Number(customerId):null};
  try{const d=await getJSON('/api/admin/hardware/provision',{method:'POST',body:JSON.stringify(body)});if($('hardwareOnceSecret')){$('hardwareOnceSecret').value=`DEVICE_ID=${d.device_id}\nX_DEVICE_TOKEN=${d.device_token}\nAPI_ENDPOINT=${API_BASE||location.origin}${d.ingest_path}`;$('hardwareOnceSecret').classList.remove('hidden');}$('hardwareCopyButton')?.classList.remove('hidden');hardwareMessage(`Device ${device_id} provisioned. Copy token ONCE, configure ESP32 with HTTPS and verify its health. Do not share the secret with the customer.`);}
  catch(e){hardwareMessage('Provisioning failed: '+e.message,true);}
}
async function copyHardwareOnceSecret(){const value=$('hardwareOnceSecret')?.value||'';if(value){try{await navigator.clipboard.writeText(value);hardwareMessage('Configuration copied. Clear the clipboard when finished.');}catch{hardwareMessage('Select and copy the one-time configuration manually.',true);}}}
async function listHardwareFromWeb(){
  if(currentUser?.role!=='admin')return;
  try{const d=await getJSON('/api/admin/hardware/devices');const el=$('hardwareRegistryPanel');if(el){el.innerHTML=(d.items||[]).length?(d.items||[]).map(x=>`<p><b>${escapeHtml(x.device_id)}</b> · ${escapeHtml(x.building_id)} · ${x.revoked?'REVOKED':x.online?'ONLINE':'WAITING / OFFLINE'} · ${x.last_seen_seconds==null?'never seen':Math.round(x.last_seen_seconds)+'s ago'}</p>`).join(''):'No physical devices provisioned.';el.classList.remove('hidden');}}
  catch(e){hardwareMessage('Registry failed: '+e.message,true);}
}
async function rotateHardwareFromWeb(){if(currentUser?.role!=='admin')return;const id=prompt('Enter provisioned Device ID to rotate:')?.trim().toUpperCase();if(!id)return;if(!confirm(`Rotate ${id}? Previous firmware token will stop immediately.`))return;try{const d=await getJSON(`/api/admin/hardware/${encodeURIComponent(id)}/rotate`,{method:'POST',body:'{}'});if($('hardwareOnceSecret')){$('hardwareOnceSecret').value=`DEVICE_ID=${id}\nX_DEVICE_TOKEN=${d.device_token}`;$('hardwareOnceSecret').classList.remove('hidden');}$('hardwareCopyButton')?.classList.remove('hidden');hardwareMessage('New token created. Copy ONCE and flash device firmware.');}catch(e){hardwareMessage(e.message,true);}}
async function revokeHardwareFromWeb(){if(currentUser?.role!=='admin')return;const id=prompt('Enter Device ID to revoke:')?.trim().toUpperCase();if(!id||!confirm(`Revoke ${id} from sending telemetry?`))return;try{await getJSON(`/api/admin/hardware/${encodeURIComponent(id)}/revoke`,{method:'POST',body:'{}'});hardwareMessage(`Device ${id} revoked. Local physical safety hardware must remain independently operational.`);listHardwareFromWeb();}catch(e){hardwareMessage(e.message,true);}}

// Authenticated app incident feed and optional first-party Web Push.


function urlBase64ToUint8Array(base64){const p='='.repeat((4-base64.length%4)%4);const raw=atob((base64+p).replace(/-/g,'+').replace(/_/g,'/'));return Uint8Array.from([...raw].map(c=>c.charCodeAt(0)));}
function pushMessage(msg,bad=false){setText('pushStatusMessage',msg);const b=$('pushStatusBadge');if(b){b.textContent=bad?'NOT ACTIVE':'CONFIGURED';b.classList.toggle('online',!bad);}}
async function enableGuardianNotifications(){
  if(!authToken){pushMessage('Sign in before enabling notifications.',true);return;}
  if(!window.isSecureContext||!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){
    pushMessage('This browser requires HTTPS or localhost and Web Push support. Try Chrome/Edge on Android or a supported installed browser.',true);return;
  }
  try{
    const d=await getJSON('/api/push/config');
    if(!d.enabled){pushMessage('Server Web Push is not configured. Set VAPID keys in .env.local and install pywebpush.',true);return;}
    const permission=await Notification.requestPermission();
    if(permission!=='granted'){pushMessage('Notification permission not granted.',true);return;}
    const reg=await navigator.serviceWorker.ready;
    let sub=await reg.pushManager.getSubscription();
    if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:urlBase64ToUint8Array(d.vapid_public_key)});
    await getJSON('/api/push/subscribe',{method:'POST',body:JSON.stringify(sub.toJSON())});
    pushMessage('This device is subscribed. Delivery still depends on browser/OS/network; use the local gateway/GSM for the emergency path.');
  }catch(e){pushMessage('Push registration failed: '+e.message,true);}
}
async function disableGuardianNotifications(){
  try{const reg=await navigator.serviceWorker.ready;const sub=await reg.pushManager.getSubscription();if(sub){await getJSON('/api/push/unsubscribe',{method:'POST',body:JSON.stringify({endpoint:sub.endpoint})});await sub.unsubscribe();}pushMessage('Phone/browser notifications disabled for this device.',true);}catch(e){pushMessage('Could not disable notifications: '+e.message,true);}
}
window.addEventListener('keydown',e=>{if(e.key==='Escape')closeSettingsDrawer();});

// ---------------- PWA / MOBILE APP LAYER ----------------
let gxDeferredInstallPrompt=null;
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();gxDeferredInstallPrompt=e;});
window.addEventListener('appinstalled',()=>{gxDeferredInstallPrompt=null;addActivity('GUARDIAN-X mobile app installed · open Control Center → Enable Phone / Web Push to authorize alerts');pushMessage('App installed. Enable Phone / Web Push to request notification permission on this device.',true);});
async function installGuardianX(){
  if(gxDeferredInstallPrompt){
    gxDeferredInstallPrompt.prompt();
    try{await gxDeferredInstallPrompt.userChoice;}catch(e){}
    gxDeferredInstallPrompt=null;
    return;
  }
  const standalone=window.matchMedia('(display-mode: standalone)').matches||window.navigator.standalone===true;
  if(standalone){alert('GUARDIAN-X is already installed as an app.');return;}
  alert('On Android/Chrome: open the browser menu and choose “Install app” or “Add to Home screen”. On iPhone/iPad: Share → Add to Home Screen. The app must be served over HTTPS or localhost for full PWA installation support.');
}
if('serviceWorker' in navigator){window.addEventListener('load',()=>navigator.serviceWorker.register('service-worker.js').catch(()=>{}));}


window.addEventListener("DOMContentLoaded",()=>{initWebAuth();});
