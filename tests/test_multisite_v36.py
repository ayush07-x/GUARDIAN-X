"""Facility classification, queue pagination and customer boundaries."""
import time
from test_response_v30 import system,user
from test_customer_v31 import uid

def site(m,c,h,a,device,kind,name):
    r=c.post('/api/admin/buildings',headers=h,json={'name':name,'site_type':kind});assert r.status_code==200
    key=r.json()['building_id']
    with m.db() as db:
        db.execute('UPDATE device_registry SET building_id=? WHERE device_id=?',(key,device))
        db.execute("INSERT INTO user_subscriptions(user_id,package_id,building_id,status,started_at,expires_at,updated_at) VALUES(?,1,?,'ACTIVE',?,?,?)",(uid(m,a),key,time.time(),time.time()+86400,time.time()))
    return key

def test_sectors_and_customer_isolation(system):
    m,c,h=system;a=user(m,'customer','HOSP-A');b=user(m,'customer','OFF-B');team=user(m,'operator','STAFF')
    site(m,c,h,a,'HOSP-A','hospital','Care West');site(m,c,h,b,'OFF-B','office','Meridian')
    for header in (h,team):
        d=c.get('/api/operations/overview',headers=header).json();assert d['totals']['sites']==2 and len(d['sectors'])==len(m.SITE_TYPES)
        d=c.get('/api/operations/overview?site_type=hospital',headers=header).json();assert d['totals']['devices']==1 and d['customers'][0]['id']==uid(m,a)
        assert c.get('/api/operations/overview?q=Care%20West',headers=header).json()['total']==1
    own=c.get('/api/operations/overview',headers=a).json();assert next(x for x in own['sectors'] if x['key']=='office')['devices']==0
    other=c.get('/api/operations/overview?site_type=office',headers=a).json();assert other['totals']['devices']==0 and not other['attention']
    assert c.get('/api/operations/customers/'+str(uid(m,b)),headers=a).status_code==403

def test_mixed_facility_customer_keeps_ownership(system):
    m,c,h=system;a=user(m,'customer','MIX-H');cid=uid(m,a)
    with m.db() as db:db.execute('INSERT INTO device_registry(device_id,name,owner_user_id,updated_at) VALUES(?,?,?,?)',('MIX-C','Coaching node',cid,time.time()))
    site(m,c,h,a,'MIX-H','hospital','Care Centre');site(m,c,h,a,'MIX-C','coaching','Study Centre')
    d=c.get('/api/operations/overview?site_type=coaching',headers=a).json();assert d['totals']['devices']==1 and d['totals']['sites']==1
    assert [x['device_id'] for x in d['attention']]==['MIX-C'] and d['customers'][0]['device_count']==1
    assert len(c.get('/api/operations/customers/'+str(cid),headers=a).json()['devices'])==2

def test_reasons_distinguish_missing_diagnostics_and_incidents(system):
    m,c,h=system;a=user(m,'customer','REVIEW-A')
    d=c.get('/api/operations/overview',headers=a).json()['attention'][0];assert d['reason']=='Awaiting first reading' and d['severity']=='SETUP' and d['next_action']
    m.process(m.SensorData(device_id='REVIEW-A',temperature=23,smoke_sensor_ok=False),'DEVICE')
    d=c.get('/api/operations/overview?attention_filter=fault',headers=a).json();assert d['attention_total']==1 and d['attention'][0]['reason']=='Sensor fault'
    m.process(m.SensorData(device_id='REVIEW-A',temperature=80,flame=True),'DEVICE')
    d=c.get('/api/operations/overview',headers=a).json();assert d['action_counts']['urgent']==1 and d['attention'][0]['action_kind']=='response'
    with m.db() as db:db.execute('UPDATE sensor_history SET timestamp=? WHERE device_id=?',(time.time()-120,'REVIEW-A'))
    d=c.get('/api/operations/overview',headers=a).json();assert not d['action_counts']['urgent'] and d['attention'][0]['reason']=='No fresh readings'
    assert 'does not prove sensor failure' in d['attention'][0]['explanation']
    assert c.get('/api/response/overview',headers=a).json()['counts']['open']>=1

def test_all_action_pages_reachable_and_clamped(system):
    m,c,h=system;a=user(m,'customer','PAGE-00');cid=uid(m,a)
    with m.db() as db:db.executemany('INSERT INTO device_registry(device_id,name,owner_user_id,updated_at) VALUES(?,?,?,?)',[(f'PAGE-{n:02d}',f'Node {n}',cid,time.time()) for n in range(1,15)])
    seen=[]
    for offset in (0,6,12):
        d=c.get(f'/api/operations/overview?attention_offset={offset}',headers=a).json();assert d['attention_total']==15
        seen.extend(x['device_id'] for x in d['attention'])
    assert len(seen)==len(set(seen))==15
    d=c.get('/api/operations/overview?attention_offset=1000',headers=a).json();assert d['attention_offset']==12 and len(d['attention'])==3
    d=c.get('/api/operations/overview?attention_filter=fault',headers=a).json();assert d['attention_total']==0 and d['totals']['attention']==15

def test_type_validation_neutral_defaults_and_legacy_aliases(system):
    m,c,h=system
    for value in ('school','office','hospital','coaching','other','institution','commercial','home'):
        d=c.post('/api/admin/buildings',headers=h,json={'name':'Example '+value,'site_type':value});assert d.status_code==200 and d.json()['config']['building']['site_type'] in m.SITE_TYPES
    assert c.post('/api/admin/buildings',headers=h,json={'name':'Generic'}).json()['config']['building']['site_type']=='other'
    assert c.post('/api/deployment/buildings',headers=h,data={'name':'Generic'}).json()['config']['building']['site_type']=='other'
    for path in ('/api/operations/overview?site_type=bad','/api/operations/overview?attention_filter=bad'):assert c.get(path,headers=h).status_code==400
    assert c.post('/api/admin/buildings',headers=h,json={'name':'Typo','site_type':'hopsital'}).status_code==400
    assert c.post('/api/deployment/buildings',headers=h,data={'name':'Typo','site_type':'bad'}).status_code==400
    assert c.get('/api/operations/overview?site_type=hospital').status_code==401

def test_reclassify_is_admin_only_versioned_and_audited(system):
    m,c,h=system;a=user(m,'customer','CHANGE');team=user(m,'operator','STAFF');key=site(m,c,h,a,'CHANGE','school','Existing facility')
    path=f'/api/admin/buildings/{key}/type';body={'site_type':'hospital','expected_version':1}
    for header in (a,team):assert c.patch(path,headers=header,json=body).status_code==403
    assert c.patch(path,headers=h,json=body).json()['version']==2
    assert c.patch(path,headers=h,json=body).status_code==409
    assert c.get('/api/deployment/buildings/'+key,headers=h).json()['config']['building']['site_type']=='hospital'
    assert c.get('/api/operations/overview?site_type=hospital',headers=a).json()['totals']['devices']==1
    with m.db() as db:
        assert db.execute('SELECT owner_user_id FROM device_registry WHERE device_id=?',('CHANGE',)).fetchone()[0]==uid(m,a)
        assert db.execute("SELECT COUNT(*) FROM audit_log WHERE action='FACILITY_TYPE_CHANGED'").fetchone()[0]==1

def test_unknown_old_type_grouped_without_rewriting_data(system):
    m,c,h=system;a=user(m,'customer','LEGACY');key=site(m,c,h,a,'LEGACY','school','Legacy site')
    with m.db() as db:db.execute('UPDATE buildings SET site_type=? WHERE building_id=?',('warehouse-old',key))
    assert c.get('/api/operations/overview?site_type=other',headers=a).json()['totals']['devices']==1
    m.init_db()
    with m.db() as db:assert db.execute('SELECT site_type FROM buildings WHERE building_id=?',(key,)).fetchone()[0]=='warehouse-old'
