"""V39 customer home: explicit facility onboarding and physical-only snapshots."""
import json
import time
import uuid
from guardian_reading_ux import describe
from fastapi import Header, HTTPException
from pydantic import BaseModel, Field


class FacilityInput(BaseModel):
    building_id: str = Field(default='', max_length=64)
    name: str = Field(default='', max_length=100)
    site_type: str = Field(default='other', pattern='^(school|office|hospital|coaching|commercial|home|other)$')


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS customer_facilities (
        building_id TEXT PRIMARY KEY, customer_id INTEGER NOT NULL, created_at REAL NOT NULL)''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_customer_facilities_owner ON customer_facilities(customer_id)')


def assert_owner(c, building, customer):
    if not c.execute('SELECT 1 FROM buildings WHERE building_id=?', (building,)).fetchone():
        raise HTTPException(404, 'Facility does not exist')
    for sql in [
        'SELECT customer_id FROM customer_facilities WHERE building_id=?',
        'SELECT user_id FROM user_subscriptions WHERE building_id=?',
        'SELECT owner_user_id FROM device_registry WHERE building_id=? AND owner_user_id IS NOT NULL',
        'SELECT owner_user_id FROM hardware_credentials WHERE building_id=? AND owner_user_id IS NOT NULL',
    ]:
        if any(int(r[0]) != customer for r in c.execute(sql, (building,))):
            raise HTTPException(409, 'Facility is linked to another customer. Choose a separate facility.')


def link_facility(c, customer, body, base_config):
    building = body.building_id.strip()
    if building:
        assert_owner(c, building, customer)
    else:
        name = body.name.strip()
        if len(name) < 2:
            raise HTTPException(400, 'Enter the facility name (at least 2 characters)')
        building = 'BLD-' + uuid.uuid4().hex[:10].upper()
        config = base_config(name, body.site_type, {'pages': 1})
        config['building']['id'] = building
        now = time.time()
        c.execute('INSERT INTO buildings(building_id,name,site_type,status,version,created_at,updated_at,config_json) VALUES(?,?,?,?,?,?,?,?)',
                  (building, name, body.site_type, 'DRAFT', 1, now, now, json.dumps(config)))
    c.execute('INSERT OR IGNORE INTO customer_facilities VALUES(?,?,?)', (building, customer, time.time()))
    return dict(c.execute('SELECT building_id,name,site_type FROM buildings WHERE building_id=?', (building,)).fetchone())


def install(app, db, auth, scope, response_devices, fleet, base_config, audit):
    @app.get('/api/admin/customer-facilities')
    def options(authorization: str = Header(default='')):
        actor = auth(authorization)
        if actor['role'] != 'admin': raise HTTPException(403, 'Admin role required')
        with db() as c:
            customers = [dict(r) for r in c.execute("SELECT id,display_name,customer_login_id FROM users WHERE role='customer' AND active=1 ORDER BY display_name")]
            sites = []
            for r in c.execute('SELECT building_id,name,site_type FROM buildings ORDER BY name').fetchall():
                owners = set()
                for sql in ['SELECT customer_id FROM customer_facilities WHERE building_id=?', 'SELECT user_id FROM user_subscriptions WHERE building_id=?', 'SELECT owner_user_id FROM device_registry WHERE building_id=? AND owner_user_id IS NOT NULL', 'SELECT owner_user_id FROM hardware_credentials WHERE building_id=? AND owner_user_id IS NOT NULL']:
                    owners.update(x[0] for x in c.execute(sql, (r['building_id'],)))
                sites.append(dict(r) | {'customer_ids': sorted(owners)})
        return {'customers': customers, 'sites': sites}

    @app.post('/api/admin/customers/{customer_id}/facility')
    def assign(customer_id: int, body: FacilityInput, authorization: str = Header(default='')):
        actor = auth(authorization)
        if actor['role'] != 'admin': raise HTTPException(403, 'Admin role required')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute("SELECT 1 FROM users WHERE id=? AND role='customer' AND active=1", (customer_id,)).fetchone():
                raise HTTPException(404, 'Active customer not found')
            site = link_facility(c, customer_id, body, base_config)
            audit(c, actor, 'CUSTOMER_FACILITY_LINKED', customer_id, site)
        return {'ok': True, 'facility': site, 'monitoring_activated': False}

    @app.get('/api/customer/home')
    def home(building_id: str = '', authorization: str = Header(default='')):
        actor = auth(authorization)
        if actor['role'] != 'customer': raise HTTPException(403, 'Customer account required')
        uid = int(actor['uid']); now = time.time()
        active_sites, allowed = scope(actor)
        own = fleet(authorization)['customers'][0]
        meta = {d['device_id']: d for d in own['devices']}
        # Include accessible, legacy plan nodes not yet recorded as individually owned.
        for d in response_devices(actor): meta.setdefault(d['device_id'], d)
        with db() as c:
            person = dict(c.execute('SELECT display_name,customer_login_id FROM users WHERE id=?', (uid,)).fetchone())
            assigned = {r[0] for r in c.execute('SELECT building_id FROM customer_facilities WHERE customer_id=?', (uid,))}
            assigned.update(r[0] for r in c.execute("SELECT building_id FROM user_subscriptions WHERE user_id=? AND building_id<>''", (uid,)))
            assigned.update(d['building_id'] for d in meta.values() if d.get('building_id'))
            facilities = [dict(r) | {'monitoring_enabled': r['building_id'] in active_sites} for r in c.execute('SELECT building_id,name,site_type FROM buildings ORDER BY name') if r['building_id'] in assigned]
            known = {s['building_id']: s for s in facilities}
            # The facility switcher is never trusted as an authorization source.
            if building_id and building_id not in known:
                raise HTTPException(403, 'Facility is not assigned to this customer')
            devices = []
            for key, d in meta.items():
                if building_id and d.get('building_id') != building_id:
                    continue
                accessible = key in allowed
                r = c.execute("SELECT * FROM sensor_history WHERE device_id=? AND data_source IN ('DEVICE','GATEWAY') AND timestamp<=? ORDER BY timestamp DESC,id DESC LIMIT 1", (key,now)).fetchone() if accessible else None
                reading = dict(r) if r else {}
                hw = c.execute('SELECT revoked,last_seen FROM hardware_credentials WHERE device_id=?', (key,)).fetchone() if accessible else None
                hb = c.execute('SELECT last_seen FROM device_heartbeats WHERE device_id=?', (key,)).fetchone() if accessible else None
                seen = max([float(t) for t in (reading.get('timestamp'),hw['last_seen'] if hw else None,hb['last_seen'] if hb else None) if t and t<=now] or [0]) or None
                revoked = bool(hw and hw['revoked'])
                fresh = bool(accessible and not revoked and reading and now-reading['timestamp']<=15)
                state = 'ACCESS_INACTIVE' if not accessible else 'REVOKED' if revoked else 'NEVER_SEEN' if not seen else 'ONLINE' if now-seen<=30 else 'OFFLINE'
                diagnostics = {k: None if not fresh or reading.get(k) is None else bool(reading[k]) for k in ('temperature_sensor_ok','smoke_sensor_ok','flame_sensor_ok','camera_ok')}
                values = {}
                for metric,health in [('temperature','temperature_sensor_ok'),('humidity','temperature_sensor_ok'),('smoke','smoke_sensor_ok'),('flame','flame_sensor_ok'),('motion',None),('sos',None)]:
                    values[metric] = reading.get(metric) if fresh and (not health or diagnostics[health] is not False) else None
                site = known.get(d.get('building_id'), {})
                devices.append({'device_id':key,'name':d.get('name') or key,'building_id':d.get('building_id') or '', 'site_name':site.get('name','Facility not assigned'),
                    'status':state,'telemetry_live':fresh,'last_seen':seen,'reading_received_at':reading.get('timestamp'),
                    'sensors':describe(reading,values,diagnostics,fresh),'diagnostics':diagnostics,'readings':values,'sensor_fault':any(diagnostics[k] is False for k in ('temperature_sensor_ok','smoke_sensor_ok','flame_sensor_ok')),
                    'signal_state':reading.get('status') if fresh else 'UNKNOWN','event':reading.get('event') if fresh else None,
                    'risk_index':reading.get('risk_score') if fresh else None,'predictive_risk':reading.get('predictive_risk') if fresh else None,'accessible':accessible})
        return {'server_time':now,'customer':person,'facilities':facilities,'selected_facility':known.get(building_id) if building_id else None,'devices':devices,'source':'PHYSICAL_ONLY'}
