"""Billing terms, calendar expiry, tenant boundaries and idempotent manual renewal."""
import time,uuid
from datetime import datetime,timezone
from unittest.mock import patch
import pytest
import guardian_billing as gb
from test_response_v30 import system,user
from test_customer_v31 import uid


def plan(c,h,months=6,amount='1200.50',name='TERM'):
    r=c.post('/api/billing/plans',headers=h,json={'name':name,'amount':amount,'duration_months':months,'features':['Monitoring','Reports']})
    assert r.status_code==200,r.text
    return r.json()


def activate(c,h,customer,p,site=''):
    body={'customer_id':customer,'building_id':site,'plan_id':p['id'],'expected_plan_version':p['version'],'request_id':str(uuid.uuid4())}
    r=c.post('/api/billing/subscriptions',headers=h,json=body);assert r.status_code==200,r.text
    return r.json(),body


def renewal(p,version=1):return {'plan_id':p['id'],'expected_plan_version':p['version'],'expected_version':version,'request_id':str(uuid.uuid4())}


def new_scope(m,c,h,customer):
    r=c.post('/api/admin/buildings',headers=h,json={'name':'Example facility','site_type':'office'});assert r.status_code==200
    return r.json()['building_id']


def test_admin_and_team_manage_plans_but_customer_cannot(system):
    m,c,h=system;team=user(m,'operator','TEAM');customer=user(m,'customer','CUSTOMER');p=plan(c,team)
    assert p['amount_minor']==120050 and p['duration_months']==6 and p['version']==1
    body={'name':'REVISED','amount':'999.99','duration_months':9,'expected_version':1}
    r=c.put('/api/billing/plans/'+str(p['id']),headers=h,json=body);assert r.json()['version']==2
    assert c.put('/api/billing/plans/'+str(p['id']),headers=team,json=body).status_code==409
    for method,url in [('post','/api/billing/plans'),('put','/api/billing/plans/'+str(p['id']))]:assert getattr(c,method)(url,headers=customer,json=body).status_code==403
    with m.db() as db:assert db.execute("SELECT COUNT(*) FROM audit_log WHERE action='BILLING_PLAN_SAVED'").fetchone()[0]==2


@pytest.mark.parametrize('body',[{'amount':'NaN'},{'amount':'-1'},{'amount':'1.001'},{'amount':'Infinity'},{'duration_months':0},{'duration_months':37},{'duration_months':6.5},{'name':'  '}])
def test_invalid_plan_terms_rejected(system,body):
    m,c,h=system;payload={'name':'Example','amount':'200','duration_months':6}|body
    assert c.post('/api/billing/plans',headers=h,json=payload).status_code in (400,422)


def test_calendar_month_end_and_leap_year():
    stamp=lambda y,m,d:datetime(y,m,d,12,34,tzinfo=timezone.utc).timestamp()
    assert gb.add_months(stamp(2027,1,31),1)==stamp(2027,2,28)
    assert gb.add_months(stamp(2028,1,31),1)==stamp(2028,2,29)
    assert gb.add_months(stamp(2028,2,29),12)==stamp(2029,2,28)
    assert gb.add_months(stamp(2026,10,17),9)==stamp(2027,7,17)


def test_assignment_renewal_snapshot_and_idempotency(system):
    m,c,h=system;customer=user(m,'customer','C');cid=uid(m,customer);site=new_scope(m,c,h,cid);p=plan(c,h)
    a,body=activate(c,h,cid,p,site);key=a['subscription_id'];path='/api/billing/subscriptions/'+str(key)+'/renew'
    assert a['payment_recorded'] is False and abs(a['expires_at']-gb.add_months(a['term_start'],6))<.01
    assert c.post('/api/billing/subscriptions',headers=h,json=body).json()==a
    assert c.post('/api/billing/subscriptions',headers=h,json={**body,'request_id':str(uuid.uuid4())}).status_code==409
    p2=c.put('/api/billing/plans/'+str(p['id']),headers=h,json={'name':'TERM NEW','amount':'1800','duration_months':9,'expected_version':1}).json()
    own=c.get('/api/billing/overview',headers=customer).json();s=next(s for s in own['subscriptions'] if s['id']==key)
    assert s['current_term']['plan_name']=='TERM' and s['current_term']['amount_minor']==120050 and s['expires_at']==a['expires_at']
    rb=renewal(p2);r=c.post(path,headers=h,json=rb);assert r.status_code==200,r.text;renew=r.json()
    assert renew['term_start']==a['expires_at'] and renew['expires_at']==gb.add_months(a['expires_at'],9)
    assert c.post(path,headers=h,json=rb).json()==renew
    assert c.post(path,headers=h,json={**rb,'request_id':str(uuid.uuid4())}).status_code==409
    assert c.post(path,headers=h,json={**rb,'plan_id':999}).status_code==409
    s=next(x for x in c.get('/api/billing/overview',headers=customer).json()['subscriptions'] if x['id']==key)
    assert s['current_term']['amount_minor']==120050 and s['next_terms'][0]['amount_minor']==180000 and len(s['terms'])==2


def test_expired_customer_can_request_but_not_activate_or_read_others(system):
    m,c,h=system;a=user(m,'customer','A',expired=True);b=user(m,'customer','B');team=user(m,'operator','TEAM');aid=uid(m,a)
    own=c.get('/api/billing/overview',headers=a);assert own.status_code==200 and own.headers['cache-control']=='no-store'
    s=own.json()['subscriptions'][0];assert s['state']=='EXPIRED' and s['days_left']==0
    assert c.get('/api/billing/overview?customer_id='+str(uid(m,b)),headers=a).status_code==403
    req=c.post('/api/billing/renewal-requests',headers=a,json={'subscription_id':s['id']});assert req.status_code==200
    assert c.post('/api/billing/renewal-requests',headers=a,json={'subscription_id':s['id']}).json()['id']==req.json()['id']
    assert c.post('/api/billing/renewal-requests',headers=b,json={'subscription_id':s['id']}).status_code==403
    assert c.get('/api/operations/sites',headers=a).json()['devices']==[]
    p=plan(c,team,9,'900');rb=renewal(p)
    assert c.post('/api/billing/subscriptions/'+str(s['id'])+'/renew',headers=a,json=rb).status_code==403
    result=c.post('/api/billing/subscriptions/'+str(s['id'])+'/renew',headers=team,json=rb);assert result.status_code==200
    assert abs(result.json()['term_start']-time.time())<5
    assert len(c.get('/api/billing/overview',headers=team).json()['requests'])==0
    assert c.get('/api/billing/overview',headers=a).json()['subscriptions'][0]['state']=='ACTIVE'


def test_team_scope_archives_and_price_conflict(system):
    m,c,h=system;a=user(m,'customer','A');b=user(m,'customer','B');team=user(m,'operator','TEAM');p=plan(c,h);key=new_scope(m,c,h,uid(m,a))
    body={'customer_id':uid(m,a),'building_id':key,'plan_id':p['id'],'expected_plan_version':1,'request_id':str(uuid.uuid4())}
    assert c.post('/api/billing/subscriptions',headers=team,json=body).status_code==403
    assert c.post('/api/billing/subscriptions',headers=h,json=body).status_code==200
    # A plan edit requires a fresh quote even for an existing subscription.
    changed={'name':p['name'],'amount':'2','duration_months':6,'expected_version':1,'active':False}
    assert c.put('/api/billing/plans/'+str(p['id']),headers=team,json=changed).status_code==200
    assert p['id'] not in {x['id'] for x in c.get('/api/billing/plans',headers=a).json()['items']}
    bid=uid(m,b)
    with m.db() as db:db.execute('UPDATE users SET active=0 WHERE id=?',(bid,))
    data=c.get('/api/billing/overview',headers=team).json();assert uid(m,a) in {x['id'] for x in data['customers']} and len(data['customers'])==1
    assert c.get('/api/billing/overview?customer_id='+str(bid),headers=team).status_code==403


def test_analytics_real_counts_monthly_value_and_future_terms(system):
    m,c,h=system;a=user(m,'customer','A');b=user(m,'customer','B',expired=True);p=plan(c,h,6,'600');key=new_scope(m,c,h,uid(m,a));a1,_=activate(c,h,uid(m,a),p,key)
    p2=plan(c,h,12,'2400','NEXT');assert c.post('/api/billing/subscriptions/'+str(a1['subscription_id'])+'/renew',headers=h,json=renewal(p2)).status_code==200
    d=c.get('/api/billing/overview',headers=h).json()['analytics']
    assert d['customer_count']==2 and d['active_customers']==1 and d['customer_states']['EXPIRED']==1
    assert sum(d['customer_states'].values())==2 and sum(x['count'] for x in d['growth'])==2
    assert d['monthly_plan_value_minor']==10000 and d['value_excluded_legacy_subscriptions']==1
    assert 'Not collected revenue' in d['value_note']


def test_migration_preserves_dates_ids_and_legacy_price_provenance(system):
    m,c,h=system;a=user(m,'customer','A');before=c.get('/api/billing/overview',headers=a).json()['subscriptions'][0]
    m.init_db();m.init_db();after=c.get('/api/billing/overview',headers=a).json()['subscriptions'][0]
    assert after['id']==before['id'] and after['expires_at']==before['expires_at'] and len(after['terms'])==1
    assert after['terms'][0]['source']=='LEGACY_CATALOG' and after['terms'][0]['duration_months'] is None
    with m.db() as db:assert db.execute("SELECT COUNT(*) FROM billing_terms WHERE subscription_id=?",(before['id'],)).fetchone()[0]==1


def test_humidity_not_synthesized_when_missing(system):
    m,c,h=system;a=user(m,'customer','DHT')
    m.process(m.SensorData(device_id='DHT',temperature=26),'DEVICE')
    data=c.get('/api/operations/trends?device_ids=DHT',headers=a).json();assert data['series'][0]['items'][0]['humidity'] is None
    assert c.get('/sensor?device_id=DHT',headers=a).json()['humidity'] is None
    m.process(m.SensorData(device_id='DHT',temperature=26,humidity=0),'DEVICE')
    assert c.get('/api/operations/trends?device_ids=DHT',headers=a).json()['series'][0]['items'][0]['humidity']==0
    m.process(m.SensorData(device_id='DHT',temperature=26,humidity=65),'DEVICE')
    assert c.get('/api/operations/trends?device_ids=DHT',headers=a).json()['series'][0]['items'][0]['humidity']==65


def test_all_billing_reads_require_auth(system):
    m,c,h=system
    for url in ('/api/billing/plans','/api/billing/overview'):assert c.get(url).status_code==401
    assert c.get('/assets/billing-v38.css').status_code==200 and c.get('/assets/billing-v38.js').status_code==200


def test_raw_legacy_schema_migrates_without_repricing_or_date_changes():
    import sqlite3
    c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
    c.executescript('''CREATE TABLE subscription_packages(id INTEGER PRIMARY KEY,name TEXT,price_yearly REAL,description TEXT,features_json TEXT,active INTEGER,updated_at REAL);
    CREATE TABLE user_subscriptions(id INTEGER PRIMARY KEY,user_id INTEGER,package_id INTEGER,building_id TEXT,status TEXT,started_at REAL,expires_at REAL,updated_at REAL);
    INSERT INTO subscription_packages VALUES(20,'OLD PAID',4399,'','[]',1,100),(21,'OLD PILOT',0,'','[]',1,100);
    INSERT INTO user_subscriptions VALUES(81,9,20,'SITE','ACTIVE',100,100000,100);''')
    gb.migrate(c);gb.migrate(c)
    assert c.execute('SELECT amount_minor,duration_months FROM subscription_packages WHERE id=20').fetchone()[:]==(439900,12)
    assert c.execute('SELECT duration_months FROM subscription_packages WHERE id=21').fetchone()[0] is None
    assert c.execute('SELECT id,started_at,expires_at FROM user_subscriptions').fetchone()[:]==(81,100,100000)
    assert c.execute('SELECT source,amount_minor FROM billing_terms').fetchone()[:]==('LEGACY_CATALOG',439900)
    assert c.execute('SELECT COUNT(*) FROM billing_terms').fetchone()[0]==1


def test_legacy_assignment_respects_free_fixed_term_and_current_snapshot(system):
    m,c,h=system;a=user(m,'customer','FREE');p=plan(c,h,6,'0','FREE TERM');site=new_scope(m,c,h,uid(m,a))
    result=c.put('/api/admin/users/'+str(uid(m,a))+'/subscription',headers=h,json={'package_id':p['id'],'building_id':site})
    assert result.status_code==200 and result.json()['duration_months']==6 and result.json()['expires_at']>time.time()
    own=c.get('/api/customer/overview',headers=a).json();s=next(x for x in own['subscriptions'] if x['building_id']==site)
    assert s['duration_months']==6 and s['package_name']=='FREE TERM'
    edit={'name':'UPDATED FREE','amount':'400','duration_months':9,'expected_version':1}
    assert c.put('/api/billing/plans/'+str(p['id']),headers=h,json=edit).status_code==200
    current=next(x for x in c.get('/api/customer/overview',headers=a).json()['subscriptions'] if x['building_id']==site)
    assert current['package_name']=='FREE TERM' and current['price_yearly']==0 and current['duration_months']==6
    assert c.post('/api/billing/subscriptions/'+str(s['id'])+'/renew',headers=h,json=renewal(p)).status_code==409
