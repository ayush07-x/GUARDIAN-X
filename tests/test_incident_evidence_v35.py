"""V35 event identity, camera retries, tenant isolation, PDF and push authorization."""
import io,json,time,hashlib,concurrent.futures
from pathlib import Path
from unittest.mock import patch
import pytest
from PIL import Image
from pypdf import PdfReader
from test_response_v30 import system,user,incident

def credential(m,dev):
    token='test-token-for-'+dev
    with m.db() as c:
        row=c.execute('SELECT owner_user_id,building_id FROM device_registry WHERE device_id=?',(dev,)).fetchone()
        c.execute('INSERT INTO hardware_credentials(device_id,building_id,owner_user_id,token_hash,created_at,updated_at) VALUES(?,?,?,?,?,?)',(dev,row['building_id'] or '' if row else '',row['owner_user_id'] if row else None,hashlib.sha256(token.encode()).hexdigest(),time.time(),time.time()))
    return {'X-Device-Token':token}

def event(c,h,event_id='NODE-A-EVENT-1',dev='NODE-A',**kw):
    return c.post('/api/gateway/ingest',headers=h,json={'gateway_id':'SCHOOL-GW1','sensor':{'device_id':dev,'flame':True,'local_emergency':True,'local_event_id':event_id,'camera_expected':True,**kw}})

def jpeg(color='red'):
    b=io.BytesIO();Image.new('RGB',(640,360),color).save(b,'JPEG');return b.getvalue()

def photo(c,h,event_id='NODE-A-EVENT-1',dev='NODE-A',data=None,**kw):
    return c.post('/api/camera/event',headers=h,data={'device_id':dev,'local_event_id':event_id,'capture_id':event_id+'-JPEG1',**kw},files={'file':('evidence.jpg',data or jpeg(),'image/jpeg')})

def test_exact_event_and_idempotent_upload(system):
    m,c,admin=system;h=credential(m,'NODE-A')
    # Camera may win the race; no guessed incident attachment and no emergency from photo alone.
    assert photo(c,h).status_code==404
    created=event(c,h);assert created.status_code==200;id=created.json()['processed']['incident_id']
    assert created.json()['processed']['event']=='FLAME SENSOR ALERT' # local latch is not manual SOS
    assert event(c,h).json()['processed']['incident_id']==id
    r=photo(c,h);assert r.status_code==200 and not r.json()['duplicate']
    assert photo(c,h).json()['media_id']==r.json()['media_id']
    assert photo(c,h,data=jpeg('blue')).status_code==409
    detail=c.get('/api/incidents/'+id,headers=admin).json()
    assert detail['photo_count']==1 and detail['gateway_id']=='SCHOOL-GW1' and detail['evidence_status']=='AVAILABLE'
    assert detail['media'][0]['capture_time_source']=='SERVER_RECEIVED'
    assert 'stored_path' not in detail['media'][0]
    # Explicit IDs cannot silently fall back to another incident.
    assert photo(c,h,incident_id='DOES-NOT-EXIST').status_code==404
    new=event(c,h,'NODE-A-EVENT-2').json()['processed']['incident_id'];assert new!=id
    assert photo(c,h,incident_id=new).status_code==409

def test_concurrent_event_deduplication(system):
    m,c,admin=system
    def make(_):return m.create_incident({'device_id':'NODE-A','local_event_id':'RETRY-SAME-EVENT','timestamp':time.time(),'status':'CRITICAL','data_source':'GATEWAY'})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:ids=list(pool.map(make,range(8)))
    assert len(set(ids))==1

def test_camera_tokens_and_tenant_read_export_isolation(system):
    m,c,admin=system;a=user(m,'customer','NODE-A');b=user(m,'customer','NODE-B');ha=credential(m,'NODE-A');hb=credential(m,'NODE-B')
    id=event(c,ha).json()['processed']['incident_id']
    assert photo(c,hb,dev='NODE-A').status_code==401
    assert photo(c,hb,dev='NODE-B',incident_id=id).status_code==403
    media=photo(c,ha).json()['media_id']
    for suffix in ['', '/media','/media/'+str(media),'/pdf']:
        assert c.get('/api/incidents/'+id+suffix,headers=b).status_code==403
        assert c.get('/api/incidents/'+id+suffix,headers=a).status_code==200
    assert c.get('/api/camera/pending?device_id=NODE-A',headers=hb).status_code==401

def test_retry_after_server_outage_does_not_refresh_live_telemetry(system):
    m,c,admin=system;h=credential(m,'NODE-A');m.process(m.SensorData(device_id='NODE-A',temperature=22),'DEVICE')
    with m.db() as db:before=db.execute('SELECT COUNT(*) FROM sensor_history').fetchone()[0]
    payload={'gateway_id':'GW-A','event_received_at':time.time()-600,'sensor':{'device_id':'NODE-A','local_event_id':'OFFLINE-EVENT','local_emergency':True,'camera_expected':True}}
    first=c.post('/api/gateway/events',headers=h,json=payload);assert first.status_code==200 and first.json()['live_telemetry_updated'] is False
    assert c.post('/api/gateway/events',headers=h,json=payload).json()['incident_id']==first.json()['incident_id']
    assert photo(c,h,'OFFLINE-EVENT',captured_at=time.time()-600).status_code==200
    with m.db() as db:assert db.execute('SELECT COUNT(*) FROM sensor_history').fetchone()[0]==before
    assert c.get('/sensor?device_id=NODE-A',headers=admin).json()['temperature']==22

def test_capture_time_and_invalid_image_rejection(system):
    m,c,admin=system;h=credential(m,'NODE-A');event(c,h)
    for value in ['nan','inf','-1','40',str(time.time()+900)]:assert photo(c,h,captured_at=value).status_code==400
    assert photo(c,h,data=b'not-a-jpeg').status_code==400
    assert photo(c,h,capture_id='../escape').status_code==400
    assert photo(c,h,captured_at=time.time()-2,capture_uptime_ms=15000).status_code==200

def test_context_is_frozen_and_pending_pdf_honest(system):
    m,c,admin=system;a=user(m,'customer','NODE-A');h=credential(m,'NODE-A')
    with m.db() as db:db.execute("UPDATE device_registry SET name='Science laboratory' WHERE device_id='NODE-A'")
    id=event(c,h).json()['processed']['incident_id']
    with m.db() as db:db.execute("UPDATE device_registry SET name='Changed room name' WHERE device_id='NODE-A'")
    detail=c.get('/api/incidents/'+id,headers=a).json();assert detail['context']['device_name']=='Science laboratory'
    assert detail['evidence_status']=='AWAITING_UPLOAD'
    pdf=c.get('/api/incidents/'+id+'/pdf',headers=a);text='\n'.join(x.extract_text() for x in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'Awaiting camera upload' in text and 'Verified Detect Guide' in text and 'Science laboratory' in text
    assert photo(c,h).status_code==200
    pdf=c.get('/api/incidents/'+id+'/pdf',headers=a);reader=PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages)>=2 and 'Evidence 01' in reader.pages[0].extract_text()
    assert len(reader.pages[0].images)>=2 # Original shield plus incident JPEG.

def test_native_push_scope_revocation_retry_and_photo_revision(system):
    m,c,admin=system;a=user(m,'customer','NODE-A');b=user(m,'customer','NODE-B');ha=credential(m,'NODE-A')
    ta={'token':'fcm-token-customer-a-0001','binding':'a'*32};tb={'token':'fcm-token-customer-b-0001','binding':'b'*32}
    assert c.post('/api/mobile/push/register',json=ta).status_code==401
    assert c.post('/api/mobile/push/register',headers=a,json=ta).status_code==200
    assert c.post('/api/mobile/push/register',headers=b,json=tb).status_code==200
    with patch.object(m,'_native_push_ready',return_value=True):
        id=event(c,ha).json()['processed']['incident_id'];photo(c,ha)
        m._queue_native_push(id,True) # Same revision doesn't create duplicate job.
    with m.db() as db:jobs=db.execute('SELECT * FROM mobile_push_jobs').fetchall()
    assert len(jobs)==2 and {r['token'] for r in jobs}=={ta['token']}
    def fail(*_):raise OSError('network unavailable')
    m._dispatch_native_push_once(fail)
    with m.db() as db:
        assert db.execute('SELECT MIN(attempts) FROM mobile_push_jobs').fetchone()[0]==1
        db.execute('UPDATE mobile_push_jobs SET next_attempt=0')
    sent=[];m._dispatch_native_push_once(lambda t,d:sent.append((t,d)))
    assert {d['revision'] for _,d in sent}=={'0','1'}
    with patch.object(m,'_native_push_ready',return_value=True):event(c,ha,'SECOND-EVENT')
    assert c.post('/api/mobile/push/unregister',headers=a,json=ta).status_code==200
    sent=[];m._dispatch_native_push_once(lambda *args:sent.append(args));assert not sent

def test_physical_camera_never_targets_demo_and_shared_key_blocked(system):
    m,c,admin=system;h=credential(m,'NODE-A');id=incident(m,'NODE-A','DEMO')
    assert c.get('/api/camera/pending?device_id=NODE-A',headers=h).json()['capture'] is False
    assert photo(c,h,event_id='',incident_id=id).status_code==403
    with patch.object(m,'SENSOR_INGEST_KEY','pilot-key'):
        assert c.get('/api/camera/pending?device_id=NODE-A',headers={'X-Guardian-Key':'pilot-key'}).status_code==403
        with patch.object(m,'PRODUCTION_MODE',True):assert c.get('/api/camera/pending?device_id=UNASSIGNED',headers={'X-Guardian-Key':'pilot-key'}).status_code==403
