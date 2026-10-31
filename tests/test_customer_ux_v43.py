"""Reading truth, physical raw preservation, and emergency contact boundaries."""
import time
from unittest.mock import patch
import pytest
from test_response_v30 import system, incident
from test_customer_home_v39 import prepared, onboard, login

def node(c, own):
    r=c.get('/api/customer/home',headers=own)
    assert r.status_code==200,r.text
    return next(d for d in r.json()['devices'] if d['device_id']=='NODE-1')

def test_measurement_health_and_calibration_are_distinct(system):
    m,c,h,own,a=prepared(system)
    m.process(m.SensorData(device_id='NODE-1',temperature=25,humidity=0,smoke_raw=1730,flame=False),'DEVICE')
    d=node(c,own);s=d['sensors']['smoke']
    assert d['readings']['smoke']==pytest.approx(1730/4095*100)
    assert s['raw_input']==1730 and s['unit']=='index /100'
    assert s['condition']=='UNKNOWN' and s['calibration']=='NOT_CALIBRATED'
    assert s['calibration_basis']=='NO_VERIFIED_RECORD' and s['interpretation']['hi']
    assert 'not smoke concentration' in s['interpretation']['en']
    assert d['sensors']['flame']['measurement']==0
    assert 'does not establish' in d['sensors']['flame']['interpretation']['en']
    assert d['sensors']['humidity']['measurement']==0
    # A normalized measurement does not imply that a raw sample was supplied.
    m.process(m.SensorData(device_id='NODE-1',smoke=25,temperature_sensor_ok=True),'DEVICE')
    d=node(c,own)
    assert d['sensors']['smoke']['raw_input'] is None
    assert d['sensors']['temperature']['condition']=='REPORTED_OK'
    assert d['sensors']['temperature']['calibration']=='NOT_CALIBRATED'

def test_fault_and_expiry_never_retain_live_measurements(system):
    m,c,h,own,a=prepared(system)
    m.process(m.SensorData(device_id='NODE-1',temperature=25,smoke_raw=1000,smoke_sensor_ok=False),'DEVICE')
    d=node(c,own);s=d['sensors']['smoke']
    assert s['measurement'] is None and s['raw_input'] is None and s['condition']=='FAULT'
    with patch('time.time',return_value=time.time()+16):
        stale=node(c,own)
        assert not stale['telemetry_live'] and stale['status']=='ONLINE'
        assert all(v is None for v in stale['readings'].values())
        assert all(s['condition']=='UNKNOWN' for s in stale['sensors'].values())
        diagnostic=c.get('/api/safety/home',headers=own).json()['diagnostics']
        assert all(v=='UNKNOWN' for d in diagnostic for v in d['components'].values())
    with patch('time.time',return_value=time.time()+31):assert node(c,own)['status']=='OFFLINE'

def contact_record(m,uid):
    with m.db() as db:
        db.execute('INSERT INTO emergency_profiles(customer_id,contact_name,contact_phone,backup_contact,updated_at) VALUES(?,?,?,?,?)',(uid,'School Safety Officer','+919876543210','Front desk',time.time()))

def test_contacts_authorized_for_incident_owner(system):
    m,c,h,own,a=prepared(system);contact_record(m,a['user_id']);key=incident(m,'NODE-1')
    onboard(c,h,'OTHER');other=login(c,'OTHER')
    assert c.get('/api/safety/contact').status_code==401
    assert c.get('/api/safety/contact',headers=h).status_code==400
    assert c.get('/api/safety/contact',headers=other).json()['contact'] is None
    for actor in (own,h):assert c.get('/api/safety/contact?incident_id='+key,headers=actor).json()['contact']['contact_name']=='School Safety Officer'
    assert c.get('/api/safety/contact?incident_id='+key,headers=other).status_code==403

def test_contact_remains_available_after_commercial_expiry(system):
    m,c,h,own,a=prepared(system);contact_record(m,a['user_id']);key=incident(m,'NODE-1')
    with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()-10*86400,a['user_id']))
    assert c.get('/api/safety/contact?incident_id='+key,headers=own).status_code==200
    assert c.get('/api/safety/contact',headers=own).json()['contact']['contact_phone']=='+919876543210'

def test_nested_icons_and_private_path_guard(system):
    m,c,h=system
    assert c.get('/assets/icons-v42/home.svg').status_code==200
    assert c.get('/assets/%2e%2e%2fmain.py').status_code==404
    assert c.get('/api/health').json()['build']==m.BUILD_ID
