"""Authenticated V41 safety API; installer approval is separate from AI suggestions."""
import hashlib,json,secrets,time
from pathlib import Path
from fastapi import Header,HTTPException
from fastapi.responses import Response
from guardian_safety import Review,Check,Plan,Receipt,Transition,Sms,scope,snapshot,log

def install(app,service):
    m=service.m;db=m.db;auth=m._auth_user
    @app.get('/api/safety/contact')
    def contact(incident_id:str='',authorization:str=Header(default='')):
        actor=auth(authorization)
        if incident_id:
            incident=service.incident(actor,incident_id)
            owner=incident['owner_user_id']
        elif actor['role']=='customer':owner=int(actor['uid'])
        else:raise HTTPException(400,'Select an incident')
        with db() as c:
            row=c.execute('SELECT contact_name,contact_phone,backup_contact,updated_at FROM emergency_profiles WHERE customer_id=?',(owner,)).fetchone()
        return {'contact':dict(row) if row else None}
    @app.get('/api/safety/home')
    def home(building_id:str='',authorization:str=Header(default='')):return service.home(auth(authorization),building_id)
    @app.get('/api/safety/policy')
    def own_policy(authorization:str=Header(default='')):
        actor=auth(authorization)
        if actor['role']!='customer':raise HTTPException(403,'Select a customer')
        return service.policy(actor,int(actor['uid']))
    @app.get('/api/safety/customers/{customer}/policy')
    def policy(customer:int,authorization:str=Header(default='')):return service.policy(auth(authorization),customer)
    @app.post('/api/safety/customers/{customer}/notices/{notice}/seen')
    def seen(customer:int,notice:int,authorization:str=Header(default='')):
        actor=auth(authorization);m._customer_access(actor,customer,write_plan=True)
        with db() as c:c.execute('UPDATE renewal_notices SET seen_at=COALESCE(seen_at,?) WHERE id=? AND subscription_id IN (SELECT id FROM user_subscriptions WHERE user_id=?)',(time.time(),notice,customer))
        return {'ok':True}
    @app.get('/api/safety/sites')
    def sites(authorization:str=Header(default='')):
        actor=auth(authorization);sites,devices=scope(db,actor)
        with db() as c:return {'sites':[dict(r) for r in c.execute('SELECT building_id,name,version FROM buildings ORDER BY name') if r['building_id'] in sites],'devices':[dict(r) for r in c.execute('SELECT device_id,name,building_id FROM device_registry ORDER BY device_id') if r['device_id'] in devices],'can_review':actor['role']=='admin'}
    @app.get('/api/safety/sites/{building}/locations')
    def locations(building:str,authorization:str=Header(default='')):
        actor=auth(authorization);sites,devices=scope(db,actor)
        if building not in sites:raise HTTPException(403,'Site belongs to another account')
        item=m._load_building(building)
        with db() as c:
            rows=c.execute('SELECT device_id,name FROM device_registry WHERE building_id=?',(building,)).fetchall()
            nodes=[dict(r)|{'location':snapshot(c,r['device_id'])} for r in rows if r['device_id'] in devices]
            file=c.execute('SELECT id FROM building_files WHERE building_id=? ORDER BY id DESC LIMIT 1',(building,)).fetchone()
        return {'version':item['version'],'map_file_id':file[0] if file else None,'pages':max(1,min(30,int(item['config'].get('map',{}).get('pages') or 1))),'has_map':bool(file),'nodes':nodes}
    @app.get('/api/safety/sites/{building}/image')
    def image(building:str,page:int=1,expected_version:int=0,expected_file_id:int=0,authorization:str=Header(default='')):
        actor=auth(authorization)
        if building not in scope(db,actor)[0]:raise HTTPException(403,'Site belongs to another account')
        if not 1<=page<=30:raise HTTPException(400,'Invalid page')
        with db() as c:
            c.execute('BEGIN')
            version=c.execute('SELECT version FROM buildings WHERE building_id=?',(building,)).fetchone()
            if not version:raise HTTPException(404,'Site not found')
            if expected_version and version[0]!=expected_version:raise HTTPException(409,'Map changed. Reload locations')
            f=c.execute('SELECT stored_path,id FROM building_files WHERE building_id=? ORDER BY id DESC LIMIT 1',(building,)).fetchone()
            if expected_file_id and f and f['id']!=expected_file_id:raise HTTPException(409,'Map file changed. Reload locations')
        if not f:raise HTTPException(404,'Map unavailable')
        try:data,mime,_,_=m._render_map_page(Path(f[0]),page)
        except Exception:raise HTTPException(400,'Invalid or unavailable map page')
        return Response(data,media_type=mime,headers={'Cache-Control':'no-store'})
    @app.post('/api/safety/sites/{building}/locations')
    def verify(building:str,body:Review,authorization:str=Header(default='')):
        actor=auth(authorization)
        if actor['role']!='admin':raise HTTPException(403,'Installer administrator review required')
        if not body.map_reviewed or not body.physically_confirmed:raise HTTPException(400,'Review the map and physically confirm this position on site')
        if not body.floor.strip() or not body.room.strip():raise HTTPException(400,'Enter the actual floor and room')
        with db() as c:
            c.execute('BEGIN IMMEDIATE');site=c.execute('SELECT version FROM buildings WHERE building_id=?',(building,)).fetchone()
            if not site:raise HTTPException(404,'Site not found')
            if site[0]!=body.expected_version:raise HTTPException(409,'Map changed. Reload and review again')
            dev=c.execute('SELECT owner_user_id FROM device_registry WHERE device_id=? AND building_id=? AND owner_user_id IS NOT NULL',(body.device_id,building)).fetchone()
            if not dev:raise HTTPException(400,'Assign this device to a customer and site first')
            file=c.execute('SELECT * FROM building_files WHERE building_id=? ORDER BY id DESC LIMIT 1',(building,)).fetchone()
            if not file:raise HTTPException(400,'Upload a school map first')
            if file['id']!=body.expected_file_id:raise HTTPException(409,'Map file changed. Reload and review again')
            try:
                path=Path(file['stored_path']);m._render_map_page(path,body.page);digest=hashlib.sha256(path.read_bytes()).hexdigest()
            except Exception:raise HTTPException(400,'This map page cannot be reviewed')
            person=c.execute('SELECT display_name FROM users WHERE id=?',(actor['uid'],)).fetchone()[0]
            cur=c.execute('INSERT INTO location_reviews(building_id,device_id,owner_user_id,map_version,file_id,file_sha256,page,floor,room,x,y,reviewer_id,reviewer_name,reviewed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(building,body.device_id,dev[0],body.expected_version,file['id'],digest,body.page,body.floor.strip(),body.room.strip(),body.x,body.y,actor['uid'],person,time.time()))
            m._ops_audit(c,actor,'PHYSICAL_LOCATION_REVIEWED',dev[0],{'review_id':cur.lastrowid,'device_id':body.device_id})
            return {'ok':True,'location':snapshot(c,body.device_id)}
    @app.get('/api/safety/incidents/{key}/image')
    def historic_image(key:str,authorization:str=Header(default='')):
        inc=service.incident(auth(authorization),key);loc=json.loads(inc['location_json'])
        if not loc.get('verified'):raise HTTPException(404,'Location was not verified at incident time')
        with db() as c:r=c.execute('SELECT stored_path FROM building_files WHERE id=? AND building_id=?',(loc['file_id'],loc['building_id'])).fetchone()
        try:
            if not r:raise ValueError()
            path=Path(r[0])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=loc['file_sha256']:raise ValueError()
            data,mime,_,_=m._render_map_page(path,loc['page'])
        except Exception:raise HTTPException(409,'Historical map unavailable or changed. Use recorded floor and room')
        return Response(data,media_type=mime,headers={'Cache-Control':'no-store'})
    @app.get('/api/safety/incidents/{key}/delivery')
    def delivery(key:str,authorization:str=Header(default='')):return service.delivery(auth(authorization),key)
    @app.post('/api/mobile/push/receipt')
    def receipt(body:Receipt,authorization:str=Header(default='')):
        actor=auth(authorization);now=time.time()
        with db() as c:
            c.execute('BEGIN IMMEDIATE');j=c.execute('SELECT * FROM mobile_push_jobs WHERE id=?',(body.job_id,)).fetchone()
            if not j or j['recipient_id']!=int(actor['uid']) or j['binding']!=body.binding or not secrets.compare_digest(j['receipt_key'],body.receipt_key):raise HTTPException(403,'Receipt does not match this notification')
            r=c.execute('SELECT * FROM mobile_push_tokens WHERE token=? AND binding=? AND user_id=?',(j['token'],body.binding,actor['uid'])).fetchone()
            if not r or r['session_version']!=actor['sv'] or r['expires_at']<=now:raise HTTPException(403,'Registration no longer active')
            if j['state'] not in ('SENDING','SUBMITTED','DELIVERED','UNKNOWN') and not (j['state']=='QUEUED' and j['attempts']>0):raise HTTPException(409,'Notification not sent')
            service.incident(actor,j['incident_id'])
            if not j['delivered_at']:c.execute("UPDATE mobile_push_jobs SET delivered_at=?,state='DELIVERED' WHERE id=?",(now,j['id']));log(c,j['id'],'DELIVERED','Authenticated app received data; not proof of reading')
        return {'ok':True,'stage':'DELIVERED','acknowledged':False}
    @app.post('/api/hardware/sms/events')
    def sms(body:Sms,x_device_token:str=Header(default='')):
        dev=body.device_id.upper();m._verify_hardware_token(dev,x_device_token)
        if body.stage=='SUBMITTED' and not body.provider_ref:raise HTTPException(400,'Submission needs a +CMGS reference')
        with db() as c:
            c.execute('BEGIN IMMEDIATE');prior=c.execute('SELECT * FROM sms_attempts WHERE device_id=? AND attempt_id=?',(dev,body.attempt_id)).fetchall()
            if any(r['local_event_id']!=body.local_event_id or r['recipient_label']!=body.recipient_label or r['stage']==body.stage and r['provider_ref']!=body.provider_ref for r in prior):raise HTTPException(409,'Attempt evidence cannot be rewritten')
            c.execute('INSERT OR IGNORE INTO sms_attempts(device_id,local_event_id,attempt_id,recipient_label,stage,provider_ref,created_at) VALUES(?,?,?,?,?,?,?)',(dev,body.local_event_id,body.attempt_id,body.recipient_label,body.stage,body.provider_ref,time.time()))
        return {'ok':True,'stage':body.stage,'delivery_receipt_available':False,'timestamp_basis':'SERVER_OBSERVED'}
    @app.post('/api/safety/customers/{customer}/checks')
    def check(customer:int,body:Check,authorization:str=Header(default='')):
        actor=auth(authorization);m._customer_access(actor,customer,write_plan=True)
        if not body.confirm_performed:raise HTTPException(400,'Confirm the check was performed')
        if body.occurred_at>time.time()+5 or body.next_due_at<=time.time():raise HTTPException(400,'Record a past check and future due date')
        if body.building_id not in scope(db,{'role':'customer','uid':customer})[0]:raise HTTPException(403,'Site belongs to another customer')
        with db() as c:
            c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM safety_checks WHERE customer_id=? AND request_id=?',(customer,body.request_id)).fetchone()
            if old:
                if any(old[k]!=getattr(body,k) for k in ('building_id','kind','outcome','occurred_at','next_due_at','note')):raise HTTPException(409,'Request ID already used')
                return {'ok':True,'id':old['id']}
            name=c.execute('SELECT display_name FROM users WHERE id=?',(actor['uid'],)).fetchone()[0]
            cur=c.execute('INSERT INTO safety_checks(customer_id,building_id,kind,outcome,occurred_at,next_due_at,note,actor_id,actor_name,created_at,request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(customer,body.building_id,body.kind,body.outcome,body.occurred_at,body.next_due_at,body.note,actor['uid'],name,time.time(),body.request_id));m._ops_audit(c,actor,'SCHOOL_CHECK_RECORDED',customer,{'record_id':cur.lastrowid})
        return {'ok':True,'id':cur.lastrowid,'certification':False}
    @app.get('/api/safety/customers/{customer}/escalation')
    def plan(customer:int,authorization:str=Header(default='')):
        actor=auth(authorization);m._customer_access(actor,customer)
        with db() as c:
            eligible=[dict(r) for r in c.execute("SELECT id,display_name FROM users WHERE active=1 AND (id=? OR role='admin' OR id IN (SELECT user_id FROM team_customer_access WHERE customer_id=? AND can_respond=1)) ORDER BY display_name",(customer,customer))]
            rows=[dict(r) for r in c.execute('SELECT user_id,delay_seconds FROM escalation_recipients WHERE customer_id=? ORDER BY delay_seconds',(customer,))]
        return {'eligible':eligible,'recipients':rows,'can_manage':actor['role']=='admin','notice':'Only registered, authorised phones receive push. Without a custom plan: customer immediately, granted responders after 2 minutes without acknowledgement. Local SMS contact is configured by the installer.'}
    @app.put('/api/safety/customers/{customer}/escalation')
    def save_plan(customer:int,body:Plan,authorization:str=Header(default='')):
        actor=auth(authorization);current=plan(customer,authorization)
        if actor['role']!='admin':raise HTTPException(403,'Administrator review required')
        if len({r.user_id for r in body.recipients})!=len(body.recipients):raise HTTPException(400,'Choose each recipient once')
        if body.recipients and not any(r.delay_seconds==0 for r in body.recipients):raise HTTPException(400,'Choose an immediate recipient')
        allowed={r['id'] for r in current['eligible']}
        if any(r.user_id not in allowed for r in body.recipients):raise HTTPException(403,'Recipient needs active response permission')
        with db() as c:
            c.execute('DELETE FROM escalation_recipients WHERE customer_id=?',(customer,));c.executemany('INSERT INTO escalation_recipients VALUES(?,?,?)',[(customer,r.user_id,r.delay_seconds) for r in body.recipients]);m._ops_audit(c,actor,'EMERGENCY_RECIPIENTS_REVIEWED',customer,{'recipients':[r.model_dump() for r in body.recipients]})
        return {'ok':True,'applies_to':'new incidents'}
    @app.post('/api/safety/customers/{customer}/transition')
    def transition(customer:int,body:Transition,authorization:str=Header(default='')):
        actor=auth(authorization);m._customer_access(actor,customer,write_plan=True)
        if body.state=='HANDOVER_RECORDED' and actor['role']!='admin':raise HTTPException(403,'Administrator handover review required')
        if body.state=='HANDOVER_RECORDED' and not (body.local_alarm_independent and body.responsible_person_confirmed):raise HTTPException(400,'Confirm local alarm independence and the named responsible person')
        with db() as c:
            if body.state=='HANDOVER_RECORDED' and not c.execute("SELECT 1 FROM service_transitions WHERE customer_id=? AND state='REVIEW_REQUESTED'",(customer,)).fetchone():raise HTTPException(409,'Request review before recording handover')
            c.execute('INSERT INTO service_transitions(customer_id,state,note,actor_id,created_at) VALUES(?,?,?,?,?)',(customer,body.state,body.note,actor['uid'],time.time()));m._ops_audit(c,actor,'SERVICE_TRANSITION_REVIEW',customer,{'state':body.state})
        return {'ok':True,'essential_access_enabled':True,'local_alarm_affected':False}
