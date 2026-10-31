"""Focused V30 regression suite. Run: python -m pytest tests/test_response_v30.py -q"""
import importlib.util
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

@pytest.fixture()
def system(tmp_path):
    root=Path(__file__).resolve().parents[1]
    env={'GUARDIAN_DB':str(tmp_path/'qa.db'),'GUARDIAN_DEPLOYMENT_ROOT':str(tmp_path/'maps'),
         'GUARDIAN_INCIDENT_MEDIA_ROOT':str(tmp_path/'media'),'GUARDIAN_AI_PROVIDER':'local',
         'GUARDIAN_BOOTSTRAP_USERNAME':'TESTADMIN','GUARDIAN_BOOTSTRAP_EMAIL':'qa@example.invalid',
         'GUARDIAN_BOOTSTRAP_PASSWORD':'qa-temporary-password-2026','GUARDIAN_VAPID_PRIVATE_KEY':'',
         'GEMINI_API_KEY':'','GUARDIAN_OPENAI_API_KEY':''}
    with patch.dict(os.environ,env):
        name='guardian_v30_test'
        spec=importlib.util.spec_from_file_location(name,root/'main.py');m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m)
        client=TestClient(m.app)
        r=client.post('/api/auth/login',json={'identifier':'TESTADMIN','password':env['GUARDIAN_BOOTSTRAP_PASSWORD']})
        assert r.status_code==200
        admin={'Authorization':'Bearer '+r.json()['token']}
        yield m,client,admin
        client.close()

def incident(m,device='NODE-A',source='DEVICE',timestamp=None):
    return m.create_incident({'device_id':device,'timestamp':timestamp or time.time(),'status':'CRITICAL','risk_score':88,
        'event':'FIRE SENSOR ALERT','action':'REVIEW','data_source':source},force=True)

def user(m,role='customer',device='NODE-A',expired=False):
    with m.db() as c:
        salt='aa';cur=c.execute("INSERT INTO users(email,display_name,password_hash,password_salt,role,created_at) VALUES(?,?,?,?,?,?)",(role+'-'+str(time.time_ns())+'@example.invalid',role,'none',salt,role,time.time()));uid=cur.lastrowid
        c.execute("INSERT OR REPLACE INTO device_registry(device_id,name,owner_user_id,updated_at) VALUES(?,?,?,?)",(device,device,uid,time.time()))
        c.execute("INSERT INTO user_subscriptions(user_id,package_id,building_id,status,started_at,expires_at,updated_at) VALUES(?,1,'','ACTIVE',?,?,?)",(uid,time.time()-10,time.time()-8*86400 if expired else time.time()+86400,time.time()));c.commit()
    return {'Authorization':'Bearer '+m._issue_token(uid,'test@example.invalid',role)}

def change(c,h,i,action,version,note='',confirm=False):
    return c.post('/api/response/incidents/'+i,headers=h,json={'action':action,'expected_version':version,'note':note,'confirm_reviewed':confirm})

def test_lifecycle_timeline_and_optimistic_conflicts(system):
    m,c,h=system;i=incident(m)
    assert change(c,h,i,'RESPOND',0).status_code==409
    assert change(c,h,i,'ACKNOWLEDGE',0).status_code==200
    assert change(c,h,i,'NOTE',0,'Stale edit').status_code==409
    assert change(c,h,i,'RESPOND',1).status_code==200
    assert change(c,h,i,'RESOLVE',2,'Inspected in person',False).status_code==400
    assert change(c,h,i,'RESOLVE',2,'On-site review completed; issue recorded.',True).status_code==200
    assert change(c,h,i,'REOPEN',3,'Further inspection required.').status_code==200
    detail=c.get('/api/incidents/'+i,headers=h).json()
    assert detail['response_state']=='OPEN' and detail['acknowledged']==0
    assert [x['action'] for x in detail['timeline']]==['ACKNOWLEDGE','RESPOND','RESOLVE','REOPEN']
    assert detail['status']=='CRITICAL' # response closure never rewrites original hazard
    assert len({x['version'] for x in detail['timeline']})==4

def test_fresh_critical_blocks_closure(system):
    m,c,h=system
    m.process(m.SensorData(device_id='NODE-A',temperature=80,smoke=90,flame=True),'DEVICE')
    i=c.get('/api/response/overview',headers=h).json()['items'][0]['incident_id']
    assert change(c,h,i,'ACKNOWLEDGE',0).status_code==200
    assert change(c,h,i,'RESOLVE',1,'Physical inspection completed.',True).status_code==409
    m.process(m.SensorData(device_id='NODE-A',temperature=23,smoke=0,flame=False),'DEVICE')
    assert change(c,h,i,'RESOLVE',1,'Physical inspection completed.',True).status_code==200

def test_closure_checks_physical_transport_changes_and_legacy_source(system):
    m,c,h=system
    for source in ['DEVICE','UNKNOWN']:
        device='TRANSPORT-'+source;i=incident(m,device,source)
        assert change(c,h,i,'ACKNOWLEDGE',0).status_code==200
        m.process(m.SensorData(device_id=device,temperature=80,flame=True),'GATEWAY')
        # A later simulated normal reading must not override physical critical telemetry.
        m.process(m.SensorData(device_id=device,temperature=23,flame=False),'DEMO')
        assert change(c,h,i,'RESOLVE',1,'Physical inspection completed.',True).status_code==409

def test_legacy_database_upgrade_preserves_records(system,tmp_path):
    import sqlite3
    m,c,h=system;legacy=tmp_path/'legacy.db'
    with sqlite3.connect(legacy) as old:
        old.execute('CREATE TABLE incidents (id INTEGER PRIMARY KEY,incident_id TEXT,timestamp REAL,device_id TEXT,status TEXT,risk_score REAL,event TEXT,action TEXT,report TEXT,escalation_level INTEGER DEFAULT 0,acknowledged INTEGER DEFAULT 0)')
        old.execute("INSERT INTO incidents VALUES(1,'LEGACY-ACK',100,'OLD-NODE','CRITICAL',90,'Historical fire','REVIEW','{}',0,1)")
        old.execute('CREATE TABLE sensor_history (id INTEGER PRIMARY KEY,device_id TEXT,timestamp REAL,temperature REAL,humidity REAL,smoke REAL,flame INTEGER,motion INTEGER,sos INTEGER,risk_score REAL,predictive_risk REAL,status TEXT,event TEXT,action TEXT,explanation TEXT)')
        old.execute("INSERT INTO sensor_history VALUES(1,'OLD-NODE',100,40,30,90,1,0,0,90,90,'CRITICAL','Historical fire','REVIEW','Keep original evidence')")
    with patch.object(m,'DB_PATH',str(legacy)):
        m.init_db();m.init_db()
        with m.db() as upgraded:
            record=upgraded.execute('SELECT * FROM incidents').fetchone()
            assert record['response_state']=='ACKNOWLEDGED' and record['response_version']==0
            assert record['data_source']=='UNKNOWN' and record['status']=='CRITICAL' and record['report']=='{}'
            reading=upgraded.execute('SELECT * FROM sensor_history').fetchone()
            assert reading['explanation']=='Keep original evidence' and reading['data_source']=='UNKNOWN'

def test_customer_scope_and_staff_permissions(system):
    m,c,h=system;own=incident(m);other=incident(m,'NODE-B');customer=user(m)
    d=c.get('/api/response/overview',headers=customer).json();assert {x['incident_id'] for x in d['items']}=={own}
    assert c.get('/api/incidents/'+other,headers=customer).status_code==403
    assert change(c,customer,other,'ACKNOWLEDGE',0).status_code==403
    assert change(c,customer,own,'ACKNOWLEDGE',0).status_code==200
    assert change(c,customer,own,'RESOLVE',1,'Some customer review completed.',True).status_code==403
    assert change(c,customer,own,'NOTE',1,'I have seen the alert.').status_code==200

def test_expired_subscription_keeps_essential_response(system):
    m,c,h=system;i=incident(m);customer=user(m,expired=True)
    assert c.get('/api/response/overview',headers=customer).json()['items'][0]['incident_id']==i
    assert change(c,customer,i,'ACKNOWLEDGE',0).status_code==200

def test_latest_risk_not_historical_max_and_mixed_devices(system):
    m,c,h=system
    m.process(m.SensorData(device_id='NODE-A',temperature=80,smoke=90,flame=True),'DEVICE')
    latest=m.process(m.SensorData(device_id='NODE-A',temperature=23,smoke=0,flame=False),'DEVICE')
    m.record_heartbeat('NODE-B','GW',1,-50,time.time()-100)
    with m.db() as db:
        db.execute("INSERT INTO device_registry(device_id,name,updated_at) VALUES('NODE-C','Never connected',?)",(time.time(),));db.commit()
    items={d['device_id']:d for d in c.get('/api/devices',headers=h).json()['items']}
    assert set(items)=={'NODE-A','NODE-B','NODE-C'}
    assert items['NODE-A']['risk_score']==latest['risk_score']
    assert items['NODE-B']['status']=='OFFLINE' and items['NODE-B']['risk_score'] is None
    assert items['NODE-C']['status']=='NEVER_SEEN'
    with m.db() as db:db.execute("UPDATE sensor_history SET timestamp=? WHERE device_id='NODE-A'",(time.time()-100,));db.commit()
    assert next(d for d in c.get('/api/devices',headers=h).json()['items'] if d['device_id']=='NODE-A')['risk_score'] is None

def test_mobile_operator_and_customer_choose_correct_device(system):
    m,c,h=system;customer=user(m);operator=user(m,'operator','STAFF-NODE')
    m.process(m.SensorData(device_id='NODE-A',temperature=25),'DEVICE')
    m.process(m.SensorData(device_id='NODE-B',temperature=28),'DEVICE')
    assert c.get('/api/mobile/status',headers=customer).json()['data']['device_id']=='NODE-A'
    assert c.get('/api/mobile/status',headers=operator).json()['data']['device_id']=='NODE-A' # V34 support sees active customer fleets

def test_demo_source_overdue_and_legacy_idempotence(system):
    m,c,h=system;demo=incident(m,'DEMO-1','DEMO',time.time()-180);physical=incident(m)
    d=c.get('/api/response/overview?source=demo',headers=h).json();assert d['total']==1 and d['counts']['overdue']==1
    assert d['items'][0]['data_source']=='DEMO'
    assert c.post('/api/incidents/'+demo+'/acknowledge',headers=h).status_code==200
    assert c.post('/api/incidents/'+demo+'/acknowledge',headers=h).json()['changed']==False
    assert len(c.get('/api/incidents/'+demo,headers=h).json()['timeline'])==1
    assert c.get('/api/response/overview?source=physical',headers=h).json()['items'][0]['incident_id']==physical

def test_validation_auth_assets_and_idempotent_migration(system):
    m,c,h=system;m.init_db();m.init_db()
    assert c.get('/api/response/overview').status_code==401
    assert c.get('/api/response/overview?view=bad',headers=h).status_code==400
    i=incident(m)
    assert c.post('/api/response/incidents/'+i,headers=h,json={'action':'NOTE','note':'x'}).status_code==422
    assert change(c,h,i,'NOTE',0,'x'*1501).status_code==422
    assert change(c,h,i,'NOTE',0,'   ').status_code==400
    assert change(c,h,i,'DELETE',0).status_code==400
    overview=c.get('/api/response/overview',headers=h)
    assert overview.headers['cache-control']=='no-store'
    assert overview.json()['items'][0]['photo_count']==0
    for path in ['/assets/response-center.css','/assets/response-center.js','/service-worker.js']:
        assert c.get(path).status_code==200
    for name in ['START_WEBSITE.bat','RUN_LOCAL_SERVER.bat']:
        assert m.BUILD_ID in (Path(m.__file__).parent/name).read_text()
