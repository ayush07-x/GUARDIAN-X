"""V38 manual subscription management. No payment processing or collections claims."""
import guardian_customer
import calendar, hashlib, json, math, sqlite3, time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from fastapi import Header, HTTPException
from pydantic import BaseModel, Field


def migrate(c):
    columns={r[1] for r in c.execute('PRAGMA table_info(subscription_packages)')}
    for key,definition in {'amount_minor':'INTEGER','duration_months':'INTEGER','version':'INTEGER NOT NULL DEFAULT 1'}.items():
        if key not in columns:c.execute(f'ALTER TABLE subscription_packages ADD COLUMN {key} {definition}')
    c.execute('UPDATE subscription_packages SET amount_minor=CAST(ROUND(price_yearly*100) AS INTEGER),duration_months=CASE WHEN price_yearly>0 THEN 12 ELSE NULL END WHERE amount_minor IS NULL')
    columns={r[1] for r in c.execute('PRAGMA table_info(user_subscriptions)')}
    if 'version' not in columns:c.execute('ALTER TABLE user_subscriptions ADD COLUMN version INTEGER NOT NULL DEFAULT 1')
    c.execute('''CREATE TABLE IF NOT EXISTS billing_terms(id INTEGER PRIMARY KEY,subscription_id INTEGER NOT NULL,
        package_id INTEGER NOT NULL,plan_version INTEGER NOT NULL,plan_name TEXT NOT NULL,amount_minor INTEGER,
        duration_months INTEGER,starts_at REAL NOT NULL,ends_at REAL,source TEXT NOT NULL,created_at REAL NOT NULL)''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_billing_terms ON billing_terms(subscription_id,starts_at,id)')
    # A legacy snapshot is only the catalog visible at migration, not proof of an agreed historical price.
    c.execute('''INSERT INTO billing_terms(subscription_id,package_id,plan_version,plan_name,amount_minor,duration_months,starts_at,ends_at,source,created_at)
        SELECT s.id,s.package_id,p.version,p.name,p.amount_minor,NULL,s.started_at,s.expires_at,'LEGACY_CATALOG',?
        FROM user_subscriptions s JOIN subscription_packages p ON p.id=s.package_id
        WHERE NOT EXISTS(SELECT 1 FROM billing_terms t WHERE t.subscription_id=s.id)''',(time.time(),))
    c.execute('''CREATE TABLE IF NOT EXISTS billing_requests(id INTEGER PRIMARY KEY,subscription_id INTEGER NOT NULL,
        customer_id INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'OPEN',created_at REAL NOT NULL,closed_at REAL)''')
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_open_billing_request ON billing_requests(subscription_id) WHERE status='OPEN'")
    c.execute('''CREATE TABLE IF NOT EXISTS billing_actions(actor_id INTEGER NOT NULL,request_id TEXT NOT NULL,
        fingerprint TEXT NOT NULL,result_json TEXT NOT NULL,created_at REAL NOT NULL,PRIMARY KEY(actor_id,request_id))''')


def add_months(timestamp,months):
    date=datetime.fromtimestamp(timestamp,timezone.utc);index=date.year*12+date.month-1+months
    year,month=divmod(index,12);month+=1
    return date.replace(year=year,month=month,day=min(date.day,calendar.monthrange(year,month)[1])).timestamp()


def money(value):
    try:amount=Decimal(str(value))
    except InvalidOperation:raise HTTPException(400,'Enter a valid INR price')
    if not amount.is_finite() or amount<0 or amount>10000000 or amount*100!=(amount*100).to_integral_value():
        raise HTTPException(400,'Price must be INR 0–10,000,000 with at most two decimal places')
    return int(amount*100)


class PlanBody(BaseModel):
    name:str=Field(min_length=2,max_length=70)
    amount:str=Field(max_length=24)
    duration_months:int=Field(ge=1,le=36,strict=True)
    description:str=Field(default='',max_length=800)
    features:list[str]=Field(default_factory=list,max_length=20)
    active:bool=True
    expected_version:int|None=Field(default=None,ge=1)


class AssignmentBody(BaseModel):
    customer_id:int=Field(gt=0)
    building_id:str=Field(default='',max_length=120)
    plan_id:int=Field(gt=0)
    expected_plan_version:int=Field(ge=1)
    request_id:str=Field(min_length=16,max_length=80)


class RenewalBody(BaseModel):
    plan_id:int=Field(gt=0)
    expected_plan_version:int=Field(ge=1)
    expected_version:int=Field(ge=1)
    request_id:str=Field(min_length=16,max_length=80)


class RequestBody(BaseModel):
    subscription_id:int=Field(gt=0)


class Billing:
    def __init__(self,db,auth):self.db,self.auth=db,auth

    def staff(self,authorization):
        actor=self.auth(authorization)
        if actor['role'] not in {'admin','operator'}:raise HTTPException(403,'Admin or team role required')
        return actor

    def customer(self,c,actor,key):
        row=c.execute("SELECT id,display_name,customer_login_id,active,created_at FROM users WHERE id=? AND role='customer'",(key,)).fetchone()
        if not row or (actor['role']=='customer' and int(actor['uid'])!=key) or (actor['role']=='operator' and not row['active']):
            raise HTTPException(403,'Customer is outside your billing scope')
        return dict(row)

    def audit(self,c,actor,action,target,details):
        c.execute("INSERT INTO audit_log(actor_user_id,action,target_type,target_id,details_json,created_at) VALUES(?,?,'billing',?,?,?)",(int(actor['uid']),action,str(target),json.dumps(details),time.time()))

    def plan(self,row):
        d=dict(row);return {k:d[k] for k in ('id','name','amount_minor','duration_months','description','active','version')}|{'currency':'INR','features':json.loads(d['features_json'] or '[]')}

    def plans(self,actor):
        with self.db() as c:rows=c.execute('SELECT * FROM subscription_packages '+('WHERE active=1 ' if actor['role']=='customer' else '')+'ORDER BY active DESC,id').fetchall()
        return {'items':[self.plan(r) for r in rows],'payment_gateway_enabled':False}

    def save_plan(self,actor,body,key=None):
        name=body.name.strip();features=[x.strip() for x in body.features]
        if len(name)<2 or any(not x or len(x)>160 for x in features):raise HTTPException(400,'Use a plan name and feature lines of 1–160 characters')
        amount=money(body.amount)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            try:
                if key is None:
                    cur=c.execute('INSERT INTO subscription_packages(name,price_yearly,description,features_json,active,updated_at,amount_minor,duration_months,version) VALUES(?,?,?,?,?,?,?,?,1)',(name.upper(),amount/100,body.description.strip(),json.dumps(features),int(body.active),time.time(),amount,body.duration_months));key=cur.lastrowid
                else:
                    if body.expected_version is None:raise HTTPException(400,'Refresh the plan before editing')
                    cur=c.execute('UPDATE subscription_packages SET name=?,price_yearly=?,description=?,features_json=?,active=?,updated_at=?,amount_minor=?,duration_months=?,version=version+1 WHERE id=? AND version=?',(name.upper(),amount/100,body.description.strip(),json.dumps(features),int(body.active),time.time(),amount,body.duration_months,key,body.expected_version))
                    if not cur.rowcount:raise HTTPException(409,'Plan changed. Refresh and review the latest version.')
            except sqlite3.IntegrityError:raise HTTPException(409,'A plan with this name already exists')
            self.audit(c,actor,'BILLING_PLAN_SAVED',key,{'amount_minor':amount,'duration_months':body.duration_months,'active':body.active})
            result=self.plan(c.execute('SELECT * FROM subscription_packages WHERE id=?',(key,)).fetchone())
        return result

    def selected_plan(self,c,key,version):
        row=c.execute('SELECT * FROM subscription_packages WHERE id=?',(key,)).fetchone()
        if not row or not row['active']:raise HTTPException(400,'Choose an active plan')
        if row['version']!=version:raise HTTPException(409,'Plan terms changed. Refresh and review the new price and duration.')
        if not row['duration_months']:raise HTTPException(400,'Set a fixed duration for this legacy plan before assigning or renewing it')
        return dict(row)

    def replay(self,c,actor,body,operation):
        fingerprint=hashlib.sha256((operation+json.dumps(body.model_dump(),sort_keys=True)).encode()).hexdigest()
        row=c.execute('SELECT * FROM billing_actions WHERE actor_id=? AND request_id=?',(int(actor['uid']),body.request_id)).fetchone()
        if row and row['fingerprint']!=fingerprint:raise HTTPException(409,'Request ID was already used for different terms')
        return fingerprint,json.loads(row['result_json']) if row else None

    def finish(self,c,actor,body,fingerprint,result):
        c.execute('INSERT INTO billing_actions VALUES(?,?,?,?,?)',(int(actor['uid']),body.request_id,fingerprint,json.dumps(result),time.time()))
        self.audit(c,actor,'BILLING_TERM_ACTIVATED',result['subscription_id'],result)
        return result

    def term(self,c,subscription_id,plan,start,end):
        c.execute("INSERT INTO billing_terms(subscription_id,package_id,plan_version,plan_name,amount_minor,duration_months,starts_at,ends_at,source,created_at) VALUES(?,?,?,?,?,?,?,?,'MANUAL_ACTIVATION',?)",(subscription_id,plan['id'],plan['version'],plan['name'],plan['amount_minor'],plan['duration_months'],start,end,time.time()))

    def assign(self,actor,body):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');customer=self.customer(c,actor,body.customer_id)
            if not customer['active']:raise HTTPException(400,'Customer account is disabled')
            fingerprint,replay=self.replay(c,actor,body,'assign')
            if replay:return replay
            plan=self.selected_plan(c,body.plan_id,body.expected_plan_version);building=body.building_id.strip()
            if building:
                guardian_customer.assert_owner(c,building,body.customer_id)
                if not c.execute('SELECT 1 FROM buildings WHERE building_id=?',(building,)).fetchone():raise HTTPException(400,'Facility does not exist')
                # Team can renew/activate existing customer sites, not change site ownership.
                if actor['role']=='operator' and not c.execute('SELECT 1 FROM user_subscriptions WHERE user_id=? AND building_id=?',(body.customer_id,building)).fetchone() and not c.execute('SELECT 1 FROM customer_facilities WHERE customer_id=? AND building_id=?',(body.customer_id,building)).fetchone():raise HTTPException(403,'Ask an admin to assign this new facility to the customer first')
                if c.execute("SELECT 1 FROM user_subscriptions WHERE building_id=? AND user_id<>? AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?)",(building,body.customer_id,time.time())).fetchone():raise HTTPException(409,'Facility has an active subscription for another customer')
            if c.execute("SELECT 1 FROM user_subscriptions WHERE user_id=? AND building_id=? AND status='ACTIVE'",(body.customer_id,building)).fetchone():raise HTTPException(409,'A subscription already exists for this scope. Use Renew to preserve its history and remaining days.')
            now=time.time();end=add_months(now,plan['duration_months'])
            cur=c.execute("INSERT INTO user_subscriptions(user_id,package_id,building_id,status,started_at,expires_at,updated_at,version) VALUES(?,?,?,'ACTIVE',?,?,?,1)",(body.customer_id,plan['id'],building,now,end,now));key=cur.lastrowid
            self.term(c,key,plan,now,end)
            return self.finish(c,actor,body,fingerprint,{'subscription_id':key,'expires_at':end,'term_start':now,'plan_id':plan['id'],'amount_minor':plan['amount_minor'],'duration_months':plan['duration_months'],'version':1,'payment_recorded':False})

    def renew(self,actor,key,body):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM user_subscriptions WHERE id=?',(key,)).fetchone()
            if not row:raise HTTPException(404,'Subscription not found')
            customer=self.customer(c,actor,row['user_id'])
            if not customer['active']:raise HTTPException(400,'Customer account is disabled')
            fingerprint,replay=self.replay(c,actor,body,'renew:'+str(key))
            if replay:return replay
            if row['status']!='ACTIVE' or row['version']!=body.expected_version:raise HTTPException(409,'Subscription changed. Refresh before renewing.')
            if row['expires_at'] is None:raise HTTPException(400,'This legacy subscription has no expiry. Ask an admin to review its terms first.')
            plan=self.selected_plan(c,body.plan_id,body.expected_plan_version);now=time.time();start=max(now,row['expires_at']);end=add_months(start,plan['duration_months'])
            # Add an immutable period; original/current terms stay intact, including an early renewal.
            if not c.execute('SELECT 1 FROM billing_terms WHERE subscription_id=?',(key,)).fetchone():
                old=c.execute('SELECT * FROM subscription_packages WHERE id=?',(row['package_id'],)).fetchone()
                c.execute("INSERT INTO billing_terms(subscription_id,package_id,plan_version,plan_name,amount_minor,duration_months,starts_at,ends_at,source,created_at) VALUES(?,?,?,?,?,NULL,?,?,'LEGACY_CATALOG',?)",(key,old['id'],old['version'],old['name'],old['amount_minor'],row['started_at'],row['expires_at'],now))
            self.term(c,key,plan,start,end)
            c.execute('UPDATE user_subscriptions SET expires_at=?,updated_at=?,version=version+1 WHERE id=?',(end,now,key))
            c.execute("UPDATE billing_requests SET status='FULFILLED',closed_at=? WHERE subscription_id=? AND status='OPEN'",(now,key))
            return self.finish(c,actor,body,fingerprint,{'subscription_id':key,'expires_at':end,'term_start':start,'plan_id':plan['id'],'amount_minor':plan['amount_minor'],'duration_months':plan['duration_months'],'version':row['version']+1,'payment_recorded':False})

    def subscriptions(self,c,customer_id):
        now=time.time();out=[]
        rows=c.execute('''SELECT s.*,p.name catalog_name,p.amount_minor,b.name site_name FROM user_subscriptions s
            JOIN subscription_packages p ON p.id=s.package_id LEFT JOIN buildings b ON b.building_id=s.building_id
            WHERE s.user_id=? ORDER BY s.updated_at DESC,s.id DESC''',(customer_id,)).fetchall()
        for row in rows:
            d=dict(row);terms=[dict(t) for t in c.execute('SELECT * FROM billing_terms WHERE subscription_id=? ORDER BY starts_at,id',(d['id'],))]
            current=next((t for t in reversed(terms) if t['starts_at']<=now and (t['ends_at'] is None or t['ends_at']>now)),None)
            latest=current or (terms[-1] if terms else {'plan_name':d['catalog_name'],'amount_minor':d['amount_minor'],'duration_months':None,'source':'LEGACY_CATALOG'})
            days=None if d['expires_at'] is None else max(0,math.ceil((d['expires_at']-now)/86400))
            state=d['status'] if d['status']!='ACTIVE' else 'EXPIRED' if d['expires_at'] is not None and d['expires_at']<=now else 'EXPIRING' if days is not None and days<=30 else 'ACTIVE'
            pending=c.execute("SELECT id FROM billing_requests WHERE subscription_id=? AND status='OPEN'",(d['id'],)).fetchone()
            out.append({k:d[k] for k in ('id','user_id','building_id','site_name','package_id','started_at','expires_at','version')}|{'state':state,'days_left':days,'current_term':latest,'terms':terms,'next_terms':[t for t in terms if t['starts_at']>now],'renewal_request_id':pending['id'] if pending else None})
        return out

    def overview(self,actor,customer_id=None):
        staff=actor['role'] in {'admin','operator'};uid=int(actor['uid']) if not staff else customer_id
        with self.db() as c:
            if uid is not None:
                customer=self.customer(c,actor,uid);subs=self.subscriptions(c,uid)
                return {'server_time':time.time(),'customer':customer,'subscriptions':subs,'can_manage':staff,'payment_gateway_enabled':False}
            customers=[dict(r) for r in c.execute("SELECT id,display_name,customer_login_id,active,created_at FROM users WHERE role='customer' "+("AND active=1 " if actor['role']=='operator' else '')+'ORDER BY display_name,id')]
            for customer in customers:
                customer['subscriptions']=self.subscriptions(c,customer['id'])
                customer['facilities']=[dict(r) for r in c.execute('SELECT b.building_id,b.name FROM buildings b JOIN customer_facilities f ON f.building_id=b.building_id WHERE f.customer_id=?',(customer['id'],))]
            sites=[dict(r) for r in c.execute('SELECT building_id,name FROM buildings ORDER BY name')] if actor['role']=='admin' else []
            ids={x['id'] for x in customers}
            requests=[dict(r) for r in c.execute("SELECT r.*,u.display_name FROM billing_requests r JOIN users u ON u.id=r.customer_id WHERE r.status='OPEN' ORDER BY r.created_at") if r['customer_id'] in ids]
        return {'server_time':time.time(),'customers':customers,'sites':sites,'requests':requests,'can_manage':True,'payment_gateway_enabled':False,'analytics':self.analytics(customers,requests)}

    def analytics(self,customers,requests):
        states={'ACTIVE':0,'EXPIRING':0,'EXPIRED':0,'NO_PLAN':0,'DISABLED':0};mix={};monthly=0;excluded=0;now=time.time()
        for u in customers:
            subs=[s for s in u['subscriptions'] if s['state'] in {'ACTIVE','EXPIRING'}]
            state='DISABLED' if not u['active'] else 'EXPIRING' if any(s['state']=='EXPIRING' for s in subs) else 'ACTIVE' if subs else 'EXPIRED' if any(s['state']=='EXPIRED' for s in u['subscriptions']) else 'NO_PLAN'
            states[state]+=1
            if not u['active']:continue
            for s in subs:
                t=s['current_term'];name=t['plan_name'];mix[name]=mix.get(name,0)+1
                if t.get('source')=='MANUAL_ACTIVATION' and t.get('duration_months'):monthly+=t['amount_minor']/t['duration_months']
                else:excluded+=1
        month=datetime.now(timezone.utc).replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp();growth=[]
        for offset in range(-5,1):
            start=add_months(month,offset);end=add_months(start,1)
            growth.append({'month':datetime.fromtimestamp(start,timezone.utc).strftime('%b %Y'),'count':sum(start<=u['created_at']<end and u['created_at']<=now for u in customers)})
        due=sum(any(s['state']=='EXPIRING' for s in u['subscriptions']) for u in customers if u['active'])
        return {'customer_count':len(customers),'active_customers':states['ACTIVE']+states['EXPIRING'],'due_customers':due,'open_requests':len(requests),'customer_states':states,'growth':growth,'plan_mix':[{'name':k,'count':v} for k,v in sorted(mix.items())],'monthly_plan_value_minor':round(monthly),'value_excluded_legacy_subscriptions':excluded,'value_note':'Monthly equivalent of current manually activated terms. Excludes legacy prices, future renewals and disabled accounts. Not collected revenue.'}

    def request_renewal(self,actor,key):
        if actor['role']!='customer':raise HTTPException(403,'Customer account required')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM user_subscriptions WHERE id=? AND user_id=?',(key,int(actor['uid']))).fetchone()
            if not row or row['status']!='ACTIVE':raise HTTPException(403,'Subscription is not available to this account')
            if row['expires_at'] is None:raise HTTPException(400,'This subscription has no renewal date')
            c.execute("INSERT OR IGNORE INTO billing_requests(subscription_id,customer_id,created_at) VALUES(?,?,?)",(key,int(actor['uid']),time.time()))
            result=dict(c.execute("SELECT id,status,created_at FROM billing_requests WHERE subscription_id=? AND status='OPEN'",(key,)).fetchone())
            self.audit(c,actor,'BILLING_RENEWAL_REQUESTED',key,{'request_id':result['id']})
        return result|{'payment_recorded':False}


def install(app,db,auth):
    service=Billing(db,auth)
    @app.get('/api/billing/plans')
    def plans(authorization:str=Header(default='')):return service.plans(auth(authorization))
    @app.post('/api/billing/plans')
    def create(body:PlanBody,authorization:str=Header(default='')):return service.save_plan(service.staff(authorization),body)
    @app.put('/api/billing/plans/{plan_id}')
    def update(plan_id:int,body:PlanBody,authorization:str=Header(default='')):return service.save_plan(service.staff(authorization),body,plan_id)
    @app.get('/api/billing/overview')
    def overview(customer_id:int|None=None,authorization:str=Header(default='')):
        actor=auth(authorization)
        if actor['role']=='customer' and customer_id is not None and customer_id!=int(actor['uid']):raise HTTPException(403,'Customer is outside your billing scope')
        return service.overview(actor,customer_id)
    @app.post('/api/billing/subscriptions')
    def assign(body:AssignmentBody,authorization:str=Header(default='')):return service.assign(service.staff(authorization),body)
    @app.post('/api/billing/subscriptions/{subscription_id}/renew')
    def renew(subscription_id:int,body:RenewalBody,authorization:str=Header(default='')):return service.renew(service.staff(authorization),subscription_id,body)
    @app.post('/api/billing/renewal-requests')
    def request(body:RequestBody,authorization:str=Header(default='')):return service.request_renewal(auth(authorization),body.subscription_id)
    return service
