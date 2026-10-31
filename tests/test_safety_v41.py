"""Evidence-backed status, scope, physical map review and emergency continuity."""
import concurrent.futures,io,json,time
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_response_v30 import system,user,incident,change
from test_customer_v31 import uid,grant
from test_multisite_v36 import site
from test_incident_evidence_v35 import credential,event

def prepared(system):
 m,c,h=system;a=user(m);b=user(m,'customer','NODE-B');key=site(m,c,h,a,'NODE-A','school','School A');out=io.BytesIO();Image.new('RGB',(600,400),'white').save(out,'PNG')
 assert c.post(f'/api/deployment/buildings/{key}/upload-map',headers=h,files={'file':('school.png',out.getvalue(),'image/png')}).status_code==200
 v=c.get(f'/api/safety/sites/{key}/locations',headers=a).json()['version'];fid=c.get(f'/api/safety/sites/{key}/locations',headers=a).json()['map_file_id'];body=dict(device_id='NODE-A',expected_version=v,expected_file_id=fid,page=1,floor='First floor',room='Science lab',x=.24,y=.62,map_reviewed=True,physically_confirmed=True)
 return m,c,h,a,b,key,body,out.getvalue()

def reg(c,a,label='a'):
 b={'token':'fcm-test-'+label*24,'binding':label*32};assert c.post('/api/mobile/push/register',headers=a,json=b).status_code==200;return b
def job(m):
 with m.db() as db:return dict(db.execute('SELECT * FROM mobile_push_jobs ORDER BY id LIMIT 1').fetchone())
def receipt(j):return {k:j[k] for k in ('receipt_key','binding')}|{'job_id':j['id']}

def test_emergency_access_after_grace_and_customer_isolation(system):
 m,c,h=system;a=user(m,expired=True);b=user(m,'customer','NODE-B');i=event(c,credential(m,'NODE-A')).json()['processed']['incident_id']
 assert c.get('/api/history?device_id=NODE-A',headers=a).status_code==403
 for url in ('/api/safety/home','/api/report/latest','/api/report/latest/pdf','/api/incidents/'+i,'/api/incidents/'+i+'/pdf','/api/safety/incidents/'+i+'/delivery'):assert c.get(url,headers=a).status_code==200,url
 assert c.get('/api/incidents/'+i,headers=b).status_code==403
 assert change(c,a,i,'ACKNOWLEDGE',0).status_code==200
 assert c.get('/api/safety/policy',headers=a).json()['subscriptions'][0]['service_state']=='COMMERCIAL_ACCESS_REDUCED'
 with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()-86400,uid(m,a)))
 assert c.get('/api/history?device_id=NODE-A',headers=a).status_code==200
 assert c.get('/api/safety/policy',headers=a).json()['subscriptions'][0]['service_state']=='GRACE'

def test_incident_owner_survives_device_reassignment(system):
 m,c,h=system;a=user(m);b=user(m,'customer','NODE-B');i=incident(m)
 with m.db() as db:db.execute("UPDATE device_registry SET owner_user_id=? WHERE device_id='NODE-A'",(uid(m,b),))
 assert c.get('/api/incidents/'+i,headers=a).status_code==200
 assert c.get('/api/incidents/'+i,headers=b).status_code==403
 assert c.get('/api/response/overview',headers=b).json()['items']==[]

def test_installer_review_and_immutable_incident_map(system):
 m,c,h,a,b,key,body,png=prepared(system);url=f'/api/safety/sites/{key}/locations'
 for actor,payload,code in ((a,body,403),(h,body|{'physically_confirmed':False},400),(h,body|{'page':2},400),(h,body|{'x':1.2},422),(h,body|{'expected_version':999},409)):assert c.post(url,headers=actor,json=payload).status_code==code
 assert c.post(url,headers=h,json=body).status_code==200
 i=incident(m);d=c.get('/api/incidents/'+i,headers=a).json();assert d['location']['verified'] and d['location']['floor']=='First floor'
 assert c.get(f'/api/safety/sites/{key}/image',headers=b).status_code==403
 assert c.get(f'/api/safety/incidents/{i}/image',headers=b).status_code==403
 assert c.post(f'/api/deployment/buildings/{key}/upload-map',headers=h,files={'file':('new.png',png,'image/png')}).status_code==200
 assert not c.get(url,headers=a).json()['nodes'][0]['location']['verified']
 assert c.get(f'/api/safety/sites/{key}/image?expected_version='+str(body['expected_version']),headers=a).status_code==409
 assert c.get(f'/api/safety/incidents/{i}/image',headers=a).status_code==200
 with m.db() as db:f=db.execute('SELECT stored_path FROM building_files WHERE id=?',(d['location']['file_id'],)).fetchone()[0]
 Path(f).write_bytes(b'changed');assert c.get(f'/api/safety/incidents/{i}/image',headers=a).status_code==409

def test_ai_map_never_verifies_positions_or_generates_evacuation_instructions(system):
 m,c,h,a,b,key,body,png=prepared(system)
 with m.db() as db:db.execute("UPDATE buildings SET status='PUBLISHED' WHERE building_id=?",(key,))
 assert not c.get(f'/api/safety/sites/{key}/locations',headers=a).json()['nodes'][0]['location']['verified']
 assert c.get('/api/evacuation?building_id='+key,headers=h).json()['recommended_route'] is None
 for language in ('en','hi'):
  scripts=m._voice_scripts({'exits':[{'name':'UNREVIEWED EXIT'}],'stairs':[{'name':'UNREVIEWED STAIR'}]},language)
  assert len(scripts)==2 and scripts[0]['filename']=='0001_emergency' and 'UNREVIEWED' not in json.dumps(scripts) and not any(x['id']=='all_clear' for x in scripts)

def test_diagnostics_use_physical_fresh_reports_and_keep_unknowns(system):
 m,c,h=system;a=user(m);m.process(m.SensorData(device_id='NODE-A',temperature=25,temperature_sensor_ok=False,gateway_ok=True),'DEVICE');m.process(m.SensorData(device_id='NODE-A',temperature=25,temperature_sensor_ok=True,power_ok=True),'DEMO')
 d=c.get('/api/safety/home',headers=a).json()['diagnostics'][0];assert d['components']['Temperature sensor']=='FAULT' and d['components']['Power']=='UNKNOWN' and d['components']['Gateway']=='OK'
 with m.db() as db:db.execute("UPDATE sensor_history SET timestamp=? WHERE data_source='DEVICE'",(time.time()-60,))
 d=c.get('/api/safety/home',headers=a).json();assert d['connected_devices']==0 and set(d['diagnostics'][0]['components'].values())=={'UNKNOWN'} and d['last_system_test'] is None

def test_checks_require_performed_confirmation_and_idempotency(system):
 m,c,h,a,b,key,review,png=prepared(system);url=f'/api/safety/customers/{uid(m,a)}/checks';body=dict(building_id=key,kind='SYSTEM_TEST',outcome='PASSED',occurred_at=time.time()-10,next_due_at=time.time()+86400,note='Physical test performed by staff',confirm_performed=True,request_id='completed-check-01')
 for actor,payload,code in ((b,body,403),(a,body|{'confirm_performed':False},400),(a,body|{'occurred_at':time.time()+600},400)):assert c.post(url,headers=actor,json=payload).status_code==code
 r=c.post(url,headers=a,json=body);assert r.status_code==200
 assert c.post(url,headers=a,json=body).json()['id']==r.json()['id']
 assert c.post(url,headers=a,json=body|{'note':'Changed test result'}).status_code==409
 assert c.get('/api/safety/home',headers=a).json()['last_system_test']['id']==r.json()['id']

def test_submission_receipt_and_human_ack_are_distinct(system):
 m,c,h=system;a=user(m);b=user(m,'customer','NODE-B');reg(c,a);i=incident(m);m.safety.queue(i);m._dispatch_native_push_once(lambda *_:'provider-123');j=job(m)
 assert j['state']=='SUBMITTED' and j['submitted_at'] and j['delivered_at'] is None
 assert c.post('/api/mobile/push/receipt',headers=b,json=receipt(j)).status_code==403
 assert c.post('/api/mobile/push/receipt',headers=a,json=receipt(j)|{'receipt_key':'x'*48}).status_code==403
 for _ in range(2):assert c.post('/api/mobile/push/receipt',headers=a,json=receipt(j)).status_code==200
 d=c.get('/api/safety/incidents/'+i+'/delivery',headers=a).json();assert d['push'][0]['state']=='DELIVERED' and d['acknowledgements']==[] and len([e for e in d['push'][0]['events'] if e['stage']=='DELIVERED'])==1
 assert change(c,a,i,'ACKNOWLEDGE',0).status_code==200
 assert c.get('/api/safety/incidents/'+i+'/delivery',headers=a).json()['acknowledgements'][0]['actor_name']

def test_unconfigured_and_revoked_notifications_never_claim_delivery(system):
 m,c,h=system;a=user(m);r=reg(c,a);i=incident(m);m.safety.queue(i)
 with patch.object(m,'_native_push_ready',return_value=False):m._dispatch_native_push_once()
 j=job(m);assert j['state']=='QUEUED' and j['attempts']==0
 with m.db() as db:db.execute('UPDATE mobile_push_jobs SET next_attempt=0')
 m._dispatch_native_push_once(lambda *_:'ref');j=job(m);c.post('/api/mobile/push/unregister',headers=a,json=r)
 assert c.post('/api/mobile/push/receipt',headers=a,json=receipt(j)).status_code==403

def test_escalation_and_late_phone_registration_and_ack_cancellation(system):
 m,c,h=system;a=user(m);team=user(m,'operator','STAFF');assert grant(c,h,uid(m,team),uid(m,a),respond=True).status_code==200
 reg(c,a);i=incident(m);m.safety.queue(i);reg(c,team,'b')
 with m.db() as db:rows=[dict(r) for r in db.execute('SELECT * FROM mobile_push_jobs ORDER BY stage')]
 assert len(rows)==2 and rows[1]['stage']==120
 m._dispatch_native_push_once(lambda *_:'ref');assert change(c,a,i,'ACKNOWLEDGE',0).status_code==200
 with m.db() as db:db.execute('UPDATE mobile_push_jobs SET next_attempt=0 WHERE stage=120')
 sent=[];m._dispatch_native_push_once(lambda *args:sent.append(args));assert not sent
 with m.db() as db:assert db.execute('SELECT state FROM mobile_push_jobs WHERE stage=120').fetchone()[0]=='CANCELLED'

def test_concurrent_workers_and_receipt_before_provider_response(system):
 m,c,h=system;a=user(m);reg(c,a);i=incident(m);m.safety.queue(i);sent=[]
 def sender(*args):
  sent.append(args);assert c.post('/api/mobile/push/receipt',headers=a,json=receipt(job(m))).status_code==200;time.sleep(.04);return 'provider'
 with concurrent.futures.ThreadPoolExecutor(2) as pool:list(pool.map(lambda _:m._dispatch_native_push_once(sender),range(2)))
 assert len(sent)==1 and job(m)['state']=='DELIVERED'

def test_late_receipt_after_ambiguous_send_and_exhausted_crash_lease(system):
 m,c,h=system;a=user(m);reg(c,a);i=incident(m);m.safety.queue(i)
 def timeout(*args):raise TimeoutError('Provider outcome unknown')
 m._dispatch_native_push_once(timeout);j=job(m);assert j['state']=='QUEUED' and j['delivered_at'] is None
 assert c.post('/api/mobile/push/receipt',headers=a,json=receipt(j)).status_code==200
 assert job(m)['state']=='DELIVERED'
 with m.db() as db:db.execute("UPDATE mobile_push_jobs SET state='SENDING',delivered_at=NULL,attempts=8,lease_until=0")
 m._dispatch_native_push_once(timeout);assert job(m)['state']=='UNKNOWN'

def test_sms_submission_requires_modem_reference_and_no_delivery_stage(system):
 m,c,h=system;a=user(m);hw=credential(m,'NODE-A');i=event(c,hw).json()['processed']['incident_id'];url='/api/hardware/sms/events';b=dict(device_id='NODE-A',local_event_id='NODE-A-EVENT-1',attempt_id='SMS-ATTEMPT-01',recipient_label='Duty contact',stage='QUEUED')
 assert c.post(url,json=b).status_code==401
 assert c.post(url,headers=hw,json=b).status_code==200
 assert c.post(url,headers=hw,json=b|{'stage':'SUBMITTED'}).status_code==400
 assert c.post(url,headers=hw,json=b|{'stage':'DELIVERED'}).status_code==422
 sent=b|{'stage':'SUBMITTED','provider_ref':'42'}
 for _ in range(2):assert c.post(url,headers=hw,json=sent).status_code==200
 assert c.post(url,headers=hw,json=sent|{'provider_ref':'43'}).status_code==409
 d=c.get('/api/safety/incidents/'+i+'/delivery',headers=a).json();assert [r['stage'] for r in d['sms']]==['QUEUED','SUBMITTED'] and not d['sms_delivery_receipt_available']

def test_repeated_renewal_notices_and_human_handover(system):
 m,c,h=system;a=user(m);cid=uid(m,a)
 with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()+13*86400,cid))
 d=c.get('/api/safety/policy',headers=a).json();assert {n['threshold_days'] for n in d['notices']}=={30,14};assert c.get('/api/safety/policy',headers=a).json()['notices']==d['notices']
 url=f'/api/safety/customers/{cid}/transition';b={'state':'HANDOVER_RECORDED','note':'Named responsible person reviewed independent local alarms.'}
 assert c.post(url,headers=h,json=b).status_code==400
 assert c.post(url,headers=h,json=b|{'local_alarm_independent':True,'responsible_person_confirmed':True}).status_code==409
 assert c.post(url,headers=a,json=b|{'state':'REVIEW_REQUESTED'}).status_code==200
 r=c.post(url,headers=h,json=b|{'local_alarm_independent':True,'responsible_person_confirmed':True});assert r.status_code==200 and r.json()['essential_access_enabled'] and not r.json()['local_alarm_affected']

def test_old_submission_timestamps_migrated_once(system):
 m,c,h=system;a=user(m);reg(c,a);i=incident(m);m.safety.queue(i)
 with m.db() as db:db.execute("DELETE FROM safety_migrations WHERE name='v41'");db.execute('UPDATE mobile_push_jobs SET delivered_at=100')
 m.init_db();j=job(m);assert j['submitted_at']==100 and j['delivered_at'] is None and j['state']=='SUBMITTED'
 with m.db() as db:db.execute("UPDATE mobile_push_jobs SET delivered_at=200,state='DELIVERED'")
 m.init_db();assert job(m)['delivered_at']==200

def test_ai_selects_only_recorded_facts_and_respects_failed_sensors(system):
 m,c,h=system;sensor=m.SensorData(device_id='NODE-A',flame=True,temperature=60,temperature_sensor_ok=False)
 with patch.object(m,'get_ai_config',return_value={'provider':'gemini'}):
  for text in ('Use north exit', '{"fact_keys":["route"]}', '{"fact_keys":"flame"}'):
   with patch.object(m,'gemini_explanation',return_value=text):assert m.external_ai_explanation(sensor,{}) is None
  with patch.object(m,'gemini_explanation',return_value='{"fact_keys":["flame","temperature"],"instructions":"Use north exit"}'):
   r=m.external_ai_explanation(sensor,{});assert 'flame' in r and 'north' not in r and '60' not in r and 'fault' in r

def test_upload_file_identity_race_rejects_stale_pins_and_review(system):
 m,c,h,a,b,key,body,png=prepared(system)
 assert c.post(f'/api/safety/sites/{key}/locations',headers=h,json=body).status_code==200
 with m.db() as db:
  row=dict(db.execute('SELECT * FROM building_files WHERE id=?',(body['expected_file_id'],)).fetchone())
  db.execute('INSERT INTO building_files(building_id,filename,stored_path,mime_type,size_bytes,uploaded_at) VALUES(?,?,?,?,?,?)',tuple(row[k] for k in ('building_id','filename','stored_path','mime_type','size_bytes','uploaded_at')))
 assert c.get(f'/api/safety/sites/{key}/image?expected_version={body["expected_version"]}&expected_file_id={body["expected_file_id"]}',headers=a).status_code==409
 assert c.post(f'/api/safety/sites/{key}/locations',headers=h,json=body).status_code==409
