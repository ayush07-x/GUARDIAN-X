"""V41: evidence-backed safety workflows, independent of commercial renewal."""
import hashlib,json,secrets,time
from pathlib import Path
from fastapi import Header,HTTPException
from fastapi.responses import Response
from pydantic import BaseModel,Field
GRACE_DAYS=7

def migrate(c):
    for table,fields in {
        'incidents':{'owner_user_id':'INTEGER','location_json':"TEXT NOT NULL DEFAULT '{}'",'facts_json':"TEXT NOT NULL DEFAULT '{}'"},
        'sensor_history':{'gateway_ok':'INTEGER','power_ok':'INTEGER','battery_percent':'REAL'},
        'mobile_push_jobs':{'submitted_at':'REAL','provider_ref':"TEXT NOT NULL DEFAULT ''",'state':"TEXT NOT NULL DEFAULT 'QUEUED'",'lease_until':'REAL NOT NULL DEFAULT 0','receipt_key':"TEXT NOT NULL DEFAULT ''",'recipient_id':'INTEGER','stage':'INTEGER NOT NULL DEFAULT 0'}
    }.items():
        existing={r[1] for r in c.execute(f'PRAGMA table_info({table})')}
        for k,v in fields.items():
            if k not in existing:c.execute(f'ALTER TABLE {table} ADD COLUMN {k} {v}')
    c.execute('CREATE TABLE IF NOT EXISTS safety_migrations(name TEXT PRIMARY KEY)')
    if not c.execute("SELECT 1 FROM safety_migrations WHERE name='v41'").fetchone():
        c.execute("UPDATE mobile_push_jobs SET submitted_at=delivered_at,delivered_at=NULL,state='SUBMITTED' WHERE delivered_at IS NOT NULL")
        c.execute('UPDATE mobile_push_jobs SET recipient_id=(SELECT user_id FROM mobile_push_tokens t WHERE t.token=mobile_push_jobs.token AND t.binding=mobile_push_jobs.binding)')
        c.execute('UPDATE incidents SET owner_user_id=(SELECT owner_user_id FROM device_registry d WHERE d.device_id=incidents.device_id)')
        c.execute("INSERT INTO safety_migrations VALUES('v41')")
    for r in c.execute("SELECT id FROM mobile_push_jobs WHERE receipt_key=''").fetchall():c.execute('UPDATE mobile_push_jobs SET receipt_key=? WHERE id=?',(secrets.token_hex(24),r[0]))
    scripts=[
        '''CREATE TABLE IF NOT EXISTS location_reviews(id INTEGER PRIMARY KEY,building_id TEXT NOT NULL,device_id TEXT NOT NULL,owner_user_id INTEGER NOT NULL,map_version INTEGER NOT NULL,file_id INTEGER NOT NULL,file_sha256 TEXT NOT NULL,page INTEGER NOT NULL,floor TEXT NOT NULL,room TEXT NOT NULL,x REAL NOT NULL,y REAL NOT NULL,reviewer_id INTEGER NOT NULL,reviewer_name TEXT NOT NULL,reviewed_at REAL NOT NULL)''',
        'CREATE INDEX IF NOT EXISTS idx_location_device ON location_reviews(device_id,id DESC)',
        '''CREATE TABLE IF NOT EXISTS safety_checks(id INTEGER PRIMARY KEY,customer_id INTEGER NOT NULL,building_id TEXT NOT NULL,kind TEXT NOT NULL,outcome TEXT NOT NULL,occurred_at REAL NOT NULL,next_due_at REAL NOT NULL,note TEXT NOT NULL,actor_id INTEGER NOT NULL,actor_name TEXT NOT NULL,created_at REAL NOT NULL,request_id TEXT NOT NULL,UNIQUE(customer_id,request_id))''',
        '''CREATE TABLE IF NOT EXISTS escalation_recipients(customer_id INTEGER NOT NULL,user_id INTEGER NOT NULL,delay_seconds INTEGER NOT NULL,PRIMARY KEY(customer_id,user_id))''',
        '''CREATE TABLE IF NOT EXISTS incident_recipients(incident_id TEXT NOT NULL,user_id INTEGER NOT NULL,delay_seconds INTEGER NOT NULL,PRIMARY KEY(incident_id,user_id))''',
        '''CREATE TABLE IF NOT EXISTS delivery_events(id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL,stage TEXT NOT NULL,created_at REAL NOT NULL,detail TEXT NOT NULL DEFAULT '')''',
        '''CREATE TABLE IF NOT EXISTS sms_attempts(id INTEGER PRIMARY KEY,device_id TEXT NOT NULL,local_event_id TEXT NOT NULL,attempt_id TEXT NOT NULL,recipient_label TEXT NOT NULL,stage TEXT NOT NULL,provider_ref TEXT NOT NULL DEFAULT '',created_at REAL NOT NULL,UNIQUE(device_id,attempt_id,stage))''',
        '''CREATE TABLE IF NOT EXISTS renewal_notices(id INTEGER PRIMARY KEY,subscription_id INTEGER NOT NULL,expires_at REAL NOT NULL,threshold_days INTEGER NOT NULL,due_at REAL NOT NULL,created_at REAL NOT NULL,seen_at REAL,UNIQUE(subscription_id,expires_at,threshold_days))''',
        '''CREATE TABLE IF NOT EXISTS service_transitions(id INTEGER PRIMARY KEY,customer_id INTEGER NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL,actor_id INTEGER NOT NULL,created_at REAL NOT NULL)''',
        '''CREATE TABLE IF NOT EXISTS web_alert_attempts(id INTEGER PRIMARY KEY,incident_id TEXT NOT NULL,recipient_id INTEGER NOT NULL,stage TEXT NOT NULL,created_at REAL NOT NULL,submitted_at REAL)'''
    ]
    for s in scripts:c.execute(s)

def scope(db,actor):
    with db() as c:
        if actor['role']=='admin':
            rows=c.execute('SELECT device_id,building_id FROM device_registry').fetchall();sites={r[0] for r in c.execute('SELECT building_id FROM buildings')}
        elif actor['role']=='operator':
            rows=c.execute("SELECT d.device_id,d.building_id FROM device_registry d JOIN users u ON u.id=d.owner_user_id WHERE u.active=1 AND u.role='customer'").fetchall();sites={r[0] for r in c.execute('SELECT f.building_id FROM customer_facilities f JOIN users u ON u.id=f.customer_id WHERE u.active=1')}
        else:
            rows=c.execute('SELECT device_id,building_id FROM device_registry WHERE owner_user_id=?',(actor['uid'],)).fetchall();sites={r[0] for r in c.execute('SELECT building_id FROM customer_facilities WHERE customer_id=?',(actor['uid'],))};sites.update(r[0] for r in c.execute("SELECT building_id FROM user_subscriptions WHERE user_id=? AND building_id<>''",(actor['uid'],)))
        return sites|{r['building_id'] for r in rows if r['building_id']},{r['device_id'] for r in rows}

def incident_filter(db,actor):
    if actor['role']=='admin':return '1=1',[]
    ids=sorted(scope(db,actor)[1]);marks=','.join('?' for _ in ids) or 'NULL'
    if actor['role']=='customer':return f'(owner_user_id=? OR (owner_user_id IS NULL AND device_id IN ({marks})))',[int(actor['uid']),*ids]
    return f"(owner_user_id IN (SELECT id FROM users WHERE active=1 AND role='customer') OR (owner_user_id IS NULL AND device_id IN ({marks})))",ids

def incident_allowed(db,actor,incident):
    if not incident:return False
    where,params=incident_filter(db,actor)
    with db() as c:return c.execute(f'SELECT 1 FROM incidents WHERE incident_id=? AND {where}',(incident['incident_id'],*params)).fetchone() is not None

def snapshot(c,device):
    r=c.execute('''SELECT r.* FROM location_reviews r JOIN device_registry d ON d.device_id=r.device_id AND d.owner_user_id=r.owner_user_id AND d.building_id=r.building_id JOIN buildings b ON b.building_id=r.building_id AND b.version=r.map_version WHERE r.device_id=? AND r.file_id=(SELECT MAX(id) FROM building_files WHERE building_id=r.building_id) ORDER BY r.id DESC LIMIT 1''',(device,)).fetchone()
    if not r:
        reg=c.execute('SELECT building_id FROM device_registry WHERE device_id=?',(device,)).fetchone()
        return {'verified':False,'building_id':reg['building_id'] if reg else None,
                'notice':'Physical position has not been verified on the current map.'}
    return {'verified':True,**{k:r[k] for k in ('building_id','map_version','file_id','file_sha256','page','floor','room','x','y','reviewed_at')},'reviewer':r['reviewer_name'],'notice':'Verified device location; not evacuation route guidance.'}

def explain(item):
    try:f=json.loads(item.get('facts_json') or '{}')
    except (ValueError,TypeError):f={}
    parts=[]
    for k,t in [('emergency_button','The emergency button was pressed.'),('local_emergency','A local alarm input was reported.'),('flame','The flame input was active.'),('camera_fire','The camera reported possible fire.'),('camera_smoke','The camera reported possible smoke.')]:
        if f.get(k) is True:parts.append(t)
    if isinstance(f.get('temperature'),(float,int)) and f.get('temperature_sensor_ok') is not False:parts.append(f"Reported temperature: {f['temperature']:g} °C.")
    if isinstance(f.get('smoke'),(float,int)) and f.get('smoke_sensor_ok') is not False:parts.append(f"Smoke channel: {f['smoke']:g} on its configured sensor scale.")
    for key,label in [('temperature_sensor_ok','Temperature sensor'),('smoke_sensor_ok','Smoke sensor'),('flame_sensor_ok','Flame sensor'),('camera_ok','Camera'),('gateway_ok','Gateway'),('power_ok','Power')]:
        if f.get(key) is False:parts.append(label+' reported a fault; check its readings.')
    return {'text':' '.join(parts) or 'A critical device event was recorded. Detailed sensor evidence is unavailable.','source':'RECORDED_SENSOR_FACTS','notice':'These readings explain the alert; they do not confirm the cause or that an area is safe. Follow the facility-approved emergency procedure.'}

def log(c,job,stage,detail=''):c.execute('INSERT INTO delivery_events(job_id,stage,created_at,detail) VALUES(?,?,?,?)',(job,stage,time.time(),detail[:200]))

class Review(BaseModel):
    model_config={'allow_inf_nan':False}
    device_id:str=Field(min_length=1,max_length=64)
    expected_version:int=Field(ge=1)
    expected_file_id:int=Field(ge=1)
    page:int=Field(ge=1,le=30)
    floor:str=Field(min_length=1,max_length=80)
    room:str=Field(min_length=1,max_length=120)
    x:float=Field(ge=0,le=1)
    y:float=Field(ge=0,le=1)
    map_reviewed:bool
    physically_confirmed:bool
class Check(BaseModel):
    model_config={'allow_inf_nan':False}
    building_id:str=Field(min_length=1,max_length=64)
    kind:str=Field(pattern='^(INSPECTION|SYSTEM_TEST)$')
    outcome:str=Field(pattern='^(PASSED|ATTENTION)$')
    occurred_at:float=Field(gt=0)
    next_due_at:float=Field(gt=0)
    note:str=Field(min_length=10,max_length=1200)
    confirm_performed:bool
    request_id:str=Field(pattern=r'^[A-Za-z0-9_-]{16,80}$')
class Recipient(BaseModel):
    user_id:int=Field(gt=0)
    delay_seconds:int=Field(ge=0,le=900)
class Plan(BaseModel):
    recipients:list[Recipient]=Field(max_length=12)
class Receipt(BaseModel):
    job_id:int=Field(gt=0)
    receipt_key:str=Field(min_length=32,max_length=80)
    binding:str=Field(min_length=16,max_length=100)
class Transition(BaseModel):
    state:str=Field(pattern='^(REVIEW_REQUESTED|HANDOVER_RECORDED)$')
    note:str=Field(min_length=20,max_length=1200)
    local_alarm_independent:bool=False
    responsible_person_confirmed:bool=False
class Sms(BaseModel):
    device_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9_-]+$')
    local_event_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9_-]+$')
    attempt_id:str=Field(min_length=8,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    recipient_label:str=Field(min_length=1,max_length=80)
    stage:str=Field(pattern='^(QUEUED|SUBMITTED|FAILED|UNKNOWN)$')
    provider_ref:str=Field(default='',max_length=40,pattern=r'^[0-9]*$')

class Service:
    def __init__(self,m):self.m=m
    def incident(self,actor,key):
        with self.m.db() as c:r=c.execute('SELECT * FROM incidents WHERE incident_id=?',(key,)).fetchone()
        if not r:raise HTTPException(404,'Incident not found')
        if not incident_allowed(self.m.db,actor,r):raise HTTPException(403,'Incident belongs to another account')
        return dict(r)
    def permission(self,actor,inc,capability):
        if not incident_allowed(self.m.db,actor,inc):return False
        if actor['role'] in ('admin','customer'):return True
        if capability not in ('can_respond','can_export'):return False
        owner=inc['owner_user_id']
        with self.m.db() as c:
            if owner is None:
                r=c.execute('SELECT owner_user_id FROM device_registry WHERE device_id=?',(inc['device_id'],)).fetchone();owner=r[0] if r else None
            return bool(c.execute(f'SELECT 1 FROM team_customer_access WHERE user_id=? AND customer_id=? AND {capability}=1',(actor['uid'],owner)).fetchone())
    def queue(self,key,photo=False):
        m=self.m;now=time.time()
        with m.db() as c:
            c.execute('BEGIN IMMEDIATE');inc=c.execute('SELECT * FROM incidents WHERE incident_id=?',(key,)).fetchone()
            if not inc:return
            revision=c.execute('SELECT COUNT(*) FROM incident_media WHERE incident_id=?',(key,)).fetchone()[0] if photo else 0
            if not c.execute('SELECT 1 FROM incident_recipients WHERE incident_id=?',(key,)).fetchone():
                recipients=[tuple(r) for r in c.execute('SELECT user_id,delay_seconds FROM escalation_recipients WHERE customer_id=?',(inc['owner_user_id'],))]
                if not recipients and inc['owner_user_id']:recipients=[(inc['owner_user_id'],0)]+[(r[0],120) for r in c.execute('SELECT user_id FROM team_customer_access WHERE customer_id=? AND can_respond=1',(inc['owner_user_id'],))]
                c.executemany('INSERT OR IGNORE INTO incident_recipients VALUES(?,?,?)',[(key,u,d) for u,d in recipients])
            rows=c.execute('SELECT p.*,u.role,u.active,u.session_version current_version,r.delay_seconds FROM mobile_push_tokens p JOIN users u ON u.id=p.user_id JOIN incident_recipients r ON r.user_id=p.user_id AND r.incident_id=? WHERE p.expires_at>?',(key,now)).fetchall()
        for r in rows:
            actor={'uid':r['user_id'],'role':r['role']}
            if not r['active'] or r['session_version']!=r['current_version'] or not self.permission(actor,inc,'can_respond'):continue
            with m.db() as c:
                cur=c.execute('INSERT OR IGNORE INTO mobile_push_jobs(incident_id,token,binding,revision,next_attempt,created_at,recipient_id,stage,receipt_key,last_error) VALUES(?,?,?,?,?,?,?,?,?,?)',(key,r['token'],r['binding'],revision,max(now,inc['timestamp']+r['delay_seconds']),now,r['user_id'],r['delay_seconds'],secrets.token_hex(24),'' if m._native_push_ready() else 'TRANSPORT_NOT_CONFIGURED'))
                if cur.rowcount:log(c,cur.lastrowid,'QUEUED','Scheduled for recipient')
    def dispatch(self,sender=None):
        m=self.m;now=time.time()
        with m.db() as c:
            c.execute("UPDATE mobile_push_jobs SET state=CASE WHEN attempts>=8 THEN 'UNKNOWN' ELSE 'QUEUED' END,last_error='PREVIOUS_SEND_OUTCOME_UNKNOWN' WHERE state='SENDING' AND lease_until<?",(now,))
            jobs=[dict(r) for r in c.execute("SELECT * FROM mobile_push_jobs WHERE state='QUEUED' AND next_attempt<=? AND attempts<8 ORDER BY next_attempt,id LIMIT 20",(now,))]
        for j in jobs:
            with m.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute("UPDATE mobile_push_jobs SET state='SENDING',lease_until=?,attempts=attempts+1 WHERE id=? AND state='QUEUED'",(now+120,j['id'])).rowcount:continue
                r=c.execute('SELECT p.*,u.role,u.active,u.session_version current_version FROM mobile_push_tokens p JOIN users u ON u.id=p.user_id WHERE p.token=? AND p.binding=?',(j['token'],j['binding'])).fetchone()
                inc=c.execute('SELECT * FROM incidents WHERE incident_id=?',(j['incident_id'],)).fetchone()
            allowed=r and inc and r['active'] and r['session_version']==r['current_version'] and r['expires_at']>time.time() and self.permission({'uid':r['user_id'],'role':r['role']},inc,'can_respond')
            cancelled=inc and ((j['stage']>0 and inc['acknowledged']) or inc['response_state']=='RESOLVED')
            if not allowed or cancelled:
                with m.db() as c:
                    c.execute("UPDATE mobile_push_jobs SET state='CANCELLED',last_error=? WHERE id=?",('ACKNOWLEDGED_OR_CLOSED' if cancelled else 'RECIPIENT_ACCESS_CHANGED',j['id']));log(c,j['id'],'CANCELLED','Acknowledgement/closure or recipient access changed')
                continue
            if not sender and not m._native_push_ready():
                with m.db() as c:c.execute("UPDATE mobile_push_jobs SET state='QUEUED',attempts=attempts-1,next_attempt=?,last_error='TRANSPORT_NOT_CONFIGURED' WHERE id=?",(time.time()+30,j['id']))
                continue
            payload={'incident_id':j['incident_id'],'binding':j['binding'],'revision':str(j['revision']),'event':inc['event'],'device_id':inc['device_id'],'site':m._incident_context(dict(inc))['site'],'data_source':inc['data_source'],'photo_available':'true' if j['revision'] else 'false','job_id':str(j['id']),'receipt_key':j['receipt_key']}
            try:
                if sender:ref=sender(j['token'],payload)
                else:
                    from guardian_mobile_push import send
                    ref=send(j['token'],payload)
                with m.db() as c:
                    c.execute("UPDATE mobile_push_jobs SET submitted_at=?,provider_ref=?,state=CASE WHEN delivered_at IS NOT NULL THEN 'DELIVERED' ELSE 'SUBMITTED' END,last_error='' WHERE id=?",(time.time(),str(ref or '')[:250],j['id']));log(c,j['id'],'SUBMITTED','Provider accepted; awaiting app receipt')
            except Exception as e:
                with m.db() as c:
                    final=j['attempts']+1>=8;c.execute("UPDATE mobile_push_jobs SET state=CASE WHEN delivered_at IS NOT NULL THEN 'DELIVERED' ELSE ? END,next_attempt=?,last_error=? WHERE id=?",('UNKNOWN' if final else 'QUEUED',time.time()+min(300,2**(j['attempts']+1)),type(e).__name__[:60],j['id']));log(c,j['id'],'UNKNOWN' if final else 'RETRY_QUEUED','Outcome unknown; a retry may duplicate delivery')
    def delivery(self,actor,key):
        inc=self.incident(actor,key)
        with self.m.db() as c:
            jobs=[dict(r) for r in c.execute('SELECT j.id,j.state,j.stage,j.created_at,j.next_attempt,j.submitted_at,j.delivered_at,j.attempts,j.last_error,u.display_name recipient FROM mobile_push_jobs j LEFT JOIN users u ON u.id=j.recipient_id WHERE j.incident_id=? ORDER BY j.next_attempt,j.id',(key,))]
            for j in jobs:j['events']=[dict(r) for r in c.execute('SELECT stage,created_at,detail FROM delivery_events WHERE job_id=? ORDER BY id',(j['id'],))]
            sms=[dict(r) for r in c.execute('SELECT recipient_label,stage,provider_ref,created_at,attempt_id FROM sms_attempts WHERE device_id=? AND local_event_id=? ORDER BY id',(inc['device_id'],inc['local_event_id']))] if inc['local_event_id'] else []
            acks=[dict(r) for r in c.execute("SELECT actor_name,created_at FROM incident_updates WHERE incident_id=? AND action='ACKNOWLEDGE' ORDER BY id",(key,))]
            missing=[{'name':r[0]} for r in c.execute('SELECT u.display_name FROM incident_recipients r JOIN users u ON u.id=r.user_id WHERE r.incident_id=? AND NOT EXISTS(SELECT 1 FROM mobile_push_tokens p WHERE p.user_id=r.user_id AND p.expires_at>? AND p.session_version=u.session_version)',(key,time.time()))]
            web=[dict(r) for r in c.execute('SELECT w.stage,w.created_at,w.submitted_at,u.display_name recipient FROM web_alert_attempts w JOIN users u ON u.id=w.recipient_id WHERE w.incident_id=? ORDER BY w.id',(key,))]
        return {'push':jobs,'sms':sms,'web_push':web,'acknowledgements':acks,'unregistered_recipients':missing,'sms_delivery_receipt_available':False,'web_delivery_receipt_available':False,'notice':'Submitted means accepted for sending. Delivered requires an authenticated receiving-app receipt; it does not mean a person read it. Acknowledgement is an explicit staff action. Included SMS firmware and browser push have no delivery receipt; their submission is never called delivered.'}
    def policy(self,actor,customer):
        m=self.m;m._customer_access(actor,customer);now=time.time()
        with m.db() as c:
            subs=[dict(r) for r in c.execute('SELECT id,status,expires_at FROM user_subscriptions WHERE user_id=?',(customer,))]
            for s in subs:
                expiry=s['expires_at'];s['grace_ends_at']=expiry+GRACE_DAYS*86400 if expiry else None
                s['service_state']='ACTIVE' if s['status']=='ACTIVE' and (not expiry or expiry>now) else 'GRACE' if s['status']=='ACTIVE' and expiry+GRACE_DAYS*86400>now else 'COMMERCIAL_ACCESS_REDUCED'
                if s['status']=='ACTIVE' and expiry:
                    for day in (30,14,7,3,1,0,-3,-7):
                        due=expiry-day*86400
                        if due<=now:c.execute('INSERT OR IGNORE INTO renewal_notices(subscription_id,expires_at,threshold_days,due_at,created_at) VALUES(?,?,?,?,?)',(s['id'],expiry,day,due,now))
            notices=[dict(r) for r in c.execute("SELECT n.* FROM renewal_notices n JOIN user_subscriptions s ON s.id=n.subscription_id WHERE s.user_id=? AND s.status='ACTIVE' AND s.expires_at=n.expires_at ORDER BY n.due_at DESC LIMIT 30",(customer,))]
            transition=c.execute('SELECT state,note,created_at FROM service_transitions WHERE customer_id=? ORDER BY id DESC LIMIT 1',(customer,)).fetchone()
        return {'grace_days':GRACE_DAYS,'subscriptions':subs,'notices':notices,'transition':dict(transition) if transition else None,'essential_emergency_access':True,'local_alarm_subscription_dependent':False,'notice_channel':'IN_APP_ONLY','policy':'Renewal notices appear 30, 14, 7, 3 and 1 days before expiry, at expiry and during the 7-day grace period. Commercial monitoring/history access reduces after grace. Incident alerts, evidence, acknowledgements, verified locations and diagnostics remain available to authorised accounts. Local alarms never depend on billing. Handover requires a named responsible person and a recorded independent-alarm review. Recording a handover does not disable emergency access or alarms.'}
    def home(self,actor,building_id=''):
        m=self.m;now=time.time();sites,devices=scope(m.db,actor);where,params=incident_filter(m.db,actor);actions=[];diagnostics=[];checks=[];connected=0
        if building_id:
            if building_id not in sites:
                raise HTTPException(403,'Facility is not assigned to this account')
            sites={building_id}
            # Use the server-side registry, never client-supplied node IDs.
            with m.db() as owned:
                devices={r['device_id'] for r in owned.execute('SELECT device_id FROM device_registry WHERE building_id=?',(building_id,)) if r['device_id'] in devices}
            # Historical incident snapshots keep their recorded building where verified;
            # unverified older incidents are attributed by their current registered device.
            where=f"({where}) AND (json_extract(location_json,'$.building_id')=? OR (json_extract(location_json,'$.building_id') IS NULL AND device_id IN (SELECT device_id FROM device_registry WHERE building_id=?)))"
            params=[*params,building_id,building_id]
        with m.db() as c:
            count=c.execute(f"SELECT COUNT(*) FROM incidents WHERE {where} AND response_state<>'RESOLVED' AND data_source IN ('DEVICE','GATEWAY')",params).fetchone()[0]
            for inc in c.execute(f"SELECT * FROM incidents WHERE {where} AND response_state<>'RESOLVED' AND data_source IN ('DEVICE','GATEWAY') ORDER BY timestamp DESC LIMIT 100",params):
                loc=json.loads(inc['location_json']);actions.append({'kind':'incident','severity':'danger','title':inc['event'] or 'Incident needs review','detail':inc['device_id']+' · '+(loc['floor']+' / '+loc['room'] if loc.get('verified') else 'Location not verified'),'action':'Review incident','incident_id':inc['incident_id']})
            for key in sorted(devices):
                reg=c.execute('SELECT * FROM device_registry WHERE device_id=?',(key,)).fetchone();r=c.execute("SELECT * FROM sensor_history WHERE device_id=? AND data_source IN ('DEVICE','GATEWAY') ORDER BY timestamp DESC LIMIT 1",(key,)).fetchone();fresh=bool(r and 0<=now-r['timestamp']<=15);connected+=int(bool(r and 0<=now-r['timestamp']<=30))
                components={label:('UNKNOWN' if not fresh or r[field] is None else 'OK' if r[field] else 'FAULT') for field,label in [('temperature_sensor_ok','Temperature sensor'),('smoke_sensor_ok','Smoke sensor'),('flame_sensor_ok','Flame sensor'),('camera_ok','Camera'),('gateway_ok','Gateway'),('power_ok','Power')]}
                faults=[k for k,v in components.items() if v=='FAULT'];name=reg['name'] if reg else key
                if not fresh or faults:actions.append({'kind':'device','severity':'amber','title':name,'detail':'No recent physical report. Arrange inspection.' if not fresh else ', '.join(faults)+' reported a fault.','action':'View device health','device_id':key})
                diagnostics.append({'device_id':key,'name':name,'fresh':fresh,'last_received_at':r['timestamp'] if r else None,'components':components,'battery_percent':r['battery_percent'] if fresh else None})
                maint=c.execute('SELECT * FROM device_maintenance WHERE device_id=? ORDER BY id DESC LIMIT 1',(key,)).fetchone()
                if maint and (maint['outcome']=='ATTENTION' or maint['next_due_at'] and maint['next_due_at']<now):actions.append({'kind':'maintenance','severity':'amber','title':'Maintenance needs attention','detail':key,'action':'View device health','device_id':key})
            for site in sorted(sites):
                b=c.execute('SELECT name FROM buildings WHERE building_id=?',(site,)).fetchone();name=b[0] if b else site
                for kind in ('INSPECTION','SYSTEM_TEST'):
                    r=c.execute('SELECT * FROM safety_checks WHERE building_id=? AND kind=?'+(' AND customer_id=?' if actor['role']=='customer' else '')+' ORDER BY occurred_at DESC,id DESC LIMIT 1',(site,kind,int(actor['uid'])) if actor['role']=='customer' else (site,kind)).fetchone();checks.append({'building_id':site,'site':name,'kind':kind,'record':dict(r) if r else None})
                    if not r or r['outcome']=='ATTENTION' or r['next_due_at']<now:actions.append({'kind':'check','severity':'amber','title':('Inspection' if kind=='INSPECTION' else 'System test')+(' not recorded' if not r else ' needs attention'),'detail':name,'action':'Record a check','building_id':site})
            customers=[int(actor['uid'])] if actor['role']=='customer' else [r[0] for r in c.execute("SELECT id FROM users WHERE role='customer' AND active=1")]
            for customer in (customers if not building_id else []):
                r=c.execute('SELECT next_drill_at FROM emergency_profiles WHERE customer_id=?',(customer,)).fetchone()
                if not r or not r[0] or r[0]<now:actions.append({'kind':'drill','severity':'amber','title':'Drill overdue' if r and r[0] else 'Plan the next drill','detail':'Review the facility drill schedule.','action':'Open readiness','customer_id':customer})
        tests=[x['record'] for x in checks if x['kind']=='SYSTEM_TEST' and x['record']]
        return {'customer_id':int(actor['uid']) if actor['role']=='customer' else None,'server_time':now,'connected_devices':connected,'total_devices':len(devices),'needs_attention':len(actions),'open_incidents':count,'last_system_test':max(tests,key=lambda r:r['occurred_at']) if tests else None,'actions':actions,'diagnostics':diagnostics,'checks':checks,'notice':'No active incident record does not prove a facility is safe. Unknown health needs checking.'}
