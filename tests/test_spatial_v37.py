"""V37 scope, map provenance and physical history regression tests."""
import json,time
from unittest.mock import patch
from fastapi.responses import Response
from test_response_v30 import system,user
from test_customer_v31 import uid
from test_multisite_v36 import site


def configure(m,key,config,status='DRAFT'):
    with m.db() as db:db.execute('UPDATE buildings SET config_json=?,status=? WHERE building_id=?',(json.dumps(config),status,key))


def test_catalog_scope_and_expiration(system):
    m,c,h=system;a=user(m,'customer','A');b=user(m,'customer','B');team=user(m,'operator','STAFF')
    sa=site(m,c,h,a,'A','hospital','Care');sb=site(m,c,h,b,'B','office','Offices')
    r=c.get('/api/operations/sites',headers=a);assert r.status_code==200 and r.headers['cache-control']=='no-store'
    assert [s['building_id'] for s in r.json()['sites']]==[sa]
    assert {d['device_id'] for d in r.json()['devices']}=={'A'}
    for header in (team,h):assert {s['building_id'] for s in c.get('/api/operations/sites',headers=header).json()['sites']}=={sa,sb}
    for suffix in ('map','image'):assert c.get(f'/api/operations/sites/{sb}/{suffix}',headers=a).status_code==403
    with m.db() as db:db.execute('UPDATE user_subscriptions SET expires_at=? WHERE user_id=?',(time.time()-8*86400,uid(m,a)))
    assert c.get('/api/operations/sites',headers=a).json()['sites']==[]
    assert c.get(f'/api/operations/sites/{sa}/map',headers=a).status_code==403
    assert c.get('/api/operations/trends?device_ids=A',headers=a).status_code==403


def test_owned_nodes_positions_and_connections(system):
    m,c,h=system;a=user(m,'customer','A');b=user(m,'customer','B');sa=site(m,c,h,a,'A','school','School')
    with m.db() as db:
        db.execute('UPDATE device_registry SET building_id=? WHERE device_id=?',(sa,'B'))
        db.executemany('INSERT INTO device_registry(device_id,name,owner_user_id,building_id,updated_at) VALUES(?,?,?,?,?)',[(x,x,uid(m,a),sa,time.time()) for x in ('UNPLACED','UPSTAIRS')])
    pos=lambda x,y,p=1:{'x':x,'y':y,'page':p}
    configure(m,sa,{'map':{'pages':2},'wifi_password':'SECRET','devices':[{'device_id':'A','position':pos(.2,.3),'private_key':'SECRET'},{'device_id':'B','position':pos(.8,.8)},{'device_id':'UNPLACED','position':pos(1.5,.3)},{'device_id':'UPSTAIRS','position':pos(.3,.3,2)}],'rooms':[{'id':'R1','name':'Lab','position':pos(.2,.3)},{'id':'R2','name':'Office','position':pos(.6,.3,2)},{'id':'BAD','position':pos(float('nan'),.2)}],'exits':[{'id':'E','name':'Exit','position':pos(.1,.9)}],'connections':[{'from':'R1','to':'E'},{'from':'R1','to':'R2'},{'from':'BAD','to':'E'}]})
    r=c.get(f'/api/operations/sites/{sa}/map',headers=a);assert r.status_code==200;d=r.json()
    assert [n['device_id'] for n in d['nodes']]==['A'] and [n['device_id'] for n in d['unplaced_devices']]==['UNPLACED']
    assert d['nodes'][0]['position']==pos(.2,.3) and len(d['connections'])==1 and d['omitted_connections']==2
    assert 'SECRET' not in r.text and 'private_key' not in r.text and d['plan_state']=='DRAFT'
    assert 'not live evacuation clearance' in d['route_notice']
    assert [n['device_id'] for n in c.get(f'/api/operations/sites/{sa}/map?page=2',headers=a).json()['nodes']]==['UPSTAIRS']
    assert c.get(f'/api/operations/sites/{sa}/map?page=3',headers=a).status_code==400


def test_duplicate_routes_and_review_state(system):
    m,c,h=system;a=user(m,'customer','A');key=site(m,c,h,a,'A','office','Office')
    cfg={'map':{'pages':1},'rooms':[{'id':'DUP','position':{'x':.1,'y':.1}},{'id':'DUP','position':{'x':.8,'y':.8}},{'id':'E','position':{'x':.2,'y':.2}}],'connections':[{'from':'DUP','to':'E'}],'deployment':{'human_verified_routes':True}}
    configure(m,key,cfg);d=c.get(f'/api/operations/sites/{key}/map',headers=a).json()
    assert d['connections']==[] and d['omitted_connections']==1 and d['plan_state']=='DRAFT'
    configure(m,key,cfg,'PUBLISHED');assert c.get(f'/api/operations/sites/{key}/map',headers=a).json()['plan_state']=='PUBLISHED_REVIEWED'
    cfg['deployment']['human_verified_routes']=False;configure(m,key,cfg,'PUBLISHED')
    assert c.get(f'/api/operations/sites/{key}/map',headers=a).json()['plan_state']=='DRAFT'


def test_image_scope_before_rendering(system):
    m,c,h=system;a=user(m,'customer','A');b=user(m,'customer','B');key=site(m,c,h,a,'A','coaching','Centre')
    with patch.object(m,'map_preview',return_value=Response(b'private image',media_type='image/png')) as render:
        assert c.get(f'/api/operations/sites/{key}/image',headers=b).status_code==403;render.assert_not_called()
        assert c.get(f'/api/operations/sites/{key}/image?page=5',headers=a).status_code==400;render.assert_not_called()
        r=c.get(f'/api/operations/sites/{key}/image',headers=a);assert r.content==b'private image' and r.headers['cache-control']=='no-store'
        render.assert_called_once_with(key,1)


def samples(m,rows):
    with m.db() as db:db.executemany('INSERT INTO sensor_history(device_id,timestamp,temperature,smoke,risk_score,data_source,temperature_sensor_ok,smoke_sensor_ok) VALUES(?,?,?,?,?,?,?,?)',rows)


def test_trends_peaks_gaps_physical_sources(system):
    m,c,h=system;a=user(m,'customer','A');now=time.time()
    samples(m,[('A',now-45,24,10,10,'DEVICE',1,1),('A',now-44,70,20,50,'GATEWAY',1,1),('A',now-43,26,12,20,'DEVICE',1,1),('A',now-42,999,999,100,'DEMO',1,1),('A',now+100,999,999,100,'DEVICE',1,1),('A',now-2,100,100,20,'DEVICE',0,0)])
    d=c.get('/api/operations/trends?device_ids=A&minutes=15&points=30',headers=a).json();s=d['series'][0]
    assert d['source']=='PHYSICAL_ONLY' and d['aggregation']=='PEAK_PER_INTERVAL'
    assert s['fresh'] and len(s['items'])==2 and sum(p['samples'] for p in s['items'])==4
    assert s['items'][0]['temperature']==70 and s['items'][0]['temperature_min']==24
    assert s['items'][1]['temperature'] is None and s['items'][1]['smoke'] is None
    assert s['items'][0]['bucket']<s['items'][1]['bucket']
    empty=c.get('/api/operations/trends?device_ids=EMPTY',headers=h).json()['series'][0]
    assert empty['items']==[] and empty['fresh'] is False and empty['last_received_at'] is None


def test_trend_comparison_atomic_and_bounded(system):
    m,c,h=system;a=user(m,'customer','A');user(m,'customer','B');team=user(m,'operator','STAFF')
    assert c.get('/api/operations/trends?device_ids=A,B',headers=a).status_code==403
    assert len(c.get('/api/operations/trends?device_ids=A,B',headers=team).json()['series'])==2
    for query in ('device_ids=A,B,C','device_ids=','device_ids=A&minutes=5','device_ids=A&points=10000'):assert c.get('/api/operations/trends?'+query,headers=h).status_code==400
    now=time.time();samples(m,[('A',now-i*.4-1,20+i%15,20,10,'DEVICE',1,1) for i in range(2500)])
    d=c.get('/api/operations/trends?device_ids=A,A&minutes=15&points=180',headers=a).json()
    assert len(d['series'])==1 and len(d['series'][0]['items'])<=180 and max(p['temperature'] for p in d['series'][0]['items'])==34


def test_route_authentication_shell(system):
    m,c,h=system
    for path in ('/api/operations/sites','/api/operations/sites/secret/map','/api/operations/sites/secret/image','/api/operations/trends?device_ids=A'):assert c.get(path).status_code==401
    for path in ('/assets/spatial-v37.css','/assets/spatial-v37.js'):assert c.get(path).status_code==200
    assert c.get('/api/health').json()['build']==m.BUILD_ID
