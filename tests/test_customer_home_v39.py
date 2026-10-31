"""Customer onboarding, physical snapshots and tenant boundaries."""
import time
from unittest.mock import patch
import guardian_customer
from test_response_v30 import system, user
from test_customer_v31 import uid
from test_billing_v38 import plan, activate


def onboard(c, admin, key='SUNRISE', kind='school'):
    r=c.post('/api/admin/users',headers=admin,json={'customer_id':key,'display_name':'Ayush <School>',
        'password':'temporary-password-123','facility':{'name':key+' Facility','site_type':kind}})
    assert r.status_code==200,r.text
    return r.json()


def login(c, key):
    r=c.post('/api/auth/login',json={'identifier':key,'password':'temporary-password-123'})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['token']}


def prepared(system):
    m,c,h=system;account=onboard(c,h);own=login(c,'SUNRISE');site=account['facility']['building_id']
    p=plan(c,h);activate(c,h,account['user_id'],p,site)
    r=c.post('/api/admin/fleet/assign',headers=h,json={'customer_id':account['user_id'],'building_id':site,'devices':[{'device_id':'NODE-1','name':'Science lab'},{'device_id':'NODE-2','name':'Hallway'}]})
    assert r.status_code==200,r.text
    return m,c,h,own,account


def test_onboard_facility_atomic_and_no_automatic_monitoring(system):
    m,c,h=system;a=onboard(c,h,kind='hospital');own=login(c,'SUNRISE')
    home=c.get('/api/customer/home',headers=own)
    assert home.status_code==200 and home.headers['cache-control']=='no-store'
    data=home.json();assert data['customer']['display_name']=='Ayush <School>'
    assert data['facilities']==[{**a['facility'],'monitoring_enabled':False}]
    assert data['devices']==[] and c.get('/api/operations/sites',headers=own).json()['sites']==[]
    assert c.get('/api/fleet',headers=h).json()['customers'][0]['sites'][0]['name']=='SUNRISE Facility'
    assert c.get('/api/billing/overview',headers=own).json()['subscriptions']==[]
    with m.db() as db:before=db.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]
    r=c.post('/api/admin/users',headers=h,json={'customer_id':'INVALID','display_name':'Test','password':'valid-password','facility':{'name':' '}})
    assert r.status_code==400
    with m.db() as db:
        assert not db.execute("SELECT 1 FROM users WHERE customer_login_id='INVALID'").fetchone()
        assert before==db.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]


def test_onboarding_admin_only_and_valid_facility_type(system):
    m,c,h=system;own=user(m);team=user(m,'operator','TEAM')
    for actor in (own,team):
        assert c.get('/api/admin/customer-facilities',headers=actor).status_code==403
        assert c.post('/api/admin/customers/2/facility',headers=actor,json={'name':'Secret'}).status_code==403
        assert c.post('/api/admin/users',headers=actor,json={'customer_id':'BAD','display_name':'Bad','password':'valid-password','facility':{'name':'Bad'}}).status_code==403
    for actor in (h,team):assert c.get('/api/customer/home',headers=actor).status_code==403
    assert c.get('/api/customer/home').status_code==401
    assert c.post('/api/admin/users',headers=h,json={'customer_id':'BAD','display_name':'Bad','password':'valid-password','facility':{'name':'Bad','site_type':'random'}}).status_code==422


def test_customer_cannot_see_other_facilities_nodes_or_graphs(system):
    m,c,h,own,a=prepared(system);b=onboard(c,h,'OTHER','office');other=login(c,'OTHER');p=plan(c,h,name='OTHER PLAN')
    activate(c,h,b['user_id'],p,b['facility']['building_id'])
    c.post('/api/admin/fleet/assign',headers=h,json={'customer_id':b['user_id'],'building_id':b['facility']['building_id'],'devices':[{'device_id':'SECRET-NODE','name':'Private room'}]})
    m.process(m.SensorData(device_id='SECRET-NODE',temperature=37),'DEVICE')
    home=c.get('/api/customer/home?customer_id='+str(b['user_id']),headers=own).json()
    assert [s['name'] for s in home['facilities']]==['SUNRISE Facility']
    assert {d['device_id'] for d in home['devices']}=={'NODE-1','NODE-2'}
    assert c.get('/api/operations/trends?device_ids=SECRET-NODE',headers=own).status_code==403
    assert c.get('/api/operations/customers/'+str(a['user_id']),headers=other).status_code==403


def test_physical_snapshot_keeps_zero_unknown_fault_and_demo_separate(system):
    m,c,h,own,a=prepared(system)
    m.process(m.SensorData(device_id='NODE-1',temperature=24,humidity=0,smoke=0,temperature_sensor_ok=True,smoke_sensor_ok=False,flame_sensor_ok=None),'DEVICE')
    m.process(m.SensorData(device_id='NODE-1',temperature=99,humidity=90,smoke=95),'DEMO')
    d=next(d for d in c.get('/api/customer/home',headers=own).json()['devices'] if d['device_id']=='NODE-1')
    assert d['readings']['temperature']==24 and d['readings']['humidity']==0 and d['readings']['smoke'] is None
    assert d['diagnostics']['smoke_sensor_ok'] is False and d['diagnostics']['flame_sensor_ok'] is None
    assert d['sensor_fault'] is True and d['telemetry_live'] is True
    m.process(m.SensorData(device_id='NODE-2',temperature=50),'DEMO')
    d=next(d for d in c.get('/api/customer/home',headers=own).json()['devices'] if d['device_id']=='NODE-2')
    assert not d['telemetry_live'] and d['readings']['temperature'] is None and d['status']=='NEVER_SEEN'


def test_stale_offline_never_seen_and_expired_access(system):
    m,c,h,own,a=prepared(system)
    m.process(m.SensorData(device_id='NODE-1',temperature=22,temperature_sensor_ok=True),'DEVICE')
    with patch.object(guardian_customer.time,'time',return_value=time.time()+90):
        data=c.get('/api/customer/home',headers=own).json();d=next(d for d in data['devices'] if d['device_id']=='NODE-1')
        assert d['status']=='OFFLINE' and d['readings']['temperature'] is None and d['diagnostics']['temperature_sensor_ok'] is None
    with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()-8*86400,a['user_id']))
    data=c.get('/api/customer/home',headers=own).json()
    assert data['facilities'][0]['name']=='SUNRISE Facility' and not data['facilities'][0]['monitoring_enabled']
    assert len(data['devices'])==2 and all(d['status']=='ACCESS_INACTIVE' and not d['accessible'] and not any(v is not None for v in d['readings'].values()) for d in data['devices'])


def test_existing_facility_link_cannot_cross_customer_in_any_billing_path(system):
    m,c,h=system;a=onboard(c,h,'FIRST');b=onboard(c,h,'SECOND');site=a['facility']['building_id'];p=plan(c,h)
    assert c.post('/api/admin/customers/'+str(a['user_id'])+'/facility',headers=h,json={'building_id':site}).status_code==200
    assert c.post('/api/admin/customers/'+str(b['user_id'])+'/facility',headers=h,json={'building_id':site}).status_code==409
    assert c.post('/api/billing/subscriptions',headers=h,json={'customer_id':b['user_id'],'building_id':site,'plan_id':p['id'],'expected_plan_version':1,'request_id':'wrong-owner-12345678'}).status_code==409
    assert c.put('/api/admin/users/'+str(b['user_id'])+'/subscription',headers=h,json={'package_id':p['id'],'building_id':site}).status_code==409
    d=c.get('/api/admin/customer-facilities',headers=h).json();assert next(s for s in d['sites'] if s['building_id']==site)['customer_ids']==[a['user_id']]


def test_existing_customer_can_link_new_facility_without_rewriting_history(system):
    m,c,h=system;own=user(m);key=uid(m,own)
    before=c.get('/api/billing/overview',headers=own).json()['subscriptions']
    r=c.post('/api/admin/customers/'+str(key)+'/facility',headers=h,json={'name':'Coaching Hub','site_type':'coaching'})
    assert r.status_code==200 and r.json()['monitoring_activated'] is False
    assert c.get('/api/customer/home',headers=own).json()['facilities'][0]['name']=='Coaching Hub'
    assert before==c.get('/api/billing/overview',headers=own).json()['subscriptions']
    m.init_db();m.init_db()
    with m.db() as db:assert db.execute('SELECT COUNT(*) FROM customer_facilities WHERE customer_id=?',(key,)).fetchone()[0]==1


def test_binary_sensor_history_preserves_gaps_and_faults(system):
    m,c,h,own,a=prepared(system)
    m.process(m.SensorData(device_id='NODE-1',flame=True,motion=True,emergency_button=True,flame_sensor_ok=False),'DEVICE')
    data=c.get('/api/operations/trends?device_ids=NODE-1',headers=own).json()['series'][0]['items']
    assert len(data)==1 and data[0]['flame'] is None and data[0]['motion']==1 and data[0]['sos']==1


def test_delete_customer_removes_explicit_links(system):
    m,c,h=system;a=onboard(c,h)
    assert c.delete('/api/admin/users/'+str(a['user_id']),headers=h).status_code==200
    with m.db() as db:assert not db.execute('SELECT 1 FROM customer_facilities WHERE customer_id=?',(a['user_id'],)).fetchone()


def test_team_can_activate_only_admin_linked_new_facility(system):
    m,c,h=system;a=onboard(c,h);team=user(m,'operator','TEAM');p=plan(c,h)
    overview=c.get('/api/billing/overview',headers=team).json()
    account=next(u for u in overview['customers'] if u['id']==a['user_id'])
    assert account['facilities']==[{'building_id':a['facility']['building_id'],'name':'SUNRISE Facility'}]
    result,_=activate(c,team,a['user_id'],p,a['facility']['building_id'])
    assert result['subscription_id']>0
