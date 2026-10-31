"""V34: multi-customer support, plan integrity, latest-state indexing and tenant boundaries."""
import json,time,sqlite3
from test_response_v30 import system,user,incident,change
from test_customer_v31 import uid,grant

def ticket(customer,device=''):
    return {'customer_id':customer,'device_id':device,'subject':'Sensor needs inspection','description':'No recent sensor readings. Please help investigate.','priority':'HIGH','request_id':'support-request-0001'}

def test_support_isolation_assignment_conflicts_and_reopen(system):
    m,c,h=system;a=user(m,'customer','NODE-A');b=user(m,'customer','NODE-B');team=user(m,'operator','TEAM')
    payload=ticket(uid(m,a),'NODE-A')
    assert c.post('/api/support/tickets',headers=b,json=payload).status_code==403
    assert c.post('/api/support/tickets',headers=a,json={**payload,'device_id':'NODE-B'}).status_code==400
    r=c.post('/api/support/tickets',headers=a,json=payload);assert r.status_code==200;id=r.json()['id']
    assert c.post('/api/support/tickets',headers=a,json=payload).json()['duplicate']
    assert c.post('/api/support/tickets',headers=a,json={**payload,'subject':'Different subject'}).status_code==409
    assert c.get('/api/support/tickets',headers=b).json()['total']==0
    assert c.get(f'/api/support/tickets/{id}',headers=b).status_code==403
    update={'expected_version':0,'note':'Inspecting the connector','status':'IN_PROGRESS','claim':True}
    assert c.post(f'/api/support/tickets/{id}',headers=a,json=update).status_code==403
    assert c.post(f'/api/support/tickets/{id}',headers=team,json=update).status_code==200
    assert c.post(f'/api/support/tickets/{id}',headers=team,json=update).status_code==409
    update.update(expected_version=1,status='RESOLVED',note='Connector replaced and reviewed on site')
    assert c.post(f'/api/support/tickets/{id}',headers=team,json=update).status_code==200
    assert c.post(f'/api/support/tickets/{id}',headers=a,json={'expected_version':2,'status':'OPEN','note':'The issue has returned'}).status_code==200
    d=c.get(f'/api/support/tickets/{id}',headers=a).json();assert d['assigned_to']==uid(m,team) and len(d['timeline'])==4 and d['version']==3
    with m.db() as db:assert db.execute("SELECT COUNT(*) FROM audit_log WHERE action LIKE 'SUPPORT_%'").fetchone()[0]==4

def test_expired_customer_can_request_support_without_telemetry_access(system):
    m,c,h=system;a=user(m,'customer','EXPIRED',expired=True);team=user(m,'operator','TEAM')
    assert c.get('/api/history?device_id=EXPIRED',headers=a).status_code==403
    assert c.post('/api/support/tickets',headers=a,json=ticket(uid(m,a),'EXPIRED')).status_code==200
    assert c.get('/api/support/tickets',headers=team).json()['total']==1
    assert c.get('/api/operations/customers/'+str(uid(m,a)),headers=team).json()['device_count']==1
    assert c.post('/api/admin/fleet/assign',headers=team,json={'customer_id':uid(m,a),'devices':[{'device_id':'NEW-01'}]}).status_code==403

def test_readiness_customer_owned_versioned_and_drills_append_only(system):
    m,c,h=system;a=user(m,'customer','NODE-A');b=user(m,'customer','NODE-B');team=user(m,'operator','TEAM');cid=uid(m,a)
    path=f'/api/operations/customers/{cid}/readiness';payload={'expected_version':0,'assembly_point':'Reviewed north assembly area','contact_name':'Site warden','contact_phone':'+91 00000 00000','instructions':'Follow the staff-reviewed site plan.','next_drill_at':time.time()+86400}
    assert c.get(path,headers=b).status_code==403
    assert c.put(path,headers=team,json=payload).status_code==403
    assert c.put(path,headers=a,json=payload).status_code==200
    assert c.put(path,headers=a,json=payload).status_code==409
    assert c.get(path,headers=team).json()['profile']['assembly_point']==payload['assembly_point']
    drill={'occurred_at':time.time()-60,'expected_count':100,'accounted_count':98,'note':'Two participants not at assigned assembly point; review completed.','request_id':'completed-drill-0001'}
    endpoint=f'/api/operations/customers/{cid}/drills'
    assert c.post(endpoint,headers=team,json=drill).status_code==403
    assert c.post(endpoint,headers=a,json={**drill,'accounted_count':101}).status_code==400
    assert c.post(endpoint,headers=a,json={**drill,'occurred_at':time.time()+1000}).status_code==400
    assert c.post(endpoint,headers=a,json=drill).json()['unaccounted']==2
    assert c.post(endpoint,headers=a,json=drill).json()['duplicate']
    assert c.post(endpoint,headers=a,json={**drill,'expected_count':101}).status_code==409
    assert len(c.get(path,headers=a).json()['drills'])==1
    assert c.get('/api/incidents',headers=a).json()['items']==[]

def test_no_report_fallback_leaks_another_school(system):
    m,c,h=system;a=user(m,'customer','NODE-A');b=user(m,'customer','NODE-B')
    m.process(m.SensorData(device_id='NODE-B',temperature=27),'DEVICE')
    assert c.get('/api/report/latest',headers=a).status_code==404

def test_latest_pointer_wal_and_index_migration(system,tmp_path):
    m,c,h=system
    m.process(m.SensorData(device_id='INDEX-NODE',temperature=22),'DEVICE');m.process(m.SensorData(device_id='INDEX-NODE',temperature=35),'DEVICE')
    with m.db() as db:
        assert db.execute('PRAGMA journal_mode').fetchone()[0]=='wal'
        assert db.execute('SELECT s.temperature FROM sensor_history s JOIN device_latest x ON x.history_id=s.id WHERE x.device_id=?',('INDEX-NODE',)).fetchone()[0]==35
        db.execute('DROP TRIGGER keep_device_latest');db.execute('DROP TABLE device_latest')
    m.init_db()
    with m.db() as db:assert db.execute('SELECT COUNT(*) FROM device_latest').fetchone()[0]==1
    cx=m.db()
    with cx:cx.execute('SELECT 1')
    try:cx.execute('SELECT 1');assert False,'Connection should close'
    except sqlite3.ProgrammingError:pass

def test_100_schools_12_nodes_each_paged_and_isolated(system):
    m,c,h=system;now=time.time();ids=[]
    with m.db() as db:
        for school in range(100):
            cur=db.execute("INSERT INTO users(email,display_name,password_hash,password_salt,role,active,created_at) VALUES(?,?,?,?,?,1,?)",(f'school{school}@example.invalid',f'School {school:03d}','none','none','customer',now));cid=cur.lastrowid;ids.append(cid)
            db.execute("INSERT INTO user_subscriptions(user_id,package_id,status,started_at,expires_at,updated_at) VALUES(?,1,'ACTIVE',?,?,?)",(cid,now,now+86400,now))
            db.executemany('INSERT INTO device_registry(device_id,name,owner_user_id,updated_at) VALUES(?,?,?,?)',[(f'S{school:03d}-N{n:02d}',f'Node {n}',cid,now) for n in range(12)])
    team=user(m,'operator','TEAM')
    for header in [h,team]:
        d=c.get('/api/operations/overview?limit=12',headers=header).json();assert d['totals']['customers']==100 and d['totals']['devices']==1200 and len(d['customers'])==12
        last=c.get('/api/operations/overview?offset=96&limit=12',headers=header).json();assert len(last['customers'])==4
        found=c.get('/api/operations/overview?q=S050-N11',headers=header).json();assert found['total']==1 and found['customers'][0]['id']==ids[50]
    customer={'Authorization':'Bearer '+m._issue_token(ids[50],'school50@example.invalid','customer')}
    d=c.get('/api/operations/overview',headers=customer).json();assert d['totals']['customers']==1 and d['totals']['devices']==12
    assert c.get(f'/api/operations/customers/{ids[51]}',headers=customer).status_code==403
    assert c.get('/api/history?device_id=S051-N00',headers=customer).status_code==403
    own=c.get(f'/api/operations/customers/{ids[50]}',headers=customer).json();assert len(own['devices'])==12
    assert all(x['status']=='NEVER_SEEN' and x['risk_score'] is None for x in own['devices'])

def test_gateway_trace_has_actual_receipt_and_unknown_diagnostics(system):
    m,c,h=system;a=user(m,'customer','TRACE-01')
    m.process(m.SensorData(device_id='TRACE-01',temperature=23),'GATEWAY')
    with m.db() as db:db.execute("INSERT INTO device_heartbeats VALUES('TRACE-01','GATEWAY-A',3,-62,?,'ONLINE',?)",(time.time(),time.time()))
    d=c.get('/api/operations/customers/'+str(uid(m,a)),headers=a).json()['devices'][0]
    assert d['gateway_id']=='GATEWAY-A' and d['rssi']==-62 and d['reading_received_at'] and d['gateway_last_seen']
    assert d['temperature_sensor_ok'] is None

def test_critical_alert_diagnostics_persist_and_camera_fault_stays_separate(system):
    m,c,h=system;a=user(m,'customer','HEALTH-NODE');cid=uid(m,a)
    m.process(m.SensorData(device_id='HEALTH-NODE',temperature=22,smoke=0,flame=False,smoke_sensor_ok=False,camera_ok=False),'GATEWAY')
    d=c.get(f'/api/operations/customers/{cid}',headers=a).json()['devices'][0]
    assert d['sensor_fault'] and d['camera_ok'] is False and d['flame_sensor_ok'] is None
    stored=c.get('/sensor?device_id=HEALTH-NODE',headers=a).json()
    assert stored['smoke_sensor_ok'] is False and stored['camera_ok'] is False
    assert c.get('/api/operations/overview',headers=a).json()['attention'][0]['reason']=='Sensor fault'
    m.process(m.SensorData(device_id='HEALTH-NODE',temperature=80,flame=True),'DEVICE')
    assert c.get('/api/operations/overview',headers=a).json()['attention'][0]['reason']=='Critical sensor alert'
    with m.db() as db:db.execute('UPDATE sensor_history SET timestamp=? WHERE device_id=?',(time.time()-60,'HEALTH-NODE'))
    d=c.get(f'/api/operations/customers/{cid}',headers=a).json()['devices'][0]
    assert not d['telemetry_live'] and not d['sensor_fault'] and d['signal_state']=='UNKNOWN'

def test_direct_telemetry_does_not_reuse_an_old_gateway_trace(system):
    m,c,h=system;a=user(m,'customer','TRACE-SWITCH');cid=uid(m,a)
    m.record_heartbeat('TRACE-SWITCH','OLD-GATEWAY',1,-60,time.time())
    m.process(m.SensorData(device_id='TRACE-SWITCH',temperature=23),'DEVICE')
    d=c.get(f'/api/operations/customers/{cid}',headers=a).json()['devices'][0]
    assert d['gateway_id'] is None and d['rssi'] is None and d['gateway_last_seen'] is None

def test_team_monitors_both_customers_but_privileged_changes_stay_scoped(system):
    m,c,h=system;a=user(m,'customer','A-NODE');b=user(m,'customer','B-NODE');team=user(m,'operator','STAFF-NODE')
    ia=incident(m,'A-NODE');ib=incident(m,'B-NODE')
    assert {x['id'] for x in c.get('/api/fleet',headers=team).json()['customers']}=={uid(m,a),uid(m,b)}
    assert change(c,team,ia,'ACKNOWLEDGE',0).status_code==403
    grant(c,h,uid(m,team),uid(m,a),respond=True,export=False)
    assert change(c,team,ia,'ACKNOWLEDGE',0).status_code==200
    assert change(c,team,ib,'ACKNOWLEDGE',0).status_code==403
    assert c.get('/api/incidents/'+ia+'/pdf',headers=team).status_code==403
    assert c.put('/api/admin/team-access/'+str(uid(m,team)),headers=team,json={'customer_ids':[uid(m,b)],'can_respond':True,'can_export':True}).status_code==403

def test_gateway_per_node_tokens_prevent_cross_customer_spoofing_and_revocation(system):
    import hashlib
    from unittest.mock import patch
    m,c,h=system;a=user(m,'customer','SECURE-A');b=user(m,'customer','SECURE-B')
    with m.db() as db:
        for device,owner,token in [('SECURE-A',uid(m,a),'token-a'),('SECURE-B',uid(m,b),'token-b')]:
            db.execute('INSERT INTO hardware_credentials(device_id,building_id,owner_user_id,token_hash,created_at,updated_at) VALUES(?,?,?,?,?,?)',(device,'SITE-'+device,owner,hashlib.sha256(token.encode()).hexdigest(),time.time(),time.time()))
    payload={'gateway_id':'SCHOOL-A-GW','sensor':{'device_id':'SECURE-A','temperature':24}}
    with patch.object(m,'PRODUCTION_MODE',True),patch.object(m,'GATEWAY_INGEST_KEY','legacy'):
        assert c.post('/api/gateway/ingest',json=payload,headers={'X-Device-Token':'token-a'}).status_code==200
        payload['sensor']['device_id']='SECURE-B'
        assert c.post('/api/gateway/ingest',json=payload,headers={'X-Device-Token':'token-a'}).status_code==401
        payload['sensor']['device_id']='UNREGISTERED'
        assert c.post('/api/gateway/ingest',json=payload,headers={'X-Gateway-Key':'legacy'}).status_code==403
        payload['sensor']['device_id']='SECURE-A'
        assert c.post('/api/admin/hardware/SECURE-A/revoke',headers=h).status_code==200
        assert c.post('/api/gateway/ingest',json=payload,headers={'X-Device-Token':'token-a'}).status_code==401
    assert c.get('/api/history?device_id=SECURE-A',headers=b).status_code==403
