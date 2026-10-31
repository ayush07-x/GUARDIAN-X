"""V33 regressions: real defects, tenant isolation, maintenance and safe ingestion."""
import time
from unittest.mock import patch
from test_response_v30 import system,user
from test_customer_v31 import uid,grant

def test_server_clock_and_shared_ingest_auth(system):
    m,c,h=system
    payload={'device_id':'CLOCK-NODE','temperature':25,'timestamp':time.time()+864000}
    with patch.object(m,'SENSOR_INGEST_KEY',''):
        assert c.post('/api/sensor',json=payload).status_code==503
    with patch.object(m,'SENSOR_INGEST_KEY','qa-ingest'):
        assert c.post('/api/sensor',json=payload).status_code==401
        r=c.post('/api/sensor',json=payload,headers={'X-Guardian-Key':'qa-ingest'})
        assert r.status_code==200 and abs(r.json()['timestamp']-time.time())<5
    with patch.object(m,'GATEWAY_INGEST_KEY','qa-gateway'):
        r=c.post('/api/gateway/ingest',json={'gateway_id':'GW-1','sensor':payload},headers={'X-Gateway-Key':'qa-gateway'})
        assert r.status_code==200 and abs(r.json()['processed']['timestamp']-time.time())<5

def test_nonfinite_telemetry_rejected(system):
    m,c,h=system
    for field in ['temperature','humidity','smoke','smoke_raw','flame_raw','timestamp']:
        r=c.post('/api/sensor',json={'device_id':'BAD-NODE',field:'NaN'})
        assert r.status_code==422,field
    assert c.post('/api/sensor',json={'device_id':'BAD-NODE','humidity':200}).status_code==422

def test_hardware_provision_cannot_steal_owner_and_sets_site(system):
    m,c,h=system;owner=user(m,'customer','OWNED-NODE');other=user(m,'customer','OTHER-NODE')
    bid=c.post('/api/admin/buildings',headers=h,json={'name':'Test site'}).json()['building_id']
    body={'device_id':'OWNED-NODE','building_id':bid,'customer_user_id':uid(m,other)}
    assert c.post('/api/admin/hardware/provision',headers=h,json=body).status_code==409
    with m.db() as db:db.execute('UPDATE user_subscriptions SET building_id=? WHERE user_id=?',(bid,uid(m,owner)));db.commit()
    body['customer_user_id']=uid(m,owner)
    r=c.post('/api/admin/hardware/provision',headers=h,json=body);assert r.status_code==200
    with m.db() as db:assert db.execute('SELECT building_id FROM device_registry WHERE device_id=?',('OWNED-NODE',)).fetchone()['building_id']==bid
    with patch.object(m,'SENSOR_INGEST_KEY','shared'):
        assert c.post('/api/sensor',headers={'X-Guardian-Key':'shared'},json={'device_id':'OWNED-NODE'}).status_code==403
    token=r.json()['device_token']
    assert c.post('/api/hardware/ingest',headers={'X-Device-Token':token},json={'device_id':'OWNED-NODE'}).status_code==200
    c.post('/api/admin/hardware/OWNED-NODE/revoke',headers=h)
    assert c.post('/api/hardware/ingest',headers={'X-Device-Token':token},json={'device_id':'OWNED-NODE'}).status_code==401

def test_fault_history_and_unknown_selected_device(system):
    m,c,h=system;m.process(m.SensorData(device_id='FAULT-NODE',temperature_sensor_ok=False))
    d=c.get('/sensor?device_id=FAULT-NODE',headers=h).json()
    assert d['temperature_sensor_ok'] is False and d['event']=='TEMPERATURE SENSOR FAULT'
    d=c.get('/sensor?device_id=UNKNOWN-NODE',headers=h).json()
    assert d['device_id']=='UNKNOWN-NODE' and not d['telemetry_live'] and d['risk_score'] is None

def test_history_owner_cannot_be_cleared_then_reassigned(system):
    m,c,h=system;owner=user(m,'customer','PRIVATE-NODE');m.process(m.SensorData(device_id='PRIVATE-NODE'))
    assert c.put('/api/admin/devices/PRIVATE-NODE/owner',headers=h,json={'user_id':None}).status_code==409
    with m.db() as db:assert db.execute('SELECT owner_user_id FROM device_registry WHERE device_id=?',('PRIVATE-NODE',)).fetchone()['owner_user_id']==uid(m,owner)

def test_maintenance_scope_retry_audit_and_no_alarm_mutation(system):
    m,c,h=system;owner=user(m,'customer','SERVICE-NODE');other=user(m,'customer','PRIVATE');team=user(m,'operator','TEAM')
    path='/api/devices/SERVICE-NODE/maintenance'
    payload={'outcome':'ATTENTION','note':'Inspect loose sensor connector','next_due_at':time.time()+86400,'request_id':'inspection-request-01'}
    assert c.post(path,headers=owner,json=payload).status_code==403
    assert c.get(path,headers=other).status_code==403
    assert c.get(path,headers=team).status_code==200 # V34 global support read access
    first=c.post(path,headers=h,json=payload);assert first.status_code==200
    again=c.post(path,headers=h,json=payload);assert again.json()['duplicate'] and first.json()['id']==again.json()['id']
    assert c.post(path,headers=h,json={**payload,'note':'Different content with same request key'}).status_code==409
    grant(c,h,uid(m,team),uid(m,owner))
    result=c.get(path,headers=team);assert result.status_code==200 and not result.json()['can_manage']
    assert c.post(path,headers=team,json={**payload,'request_id':'team-cannot-write'}).status_code==403
    with m.db() as db:
        assert db.execute("SELECT COUNT(*) FROM audit_log WHERE action='MAINTENANCE_RECORDED'").fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM sensor_history').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]==0
        db.execute('UPDATE device_maintenance SET next_due_at=?',(time.time()-8*86400,));db.commit()
    d=c.get('/api/fleet',headers=owner).json()['customers'][0]
    assert d['service_due_count']==1 and d['devices'][0]['maintenance']['overdue']
    with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()-8*86400,uid(m,owner)));db.commit()
    assert c.get(path,headers=owner).status_code==403
    assert c.get(path,headers=team).status_code==200 # V34 global support read access

def test_maintenance_validation_and_migration(system):
    m,c,h=system;user(m,'customer','VALIDATE-NODE');m.init_db();m.init_db()
    path='/api/devices/VALIDATE-NODE/maintenance'
    valid={'outcome':'PASSED','note':'Connections checked','request_id':'validation-test-001'}
    assert c.post(path,headers=h,json={**valid,'next_due_at':time.time()-1}).status_code==400
    assert c.post(path,headers=h,json={**valid,'note':'     '}).status_code==400
    assert c.post(path,headers=h,json={**valid,'outcome':'SAFE'}).status_code==422
    assert c.get(path,headers=h).headers['cache-control']=='no-store'
    assert c.get('/api/history',headers=h).headers['cache-control']=='no-store'

def test_map_content_extension_and_render(system):
    import fitz
    m,c,h=system;bid=c.post('/api/admin/buildings',headers=h,json={'name':'Map review'}).json()['building_id']
    doc=fitz.open();page=doc.new_page();page.insert_text((60,60),'School test floor plan');pdf=doc.tobytes();doc.close()
    path=f'/api/deployment/buildings/{bid}'
    assert c.post(path+'/upload-map',headers=h,files={'file':('wrong-extension.png',pdf,'image/png')}).status_code==200
    preview=c.get(path+'/map-preview?page=1',headers=h);assert preview.status_code==200 and preview.headers['content-type'].startswith('image/')


def test_concurrent_latest_update_does_not_change_ingest_response(system):
    m,c,h=system
    def another_device_updates(*args,**kwargs):m.LATEST={'device_id':'OTHER-CUSTOMER','telemetry_live':True}
    with patch.object(m,'create_incident',side_effect=another_device_updates):
        result=m.process(m.SensorData(device_id='ORIGINAL-NODE',flame=True))
    assert result['device_id']=='ORIGINAL-NODE' and result['event']=='FLAME SENSOR ALERT'
