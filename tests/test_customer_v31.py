"""V31 tenant isolation, login, fleet, branded reports and voice publication."""
import io,json,time,wave
from pathlib import Path
from unittest.mock import patch
import pytest
from test_response_v30 import system,user,incident,change

def uid(m,h):return m._auth_user(h['Authorization'])['uid']
def grant(c,h,operator,customer,respond=False,export=False):
    return c.put('/api/admin/team-access/'+str(operator),headers=h,json={'customer_ids':[customer],'can_respond':respond,'can_export':export})

def test_team_scope_and_capabilities_cover_all_read_paths(system):
    m,c,admin=system;a=user(m,'customer','SCHOOL-A-01');b=user(m,'customer','SCHOOL-B-01');team=user(m,'operator','STAFF')
    ia=incident(m,'SCHOOL-A-01');ib=incident(m,'SCHOOL-B-01')
    m.process(m.SensorData(device_id='SCHOOL-A-01',temperature=24),'DEVICE');m.process(m.SensorData(device_id='SCHOOL-B-01',temperature=27),'DEVICE')
    assert {x['id'] for x in c.get('/api/fleet',headers=team).json()['customers']}=={uid(m,a),uid(m,b)}
    assert grant(c,admin,uid(m,team),uid(m,a)).status_code==200
    for url in ['/api/incidents','/api/response/overview','/api/devices']:
        d=c.get(url,headers=team);assert d.status_code==200
        assert {x['device_id'] for x in d.json()['items']}=={'SCHOOL-A-01','SCHOOL-B-01'}
    for url in ['/sensor?device_id=SCHOOL-B-01','/api/history?device_id=SCHOOL-B-01','/api/incidents/'+ib,'/api/incidents/'+ib+'/media']:
        assert c.get(url,headers=team).status_code==200,url
    assert c.get('/api/incidents/'+ib+'/pdf',headers=team).status_code==403
    assert c.get('/api/mobile/status',headers=team).json()['data']['device_id'] in {'SCHOOL-A-01','SCHOOL-B-01'}
    assert c.get('/api/system/diagnostics',headers=team).json()['latest_device'] in {'SCHOOL-A-01','SCHOOL-B-01'}
    assert c.get('/api/incidents/'+ia+'/pdf',headers=team).status_code==403
    assert change(c,team,ia,'ACKNOWLEDGE',0).status_code==403
    for url in ['/api/admin/overview','/api/ai/status','/api/deployment/buildings','/api/demo/status']:
        assert c.get(url,headers=team).status_code==403
    assert grant(c,admin,uid(m,team),uid(m,a),True,True).status_code==200
    assert change(c,team,ia,'ACKNOWLEDGE',0).status_code==200
    pdf=c.get('/api/incidents/'+ia+'/pdf',headers=team);assert pdf.status_code==200 and pdf.content.startswith(b'%PDF')
    # Changing assignments is immediate without waiting for token expiry.
    assert c.put('/api/admin/team-access/'+str(uid(m,team)),headers=admin,json={'customer_ids':[]}).status_code==200
    assert c.get('/api/incidents/'+ia,headers=team).status_code==200
    assert c.get('/api/incidents/'+ia+'/pdf',headers=team).status_code==403
    assert change(c,team,ia,'NOTE',1,'Further review').status_code==403

def test_ten_device_fleet_customer_history_and_atomic_assignment(system):
    m,c,h=system;customer=user(m,'customer','EXISTING');other=user(m,'customer','OTHER')
    rows=[{'device_id':f'SCHOOL-A-{i:02d}','name':f'Floor {i}'} for i in range(1,11)]
    assert c.post('/api/admin/fleet/assign',headers=customer,json={'customer_id':uid(m,customer),'devices':rows}).status_code==403
    r=c.post('/api/admin/fleet/assign',headers=h,json={'customer_id':uid(m,customer),'devices':rows});assert r.status_code==200
    for i in range(1,11):m.process(m.SensorData(device_id=f'SCHOOL-A-{i:02d}',temperature=20+i),'DEVICE')
    fleet=c.get('/api/fleet',headers=customer).json()['customers'][0]
    assert fleet['device_count']==11 and fleet['counts']['ONLINE']==10
    for i in range(1,11):
        history=c.get(f'/api/history?device_id=SCHOOL-A-{i:02d}',headers=customer).json()['items'];assert len(history)==1 and history[0]['temperature']==20+i
    assert c.get('/api/history?device_id=SCHOOL-A-01',headers=other).status_code==403
    conflict=c.post('/api/admin/fleet/assign',headers=h,json={'customer_id':uid(m,other),'devices':[{'device_id':'ROLLBACK-NODE'},rows[0]]})
    assert conflict.status_code==409
    with m.db() as db:assert not db.execute("SELECT 1 FROM device_registry WHERE device_id='ROLLBACK-NODE'").fetchone()

def test_bootstrap_cannot_restore_old_password_or_disabled_account(system):
    m,c,h=system
    assert c.post('/api/auth/change-password',headers=h,json={'current_password':'qa-temporary-password-2026','new_password':'new-password-2026-strong'}).status_code==200
    assert c.post('/api/auth/login',json={'identifier':'TESTADMIN','password':'qa-temporary-password-2026'}).status_code==401
    fresh=c.post('/api/auth/login',json={'identifier':'TESTADMIN','password':'new-password-2026-strong'});assert fresh.status_code==200
    with m.db() as db:db.execute("UPDATE users SET active=0 WHERE role='admin'");db.commit()
    assert c.post('/api/auth/login',json={'identifier':'TESTADMIN','password':'qa-temporary-password-2026'}).status_code==401

def test_role_change_and_sign_out_all_revoke_tokens(system):
    m,c,h=system;team=user(m,'operator','TEAM')
    target=uid(m,team)
    assert c.post('/api/admin/users/'+str(target)+'/role',headers=h,json={'role':'customer','active':True}).status_code==200
    assert c.get('/api/auth/me',headers=team).status_code==401
    assert c.post('/api/admin/users/'+str(uid(m,h))+'/role',headers=h,json={'role':'admin','active':False}).status_code==400
    assert c.post('/api/auth/sign-out-all',headers=h).status_code==200
    assert c.get('/api/auth/me',headers=h).status_code==401

def test_report_pagination_logo_evidence_and_untruncated_notes(system,tmp_path):
    from pypdf import PdfReader
    from PIL import Image
    m,c,h=system;customer=user(m,'customer','REPORT-NODE');i=incident(m,'REPORT-NODE','DEMO')
    assert change(c,h,i,'ACKNOWLEDGE',0).status_code==200
    long_note=('Verified all classroom sensors and recorded each inspection result. '*20)+'END_OF_FULL_NOTE'
    assert change(c,h,i,'NOTE',1,long_note).status_code==200
    for n in range(3):
        f=tmp_path/f'photo-{n}.png';Image.new('RGB',(900,500),(20,50+n*40,90)).save(f);m._attach_media_record(i,'REPORT-NODE',time.time(),f,'image/png','DEMO')
    pdf=c.get('/api/incidents/'+i+'/pdf',headers=h);assert pdf.status_code==200
    r=PdfReader(io.BytesIO(pdf.content));text='\n'.join(p.extract_text() for p in r.pages)
    assert len(r.pages)>=3 and 'END_OF_FULL_NOTE' in text
    assert 'Evidence 03' in text and 'SIMULATION' in text and 'REPORT-NODE' in text
    assert all('GUARDIAN-X' in p.extract_text() for p in r.pages)
    out=tmp_path/'rendered-reports';out.mkdir(exist_ok=True)
    (out/'Guardian-X_V31_SAMPLE_Incident_Report.pdf').write_bytes(pdf.content)

def test_voice_atomic_publication_metadata_and_failure_preservation(system):
    m,c,h=system
    result=c.post('/api/admin/buildings',headers=h,json={'name':'QA School','site_type':'school'}).json();bid=result['building_id']
    item=m._load_building(bid);item['config']['exits']=[{'id':'EXIT-A','name':'Main exit'}];m._save_building(bid,item['config'],'DRAFT')
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\0\0'*16000)
    wav=buf.getvalue()
    def convert(data,path):path=path.with_suffix('.wav');path.write_bytes(data);return path
    payload={'voices':['female'],'language':'en','tts_model':'offline-windows-sapi'}
    with patch.object(m,'_windows_offline_tts_wav',return_value=wav),patch.object(m,'_wav_to_mp3',side_effect=convert):
        result=c.post(f'/api/deployment/buildings/{bid}/voice-pack',headers=h,json=payload)
    assert result.status_code==200 and result.json()['complete']
    first=m._load_building(bid)['config']['voice']['active_run']
    assert m._load_building(bid)['config']['voice']['dynamic_tts']==False
    asset=result.json()['profiles']['female']['assets'][0]
    assert asset['duration_seconds']==1 and len(asset['sha256'])==64
    assert c.get(f"/api/deployment/buildings/{bid}/voice-pack/audio/female/{asset['id']}",headers=h).status_code==200
    before=c.get(f'/api/deployment/buildings/{bid}/voice-pack/download',headers=h).content
    with patch.object(m,'_windows_offline_tts_wav',side_effect=RuntimeError('Test synthesis failure')):
        fail=c.post(f'/api/deployment/buildings/{bid}/voice-pack',headers=h,json=payload)
    assert fail.status_code==200 and fail.json()['previous_pack_preserved']
    assert m._load_building(bid)['config']['voice']['active_run']==first
    assert c.get(f'/api/deployment/buildings/{bid}/voice-pack/download',headers=h).content==before
