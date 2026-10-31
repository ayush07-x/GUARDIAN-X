"""V42.1 multi-sector customer ownership and facility-scoped safety tests."""
from test_response_v30 import system
from test_customer_home_v39 import onboard, login, prepared
from test_billing_v38 import plan, activate


def test_home_commercial_are_first_class_facilities(system):
    m,c,admin=system
    for sector in ("home", "commercial", "school", "hospital", "office", "coaching", "other"):
        key="TEST"+sector.upper()
        result=onboard(c,admin,key,sector)
        auth=login(c,key)
        response=c.get('/api/customer/home',headers=auth)
        assert response.status_code==200,response.text
        assert response.json()['facilities'][0]['site_type']==sector
        assert m._site_type(sector)==sector
        assert c.get('/api/safety/home?building_id='+result['facility']['building_id'],headers=auth).status_code==200


def test_scoped_home_and_safety_do_not_mix_properties(system):
    m,c,admin,own,account=prepared(system)
    school=account['facility']['building_id']
    response=c.post('/api/admin/customers/'+str(account['user_id'])+'/facility',
                    headers=admin,json={'name':'My Residence','site_type':'home'})
    assert response.status_code==200,response.text
    home=response.json()['facility']['building_id']
    subscription=plan(c,admin,name='HOME PLAN')
    activate(c,admin,account['user_id'],subscription,home)
    assignment=c.post('/api/admin/fleet/assign',headers=admin,
                      json={'customer_id':account['user_id'],'building_id':home,
                            'devices':[{'device_id':'HOME-NODE','name':'Kitchen'}]})
    assert assignment.status_code==200,assignment.text
    school_resp=c.get('/api/customer/home?building_id='+school,headers=own)
    home_resp=c.get('/api/customer/home?building_id='+home,headers=own)
    assert school_resp.status_code==home_resp.status_code==200
    assert len(school_resp.json()['facilities'])==len(home_resp.json()['facilities'])==2
    assert {d['device_id'] for d in school_resp.json()['devices']}=={'NODE-1','NODE-2'}
    assert {d['device_id'] for d in home_resp.json()['devices']}=={'HOME-NODE'}
    assert home_resp.json()['selected_facility']['site_type']=='home'
    school_health=c.get('/api/safety/home?building_id='+school,headers=own)
    home_health=c.get('/api/safety/home?building_id='+home,headers=own)
    assert school_health.status_code==home_health.status_code==200
    assert {d['device_id'] for d in school_health.json()['diagnostics']}=={'NODE-1','NODE-2'}
    assert {d['device_id'] for d in home_health.json()['diagnostics']}=={'HOME-NODE'}
    assert {i['building_id'] for i in home_health.json()['checks']}=={home}
    foreign=onboard(c,admin,'FOREIGN','hospital')['facility']['building_id']
    for url in ('/api/customer/home?building_id='+foreign,'/api/safety/home?building_id='+foreign):
        assert c.get(url,headers=own).status_code==403


def test_stale_risk_indicators_are_not_presented_as_live(system):
    m,c,admin,own,account=prepared(system)
    inactive=c.get('/api/customer/home',headers=own).json()['devices'][0]
    assert inactive['risk_index'] is None
    assert inactive['predictive_risk'] is None
