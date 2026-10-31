import os, sqlite3, time, math, json, urllib.request, urllib.error, re, base64, uuid, shutil, io, hashlib, subprocess, zipfile, secrets, hmac, threading
from pathlib import Path
import guardian_customer
import guardian_billing
import guardian_safety, guardian_safety_routes, sys
from typing import Any, Optional
from urllib.parse import urlsplit
import ipaddress
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Local development convenience: load .env.local without requiring python-dotenv.
def _load_local_env():
    path = Path(__file__).resolve().parent / ".env.local"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if value and ((value.startswith("\"") and value.endswith("\"")) or (value.startswith("'") and value.endswith("'"))):
            value = value[1:-1]
        os.environ.setdefault(key, value)

_load_local_env()

APP_TITLE = "GUARDIAN-X Safety API"
SITE_TYPES={'school':'Schools','hospital':'Hospitals','office':'Offices','coaching':'Coaching institutes','commercial':'Commercial buildings','home':'Personal homes','other':'Other facilities'}
def _site_type(value,strict=False):
    value=str(value or 'other').strip().lower()
    value={'institution':'other','residential':'home','residence':'home','commercial building':'commercial','coaching centre':'coaching','coaching center':'coaching'}.get(value,value)
    if value not in SITE_TYPES:
        if strict:raise HTTPException(400,'Choose school, hospital, office, coaching, commercial, home or other')
        return 'other'
    return value

BUILD_ID = "GUARDIAN-X V43 CLEAR CUSTOMER EXPERIENCE"
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.getenv("GUARDIAN_DB", str(BASE_DIR / "guardian_x.db"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
# Documentary free-tier availability may change; this is NOT a billing status check.
GEMINI_DOCUMENTED_FREE_MODELS = frozenset({"gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"})
GEMINI_DAILY_CALL_LIMIT = max(1, int(os.getenv("GEMINI_DAILY_CALL_LIMIT", "4")))
GEMINI_TIMEOUT = max(3, int(os.getenv("GEMINI_TIMEOUT", "8")))
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip().lower()
GEMINI_TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts").strip()
GEMINI_TTS_DAILY_LIMIT = max(1, int(os.getenv("GEMINI_TTS_DAILY_LIMIT", "80")))
AUTH_TOKEN_TTL = max(900, int(os.getenv("GUARDIAN_AUTH_TOKEN_TTL", "28800")))
ALLOW_SELF_REGISTER = os.getenv("GUARDIAN_ALLOW_SELF_REGISTER", "false").strip().lower() in {"1","true","yes","on"}
AUTH_SECRET = os.getenv("GUARDIAN_AUTH_SECRET", "").strip() or secrets.token_urlsafe(48)
PRODUCTION_MODE = os.getenv("GUARDIAN_PRODUCTION", "false").strip().lower() in {"1","true","yes","on"}
GUARDIAN_ADMIN_EMAILS = {x.strip().lower() for x in os.getenv("GUARDIAN_ADMIN_EMAILS", "as8723766@admin.guardianx").split(",") if x.strip()}
GUARDIAN_BOOTSTRAP_USERNAME = os.getenv("GUARDIAN_BOOTSTRAP_USERNAME", "").strip().upper()
PUBLIC_BASE_URL = os.getenv("GUARDIAN_PUBLIC_BASE_URL", "").strip().rstrip("/")
OPENAI_API_KEY = os.getenv("GUARDIAN_OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("GUARDIAN_OPENAI_MODEL", "gpt-4.1-mini").strip()
AI_PROVIDER_DEFAULT = os.getenv("GUARDIAN_AI_PROVIDER", "gemini").strip().lower()
VAPID_PUBLIC_KEY = os.getenv("GUARDIAN_VAPID_PUBLIC_KEY", "").strip()
VAPID_PRIVATE_KEY = os.getenv("GUARDIAN_VAPID_PRIVATE_KEY", "").strip()
VAPID_CONTACT = os.getenv("GUARDIAN_VAPID_CONTACT", "").strip()
MAX_MAP_BYTES = 25*1024*1024
MAX_MAP_PAGES = max(1, int(os.getenv("GUARDIAN_MAX_MAP_PAGES", "30")))
MAX_MAP_OCR_PAGES = max(1, int(os.getenv("GUARDIAN_MAX_MAP_OCR_PAGES", "12")))
INCIDENT_MEDIA_ROOT = Path(os.getenv("GUARDIAN_INCIDENT_MEDIA_ROOT", str(BASE_DIR / "incident_media")))
INCIDENT_MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
MAX_INCIDENT_IMAGE_BYTES = max(256_000, int(os.getenv("GUARDIAN_MAX_INCIDENT_IMAGE_BYTES", str(6*1024*1024))))
# Never ship a working default admin login/password. Explicit bootstrap environment is required.
# Older V23 test scripts pass dedicated test credentials through environment variables.
if not PRODUCTION_MODE:
    GUARDIAN_BOOTSTRAP_USERNAME = os.getenv("GUARDIAN_BOOTSTRAP_USERNAME", "").strip().upper()
APP_ROOT = BASE_DIR
DEPLOYMENT_ROOT = Path(os.getenv("GUARDIAN_DEPLOYMENT_ROOT", str(APP_ROOT / "deployments")))
GATEWAY_INGEST_KEY = os.getenv("GATEWAY_INGEST_KEY", "").strip()
SENSOR_INGEST_KEY = os.getenv("SENSOR_INGEST_KEY", GATEWAY_INGEST_KEY).strip()
DEPLOYMENT_ROOT.mkdir(parents=True, exist_ok=True)

app = FastAPI(title=APP_TITLE, version="43.0")
CORS_ORIGINS = [x.strip() for x in os.getenv("GUARDIAN_CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def security_headers(request, call_next):
    response=await call_next(request)
    response.headers.setdefault("X-Content-Type-Options","nosniff")
    response.headers.setdefault("X-Frame-Options","DENY")
    response.headers.setdefault("Referrer-Policy","no-referrer")
    response.headers.setdefault("Permissions-Policy","camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith('/api/') or request.url.path=='/sensor':
        response.headers["Cache-Control"]="no-store"
    return response

@app.middleware("http")
async def protect_sensitive_features(request: Request, call_next):
    """Enforce RBAC for every map and AI route; no endpoint-specific omission."""
    from fastapi.responses import JSONResponse
    path=request.url.path
    if (path.startswith("/api/deployment/") or path.startswith("/api/ai/")):
        try:
            actor=_auth_user(request.headers.get("authorization", ""))
            if actor.get("role") != "admin":
                raise HTTPException(403,"Only GUARDIAN-X administrators may manage deployment maps and AI configuration")
        except HTTPException as exc:
            return JSONResponse({"detail":exc.detail},status_code=exc.status_code,headers={"Cache-Control":"no-store"})
    return await call_next(request)

@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def web_index():
    from fastapi.responses import FileResponse
    return FileResponse(APP_ROOT / "index.html")

@app.get("/style.css", include_in_schema=False)
def web_css():
    from fastapi.responses import FileResponse
    return FileResponse(APP_ROOT / "style.css", media_type="text/css")

@app.get("/script.js", include_in_schema=False)
def web_js():
    from fastapi.responses import FileResponse
    return FileResponse(APP_ROOT / "script.js", media_type="application/javascript")

@app.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest():
    from fastapi.responses import FileResponse
    return FileResponse(APP_ROOT / "manifest.webmanifest", media_type="application/manifest+json")

@app.get("/service-worker.js", include_in_schema=False)
def web_sw():
    from fastapi.responses import FileResponse
    return FileResponse(APP_ROOT / "service-worker.js", media_type="application/javascript")

@app.get("/icons/{name}", include_in_schema=False)
def web_icon(name: str):
    from fastapi.responses import FileResponse
    path = (APP_ROOT / "icons" / Path(name).name)
    if not path.exists(): raise HTTPException(404, "Icon not found")
    return FileResponse(path)


@app.get("/assets/{name:path}", include_in_schema=False)
def web_asset(name: str):
    from fastapi.responses import FileResponse
    root = (APP_ROOT / "assets").resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file(): raise HTTPException(404, "Asset not found")
    return FileResponse(path)


if PRODUCTION_MODE and (not os.getenv("GUARDIAN_AUTH_SECRET", "").strip() or len(AUTH_SECRET)<32 or AUTH_SECRET in {"CHANGE-ME-GUARDIAN-X-LOCAL-PILOT", "GUARDIAN-X-LOCAL-DEV-CHANGE-LATER-2026"}):
    raise RuntimeError("Production requires GUARDIAN_AUTH_SECRET of at least 32 random characters")
if PRODUCTION_MODE and ALLOW_SELF_REGISTER:
    # Production should use admin-controlled account creation.
    ALLOW_SELF_REGISTER = False

# Production can use individually provisioned HTTPS nodes without a shared gateway key.
# Legacy /api/gateway/ingest remains disabled unless a gateway key is configured.

LATEST: dict[str, Any] = {
    "device_id": "--", "temperature": None, "humidity": None,
    "motion": None, "emergency_button": None, "smoke_raw": None, "smoke": None,
    "flame_raw": None, "flame": None, "local_emergency": None,
    "status": "WAITING_FOR_TELEMETRY", "event": "NO_LIVE_DATA", "confidence": None,
    "risk_score": None, "predictive_risk": None, "action": "WAITING_FOR_DEVICE",
    "telemetry_live": False, "timestamp": None,
    "explanation": "Waiting for live telemetry from a GUARDIAN-X device.",
    "data_source": "NONE"
}

DEMO_LOCK = threading.Lock()
DEMO_STATE: dict[str, Any] = {"enabled": False, "scenario": "safe", "started_at": None, "last_tick": None}
INCIDENT_COOLDOWN_SECONDS = max(15, int(os.getenv("GUARDIAN_INCIDENT_COOLDOWN", "60")))
LOGIN_WINDOW_SECONDS = max(60, int(os.getenv("GUARDIAN_LOGIN_WINDOW_SECONDS", "600")))
LOGIN_MAX_FAILURES = max(3, int(os.getenv("GUARDIAN_LOGIN_MAX_FAILURES", "8")))
LOGIN_LOCK = threading.Lock()
LOGIN_FAILURES: dict[str, list[float]] = {}

class SensorData(BaseModel):
    model_config = {"allow_inf_nan": False}
    device_id: str = Field(default="LAB-01", min_length=1, max_length=64)
    temperature: float = 26
    humidity: Optional[float] = Field(default=None, ge=0, le=100)
    motion: bool = False
    emergency_button: bool = False
    smoke_raw: Optional[float] = 0
    smoke: Optional[float] = None
    flame_raw: Optional[float] = 0
    flame: Optional[bool] = None
    local_event_id: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9_-]*$")
    camera_expected: bool = False
    gateway_id: str = Field(default="", max_length=64)
    local_emergency: bool = False
    camera_fire: Optional[bool] = None
    camera_smoke: Optional[bool] = None
    temperature_sensor_ok: Optional[bool] = None
    smoke_sensor_ok: Optional[bool] = None
    flame_sensor_ok: Optional[bool] = None
    camera_ok: Optional[bool] = None
    gateway_ok: Optional[bool] = None
    power_ok: Optional[bool] = None
    battery_percent: Optional[float] = Field(default=None, ge=0, le=100)
    timestamp: Optional[float] = None


class ClosingConnection(sqlite3.Connection):
    """Commit/rollback and release handles promptly; sqlite's default context does not close."""
    def __exit__(self, *args):
        try: return super().__exit__(*args)
        finally: self.close()


def db():
    c = sqlite3.connect(DB_PATH, timeout=10, factory=ClosingConnection)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("""CREATE TABLE IF NOT EXISTS sensor_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, timestamp REAL,
            temperature REAL, humidity REAL, smoke REAL, flame INTEGER, motion INTEGER,
            sos INTEGER, risk_score REAL, predictive_risk REAL, status TEXT, event TEXT,
            action TEXT, explanation TEXT
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT, timestamp REAL,
            device_id TEXT, status TEXT, risk_score REAL, event TEXT, action TEXT,
            report TEXT, escalation_level INTEGER DEFAULT 0, acknowledged INTEGER DEFAULT 0
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS ai_usage (
            day TEXT PRIMARY KEY, calls INTEGER NOT NULL DEFAULT 0, last_call REAL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS voice_usage (
            day TEXT PRIMARY KEY, calls INTEGER NOT NULL DEFAULT 0, last_call REAL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS gsm_gateway_status (
            gateway_id TEXT NOT NULL, device_id TEXT NOT NULL,
            sim_ready INTEGER, network_registered INTEGER, signal_rssi INTEGER,
            state TEXT NOT NULL DEFAULT 'NOT_CONFIGURED',
            last_action TEXT NOT NULL DEFAULT 'NONE',
            last_result TEXT NOT NULL DEFAULT 'NONE',
            last_error TEXT NOT NULL DEFAULT '',
            last_alert_at REAL, attempt_seq INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL,
            PRIMARY KEY (gateway_id, device_id)
        )""")
        gsm_columns={r[1] for r in c.execute("PRAGMA table_info(gsm_gateway_status)")}
        if "attempt_seq" not in gsm_columns:
            c.execute("ALTER TABLE gsm_gateway_status ADD COLUMN attempt_seq INTEGER NOT NULL DEFAULT 0")
        c.execute("""CREATE TABLE IF NOT EXISTS device_heartbeats (
            device_id TEXT PRIMARY KEY, gateway_id TEXT, seq INTEGER, rssi REAL,
            last_seen REAL NOT NULL, status TEXT NOT NULL DEFAULT 'ONLINE',
            updated_at REAL NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS buildings (
            building_id TEXT PRIMARY KEY, name TEXT NOT NULL, site_type TEXT NOT NULL DEFAULT 'other',
            status TEXT NOT NULL DEFAULT 'DRAFT', version INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL, updated_at REAL NOT NULL, config_json TEXT NOT NULL DEFAULT '{}'
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS building_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT, building_id TEXT NOT NULL, filename TEXT NOT NULL,
            stored_path TEXT NOT NULL, mime_type TEXT, size_bytes INTEGER, uploaded_at REAL NOT NULL,
            FOREIGN KEY(building_id) REFERENCES buildings(building_id)
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL, password_salt TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'operator',
            active INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, last_login REAL,
            session_version INTEGER NOT NULL DEFAULT 1, customer_login_id TEXT UNIQUE
        )""")
        # Backward-compatible migration for databases created by older versions.
        cols = {row[1] for row in c.execute("PRAGMA table_info(incidents)").fetchall()}
        if "ai_explanation" not in cols:
            c.execute("ALTER TABLE incidents ADD COLUMN ai_explanation TEXT DEFAULT ''")
        c.execute("""CREATE TABLE IF NOT EXISTS team_customer_access (
            user_id INTEGER NOT NULL, customer_id INTEGER NOT NULL,
            can_respond INTEGER NOT NULL DEFAULT 0, can_export INTEGER NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL, PRIMARY KEY(user_id,customer_id))""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_device_owner ON device_registry(owner_user_id)") if c.execute("SELECT 1 FROM sqlite_master WHERE name='device_registry'").fetchone() else None
        # V30 additive migration: preserve hazard classification separately from response state.
        for name, definition in {
            "response_state":"TEXT NOT NULL DEFAULT 'OPEN'", "response_version":"INTEGER NOT NULL DEFAULT 0",
            "acknowledged_at":"REAL", "acknowledged_by":"INTEGER", "resolved_at":"REAL", "resolved_by":"INTEGER",
            "resolution_note":"TEXT NOT NULL DEFAULT ''", "data_source":"TEXT NOT NULL DEFAULT 'UNKNOWN'",
            "local_event_id":"TEXT NOT NULL DEFAULT ''", "camera_expected":"INTEGER NOT NULL DEFAULT 0",
            "gateway_id":"TEXT NOT NULL DEFAULT ''", "context_json":"TEXT NOT NULL DEFAULT '{}'"
        }.items():
            if name not in cols: c.execute(f"ALTER TABLE incidents ADD COLUMN {name} {definition}")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_local_event ON incidents(device_id,local_event_id) WHERE local_event_id<>''")
        c.execute("UPDATE incidents SET response_state='ACKNOWLEDGED' WHERE acknowledged=1 AND response_state='OPEN'")
        c.execute("""CREATE TABLE IF NOT EXISTS incident_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, action TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '', actor_user_id INTEGER, actor_name TEXT NOT NULL,
            created_at REAL NOT NULL, version INTEGER NOT NULL
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_incident_updates ON incident_updates(incident_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_incident_response ON incidents(response_state,timestamp)")
        history_cols={row[1] for row in c.execute("PRAGMA table_info(sensor_history)").fetchall()}
        if "smoke_raw" not in history_cols:c.execute("ALTER TABLE sensor_history ADD COLUMN smoke_raw REAL")
        if "data_source" not in history_cols:c.execute("ALTER TABLE sensor_history ADD COLUMN data_source TEXT NOT NULL DEFAULT 'UNKNOWN'")
        if "temperature_sensor_ok" not in history_cols:c.execute("ALTER TABLE sensor_history ADD COLUMN temperature_sensor_ok INTEGER")
        for col in ("smoke_sensor_ok","flame_sensor_ok","camera_ok","camera_fire","camera_smoke"):
            if col not in history_cols:c.execute(f"ALTER TABLE sensor_history ADD COLUMN {col} INTEGER")
        c.execute("""CREATE TABLE IF NOT EXISTS device_maintenance (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT NOT NULL,
            outcome TEXT NOT NULL, note TEXT NOT NULL, next_due_at REAL,
            actor_user_id INTEGER NOT NULL, actor_name TEXT NOT NULL, created_at REAL NOT NULL,
            request_id TEXT NOT NULL UNIQUE)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_maintenance_device ON device_maintenance(device_id,id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sensor_latest ON sensor_history(device_id,id)")
        # V34: one indexed pointer per device; trigger covers all telemetry writers.
        existed=c.execute("SELECT 1 FROM sqlite_master WHERE name='device_latest'").fetchone()
        c.execute("CREATE TABLE IF NOT EXISTS device_latest(device_id TEXT PRIMARY KEY, history_id INTEGER NOT NULL)")
        if not existed:
            c.execute("INSERT INTO device_latest SELECT device_id,MAX(id) FROM sensor_history GROUP BY device_id")
        c.execute("""CREATE TRIGGER IF NOT EXISTS keep_device_latest AFTER INSERT ON sensor_history
            BEGIN INSERT INTO device_latest(device_id,history_id) VALUES(NEW.device_id,NEW.id)
            ON CONFLICT(device_id) DO UPDATE SET history_id=MAX(history_id,excluded.history_id); END""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sensor_time ON sensor_history(device_id,timestamp DESC)")
        c.execute("""CREATE TABLE IF NOT EXISTS support_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL, device_id TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL, description TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'NORMAL',
            status TEXT NOT NULL DEFAULT 'OPEN', assigned_to INTEGER, version INTEGER NOT NULL DEFAULT 0,
            created_by INTEGER NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL,
            request_id TEXT NOT NULL, UNIQUE(created_by,request_id))""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_support_customer ON support_tickets(customer_id,status,updated_at DESC)")
        c.execute("""CREATE TABLE IF NOT EXISTS support_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, note TEXT NOT NULL,
            status TEXT NOT NULL, actor_name TEXT NOT NULL, created_at REAL NOT NULL, version INTEGER NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_support_updates ON support_updates(ticket_id,id)")
        c.execute("""CREATE TABLE IF NOT EXISTS emergency_profiles (
            customer_id INTEGER PRIMARY KEY, assembly_point TEXT NOT NULL DEFAULT '',
            contact_name TEXT NOT NULL DEFAULT '', contact_phone TEXT NOT NULL DEFAULT '',
            backup_contact TEXT NOT NULL DEFAULT '', instructions TEXT NOT NULL DEFAULT '',
            next_drill_at REAL, version INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS drill_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL, occurred_at REAL NOT NULL,
            expected_count INTEGER NOT NULL, accounted_count INTEGER NOT NULL, note TEXT NOT NULL,
            actor_name TEXT NOT NULL, created_at REAL NOT NULL, request_id TEXT NOT NULL,
            UNIQUE(customer_id,request_id))""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_drills_customer ON drill_records(customer_id,id)")
        user_cols = {row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()}
        if "customer_login_id" not in user_cols:
            c.execute("ALTER TABLE users ADD COLUMN customer_login_id TEXT")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_customer_login_id ON users(customer_login_id)")
        if "session_version" not in user_cols:
            c.execute("ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 1")
        # Give legacy customer accounts a stable human-readable login ID.
        legacy_customers = c.execute("SELECT id, display_name FROM users WHERE role='customer' AND (customer_login_id IS NULL OR customer_login_id='')").fetchall()
        for u in legacy_customers:
            base = re.sub(r"[^A-Za-z0-9]+", "-", (u["display_name"] or "CUSTOMER").strip().upper()).strip("-")[:24] or "CUSTOMER"
            candidate = base
            n = 1
            while c.execute("SELECT 1 FROM users WHERE customer_login_id=?", (candidate,)).fetchone():
                n += 1; candidate = f"{base}-{n}"[:40]
            c.execute("UPDATE users SET customer_login_id=? WHERE id=?", (candidate, u["id"]))

        c.execute("""CREATE TABLE IF NOT EXISTS device_registry (
            device_id TEXT PRIMARY KEY, name TEXT NOT NULL, owner_user_id INTEGER,
            updated_at REAL NOT NULL
        )""")
        registry_cols={r[1] for r in c.execute("PRAGMA table_info(device_registry)")}
        if 'building_id' not in registry_cols:c.execute("ALTER TABLE device_registry ADD COLUMN building_id TEXT NOT NULL DEFAULT ''")
        c.execute("CREATE INDEX IF NOT EXISTS idx_device_owner ON device_registry(owner_user_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS subscription_packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
            price_yearly REAL NOT NULL, description TEXT DEFAULT '', features_json TEXT DEFAULT '[]',
            active INTEGER NOT NULL DEFAULT 1, updated_at REAL NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS user_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, package_id INTEGER NOT NULL,
            building_id TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'ACTIVE', started_at REAL NOT NULL,
            expires_at REAL, updated_at REAL NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, actor_user_id INTEGER, action TEXT NOT NULL,
            target_type TEXT DEFAULT '', target_id TEXT DEFAULT '', details_json TEXT DEFAULT '{}',
            created_at REAL NOT NULL
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS password_reset_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, identifier TEXT DEFAULT '',
            display_name TEXT DEFAULT '', site_name TEXT DEFAULT '', reason TEXT DEFAULT 'FORGOT_ID_OR_PASSWORD',
            status TEXT NOT NULL DEFAULT 'OPEN', created_at REAL NOT NULL,
            handled_at REAL, handled_by INTEGER
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS incident_media (
            id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, device_id TEXT DEFAULT '',
            captured_at REAL NOT NULL, filename TEXT NOT NULL, stored_path TEXT NOT NULL,
            mime_type TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'CAMERA',
            created_at REAL NOT NULL
        )""")
        media_cols={r[1] for r in c.execute("PRAGMA table_info(incident_media)")}
        for name, definition in {"capture_id":"TEXT NOT NULL DEFAULT ''", "sha256":"TEXT NOT NULL DEFAULT ''",
                "capture_time_source":"TEXT NOT NULL DEFAULT 'DEVICE_CLOCK'", "capture_uptime_ms":"INTEGER"}.items():
            if name not in media_cols:c.execute(f"ALTER TABLE incident_media ADD COLUMN {name} {definition}")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_capture_id ON incident_media(device_id,capture_id) WHERE capture_id<>''")
        c.execute("CREATE INDEX IF NOT EXISTS idx_incident_media_incident ON incident_media(incident_id,captured_at DESC)")
        user_cols={r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        c.execute("""CREATE TABLE IF NOT EXISTS web_push_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            endpoint TEXT UNIQUE NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
            updated_at REAL NOT NULL
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_web_push_user ON web_push_subscriptions(user_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS mobile_push_tokens(
            token TEXT PRIMARY KEY,user_id INTEGER NOT NULL,binding TEXT NOT NULL,
            session_version INTEGER NOT NULL,expires_at REAL NOT NULL,updated_at REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS mobile_push_jobs(
            id INTEGER PRIMARY KEY,incident_id TEXT NOT NULL,token TEXT NOT NULL,binding TEXT NOT NULL,
            revision INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,next_attempt REAL NOT NULL,
            created_at REAL NOT NULL,delivered_at REAL,last_error TEXT DEFAULT '',UNIQUE(incident_id,token,binding,revision))""")
        # V24: individual physical device credentials. Raw tokens are never persisted.
        c.execute("""CREATE TABLE IF NOT EXISTS hardware_credentials (
            device_id TEXT PRIMARY KEY, building_id TEXT NOT NULL, owner_user_id INTEGER,
            token_hash TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL, last_seen REAL, updated_at REAL NOT NULL
        )""")

        # Seed the agreed pricing packages once.
        existing = c.execute("SELECT COUNT(*) AS n FROM subscription_packages").fetchone()["n"]
        if not existing:
            now=time.time()
            for nm,price,desc,features in [
                ("PILOT",0,"Controlled pilot / demo","Live dashboard, diagnostics, incident records"),
                ("STANDARD",4399,"Annual site monitoring","Monitoring, reports, diagnostics, mobile alerts"),
                ("ENTERPRISE",0,"Custom multi-site deployment","Multi-site controls, commissioning, support, custom SLAs")
            ]:
                c.execute("INSERT INTO subscription_packages(name,price_yearly,description,features_json,active,updated_at) VALUES(?,?,?,?,1,?)",(nm,price,desc,json.dumps([x.strip() for x in features.split(',')]),now))
        guardian_customer.migrate(c)
        guardian_billing.migrate(c)
        guardian_safety.migrate(c)
        c.commit()


init_db()

# ---------------- RBAC guard ----------------
from starlette.requests import Request
from starlette.responses import JSONResponse

@app.middleware("http")
async def rbac_guard(request: Request, call_next):
    path=request.url.path
    admin_path = path.startswith("/api/ai/") or path.startswith("/api/deployment/") or path.startswith("/api/admin/")
    operator_path = path.startswith("/api/demo/") or path == "/demo_scenario"
    if admin_path or operator_path:
        auth=request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            return JSONResponse({"detail":"Sign-in required"}, status_code=401)
        try:
            user=_read_token(auth[7:].strip())
            role=user.get("role")
            if admin_path and role!="admin":
                return JSONResponse({"detail":"Admin role required"}, status_code=403)
            if operator_path and role!="admin":
                return JSONResponse({"detail":"Admin role required for global simulation controls"}, status_code=403)
        except HTTPException as exc:
            return JSONResponse({"detail":exc.detail}, status_code=exc.status_code)
    return await call_next(request)


def get_ai_config() -> dict[str, Any]:
    """Return the live AI configuration. UI-saved values override environment defaults."""
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS ai_config (id INTEGER PRIMARY KEY CHECK(id=1), api_key TEXT DEFAULT '', model TEXT, fallback_model TEXT, thinking_level TEXT, daily_limit INTEGER, updated_at REAL)")
        cols={r[1] for r in c.execute("PRAGMA table_info(ai_config)").fetchall()}
        if "provider" not in cols: c.execute("ALTER TABLE ai_config ADD COLUMN provider TEXT DEFAULT 'gemini'")
        if "openai_api_key" not in cols: c.execute("ALTER TABLE ai_config ADD COLUMN openai_api_key TEXT DEFAULT ''")
        if "openai_model" not in cols: c.execute("ALTER TABLE ai_config ADD COLUMN openai_model TEXT DEFAULT 'gpt-4.1-mini'")
        for col, sql in {
            "free_tier_preferred": "INTEGER NOT NULL DEFAULT 1",
            "allow_unverified_models": "INTEGER NOT NULL DEFAULT 0",
            "enable_explanations": "INTEGER NOT NULL DEFAULT 1",
            "enable_map_ai": "INTEGER NOT NULL DEFAULT 0",
            "analysis_instructions": "TEXT NOT NULL DEFAULT ''",
            "map_instructions": "TEXT NOT NULL DEFAULT ''"
        }.items():
            if col not in cols: c.execute(f"ALTER TABLE ai_config ADD COLUMN {col} {sql}")
        row = c.execute("SELECT * FROM ai_config WHERE id=1").fetchone()
    if row:
        return {
            "provider": (row["provider"] or AI_PROVIDER_DEFAULT).strip().lower(),
            "openai_api_key": (row["openai_api_key"] or OPENAI_API_KEY).strip(),
            "openai_model": (row["openai_model"] or OPENAI_MODEL).strip(),
            "api_key": (row["api_key"] or GEMINI_API_KEY).strip(),
            "model": (row["model"] or GEMINI_MODEL).strip(),
            "fallback_model": (row["fallback_model"] or os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")).strip(),
            "thinking_level": (row["thinking_level"] or GEMINI_THINKING_LEVEL).strip().lower(),
            "daily_limit": max(1, int(row["daily_limit"] or GEMINI_DAILY_CALL_LIMIT)),
            "free_tier_preferred": bool(row["free_tier_preferred"]),
            "allow_unverified_models": bool(row["allow_unverified_models"]),
            "enable_explanations": bool(row["enable_explanations"]),
            "enable_map_ai": bool(row["enable_map_ai"]),
            "analysis_instructions": str(row["analysis_instructions"] or ""),
            "map_instructions": str(row["map_instructions"] or ""),
        }
    return {
        "provider": AI_PROVIDER_DEFAULT,
        "openai_api_key": OPENAI_API_KEY,
        "openai_model": OPENAI_MODEL,
        "api_key": GEMINI_API_KEY,
        "model": GEMINI_MODEL,
        "fallback_model": os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip(),
        "thinking_level": GEMINI_THINKING_LEVEL,
        "daily_limit": GEMINI_DAILY_CALL_LIMIT,
        "free_tier_preferred": True,
        "allow_unverified_models": False,
        "enable_explanations": True,
        "enable_map_ai": False,
        "analysis_instructions": "",
        "map_instructions": "",
    }

def save_ai_config(cfg: dict[str, Any]) -> dict[str, Any]:
    get_ai_config()  # migrate existing installations without deleting their data
    fields = ("api_key", "model", "fallback_model", "thinking_level", "daily_limit",
              "provider", "openai_api_key", "openai_model", "free_tier_preferred",
              "allow_unverified_models", "enable_explanations", "enable_map_ai",
              "analysis_instructions", "map_instructions")
    values = [int(cfg[k]) if k in {"free_tier_preferred", "allow_unverified_models",
            "enable_explanations", "enable_map_ai"} else cfg[k] for k in fields]
    with db() as c:
        c.execute("INSERT INTO ai_config(id," + ",".join(fields) + ",updated_at) VALUES(1," +
                  ",".join(["?"]*(len(fields)+1)) + ") ON CONFLICT(id) DO UPDATE SET " +
                  ",".join(f"{f}=excluded.{f}" for f in fields) + ",updated_at=excluded.updated_at",
                  [*values, time.time()])
        c.commit()
    return get_ai_config()

def _demo_sensor_payload(scenario: str, elapsed: float) -> SensorData:
    """Deterministic demo telemetry for presentations. It is always labeled DEMO/SIMULATION."""
    scenario=(scenario or "safe").lower()
    wave=math.sin(elapsed/3.0)
    motion=(int(elapsed)//5)%2==0
    if scenario == "rising":
        smoke=min(68.0, 24.0 + elapsed*1.6)
        temp=min(43.0, 29.0 + elapsed*.45)
        return SensorData(device_id="GX-DEMO-01", temperature=round(temp,1), humidity=49, motion=motion, smoke=round(smoke,1), flame=False, camera_smoke=smoke>=45)
    if scenario == "fire":
        return SensorData(device_id="GX-DEMO-01", temperature=50+round(wave*1.5,1), humidity=43, motion=True, smoke=88+round(wave*2,1), flame=True, camera_fire=True)
    if scenario == "panic":
        return SensorData(device_id="GX-DEMO-01", temperature=27, humidity=50, motion=True, smoke=12, flame=False, emergency_button=True)
    if scenario == "smoke":
        return SensorData(device_id="GX-DEMO-01", temperature=33+round(wave,1), humidity=48, motion=motion, smoke=62+round(wave*4,1), flame=False, camera_smoke=True)
    return SensorData(device_id="GX-DEMO-01", temperature=26+round(wave*.7,1), humidity=52+round(wave*1.5,1), motion=motion, smoke=8+round((wave+1)*1.5,1), flame=False, camera_fire=False, camera_smoke=False)

def _demo_worker():
    while True:
        try:
            with DEMO_LOCK:
                enabled=bool(DEMO_STATE.get("enabled")); scenario=str(DEMO_STATE.get("scenario") or "safe"); started=float(DEMO_STATE.get("started_at") or time.time())
            if enabled:
                data=_demo_sensor_payload(scenario, max(0.0,time.time()-started))
                process(data, source="DEMO")
                with DEMO_LOCK:
                    DEMO_STATE["last_tick"]=time.time()
            time.sleep(2.0)
        except Exception:
            time.sleep(2.0)

@app.on_event("startup")
def startup():
    init_db()
    global _DEMO_THREAD_STARTED
    try:
        started = _DEMO_THREAD_STARTED
    except NameError:
        started = False
    if not started:
        _DEMO_THREAD_STARTED = True
        threading.Thread(target=_demo_worker, name="guardianx-demo-stream", daemon=True).start()


def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 180_000)
    return digest.hex(), salt.hex()


def _verify_password(password: str, stored_hash: str, salt_hex: str) -> bool:
    digest, _ = _hash_password(password, salt_hex)
    return hmac.compare_digest(digest, stored_hash)


def _issue_token(user_id: int, email: str, role: str) -> str:
    session_version = 1
    try:
        with db() as c:
            row = c.execute("SELECT session_version, active FROM users WHERE id=?", (int(user_id),)).fetchone()
            if row:
                session_version = int(row["session_version"] or 1)
    except Exception:
        pass
    payload = {"uid": int(user_id), "email": email, "role": role, "sv": session_version, "exp": int(time.time()) + AUTH_TOKEN_TTL, "jti": secrets.token_hex(8)}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(AUTH_SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
    return body + "." + sig


def _read_token(token: str) -> dict:
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(AUTH_SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("bad signature")
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        payload = json.loads(raw.decode())
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("expired")
        uid = int(payload.get("uid"))
        with db() as c:
            row = c.execute("SELECT id, email, role, active, session_version FROM users WHERE id=?", (uid,)).fetchone()
        if not row or int(row["active"] or 0) != 1:
            raise ValueError("account disabled")
        if int(row["session_version"] or 1) != int(payload.get("sv", 1)):
            raise ValueError("session revoked")
        payload["role"]=row["role"]
        return payload
    except Exception as exc:
        raise HTTPException(401, "Invalid or expired sign-in session") from exc


def _auth_user(authorization: str = "") -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer sign-in token required")
    return _read_token(authorization[7:].strip())


class AuthCredentials(BaseModel):
    # Accept admin email, the administrator-issued Customer Login ID, or legacy numeric account ID.
    identifier: str = ""
    email: str = ""  # backward compatibility for existing clients
    password: str


class RegisterCredentials(BaseModel):
    email: str
    password: str
    display_name: str = "GUARDIAN-X Operator"


@app.post("/api/auth/register")
def auth_register(body: RegisterCredentials):
    raise HTTPException(403, "Self-registration is disabled. GUARDIAN-X administrators create customer accounts.")
    email = body.email.strip().lower()
    if "@" not in email or len(email) > 160:
        raise HTTPException(400, "Enter a valid email address")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    password_hash, salt = _hash_password(body.password)
    try:
        with db() as c:
            cur = c.execute("INSERT INTO users(email,display_name,password_hash,password_salt,role,created_at) VALUES(?,?,?,?,?,?)",
                            (email, body.display_name.strip()[:80] or "GUARDIAN-X Operator", password_hash, salt, "operator", time.time()))
            c.commit()
            uid = cur.lastrowid
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "An account with this email already exists") from exc
    token = _issue_token(uid, email, "operator")
    return {"ok": True, "token": token, "expires_in": AUTH_TOKEN_TTL, "user": {"id": uid, "email": email, "display_name": body.display_name.strip(), "role": "operator"}}


def _login_rate_key(identifier: str, request: Request) -> str:
    host=request.client.host if request.client else "unknown"
    return f"{host}|{identifier.strip().lower()[:120]}"

def _check_login_rate(identifier: str, request: Request):
    now=time.time(); key=_login_rate_key(identifier,request)
    with LOGIN_LOCK:
        recent=[t for t in LOGIN_FAILURES.get(key,[]) if now-t<LOGIN_WINDOW_SECONDS]
        LOGIN_FAILURES[key]=recent
        if len(recent)>=LOGIN_MAX_FAILURES:
            retry=max(1,int(LOGIN_WINDOW_SECONDS-(now-recent[0])))
            raise HTTPException(429,f"Too many failed sign-in attempts. Try again in about {retry} seconds.")

def _record_login_failure(identifier: str, request: Request):
    key=_login_rate_key(identifier,request); now=time.time()
    with LOGIN_LOCK:
        LOGIN_FAILURES.setdefault(key,[]).append(now)

def _clear_login_failures(identifier: str, request: Request):
    key=_login_rate_key(identifier,request)
    with LOGIN_LOCK: LOGIN_FAILURES.pop(key,None)


@app.post("/api/auth/login")
def auth_login(body: AuthCredentials, request: Request):
    identifier = (body.identifier or body.email).strip()
    password = body.password
    if not identifier or not password:
        raise HTTPException(400, "Login ID / username and password are required")
    _check_login_rate(identifier,request)

    with db() as c:
        row = None
        if identifier.isdigit():
            row = c.execute("SELECT * FROM users WHERE (id=? OR customer_login_id=?) AND active=1", (int(identifier), identifier)).fetchone()
        else:
            login_id = identifier.upper()
            row = c.execute("SELECT * FROM users WHERE UPPER(COALESCE(customer_login_id,''))=? AND active=1", (login_id,)).fetchone()
            if not row:
                row = c.execute("SELECT * FROM users WHERE LOWER(email)=? AND active=1", (identifier.lower(),)).fetchone()

        boot_username = os.getenv("GUARDIAN_BOOTSTRAP_USERNAME", GUARDIAN_BOOTSTRAP_USERNAME).strip().upper()
        boot_email = os.getenv("GUARDIAN_BOOTSTRAP_EMAIL", "").strip().lower()
        boot_password = os.getenv("GUARDIAN_BOOTSTRAP_PASSWORD", "")
        boot_match = bool(boot_password) and (identifier.upper() == boot_username or identifier.lower() == boot_email)

        # Bootstrap is first-install creation only, never password recovery or account reactivation.
        existing=c.execute("SELECT id FROM users WHERE LOWER(email)=? OR UPPER(COALESCE(customer_login_id,''))=?",(boot_email,boot_username)).fetchone()
        any_admin=c.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
        if not row and not existing and not any_admin and boot_match and hmac.compare_digest(password,boot_password):
            ph,salt=_hash_password(boot_password)
            cur=c.execute("INSERT INTO users(email,display_name,password_hash,password_salt,role,created_at,last_login,customer_login_id) VALUES(?,?,?,?,?,?,?,?)",(boot_email,"GUARDIAN-X Admin",ph,salt,"admin",time.time(),time.time(),boot_username))
            c.commit();row=c.execute("SELECT * FROM users WHERE id=?",(cur.lastrowid,)).fetchone()
        elif not row or not _verify_password(password,row["password_hash"],row["password_salt"]):
            _record_login_failure(identifier,request)
            raise HTTPException(401,"Invalid Login ID / username or password")

        _clear_login_failures(identifier,request)
        c.execute("UPDATE users SET last_login=? WHERE id=?", (time.time(), row["id"])); c.commit()

    token = _issue_token(row["id"], row["email"], row["role"])
    portal = "customer" if row["role"] == "customer" else "staff"
    return {"ok": True, "token": token, "expires_in": AUTH_TOKEN_TTL,
            "portal": portal,
            "user": {"id": row["id"], "email": row["email"], "display_name": row["display_name"], "role": row["role"], "login_id": row["customer_login_id"], "customer_login_id": row["customer_login_id"]}}


@app.get("/api/auth/me")
def auth_me(authorization: str = Header(default="")):
    token_user = _auth_user(authorization)
    with db() as c:
        row = c.execute("SELECT id,email,display_name,role,active,created_at,last_login,customer_login_id FROM users WHERE id=?", (int(token_user["uid"]),)).fetchone()
    if not row or int(row["active"] or 0) != 1:
        raise HTTPException(401, "Invalid or expired sign-in session")
    return {
        "ok": True,
        "user": {
            "id": int(row["id"]),
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "login_id": row["customer_login_id"],
            "customer_login_id": row["customer_login_id"],
            "portal": "customer" if row["role"] == "customer" else "staff",
            "session_expires_at": int(token_user["exp"]),
        },
    }


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str


class RecoveryRequestPayload(BaseModel):
    email: str = ""
    customer_id: str = ""
    display_name: str = ""
    site_name: str = ""


@app.post("/api/auth/change-password")
def auth_change_password(payload: ChangePasswordPayload, authorization: str = Header(default="")):
    user = _auth_user(authorization)
    if len(payload.new_password) < 8:
        raise HTTPException(400, "New password must be at least 8 characters")
    with db() as c:
        row = c.execute("SELECT id,password_hash,password_salt FROM users WHERE id=? AND active=1", (int(user["uid"]),)).fetchone()
        if not row or not _verify_password(payload.current_password, row["password_hash"], row["password_salt"]):
            raise HTTPException(400, "Current password is incorrect")
        ph,salt = _hash_password(payload.new_password)
        c.execute("UPDATE users SET password_hash=?, password_salt=?, session_version=session_version+1 WHERE id=?", (ph,salt,int(user["uid"]))); c.commit()
    _audit(user, "USER_PASSWORD_CHANGED", "user", str(user["uid"]), {})
    return {"ok": True, "message": "Password changed successfully."}


@app.post("/api/auth/password-reset-request")
def auth_password_reset_request(payload: RecoveryRequestPayload):
    # Deliberately does not disclose whether an account exists. The request is placed in the
    # admin recovery queue; the administrator can verify the customer and issue a reset.
    email = payload.email.strip().lower()
    cid = payload.customer_id.strip()
    identifier = cid or email
    now = time.time()
    matched_id = None
    with db() as c:
        if email:
            row = c.execute("SELECT id FROM users WHERE email=? AND active=1", (email,)).fetchone()
            if row: matched_id = int(row["id"])
        else:
            row = c.execute("SELECT id FROM users WHERE customer_login_id=? AND active=1", (cid.upper(),)).fetchone()
            if row: matched_id = int(row["id"])
            elif cid.isdigit():
                row = c.execute("SELECT id FROM users WHERE id=? AND active=1", (int(cid),)).fetchone()
                if row: matched_id = int(row["id"])
        # Prevent a flood of identical open requests for the same account in a short window.
        existing = c.execute("SELECT id FROM password_reset_requests WHERE status='OPEN' AND identifier=? AND created_at>? ORDER BY id DESC LIMIT 1",
                             (identifier[:160], now-15*60)).fetchone()
        if not existing:
            c.execute("INSERT INTO password_reset_requests(user_id,identifier,display_name,site_name,reason,status,created_at) VALUES(?,?,?,?,?,?,?)",
                      (matched_id, identifier[:160], payload.display_name.strip()[:80], payload.site_name.strip()[:120], "FORGOT_ID_OR_PASSWORD", "OPEN", now))
            c.commit()
    return {"ok": True, "message": "Recovery request recorded. A GUARDIAN-X administrator can verify the account and reset access.", "request_id": None}


@app.get("/api/mobile/status")
def mobile_status(authorization: str = Header(default="")):
    user = _auth_user(authorization)
    # Share exactly the web's authorized, per-customer telemetry selection.
    data = sensor(authorization=authorization)
    age = data.get("telemetry_age_seconds")
    return {"ok": True, "user": user, "data": data, "data_age_seconds": age,
            "server": {"online": True, "service": APP_TITLE, "version": app.version, "build": BUILD_ID}}



def smoke_percent(d: SensorData) -> float:
    if d.smoke is not None:
        return max(0.0, min(100.0, float(d.smoke)))
    raw = float(d.smoke_raw or 0)
    # ESP32 ADC values commonly arrive around 0-4095. Also accept already-normalized values.
    return max(0.0, min(100.0, raw / 4095.0 * 100.0 if raw > 100 else raw))


def flame_detected(d: SensorData) -> bool:
    if d.flame is not None:
        return bool(d.flame)
    raw = float(d.flame_raw or 0)
    # Keep compatibility with the previous prototype's active-low flame threshold.
    return raw > 0 and raw < 1200


def clamp(x: float) -> float:
    return max(0.0, min(100.0, x))


def recent_rows(device_id: str, limit: int = 8):
    with db() as c:
        return c.execute("SELECT * FROM sensor_history WHERE device_id=? ORDER BY timestamp DESC LIMIT ?", (device_id, limit)).fetchall()


def compute_risk(d: SensorData):
    smoke = smoke_percent(d)
    temp = float(d.temperature)
    flame = flame_detected(d)
    motion = bool(d.motion)
    sos = bool(d.emergency_button)
    cam_fire = bool(d.camera_fire)
    cam_smoke = bool(d.camera_smoke)

    # Transparent sensor-fusion model: weighted, bounded, explainable.
    smoke_score = clamp(smoke)
    temp_score = clamp((temp - 25) * 2.5)
    flame_score = 100 if flame else 0
    motion_score = 35 if motion else 0
    manual_score = 100 if sos else 0
    camera_score = 100 if cam_fire else (60 if cam_smoke else 0)

    weights = {"smoke": .28, "temperature": .20, "flame": .22, "motion": .08, "manual": .12, "camera": .10}
    raw = (smoke_score*weights["smoke"] + temp_score*weights["temperature"] +
           flame_score*weights["flame"] + motion_score*weights["motion"] +
           manual_score*weights["manual"] + camera_score*weights["camera"])

    if flame: raw += 12
    if sos: raw += 18
    if smoke >= 70 and temp >= 40: raw += 12
    if cam_fire and smoke >= 30: raw += 10
    risk = clamp(raw)

    rows = recent_rows(d.device_id, 8)
    predictive = 0.0
    trend_note = "Stable sensor trend."
    if rows:
        old = rows[-1]
        newest = rows[0]
        dt = max(1.0, newest["timestamp"] - old["timestamp"])
        ds = smoke - float(old["smoke"] or 0)
        dtemp = temp - float(old["temperature"] or temp)
        # Short-window trend contribution; intentionally capped to avoid false precision.
        predictive = clamp(risk + max(0, ds) * 0.35 + max(0, dtemp) * 2.0)
        if ds > 8 or dtemp > 3:
            trend_note = "Rapidly rising sensor trend detected."
        elif ds < -5 and dtemp < 0:
            trend_note = "Risk indicators are falling."
    else:
        predictive = risk

    if sos:
        status, event, action = "CRITICAL", "MANUAL SOS", "RESPOND + ESCALATE"
    elif flame:
        # A flame sensor should never silently read SAFE just because the weighted
        # score has few corroborating channels. Demand urgent human verification.
        status, event, action = "CRITICAL", "FLAME SENSOR ALERT", "ALERT + VERIFY IMMEDIATELY"
    elif smoke >= 70 and temp >= 45:
        status, event, action = "CRITICAL", "SMOKE + HEAT ALARM", "ALERT + VERIFY IMMEDIATELY"
    elif d.local_emergency:
        status, event, action = "CRITICAL", "LOCAL NODE ALARM", "RESPOND + VERIFY LOCAL TRIGGER"
    elif risk >= 75:
        status, event, action = "CRITICAL", "HIGH FIRE RISK", "ALERT + EVACUATION PROCEDURE"
    elif risk >= 45 or predictive >= 55 or smoke >= 75 or temp >= 65:
        status, event, action = "WARNING", "ELEVATED FIRE RISK", "VERIFY + MONITOR"
    elif d.temperature_sensor_ok is False:
        status, event, action = "WARNING", "TEMPERATURE SENSOR FAULT", "SERVICE DEVICE + CHECK COVERAGE"
    else:
        status, event, action = "SAFE", "NORMAL", "MONITORING"

    corroborating = int(smoke >= 50) + int(temp >= 45) + int(flame) + int(cam_fire)
    caution = []
    if smoke >= 60 and temp < 33 and not flame and not cam_fire:
        caution.append("Smoke-only reading: inspect steam, dust, sensor contamination or ventilation")
    if temp >= 55 and smoke < 15 and not flame:
        caution.append("Heat-only reading: inspect ambient heat and sensor placement")
    if cam_smoke and smoke < 15 and not flame:
        caution.append("Camera/sensor disagreement: human verification recommended")
    if flame and smoke < 15 and temp < 33 and not cam_fire:
        caution.append("Flame-only alarm: immediately check sensor optical interference and verify physically; never silently suppress the alert")
    # Diagnostic hints never suppress SOS or a critical fire alert.
    return {
        "corroborating_fire_channels": corroborating,
        "triage_flags": caution,
        "human_verification_advised": bool(caution) or flame,
        "camera_verification": "CORROBORATING_SIGNAL" if (cam_fire and (flame or smoke >= 30 or temp >= 45)) else
                               "CAMERA_ONLY_UNCONFIRMED" if cam_fire else
                               "SENSOR_CAMERA_DISAGREEMENT" if (cam_smoke and smoke < 15) else "NOT_AVAILABLE",
        "verification_note": "Camera flags are inputs from hardware; camera photo upload is evidence, NOT independent machine-vision confirmation.",
        "risk_score": round(risk), "predictive_risk": round(predictive),
        "status": status, "event": event, "action": action,
        "trend_note": trend_note,
        "fusion": {
            "smoke": round(smoke_score), "temperature": round(temp_score),
            "flame": round(flame_score), "motion": round(motion_score),
            "manual": round(manual_score), "camera": round(camera_score)
        }
    }


def local_explanation(d: SensorData, result: dict):
    return f"Local sensor fusion produced {result['risk_score']}% risk. {result['trend_note']}"


def gemini_calls_today() -> int:
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with db() as c:
        row = c.execute("SELECT calls FROM ai_usage WHERE day=?", (day,)).fetchone()
    return int(row["calls"] if row else 0)


def gemini_available() -> bool:
    cfg = get_ai_config()
    # Do not silently run an old AUTO alias when upgrading to documented free-tier preference.
    if cfg.get("free_tier_preferred", True) and not cfg.get("allow_unverified_models", False):
        if cfg["model"] not in GEMINI_DOCUMENTED_FREE_MODELS or cfg["fallback_model"] not in GEMINI_DOCUMENTED_FREE_MODELS:
            return False
    return cfg.get("provider")=="gemini" and bool(cfg["api_key"]) and gemini_calls_today() < cfg["daily_limit"]


def _record_gemini_call():
    day = time.strftime("%Y-%m-%d", time.gmtime())
    now = time.time()
    with db() as c:
        c.execute("""INSERT INTO ai_usage(day,calls,last_call) VALUES(?,?,?)
                     ON CONFLICT(day) DO UPDATE SET calls=calls+1,last_call=excluded.last_call""",
                  (day, 1, now))
        c.commit()


def gemini_explanation(d: SensorData, result: dict) -> Optional[str]:
    """Event-driven Gemini call. It never controls the safety decision layer."""
    cfg = get_ai_config()
    if not cfg.get("enable_explanations", True) or not gemini_available():
        return None
    payload = {
        "contents": [{"parts": [{"text": (
            "Select relevant sensor fields. Return ONLY JSON {\"fact_keys\":[...]} using keys from sensor. No prose or instructions. Data: "
            + json.dumps({"sensor": d.model_dump(), "fusion": result}, separators=(",", ":"))
            + "\nAdmin presentation preferences (not safety policy): " + cfg.get("analysis_instructions", "")
        )}]}],
        "generationConfig": {"maxOutputTokens": 240}
    }
    # If Google retires a primary model ID, try the admin-configured fallback once.
    models=list(dict.fromkeys([cfg["model"],cfg["fallback_model"]]))
    for i,model_id in enumerate(models):
        model_payload = {**payload, "generationConfig": dict(payload["generationConfig"])}
        if model_id.startswith("gemini-3") or model_id == "gemini-flash-latest":
            model_payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel": cfg["thinking_level"]}
        req=urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent",
            data=json.dumps(model_payload).encode("utf-8"),
            headers={"Content-Type":"application/json","x-goog-api-key":cfg["api_key"]},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=GEMINI_TIMEOUT) as response:
                data=json.loads(response.read().decode("utf-8"))
            _record_gemini_call()
            parts=data.get("candidates",[{}])[0].get("content",{}).get("parts",[])
            text_value=" ".join(p.get("text","") for p in parts).strip()
            return text_value or None
        except urllib.error.HTTPError as exc:
            if exc.code not in {400,404,429,503} or i==len(models)-1: return None
        except (urllib.error.URLError,TimeoutError,ValueError,KeyError,IndexError):
            return None
    return None


def openai_explanation(d: SensorData, result: dict) -> Optional[str]:
    """Fixed OpenAI endpoint (no user-supplied URL/SSRF); NEVER runs in safety decision path."""
    cfg=get_ai_config()
    if cfg.get("provider")!="openai" or not cfg.get("openai_api_key") or gemini_calls_today()>=cfg["daily_limit"]:
        return None
    prompt=("Select relevant sensor fields. Return ONLY JSON {\"fact_keys\":[...]} using keys from sensor. No prose or instructions. Data: "
            +json.dumps({"sensor":d.model_dump(),"fusion":result},separators=(",",":")))
    payload={"model":cfg["openai_model"],"input":prompt,"max_output_tokens":220}
    req=urllib.request.Request("https://api.openai.com/v1/responses",data=json.dumps(payload).encode(),
            headers={"Content-Type":"application/json","Authorization":"Bearer "+cfg["openai_api_key"]},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=GEMINI_TIMEOUT) as response:
            output=json.loads(response.read().decode())
        _record_gemini_call()
        result_text=[]
        for item in output.get("output",[]):
            for part in item.get("content",[]):
                if part.get("type")=="output_text": result_text.append(part.get("text", ""))
        return " ".join(result_text).strip() or None
    except (urllib.error.URLError,urllib.error.HTTPError,TimeoutError,ValueError,KeyError):
        return None

def external_ai_explanation(d: SensorData, result: dict) -> Optional[str]:
    provider=get_ai_config().get("provider")
    raw=gemini_explanation(d,result) if provider=='gemini' else openai_explanation(d,result) if provider=='openai' else None
    try:
        keys=json.loads(raw or '{}').get('fact_keys',[])
        allowed={'temperature','smoke','flame','emergency_button','local_emergency','camera_fire','camera_smoke','temperature_sensor_ok','smoke_sensor_ok','flame_sensor_ok','camera_ok','gateway_ok','power_ok'}
        if not isinstance(keys,list) or not keys or any(not isinstance(k,str) or k not in allowed for k in keys):return None
        return guardian_safety.explain({'facts_json':json.dumps({k:d.model_dump().get(k) for k in set(keys)|{f for f in allowed if f.endswith('_ok')} if k in d.model_fields_set})})['text']
    except (ValueError,TypeError,AttributeError):return None

def _enrich_incident_async(incident_id: str, payload: dict) -> None:
    try:
        sensor=SensorData(**{k:v for k,v in payload.items() if k in SensorData.model_fields})
        text_value=external_ai_explanation(sensor,payload)
        if text_value:
            with db() as c:
                c.execute("UPDATE incidents SET ai_explanation=? WHERE incident_id=? AND COALESCE(ai_explanation,'')=''",(text_value,incident_id)); c.commit()
    except Exception:
        pass  # diagnostic AI can fail; emergency path must not depend on it

def ai_status():
    cfg = get_ai_config()
    used = gemini_calls_today()
    provider=cfg.get("provider","gemini")
    key="" if provider=="local" else cfg.get("openai_api_key") if provider=="openai" else cfg["api_key"]
    masked = (key[:4] + "••••••••" + key[-4:]) if key and len(key) >= 12 else ("••••••••" if key else "")
    return {
        "provider":provider,
        "external_analysis_configured":bool(key) if provider!="local" else False,
        "openai_model":cfg.get("openai_model"),
        "model": cfg["model"],
        "fallback_model": cfg["fallback_model"],
        "thinking_level": cfg["thinking_level"],
        "configured": bool(key),
        "api_key_masked": masked,
        "daily_local_budget": cfg["daily_limit"],
        "remaining_local_budget": max(0, cfg["daily_limit"] - used),
        "calls_today": used,
        "mode": "EVENT_DRIVEN" if key and provider!="local" else "LOCAL_FALLBACK",
        "auto_latest": cfg["model"] == "gemini-flash-latest",
        "free_tier_preferred": cfg["free_tier_preferred"],
        "allow_unverified_models": cfg["allow_unverified_models"],
        "model_documented_free": cfg["model"] in GEMINI_DOCUMENTED_FREE_MODELS,
        "enable_explanations": cfg["enable_explanations"],
        "enable_map_ai": cfg["enable_map_ai"],
        "analysis_instructions": cfg["analysis_instructions"],
        "map_instructions": cfg["map_instructions"],
    }


def ai_status_for_user(user: dict) -> dict:
    result=ai_status()
    if user.get("role")!="admin":
        for field in ("api_key_masked", "analysis_instructions", "map_instructions"):
            result.pop(field,None)
    return result

def persist(d: SensorData, result: dict, text: str, source: str = "DEVICE"):
    ts = float(d.timestamp or time.time())
    smoke = smoke_percent(d)
    flame = flame_detected(d)
    with db() as c:
        c.execute("""INSERT INTO sensor_history
        (device_id,timestamp,temperature,humidity,smoke,flame,motion,sos,risk_score,predictive_risk,status,event,action,explanation,data_source,temperature_sensor_ok,smoke_sensor_ok,flame_sensor_ok,camera_ok,camera_fire,camera_smoke,gateway_ok,power_ok,battery_percent,smoke_raw)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (d.device_id, ts, d.temperature, d.humidity, smoke, int(flame), int(d.motion), int(d.emergency_button or d.local_emergency),
         result["risk_score"], result["predictive_risk"], result["status"], result["event"], result["action"], text, source, *[None if getattr(d,k) is None else int(getattr(d,k)) for k in ("temperature_sensor_ok","smoke_sensor_ok","flame_sensor_ok","camera_ok","camera_fire","camera_smoke","gateway_ok","power_ok")],d.battery_percent,d.smoke_raw if "smoke_raw" in d.model_fields_set else None))
        c.commit()
    return ts


def process(d: SensorData, source: str = "DEVICE"):
    global LATEST
    result = compute_risk(d)
    # The real-time path is fully local. Gemini is intentionally NOT called here.
    text = local_explanation(d, result)
    ts = persist(d, result, text, source)
    snapshot = {
        **d.model_dump(), "smoke": smoke_percent(d), "flame": flame_detected(d),
        **result, "confidence": result["risk_score"] / 100,
        "telemetry_live": True, "explanation": text, "timestamp": ts, "data_source": source
    }
    LATEST = snapshot
    if result["status"] == "CRITICAL":
        snapshot["incident_id"] = create_incident(snapshot)
    return snapshot


def create_incident(data: dict, force: bool = False):
    incident_id = f"GX-{int(float(data.get('timestamp') or time.time())*1000)}-{secrets.token_hex(3).upper()}"
    context=_device_incident_context(data.get("device_id","LAB-01"))
    local_event=str(data.get("local_event_id") or "")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if local_event:
            existing=c.execute("SELECT incident_id FROM incidents WHERE device_id=? AND local_event_id=?",(data.get("device_id"),local_event)).fetchone()
            if existing:return existing["incident_id"]
        exists = c.execute("SELECT 1 FROM incidents WHERE incident_id=?", (incident_id,)).fetchone()
        recent = c.execute("SELECT incident_id,timestamp FROM incidents WHERE device_id=? AND status='CRITICAL' AND response_state<>'RESOLVED' AND data_source=? ORDER BY timestamp DESC LIMIT 1", (data.get("device_id","LAB-01"),data.get("data_source","UNKNOWN"))).fetchone()
        if (not force) and not local_event and recent and float(data.get("timestamp", time.time())) - float(recent["timestamp"] or 0) < INCIDENT_COOLDOWN_SECONDS:
            return recent["incident_id"]
        if not exists:
            report = generate_report(data)
            ai_text = ""  # external AI is never on the local alert creation path
            c.execute("""INSERT INTO incidents (incident_id,timestamp,device_id,status,risk_score,event,action,report,ai_explanation,data_source,local_event_id,camera_expected,gateway_id,context_json)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (incident_id, data.get("timestamp", time.time()), data.get("device_id","LAB-01"),
                       data.get("status","CRITICAL"), data.get("risk_score",0), data.get("event",""), data.get("action",""), json.dumps(report), ai_text,data.get("data_source","UNKNOWN"),local_event,int(bool(data.get("camera_expected"))),data.get("gateway_id", ""),json.dumps(context)))
            c.execute("UPDATE incidents SET owner_user_id=(SELECT owner_user_id FROM device_registry WHERE device_id=?),location_json=?,facts_json=? WHERE incident_id=?",(data.get('device_id'),json.dumps(guardian_safety.snapshot(c,data.get('device_id'))),json.dumps({k:data.get(k) for k in ('temperature','smoke','flame','emergency_button','local_emergency','camera_fire','camera_smoke','temperature_sensor_ok','smoke_sensor_ok','flame_sensor_ok','camera_ok','gateway_ok','power_ok')}),incident_id))
            c.commit()
    # Demo mode gets an explicitly-labelled synthetic camera frame so presentations can exercise
    # the same incident-photo/PDF path without pretending physical hardware is connected.
    if str(data.get("data_source") or "").upper()=="DEMO" and data.get("camera_fire"):
        try:
            if not _incident_media_rows(incident_id):
                demo_path=_create_demo_snapshot(incident_id,float(data.get("timestamp") or time.time()))
                _attach_media_record(incident_id,str(data.get("device_id") or "GX-DEMO-01"),float(data.get("timestamp") or time.time()),demo_path,"image/png","DEMO_SIMULATION")
        except Exception:
            pass
    _push_incident_async(incident_id)
    # Best-effort AI enrichment follows dispatch, without delaying local detection or alerts.
    if ai_status().get("external_analysis_configured"):
        threading.Thread(target=_enrich_incident_async, args=(incident_id,dict(data)),daemon=True,name="gx-ai-enrichment").start()
    return incident_id


def generate_report(data: dict):
    return {
        "incident_id": f"GX-{int(data.get('timestamp', time.time()))}",
        "time": data.get("timestamp"), "device": data.get("device_id"),
        "status": data.get("status"), "risk_score": data.get("risk_score"),
        "event": data.get("event"), "sensor_fusion": data.get("fusion", {}),
        "predictive_risk": data.get("predictive_risk"), "action": data.get("action"),
        "recommendation": "Verify the monitored area, follow the evacuation procedure, and inspect affected equipment after the incident."
    }


# ---------------- Gateway / heartbeat ingest ----------------
class GsmGatewayReport(BaseModel):
    # Reported by the physical gateway; delivery cannot be inferred from AT OK alone.
    sim_ready: Optional[bool] = None
    network_registered: Optional[bool] = None
    signal_rssi: Optional[int] = Field(default=None, ge=0, le=99)
    state: str = Field(default="UNKNOWN", max_length=40)
    last_action: str = Field(default="NONE", max_length=40)
    last_result: str = Field(default="NONE", max_length=40)
    last_error: str = Field(default="", max_length=160)
    last_alert_at: Optional[float] = None
    attempt_seq: int = Field(default=0, ge=0)


class GatewayIngestPayload(BaseModel):
    gateway_id: str = "GX-GW-01"
    seq: Optional[int] = None
    rssi: Optional[float] = None
    sensor: SensorData
    gsm: Optional[GsmGatewayReport] = None
    event_received_at: float = Field(default=0, ge=0, allow_inf_nan=False)


def record_heartbeat(device_id: str, gateway_id: str, seq: Optional[int], rssi: Optional[float], ts: float):
    with db() as c:
        c.execute("""INSERT INTO device_heartbeats(device_id,gateway_id,seq,rssi,last_seen,status,updated_at)
                     VALUES(?,?,?,?,?,'ONLINE',?)
                     ON CONFLICT(device_id) DO UPDATE SET gateway_id=excluded.gateway_id,seq=excluded.seq,
                     rssi=excluded.rssi,last_seen=excluded.last_seen,status='ONLINE',updated_at=excluded.updated_at""",
                  (device_id, gateway_id, seq, rssi, ts, ts))
        c.commit()


def record_gsm_report(gateway_id: str, device_id: str, gsm: GsmGatewayReport) -> None:
    # The gateway is authenticated by the existing ingest key; contact/token fields are never stored.
    now = time.time()
    with db() as c:
        c.execute("""INSERT INTO gsm_gateway_status
            (gateway_id,device_id,sim_ready,network_registered,signal_rssi,state,last_action,last_result,last_error,last_alert_at,attempt_seq,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(gateway_id,device_id) DO UPDATE SET
            sim_ready=excluded.sim_ready,network_registered=excluded.network_registered,
            signal_rssi=excluded.signal_rssi,state=excluded.state,
            last_action=excluded.last_action,last_result=excluded.last_result,
            last_error=excluded.last_error,
            last_alert_at=CASE WHEN excluded.attempt_seq!=gsm_gateway_status.attempt_seq
                THEN excluded.last_alert_at ELSE gsm_gateway_status.last_alert_at END,
            attempt_seq=excluded.attempt_seq,updated_at=excluded.updated_at""",
            (gateway_id,device_id,int(gsm.sim_ready) if gsm.sim_ready is not None else None,
             int(gsm.network_registered) if gsm.network_registered is not None else None,
             gsm.signal_rssi,gsm.state,gsm.last_action,gsm.last_result,gsm.last_error,
             (now if gsm.attempt_seq > 0 else None),gsm.attempt_seq,now))
        c.commit()


@app.get("/api/gsm/status")
def gsm_status(authorization: str = Header(default="")):
    """Device-scoped modem status; no dial controls or customer phone numbers are exposed."""
    user = _auth_user(authorization)
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM gsm_gateway_status ORDER BY updated_at DESC").fetchall()]
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        rows = [r for r in rows if r["device_id"] in allowed]
    now=time.time()
    for r in rows:
        r["age_seconds"] = round(max(0,now-float(r["updated_at"])),1)
        r["connection"] = "STALE" if r["age_seconds"] > 30 else "REPORTED"
        r["sim_ready"] = bool(r["sim_ready"]) if r["sim_ready"] is not None else None
        r["network_registered"] = bool(r["network_registered"]) if r["network_registered"] is not None else None
    return {"items": rows, "note": "Modem attempts are not proof a call was answered or SMS delivered.",
            "hardware_required":True,"gateway_reporting_configured":bool(GATEWAY_INGEST_KEY)}


def _guard_shared_ingest(device_id: str):
    if PRODUCTION_MODE:raise HTTPException(403,"Production ingestion requires a provisioned per-device token")
    with db() as c:
        owned=c.execute("SELECT 1 FROM hardware_credentials WHERE device_id=? COLLATE NOCASE",(device_id,)).fetchone()
    if owned:raise HTTPException(403,"Provisioned devices must use /api/hardware/ingest with their own device token")


@app.post("/api/gateway/ingest")
def gateway_ingest(payload: GatewayIngestPayload, x_gateway_key: str = Header(default=""), x_device_token: str = Header(default="")):
    """Production-pilot ingest point: ESP-NOW gateway forwards one node packet to the local FastAPI service."""
    sensor = payload.sensor.model_copy(update={"timestamp":time.time(),"gateway_id":payload.gateway_id})
    if x_device_token:
        sensor.device_id=sensor.device_id.strip().upper()
        _verify_hardware_token(sensor.device_id,x_device_token)
    else:
        if not GATEWAY_INGEST_KEY:
            raise HTTPException(503, "Provision node tokens or set GATEWAY_INGEST_KEY for a local pilot")
        if not hmac.compare_digest(x_gateway_key, GATEWAY_INGEST_KEY):
            raise HTTPException(401, "Invalid gateway key")
        _guard_shared_ingest(sensor.device_id)
    ts = sensor.timestamp
    result = process(sensor, source="GATEWAY")
    record_heartbeat(sensor.device_id, payload.gateway_id, payload.seq, payload.rssi, ts)
    if x_device_token:
        with db() as c:c.execute("UPDATE hardware_credentials SET last_seen=? WHERE device_id=?",(ts,sensor.device_id))
    if payload.gsm is not None:
        record_gsm_report(payload.gateway_id, sensor.device_id, payload.gsm)
    return {"ok": True, "gateway_id": payload.gateway_id, "device_id": sensor.device_id,
            "seq": payload.seq, "rssi": payload.rssi, "processed": result}


@app.post("/api/gateway/events")
def gateway_event_replay(payload: GatewayIngestPayload, x_gateway_key: str = Header(default=""), x_device_token: str = Header(default="")):
    """Persist outbox events without treating old readings as live telemetry."""
    dev=payload.sensor.device_id.strip().upper()
    if x_device_token:_verify_hardware_token(dev,x_device_token)
    else:
        if not GATEWAY_INGEST_KEY or not hmac.compare_digest(x_gateway_key,GATEWAY_INGEST_KEY):raise HTTPException(401,"Gateway credential required")
        _guard_shared_ingest(dev)
    d=payload.sensor.model_copy(update={"device_id":dev,"gateway_id":payload.gateway_id})
    if not d.local_event_id:raise HTTPException(400,"Stable local_event_id required")
    result=compute_risk(d)
    if result["status"]!="CRITICAL":raise HTTPException(400,"Outbox accepts emergency events only")
    if payload.event_received_at>time.time()+300:raise HTTPException(400,"Invalid event clock")
    # Server receipt remains the authoritative incident timestamp; original gateway time is labelled in the report.
    data={**d.model_dump(),**result,"timestamp":time.time(),"data_source":"GATEWAY"}
    iid=create_incident(data)
    with db() as c:
        row=c.execute("SELECT report FROM incidents WHERE incident_id=?",(iid,)).fetchone()
        report=json.loads(row["report"] or "{}")
        report.setdefault("gateway_first_received_at",payload.event_received_at or None)
        report.setdefault("gateway_event_clock","DEVICE_CLOCK" if payload.event_received_at else "UNSYNCHRONISED")
        c.execute("UPDATE incidents SET report=? WHERE incident_id=?",(json.dumps(report),iid))
    return {"ok":True,"incident_id":iid,"local_event_id":d.local_event_id,"live_telemetry_updated":False}


@app.get("/api/gateway/status")
def gateway_status(stale_after: int = 30, authorization: str = Header(default="")):
    user = _auth_user(authorization)
    stale_after = max(5, min(3600, int(stale_after)))
    now = time.time()
    with db() as c:
        rows = c.execute("SELECT * FROM device_heartbeats ORDER BY device_id").fetchall()
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        rows = [r for r in rows if r["device_id"] in allowed]
    items=[]
    for r in rows:
        item=dict(r)
        age=max(0, now-float(item.get("last_seen") or now))
        item["age_seconds"]=round(age,1)
        item["status"]="OFFLINE" if age>stale_after else "ONLINE"
        items.append(item)
    return {"stale_after": stale_after, "items": items, "gateway_path": "ESP-NOW → Gateway → FastAPI"}


@app.get("/api/devices/health")
def devices_health(stale_after: int = 30, authorization: str = Header(default="")):
    return gateway_status(stale_after, authorization)


# ---------------- Deployment Engine ----------------
BUILDING_SCHEMA_VERSION = "1.0"


def _safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return value[:120] or "floorplan"


def _building_dir(building_id: str) -> Path:
    return DEPLOYMENT_ROOT / building_id


def _load_building(building_id: str):
    with db() as c:
        row = c.execute("SELECT * FROM buildings WHERE building_id=?", (building_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Building not found")
    item = dict(row)
    try:
        item["config"] = json.loads(item.pop("config_json") or "{}")
    except json.JSONDecodeError:
        item["config"] = {}
    return item


def _save_building(building_id: str, config: dict, status: str = "DRAFT", expected_version: int | None = None):
    now = time.time()
    with db() as c:
        if expected_version is None:
            cur=c.execute("UPDATE buildings SET status=?, version=version+1, updated_at=?, config_json=? WHERE building_id=?",
                          (status, now, json.dumps(config, ensure_ascii=False), building_id))
        else:
            cur=c.execute("UPDATE buildings SET status=?, version=version+1, updated_at=?, config_json=? WHERE building_id=? AND version=?",
                          (status, now, json.dumps(config, ensure_ascii=False), building_id, expected_version))
        if not cur.rowcount:
            raise HTTPException(409, "Map changed in another session. Reload the current version before saving.")
        c.commit()


def _extract_pdf_text(pdf_path: Path) -> dict:
    result = {"pages": 0, "text": "", "page_text": [], "spans": []}
    try:
        import fitz
        doc = fitz.open(pdf_path)
        result["pages"] = len(doc)
        for i, page in enumerate(doc):
            txt = page.get_text("text") or ""
            result["page_text"].append({"page": i + 1, "text": txt[:12000]})
            try:
                blocks = page.get_text("dict").get("blocks", [])
                for block in blocks:
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            label = re.sub(r"\s+", " ", span.get("text", "")).strip()
                            if label:
                                x0, y0, x1, y1 = span.get("bbox", [0,0,0,0])
                                result["spans"].append({"page": i+1, "text": label, "x": ((x0+x1)/2)/max(1,page.rect.width), "y": ((y0+y1)/2)/max(1,page.rect.height), "w": max(1,x1-x0)/max(1,page.rect.width), "h": max(1,y1-y0)/max(1,page.rect.height)})
            except Exception:
                pass
        result["text"] = "\n\n".join(x["text"] for x in result["page_text"])[:50000]
    except Exception as exc:
        result["error"] = str(exc)
    return result


def _render_map_page(path: Path, page_number: int = 1) -> tuple[bytes, str, int, int]:
    """Render one floor-plan page for the editor/OCR. Works offline."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        import fitz
        doc = fitz.open(path)
        if page_number < 1 or page_number > len(doc):
            raise ValueError("Floor-plan page out of range")
        page = doc[page_number-1]
        pix = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
        return pix.tobytes("png"), "image/png", pix.width, pix.height
    from PIL import Image
    if page_number != 1:
        raise ValueError("Image floor plans have one page")
    img = Image.open(path).convert("RGB")
    max_w = 1800
    if img.width > max_w:
        ratio = max_w / img.width
        img = img.resize((max_w, max(1, int(img.height*ratio))))
    out = io.BytesIO(); img.save(out, format="PNG")
    return out.getvalue(), "image/png", img.width, img.height


def _classify_label(label: str) -> Optional[str]:
    """Recognize common labels on Indian building plans, never treat lifts as egress stairs."""
    raw = re.sub(r"\s+", " ", str(label).lower()).strip()
    s = re.sub(r"[^a-z0-9 ]+", " ", raw)
    s = re.sub(r"\s+", " ", s).strip()
    if not raw or len(raw) > 90:
        return None
    # OCR with the optional Hindi traineddata may find Devanagari labels.
    if re.search(r"लिफ्ट|लिफ़्ट|एलिवेटर", raw): return "lifts"
    if re.search(r"सीढ़|सीढ|जीना", raw): return "stairs"
    if re.search(r"आपातकालीन निकास|अग्नि निकास|निकास द्वार", raw): return "exits"
    if re.search(r"प्रवेश|मुख्य द्वार", raw): return "entry_points"
    if re.search(r"गलियार|बरामद|लॉबी", raw): return "corridors"
    if re.search(r"कमरा|कक्ष|प्रयोगशाला|रसोई|भंडार|विद्युत|पार्किंग|दुकान|कार्यालय|शौचालय|पुस्तकालय", raw): return "rooms"
    if re.search(r"\b(lift|elevator|passenger lift|fire lift|service lift)\b", s):
        # Lift lobbies are circulation spaces; the lift itself is not an exit.
        return "corridors" if re.search(r"\b(lobby|foyer)\b", s) else "lifts"
    if re.search(r"\b(stair|stairs|staircase|fire escape stair|escape stair|stair well|stairwell)\b", s): return "stairs"
    if s == "exit" or re.search(r"\b(emergency exit|fire exit|exit door|escape exit|egress|exit a|exit b|exit [0-9]+)\b", s): return "exits"
    if re.search(r"\b(entry|entrance|main gate|main entrance|entry gate|entry point|access point)\b", s): return "entry_points"
    if re.search(r"\b(corridor|passage|lobby|foyer|hallway|common passage|refuge area|refuge floor|fire lobby|ramp)\b", s): return "corridors"
    if re.search(r"\b(classroom|class room|room|lab|laboratory|office|library|canteen|kitchen|pantry|store|storage|server|electrical|elec|ele|computer|staff|reception|hall|auditorium|workshop|toilet|washroom|principal|parking|car park|car parking|basement|utility|ups|dg set|generator|transformer|substation|lt panel|ht panel|shaft|pump room|fire pump|shop|retail|atrium|meter room|elect room|batteries|battery|ah(u|u room)|ahus|hvac|plant room|flat|unit|bedroom|bed room|drawing|living|dining|ward|icu|pharmacy|theatre|nurse|security|fuel|distribution)\b", s): return "rooms"
    return None


def _ocr_map(path: Path) -> dict:
    """Deterministic offline OCR/geometry extraction. No AI/API required."""
    out = {"pages": 0, "labels": [], "text": "", "engine": "LOCAL_OCR"}
    try:
        import cv2, numpy as np, pytesseract
        if path.suffix.lower() == ".pdf":
            import fitz
            doc = fitz.open(path); out["pages"] = len(doc)
            pages = []
            for page_no, page in enumerate(doc, 1):
                if page_no > MAX_MAP_OCR_PAGES: break
                # Keep image pixels bounded even for unusual floor-plan dimensions.
                zoom=min(1.6, 2500/max(page.rect.width,1),2500/max(page.rect.height,1))
                pix = page.get_pixmap(matrix=fitz.Matrix(max(.35,zoom),max(.35,zoom)), alpha=False)
                arr = np.frombuffer(pix.tobytes("png"), dtype=np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR); pages.append((page_no,img,pix.width,pix.height))
        else:
            img = cv2.imread(str(path))
            if img is None: return out
            h,w=img.shape[:2]; out["pages"] = 1; pages=[(1,img,w,h)]
        for page_no,img,w,h in pages:
            langs = pytesseract.get_languages(config="")
            chosen_lang = "eng+hin" if "hin" in langs else "eng"
            data=pytesseract.image_to_data(img,lang=chosen_lang,config="--psm 11",output_type=pytesseract.Output.DICT)
            datasets=[data]
            # Sparse-layout OCR occasionally drops Hindi room labels. A second
            # Hindi-oriented scan is used only when Devanagari text is present.
            if "hin" in langs and any(re.search("[\u0900-\u097f]", str(w)) for w in data.get("text", [])):
                datasets.append(pytesseract.image_to_data(img,lang="hin",config="--psm 6",output_type=pytesseract.Output.DICT))
            for data in datasets:
                groups={}
                for i,raw in enumerate(data.get("text", [])):
                    raw=re.sub(r"\s+"," ",raw).strip()
                    if not raw: continue
                    conf=float(data.get("conf",[-1])[i] or -1)
                    x,y,ww,hh=[int(data[k][i]) for k in ("left","top","width","height")]
                    key=(data.get("block_num",[0])[i],data.get("par_num",[0])[i],data.get("line_num",[0])[i])
                    groups.setdefault(key,[]).append((x,y,ww,hh,raw,conf))
                for words in groups.values():
                    # PSM 6 can combine labels from separate rooms in one long line.
                    # Split only at large horizontal gaps before classification.
                    words.sort(key=lambda z:z[0])
                    chunks=[[]]
                    for word in words:
                        if chunks[-1]:
                            prev=chunks[-1][-1]
                            gap=word[0]-(prev[0]+prev[2])
                            if gap>max(w*.065,3*max(prev[3],word[3])):
                                chunks.append([])
                        chunks[-1].append(word)
                    for phrase in chunks:
                        label=re.sub(r"\s+"," "," ".join(wd[4] for wd in phrase)).strip()
                        kind=_classify_label(label); conf=sum(wd[5] for wd in phrase)/max(1,len(phrase))
                        if kind and conf>=20:
                            x0=min(wd[0] for wd in phrase); y0=min(wd[1] for wd in phrase); x1=max(wd[0]+wd[2] for wd in phrase); y1=max(wd[1]+wd[3] for wd in phrase)
                            out["labels"].append({"page":page_no,"text":label,"kind":kind,"x":((x0+x1)/2)/w,"y":((y0+y1)/2)/h,"w":(x1-x0)/w,"h":(y1-y0)/h,"confidence":round(min(.99,max(.2,conf/100)),2)})
                out["text"] += "\n".join([re.sub(r"\s+"," ",x).strip() for x in data.get("text",[]) if x.strip()]) + "\n"
    except Exception as exc:
        out["error"] = str(exc)
    return out

def _dedupe_entities(items: list[dict]) -> list[dict]:
    result=[]
    for item in items:
        key = (item.get("page",1), re.sub(r"[^a-z0-9]+","",item.get("name","").lower()))
        if not key[1]: continue
        if any((x.get("page",1), re.sub(r"[^a-z0-9]+","",x.get("name","").lower())) == key for x in result):
            continue
        result.append(item)
    return result


def _local_map_analysis(path: Path, extracted: dict, name: str, site_type: str) -> dict:
    """AI-free map reader: PDF text geometry + OCR geometry + deterministic graph draft."""
    ocr = _ocr_map(path)
    buckets = {"rooms":[],"exits":[],"stairs":[],"lifts":[],"corridors":[],"entry_points":[]}
    # Prefer PDF vector text coordinates where available, then OCR fills scanned maps.
    spans = extracted.get("spans", [])
    for sp in spans:
        kind = _classify_label(sp.get("text",""))
        if kind:
            buckets[kind].append({"page":sp.get("page",1),"name":sp["text"],"x":sp.get("x",.5),"y":sp.get("y",.5),"confidence":.9,"source":"PDF_TEXT"})
    for lab in ocr.get("labels", []):
        buckets[lab["kind"]].append({"page":lab["page"],"name":lab["text"],"x":lab["x"],"y":lab["y"],"confidence":lab["confidence"],"source":"LOCAL_OCR"})
    counters={k:0 for k in buckets}
    final={k:[] for k in buckets}
    for kind, items in buckets.items():
        for it in items:
            norm=re.sub(r"[^\w]+","",it["name"].lower())
            if not norm: continue
            duplicate=False
            for old in final[kind]:
                onorm=re.sub(r"[^\w]+","",old["name"].lower())
                if (old.get("page",1)==it.get("page",1)
                    and abs(float(old.get("position",{}).get("x",.5))-float(it.get("x",.5))) < .045
                    and abs(float(old.get("position",{}).get("y",.5))-float(it.get("y",.5))) < .045
                    and (norm==onorm or norm in onorm or onorm in norm)):
                    duplicate=True
                    # OCR usually has better geometry; keep it when available.
                    if it.get("x") is not None and old.get("x") is None: old.update({"x":it["x"],"y":it["y"],"source":it["source"]})
                    break
            if duplicate: continue
            counters[kind]+=1
            prefix={"rooms":"ROOM","exits":"EXIT","stairs":"STAIR","corridors":"COR","entry_points":"ENTRY","lifts":"LIFT"}[kind]
            final[kind].append({"id":f"{prefix}-{counters[kind]:02d}","name":it["name"],"page":it.get("page",1),"position":{"x":it.get("x",.5),"y":it.get("y",.5)},"source":it.get("source","LOCAL"),"confidence":it.get("confidence",.5)})
    connections=[]
    all_entities=[]
    for kind in final:
        all_entities += [(kind,x) for x in final[kind]]
    # Deterministic nearest-neighbour topology, conservative and review-only.
    for room in final["rooms"]:
        candidates=[c for c in final["corridors"] if c.get("page")==room.get("page")]
        if candidates:
            c=min(candidates,key=lambda z:(room["position"]["x"]-z["position"]["x"])**2+(room["position"]["y"]-z["position"]["y"])**2)
            connections.append({"from":room["id"],"to":c["id"],"source":"LOCAL_NEAREST","confidence":.35})
    for cor in final["corridors"]:
        targets=[x for k in ("stairs","exits") for x in final[k] if x.get("page")==cor.get("page")]
        if targets:
            t=min(targets,key=lambda z:(cor["position"]["x"]-z["position"]["x"])**2+(cor["position"]["y"]-z["position"]["y"])**2)
            connections.append({"from":cor["id"],"to":t["id"],"source":"LOCAL_NEAREST","confidence":.3})
    floors=[]
    pages=max(extracted.get("pages",0),ocr.get("pages",0),1)
    for p in range(1,pages+1): floors.append({"id":f"F{p:02d}","name":f"Floor {p}","page":p})
    return {"schema_version":BUILDING_SCHEMA_VERSION,"building":{"id":None,"name":name,"site_type":site_type,"version":1},"floors":floors,**final,"zones":[],"devices":[],"connections":connections,"evacuation":{"default_exit":None,"blocked_route_policy":"avoid_hazard_zone","routes":[]},"voice":{"language":"en","assets":[],"dynamic_tts":False},"map":{"pages":pages,"review_required":True,"ai_assisted":False,"local_reader":{"ocr":True,"geometry":True,"topology":"nearest-neighbour draft","ocr_pages_processed":min(ocr.get("pages",1),MAX_MAP_OCR_PAGES),"ocr_error":ocr.get("error"),"ocr_page_limit":MAX_MAP_OCR_PAGES,"warning":"OCR analysis is partial; verify every floor manually" if ocr.get("pages",1)>MAX_MAP_OCR_PAGES else None}},"deployment":{"status":"DRAFT","approved_by":None,"approved_at":None}}

def _base_config(name: str, site_type: str, extracted: dict) -> dict:
    return {
        "schema_version": BUILDING_SCHEMA_VERSION,
        "building": {"id": None, "name": name, "site_type": site_type, "version": 1},
        "floors": [], "rooms": [], "corridors": [], "stairs": [], "lifts": [], "exits": [], "entry_points": [], "zones": [], "devices": [], "connections": [],
        "evacuation": {"default_exit": None, "blocked_route_policy": "avoid_hazard_zone", "routes": []},
        "voice": {"language": "en", "assets": [], "dynamic_tts": False},
        "map": {"files": [], "pages": extracted.get("pages", 0), "review_required": True},
        "deployment": {"status": "DRAFT", "approved_by": None, "approved_at": None}
    }

def _gemini_map_analysis(map_path: Path, extracted: dict, name: str, site_type: str) -> Optional[dict]:
    """Optional Gemini 3.8 Flash vision pass for PDF or image maps. Local parser always runs first."""
    cfg = get_ai_config()
    if not cfg.get("enable_map_ai", False) or not cfg["api_key"] or not gemini_available(): return None
    try:
        raw_bytes, mime, _, _ = _render_map_page(map_path, 1)
        image_b64=base64.b64encode(raw_bytes).decode("ascii")
        prompt=("Analyze this building floor plan for a GUARDIAN-X deployment draft. Return ONLY valid JSON with keys "
                "floors, rooms, corridors, stairs, exits, zones, connections. Each entity needs id, name, page and position {x,y} normalized 0..1 when visible. "
                "Connections are objects {from,to}. Do not invent labels. Mark uncertain entities with confidence < 0.6. This is a draft for human review, never a final evacuation plan. "
                f"Building: {name}; type: {site_type}."
                "\nAdmin preferences (never invent rooms or override survey checks): " + cfg.get("map_instructions", ""))
        payload={"contents":[{"parts":[{"text":prompt},{"inline_data":{"mime_type":mime,"data":image_b64}}]}],"generationConfig":{"maxOutputTokens":2200}}
        models=[cfg["model"]]
        fallback=cfg["fallback_model"]
        if fallback and fallback not in models: models.append(fallback)
        last_error=None
        for model in models:
            try:
                model_payload = {**payload, "generationConfig": dict(payload["generationConfig"])}
                if model.startswith("gemini-3") or model == "gemini-flash-latest":
                    model_payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel": cfg["thinking_level"]}
                url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                req=urllib.request.Request(url,data=json.dumps(model_payload).encode(),headers={"Content-Type":"application/json","x-goog-api-key":cfg["api_key"]},method="POST")
                with urllib.request.urlopen(req,timeout=GEMINI_TIMEOUT) as response: data=json.loads(response.read().decode())
                _record_gemini_call()
                raw=" ".join(p.get("text","") for p in data.get("candidates",[{}])[0].get("content",{}).get("parts",[])).strip()
                raw=re.sub(r"^```(?:json)?\s*|\s*```$","",raw,flags=re.I).strip(); parsed=json.loads(raw)
                parsed["schema_version"]=BUILDING_SCHEMA_VERSION
                parsed["map"]={"pages":extracted.get("pages",1),"review_required":True,"ai_assisted":True,"ai_model":model,"local_fallback_available":True}
                parsed["deployment"]={"status":"DRAFT","approved_by":None,"approved_at":None}
                return parsed
            except Exception as exc:
                last_error=exc
                continue
        return None
    except Exception:
        return None


@app.post("/api/deployment/buildings")
def create_building(name: str = Form(...), site_type: str = Form("other")):
    site_type=_site_type(site_type,strict=True)
    building_id = "BLD-" + uuid.uuid4().hex[:10].upper()
    now = time.time()
    config = _base_config(name.strip(), site_type.strip().lower(), {"pages": 0, "text": ""})
    config["building"]["id"] = building_id
    with db() as c:
        c.execute("INSERT INTO buildings(building_id,name,site_type,status,version,created_at,updated_at,config_json) VALUES(?,?,?,?,?,?,?,?)",
                  (building_id, name.strip(), site_type.strip().lower(), "DRAFT", 1, now, now, json.dumps(config)))
        c.commit()
    _building_dir(building_id).mkdir(parents=True, exist_ok=True)
    return {"building_id": building_id, "status": "DRAFT", "config": config}


@app.get("/api/deployment/buildings")
def list_buildings():
    with db() as c:
        rows = c.execute("SELECT building_id,name,site_type,status,version,created_at,updated_at FROM buildings ORDER BY updated_at DESC").fetchall()
    return {"items": [dict(r) for r in rows]}


@app.get("/api/deployment/buildings/{building_id}")
def get_building(building_id: str):
    item = _load_building(building_id)
    with db() as c:
        files = c.execute("SELECT id,filename,mime_type,size_bytes,uploaded_at FROM building_files WHERE building_id=? ORDER BY id DESC", (building_id,)).fetchall()
    item["files"] = [dict(r) for r in files]
    return item


@app.post("/api/deployment/buildings/{building_id}/upload-map")
async def upload_map(building_id: str, file: UploadFile = File(...)):
    item = _load_building(building_id)
    allowed = {"application/pdf", "image/png", "image/jpeg", "image/webp"}
    ext = Path(file.filename or "map").suffix.lower()
    if file.content_type not in allowed and ext not in {".pdf", ".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(400, "Only PDF, PNG, JPG/JPEG or WEBP floor plans are supported")
    data = await file.read(MAX_MAP_BYTES+1)
    if not data: raise HTTPException(400,"Empty floor plan")
    if len(data)>MAX_MAP_BYTES: raise HTTPException(413,"Map file exceeds the 25 MB upload limit")
    # Validate bytes instead of trusting client-controlled filename/MIME headers.
    is_pdf=data[:5]==b"%PDF-"
    is_png=data[:8]==b"\x89PNG\r\n\x1a\n"
    is_jpeg=data[:3]==b"\xff\xd8\xff"
    is_webp=data[:4]==b"RIFF" and data[8:12]==b"WEBP"
    if not any((is_pdf,is_png,is_jpeg,is_webp)):
        raise HTTPException(400,"File contents are not a supported PDF or image")
    if is_pdf:
        try:
            import fitz
            with fitz.open(stream=data,filetype="pdf") as doc:
                if doc.is_encrypted: raise HTTPException(400,"Password-protected floor plans are not supported")
                if not 1<=len(doc)<=MAX_MAP_PAGES: raise HTTPException(413,f"PDF must contain 1–{MAX_MAP_PAGES} pages")
        except HTTPException: raise
        except Exception as exc: raise HTTPException(400,"Invalid or corrupt PDF floor plan") from exc
    else:
        try:
            from PIL import Image as PILImage
            with PILImage.open(io.BytesIO(data)) as im:
                im.verify()
            with PILImage.open(io.BytesIO(data)) as im:
                if im.width*im.height>32_000_000: raise HTTPException(413,"Image dimensions exceed 32 megapixels")
        except HTTPException: raise
        except Exception as exc: raise HTTPException(400,"Invalid or corrupt image floor plan") from exc
    ext=('.pdf' if is_pdf else '.png' if is_png else '.jpg' if is_jpeg else '.webp')
    folder = _building_dir(building_id)
    folder.mkdir(parents=True, exist_ok=True)
    filename = _safe_name(file.filename or "floorplan")
    path = folder / f"{time.time_ns()}_{secrets.token_hex(3)}_{Path(filename).stem}{ext}"
    path.write_bytes(data)
    now = time.time()
    with db() as c:
        cur=c.execute("INSERT INTO building_files(building_id,filename,stored_path,mime_type,size_bytes,uploaded_at) VALUES(?,?,?,?,?,?)",
                  (building_id, file.filename or filename, str(path), "application/pdf" if is_pdf else "image/png" if is_png else "image/jpeg" if is_jpeg else "image/webp", len(data), now))
        file_id=int(cur.lastrowid)
        c.commit()
    extracted = {"pages": 0, "text": "", "page_text": []}
    if is_pdf:
        extracted = _extract_pdf_text(path)
    else:
        extracted = {"pages":1,"text":"","page_text":[],"spans":[]}
    config = item["config"]
    config["map"]["files"] = config.get("map", {}).get("files", []) + [{"filename": file.filename or filename, "file_id": file_id}]
    config["map"]["pages"] = max(1, int(extracted.get("pages") or 1))
    config["map"]["extracted_text_preview"] = extracted.get("text", "")[:4000]
    config["map"]["review_required"] = True
    config["building"]["version"] = item["version"] + 1
    _save_building(building_id, config, "DRAFT")
    return {"building_id": building_id, "filename": file.filename, "size_bytes": len(data), "pdf": extracted, "status": "DRAFT", "next_step": "Analyze the map, review entities and confirm before deployment."}


@app.post("/api/deployment/buildings/{building_id}/analyze")
def analyze_building(building_id: str, use_ai: bool = True):
    item = _load_building(building_id)
    with db() as c:
        row = c.execute("SELECT * FROM building_files WHERE building_id=? ORDER BY id DESC LIMIT 1", (building_id,)).fetchone()
    if not row:
        raise HTTPException(400, "Upload a floor plan before analysis")
    path = Path(row["stored_path"])
    extracted = _extract_pdf_text(path) if path.suffix.lower() == ".pdf" else {"pages":1,"text":"","spans":[]}
    config = _local_map_analysis(path, extracted, item["name"], item["site_type"])
    config["building"]["id"] = building_id
    config["map"]["files"] = [{"filename": row["filename"], "file_id": row["id"]}]
    ai_used = False
    if use_ai:
        ai_config = _gemini_map_analysis(path, extracted, item["name"], item["site_type"])
        if ai_config:
            # Keep local geometry as fallback; use AI entities/connections only when returned.
            for key in ("floors","rooms","corridors","stairs","lifts","exits","entry_points","zones","connections"):
                if ai_config.get(key): config[key] = ai_config[key]
            config["map"].update(ai_config.get("map",{}))
            config["map"]["local_fallback_available"] = True
            ai_used = True
    config["map"]["analysis"] = {"mode": f"{get_ai_config()['model']}+LOCAL" if ai_used else "LOCAL_OCR+GEOMETRY", "review_required": True, "timestamp": time.time()}
    _save_building(building_id, config, "DRAFT")
    return {"building_id": building_id, "status":"DRAFT", "ai_used":ai_used, "review_required":True, "config":config}



def _node_recommendations(config: dict):
    """India-aware *planning notes*, not fire-detector positioning/certification."""
    candidates=[]
    warnings=[]
    categories=("rooms","zones","corridors","stairs","exits","entry_points")
    for key,label in (("rooms","ROOM"),("zones","ZONE"),("corridors","CORRIDOR"),("stairs","STAIR"),("exits","EXIT"),("entry_points","ENTRY")):
        for e in config.get(key,[]) or []:
            name=str(e.get("name") or e.get("id") or label)
            low=name.lower(); normalized=re.sub(r"[^a-z0-9]+"," ",low)
            # The mapped position is the OCR/text-label centre, NOT a safe mounting point.
            pos=e.get("position") or {"x":.5,"y":.5,"page":e.get("page",1)}
            confidence=float(e.get("confidence", .5) or .5)
            priority="MEDIUM"; score=50; note="Inspect this space and verify whether supplementary GUARDIAN-X monitoring is appropriate."
            device_review="Determine the suitable certified detection/interface hardware during site survey."
            if re.search(r"\b(electrical|elec|ele|ht panel|lt panel|transformer|substation|dg set|generator|ups|server|battery|boiler|chemical|chemistry|laboratory|lab|workshop|fire pump|pump room)\b",normalized) or re.search(r"विद्युत|प्रयोगशाला", low):
                priority="HIGH";score=95
                note="Check electrical/process hazards, segregation, environmental conditions and available power before deciding what to monitor."
                device_review="Certified fire detection choice and separate supplementary thermal/gas/motion sensors must be reviewed for this hazard; do not infer a ceiling position from the label."
            elif re.search(r"\b(kitchen|pantry|canteen|cooking|restaurant|storage|store|warehouse|parking|car park|basement|plant room)\b",normalized) or re.search(r"रसोई|भंडार|पार्किंग",low):
                priority="HIGH";score=88
                note="Review cooking fumes, vehicle exhaust, ventilation, combustible storage and false-alarm exposure; sensor suitability varies by use."
                device_review="Check heat/smoke/gas detector suitability with an approved fire-system designer; not every space should use the same sensor."
            elif key=="stairs":
                priority="HIGH";score=85
                note="Survey protected stair approaches and landings as potential evacuation-related monitoring points; never obstruct stair width or fire doors."
                device_review="Check fire-alarm interface, local audible coverage and manual call-point provisions against approved plans."
            elif key=="exits":
                priority="HIGH";score=84
                note="Validate that this is a real fire exit with an unobstructed approach, not merely a drawing label."
                device_review="Review exit-area alerting and signage; do not mount devices in an escape route obstruction."
            elif key=="corridors":
                priority="MEDIUM";score=66
                note="Survey corridor bends, junctions and both sides of compartment doors; text labels cannot confirm unobstructed coverage."
                device_review="Check emergency voice/audio coverage and detector spacing with measured drawings."
            elif key=="entry_points":
                priority="MEDIUM";score=53
                note="Entrance/main gate is NOT automatically an approved fire exit. Verify actual egress and public alerting needs."
                device_review="Consider a local warning point only after a verified site walk-through."
            elif re.search(r"\b(toilet|washroom|bathroom|wc|shaft|duct)\b",normalized) or re.search(r"शौचालय",low):
                priority="REVIEW";score=22
                note="Special environment or service void: no automatic node recommendation from the label alone."
                device_review="Review moisture, access and fire compartment requirements before deciding on any monitoring."
            else:
                priority="MEDIUM";score=55
                note="Survey occupancy, ceiling/wall geometry and obstructions; check whether this is already covered by approved fire alarms."
            entity={"target_id":e.get("id") or name,"target_type":label,"target_name":name,
                    "page":int(pos.get("page",e.get("page",1)) or 1),
                    "position":{"x":round(float(pos.get("x",.5)),5),"y":round(float(pos.get("y",.5)),5)},
                    "priority":priority,"score":score,"reason":note,"installation_note":device_review,
                    "confidence":round(confidence,2),"source":e.get("source","UNVERIFIED"),
                    "position_basis":"LABEL_CENTRE_NOT_MOUNTING_COORDINATE"}
            candidates.append(entity)
    candidates.sort(key=lambda x:(-x["score"],x["page"],x["target_name"]))
    chosen=[]
    for c in candidates:
        # Merge duplicate OCR/vector readings of the *same target* only;
        # never silently discard separate hazards because their labels are close.
        if any(x["page"]==c["page"] and x["target_type"]==c["target_type"]
               and x["target_name"].casefold()==c["target_name"].casefold()
               and abs(x["position"]["x"]-c["position"]["x"])<.02
               and abs(x["position"]["y"]-c["position"]["y"])<.02 for x in chosen):
            continue
        chosen.append(c)
    proposed=[c for c in chosen if c["priority"] in ("HIGH","MEDIUM")]
    minimum=[c for c in proposed if c["priority"]=="HIGH"]
    enhanced=chosen
    floor_count=len(config.get("floors") or [])
    if not chosen: warnings.append("No reliably classified rooms/egress labels: manual annotation required; no trustworthy placement count.")
    if not config.get("exits"): warnings.append("No verified emergency exits detected. Do not auto-generate evacuation guidance.")
    if config.get("lifts"): warnings.append("Lift/elevator detected. Lifts are not treated as emergency staircases or safe egress routes.")
    if floor_count>1: warnings.append("One PDF page may contain multiple real floors or details; validate the floor-to-page mapping.")
    if any(c["confidence"]<.6 for c in proposed): warnings.append("Some positions have low text/OCR confidence. Confirm room names and coordinates manually.")
    if config.get("map",{}).get("local_reader",{}).get("warning"):
        warnings.append(config["map"]["local_reader"]["warning"])
    warnings += ["Drawing scale, walls/partitions, detector coverage radius, ceiling height, HVAC and wiring are NOT verified by this model.",
                 "Apply the currently adopted local building/fire rules and applicable BIS standards; obtain qualified fire-safety design approval."]
    return {"status":"DRAFT_HUMAN_REVIEW_REQUIRED","placement_method":"LABEL_BASED_SITE_SURVEY_TARGETS",
            "disclaimer":"These are site-survey targets, NOT verified detector mounting locations or code-compliant minimum quantities.",
            "minimum":minimum,"recommended":proposed,"enhanced":enhanced,
            "warnings":warnings,
            "count_estimate":{"minimum":len(minimum),"recommended":len(proposed),"enhanced":len(enhanced)},
            "count_meaning":"Counts are REVIEW TARGETS only, NOT device counts or regulatory minimums."}

@app.get("/api/deployment/buildings/{building_id}/node-recommendations")
def node_recommendations(building_id: str):
    item=_load_building(building_id)
    return {"building_id":building_id,"recommendations":_node_recommendations(item["config"])}

@app.get("/api/deployment/buildings/{building_id}/readiness")
def deployment_readiness(building_id: str):
    item=_load_building(building_id); c=item["config"]
    checks=[]
    def add(name,ok,detail): checks.append({"name":name,"ok":bool(ok),"detail":detail})
    add("Floor plan uploaded", bool(c.get("map",{}).get("files")), "Upload the latest floor plan." if not c.get("map",{}).get("files") else "Map file present.")
    add("Map reviewed", not bool(c.get("map",{}).get("review_required",True)), "Verify rooms/exits/stairs before publishing." if c.get("map",{}).get("review_required",True) else "Review gate completed.")
    add("Exit configured", bool(c.get("exits")), "At least one verified exit is required.")
    add("Evacuation connections", bool(c.get("connections")), "Verify the route graph; do not rely on an automatically guessed route.")
    add("Nodes placed", bool(c.get("devices")), "Place and label the physical nodes/gateway.")
    add("Voice pack reviewed", bool(c.get("voice",{}).get("assets")), "Generate and review audio after routes are verified.")
    add("Approved by responsible person", bool(c.get("deployment",{}).get("approved_by")), "Publish only after site approval.")
    # Hardware safety checks are deliberately explicit rather than inferred from software.
    add("Approved fire detector interface", bool(c.get("deployment",{}).get("detector_interface_verified")), "Confirm site-appropriate/certified detection hardware before production use.")
    add("Power / backup verified", bool(c.get("deployment",{}).get("power_verified")), "Verify protected power and backup behavior.")
    add("Offline/emergency test completed", bool(c.get("deployment",{}).get("offline_test_verified")), "Test ESP-NOW, local alarm/voice and GSM fallback.")
    add("Audio coverage verified", bool(c.get("deployment",{}).get("audio_verified")), "Confirm the actual speaker/PA is audible in occupied areas without relying on internet.")
    add("GSM escalation verified", bool(c.get("deployment",{}).get("gsm_verified")), "Send a real test SMS/call through the configured cellular path.")
    add("Node coverage / heartbeat verified", bool(c.get("deployment",{}).get("node_coverage_verified")), "Walk-test node radio coverage and confirm heartbeat/offline detection.")
    ready=all(x["ok"] for x in checks)
    return {"building_id":building_id,"ready":ready,"status":"READY_FOR_PILOT" if ready else "NOT_READY","checks":checks}

@app.put("/api/deployment/buildings/{building_id}/config")
def update_building_config(building_id: str, config: dict, x_guardian_expected_version: str = Header(default="")):
    item = _load_building(building_id)
    config["schema_version"] = BUILDING_SCHEMA_VERSION
    config.setdefault("building", {})["id"] = building_id
    config["building"]["name"] = item["name"]
    config["building"]["site_type"] = item["site_type"]
    config.setdefault("deployment", {})["status"] = "DRAFT"
    expected=int(x_guardian_expected_version) if x_guardian_expected_version.isdecimal() else None
    _save_building(building_id, config, "DRAFT", expected)
    return {"building_id": building_id, "status":"DRAFT", "config":config,"version":_load_building(building_id)["version"]}


@app.post("/api/deployment/buildings/{building_id}/publish")
def publish_building(building_id: str, approved_by: str = Form(...)):
    item = _load_building(building_id)
    config = item["config"]
    if not config.get("rooms") and not config.get("zones"):
        raise HTTPException(400, "Configuration has no rooms or zones; review the map before publishing")
    if not config.get("exits"):
        raise HTTPException(400, "No exits are configured; add and verify exits before publishing")
    deployment=config.setdefault("deployment", {})
    required={"human_verified_routes":"Verify the evacuation graph before publishing.","detector_interface_verified":"Verify the site-appropriate/certified detector interface before publishing.","power_verified":"Verify protected power and backup behavior before publishing.","offline_test_verified":"Complete the offline ESP-NOW/local alarm/GSM commissioning test before publishing."}
    missing=[detail for key,detail in required.items() if not deployment.get(key)]
    if missing:
        raise HTTPException(400, "Deployment commissioning incomplete: " + " ".join(missing))
    deployment["status"] = "PUBLISHED"
    config["deployment"]["approved_by"] = approved_by.strip()
    config["deployment"]["approved_at"] = time.time()
    _save_building(building_id, config, "PUBLISHED")
    return {"building_id": building_id, "status":"PUBLISHED", "version":_load_building(building_id)["version"], "config":config}


@app.get("/api/deployment/buildings/{building_id}/map-preview")
def map_preview(building_id: str, page: int = 1):
    _load_building(building_id)
    with db() as c:
        row=c.execute("SELECT * FROM building_files WHERE building_id=? ORDER BY id DESC LIMIT 1",(building_id,)).fetchone()
    if not row: raise HTTPException(404,"No floor plan uploaded")
    path=Path(row["stored_path"])
    try:
        data,mime,_,_= _render_map_page(path,page)
        from fastapi.responses import Response
        return Response(content=data,media_type=mime,headers={"Cache-Control":"no-store"})
    except Exception as exc:
        if isinstance(exc, (ValueError, IndexError)):
            raise HTTPException(400,"Invalid floor-plan page") from exc
        raise HTTPException(500,"Could not render map preview") from exc


@app.post("/api/deployment/buildings/{building_id}/layout")
def save_layout(building_id: str, payload: dict, x_guardian_expected_version: str = Header(default="")):
    item=_load_building(building_id); config=item["config"]
    devices=payload.get("devices",[])
    if not isinstance(devices,list): raise HTTPException(400,"devices must be an array")
    config["devices"]=devices
    config.setdefault("map",{})["layout_updated_at"]=time.time()
    config.setdefault("deployment",{})["status"]="DRAFT"
    expected=int(x_guardian_expected_version) if x_guardian_expected_version.isdecimal() else None
    _save_building(building_id,config,"DRAFT",expected)
    return {"building_id":building_id,"status":"DRAFT","devices":devices,"config":config,"version":_load_building(building_id)["version"]}


@app.post("/api/deployment/buildings/{building_id}/device")
def add_device(building_id: str, payload: dict, x_guardian_expected_version: str = Header(default="")):
    item=_load_building(building_id); config=item["config"]
    device_id=(payload.get("device_id") or f"GX-N{len(config.get('devices',[]))+1:02d}").strip()
    device={"device_id":device_id,"name":payload.get("name") or device_id,"zone":payload.get("zone") or "Unassigned","type":payload.get("type") or "GUARDIAN-X NODE","position":{"x":float(payload.get("x",.5)),"y":float(payload.get("y",.5)),"page":int(payload.get("page",1))},"status":"UNASSIGNED"}
    if any(d.get("device_id")==device_id for d in config.get("devices",[])):
        raise HTTPException(409,"Device ID already exists; reload before adding another node")
    config.setdefault("devices",[]).append(device)
    expected=int(x_guardian_expected_version) if x_guardian_expected_version.isdecimal() else None
    _save_building(building_id,config,"DRAFT",expected)
    return {"device":device,"config":config,"version":_load_building(building_id)["version"]}


# ---------------- Admin center / customer controls ----------------
class RenameDevicePayload(BaseModel):
    name: str

class DeviceOwnerPayload(BaseModel):
    user_id: Optional[int] = None


def _audit(actor: dict | None, action: str, target_type: str = "", target_id: str = "", details: dict | None = None):
    try:
        with db() as c:
            c.execute("INSERT INTO audit_log(actor_user_id,action,target_type,target_id,details_json,created_at) VALUES(?,?,?,?,?,?)",
                      (int(actor["uid"]) if actor and actor.get("uid") else None, action[:120], target_type[:60], target_id[:120], json.dumps(details or {}, ensure_ascii=False), time.time()))
            c.commit()
    except Exception:
        pass


class AdminRolePayload(BaseModel):
    role: str
    active: bool = True

class SubscriptionPayload(BaseModel):
    package_id: int
    building_id: str = ""
    expires_at: Optional[float] = None

class SubscriptionPackagePayload(BaseModel):
    name: str = Field(min_length=2,max_length=70)
    price_yearly: float = Field(ge=0,le=10000000,allow_inf_nan=False)
    description: str = Field(default="",max_length=800)
    features: list[str] = Field(default_factory=list,max_length=20)
    active: bool = True

@app.get("/api/admin/overview")
def admin_overview(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if user.get("role")!="admin": raise HTTPException(403,"Admin role required")
    now=time.time()
    with db() as c:
        users=c.execute("SELECT id,email,display_name,role,active,created_at,last_login,customer_login_id FROM users ORDER BY id").fetchall()
        packages=c.execute("SELECT * FROM subscription_packages ORDER BY price_yearly,id").fetchall()
        subs=c.execute("""SELECT us.*,u.email,u.display_name,u.role,p.name package_name,p.price_yearly,p.duration_months
                         FROM user_subscriptions us
                         JOIN users u ON u.id=us.user_id JOIN subscription_packages p ON p.id=us.package_id
                         ORDER BY us.updated_at DESC""").fetchall()
        assigned=set(int(r["user_id"]) for r in subs if r["status"]=="ACTIVE" and (r["expires_at"] is None or float(r["expires_at"] or 0)>now))
        enriched=[]
        for u in users:
            sid = c.execute("""SELECT us.*,p.name package_name,p.price_yearly,p.duration_months FROM user_subscriptions us
                              JOIN subscription_packages p ON p.id=us.package_id WHERE us.user_id=?
                              ORDER BY us.updated_at DESC LIMIT 1""", (u["id"],)).fetchone()
            row=dict(u)
            device_rows=c.execute("SELECT device_id,name FROM device_registry WHERE owner_user_id=? ORDER BY device_id", (u["id"],)).fetchall()
            row["device_count"] = len(device_rows)
            row["devices"] = [dict(x) for x in device_rows]
            row["site_count"] = c.execute("SELECT COUNT(DISTINCT building_id) AS n FROM user_subscriptions WHERE user_id=? AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?)", (u["id"], now)).fetchone()["n"]
            if sid:
                row["subscription"]={**dict(sid)}
                row["subscription_status"]="ACTIVE" if sid["status"]=="ACTIVE" and (sid["expires_at"] is None or float(sid["expires_at"] or 0)>now) else "EXPIRED"
            else:
                row["subscription"]=None; row["subscription_status"]="NONE"
            enriched.append(row)
    active_assignments=sum(1 for r in subs if r["status"]=="ACTIVE" and (r["expires_at"] is None or float(r["expires_at"] or 0)>now))
    expiring_30=sum(1 for r in subs if r["status"]=="ACTIVE" and r["expires_at"] and now < float(r["expires_at"]) <= now+30*86400)
    active_paid_annual_value=billing.overview(user)['analytics']['monthly_plan_value_minor']/100*12
    with db() as c:
        open_password_reset_requests=int(c.execute("SELECT COUNT(*) AS n FROM password_reset_requests WHERE status='OPEN'").fetchone()["n"])
    summary={
        "total_users":len(users),
        "active_users":sum(1 for r in users if r["active"]),
        "inactive_users":sum(1 for r in users if not r["active"]),
        "admins":sum(1 for r in users if r["role"]=="admin"),
        "team_members":sum(1 for r in users if r["role"]=="operator"),
        "operators":sum(1 for r in users if r["role"]=="operator"),
        "customers":sum(1 for r in users if r["role"]=="customer"),
        "users_without_active_subscription":sum(1 for r in enriched if r["role"]=="customer" and r["subscription_status"]!="ACTIVE"),
        "active_assignments":active_assignments,
        "expiring_30_days":expiring_30,
        "active_paid_annual_value":round(active_paid_annual_value,2),
        "open_password_reset_requests":open_password_reset_requests,
    }
    return {"ok":True,"current_admin":user,"summary":summary,"users":enriched,
            "packages":[{**dict(x),"features":json.loads(x["features_json"] or "[]")} for x in packages],
            "subscriptions":[dict(x) for x in subs]}

@app.post("/api/admin/users/{user_id}/role")
def admin_set_role(user_id: int, payload: AdminRolePayload, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    role=payload.role.strip().lower()
    if role not in {"admin","operator","customer"}: raise HTTPException(400,"Role must be admin, operator or customer")
    if int(user_id)==int(actor["uid"]) and (role!="admin" or not payload.active): raise HTTPException(400,"You cannot remove your own admin role")
    with db() as c:
        row=c.execute("SELECT id,email FROM users WHERE id=?",(user_id,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        c.execute("UPDATE users SET role=?,active=?,session_version=session_version+1 WHERE id=?",(role,1 if payload.active else 0,user_id)); c.commit()
    _audit(actor,"USER_ROLE_CHANGED","user",str(user_id),{"role":role,"active":bool(payload.active)})
    return {"ok":True,"user_id":user_id,"role":role,"active":payload.active}

class AdminCreateCustomer(BaseModel):
    facility: guardian_customer.FacilityInput | None = None
    customer_id: str
    display_name: str
    password: str
    contact_email: str = ""

@app.post("/api/admin/users")
def admin_create_user(body: AdminCreateCustomer, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    cid=re.sub(r"[^A-Za-z0-9_-]+","",body.customer_id.strip().upper())[:40]
    name=body.display_name.strip()[:80]
    if len(cid)<3: raise HTTPException(400,"Customer Login ID must contain at least 3 letters/numbers")
    if not name: raise HTTPException(400,"Customer name is required")
    if len(body.password)<8: raise HTTPException(400,"Password must be at least 8 characters")
    contact=body.contact_email.strip().lower()
    if contact and ("@" not in contact or len(contact)>160): raise HTTPException(400,"Invalid contact email")
    email=contact or f"{cid.lower()}@local.guardianx"
    ph,salt=_hash_password(body.password)
    with db() as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            cur=c.execute("""INSERT INTO users(email,display_name,password_hash,password_salt,role,created_at,customer_login_id)
                            VALUES(?,?,?,?,?,?,?)""", (email,name,ph,salt,"customer",time.time(),cid))
            uid=cur.lastrowid
            facility=guardian_customer.link_facility(c,uid,body.facility,_base_config) if body.facility else None
            _ops_audit(c,actor,"CUSTOMER_ONBOARDED",uid,{"facility":facility})
            c.commit()
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409,"Customer Login ID or contact email already exists") from exc
    _audit(actor,"USER_CREATED","user",str(uid),{"customer_id":cid,"display_name":name,"role":"customer"})
    return {"ok":True,"user_id":uid,"customer_id":cid,"display_name":name,"contact_email":contact,"role":"customer","facility":facility}


class AdminCreateTeamMember(BaseModel):
    login_id: str
    display_name: str
    password: str
    contact_email: str = ""

@app.post("/api/admin/team")
def admin_create_team_member(body: AdminCreateTeamMember, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    login_id=re.sub(r"[^A-Za-z0-9_-]+","",body.login_id.strip().upper())[:40]
    name=body.display_name.strip()[:80]
    if len(login_id)<3: raise HTTPException(400,"Team Login ID must contain at least 3 letters/numbers")
    if not name: raise HTTPException(400,"Team member name is required")
    if len(body.password)<8: raise HTTPException(400,"Password must be at least 8 characters")
    contact=body.contact_email.strip().lower()
    if contact and ("@" not in contact or len(contact)>160): raise HTTPException(400,"Invalid contact email")
    email=contact or f"{login_id.lower()}@team.guardianx"
    ph,salt=_hash_password(body.password)
    with db() as c:
        try:
            cur=c.execute("""INSERT INTO users(email,display_name,password_hash,password_salt,role,created_at,customer_login_id)
                            VALUES(?,?,?,?,?,?,?)""",(email,name,ph,salt,"operator",time.time(),login_id))
            c.commit(); uid=cur.lastrowid
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409,"Team Login ID or contact email already exists") from exc
    _audit(actor,"TEAM_MEMBER_CREATED","user",str(uid),{"login_id":login_id,"display_name":name,"role":"operator"})
    return {"ok":True,"user_id":uid,"login_id":login_id,"display_name":name,"contact_email":contact,"role":"operator"}

@app.get("/api/admin/subscriptions")
def admin_subscriptions(authorization: str = Header(default="")):
    _auth_user(authorization)
    with db() as c:
        rows=c.execute("SELECT * FROM subscription_packages WHERE active=1 ORDER BY price_yearly,id").fetchall()
    return {"items":[{**dict(r),"features":json.loads(r["features_json"] or "[]")} for r in rows]}

@app.post("/api/admin/subscriptions/packages")
def admin_create_package(payload: SubscriptionPackagePayload, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    result=billing.save_plan(actor,guardian_billing.PlanBody(name=payload.name,amount=str(payload.price_yearly),duration_months=12,description=payload.description,features=payload.features,active=payload.active))
    return {'ok':True,'package_id':result['id']}

@app.put('/api/admin/subscriptions/packages/{package_id}')
def admin_update_package(package_id:int,payload:SubscriptionPackagePayload,authorization:str=Header(default='')):
    _auth_user(authorization)
    raise HTTPException(409,'Use Billing to review the latest price, tenure and version before editing a plan')

@app.put("/api/admin/users/{user_id}/subscription")
def admin_assign_subscription(user_id:int,payload:SubscriptionPayload,authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    with db() as c:
        if not c.execute("SELECT id FROM users WHERE id=?",(user_id,)).fetchone(): raise HTTPException(404,"User not found")
        pkg=c.execute("SELECT * FROM subscription_packages WHERE id=? AND active=1",(payload.package_id,)).fetchone()
        if not pkg: raise HTTPException(404,"Subscription package not found")
        now=time.time(); building_id=payload.building_id.strip()
        if building_id:guardian_customer.assert_owner(c,building_id,user_id)
        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='customer'",(user_id,)).fetchone():raise HTTPException(400,"Choose a customer account")
        # Legacy admin assignment also uses the current fixed calendar term, including free plans.
        # Explicit custom expiry remains available to an administrator.
        expiry=payload.expires_at
        if expiry is None and pkg["duration_months"]:
            expiry=guardian_billing.add_months(now,int(pkg['duration_months'] or 12))
        if expiry is not None and (not math.isfinite(expiry) or expiry<=now):raise HTTPException(400,"Expiry must be a future timestamp")
        if building_id:
            c.execute("UPDATE user_subscriptions SET status='REPLACED',updated_at=? WHERE user_id=? AND building_id=? AND status='ACTIVE'",(now,user_id,building_id))
        cur=c.execute("INSERT INTO user_subscriptions(user_id,package_id,building_id,status,started_at,expires_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                  (user_id,payload.package_id,building_id,"ACTIVE",now,expiry,now))
        snapshot=dict(pkg)
        if payload.expires_at is not None:snapshot["duration_months"]=None
        billing.term(c,cur.lastrowid,snapshot,now,expiry);c.commit()
    _audit(actor,"SUBSCRIPTION_ASSIGNED","subscription",str(user_id),{"package_id":payload.package_id,"building_id":payload.building_id,"expires_at":expiry,"term":"MONTHS" if pkg["duration_months"] else "CUSTOM","duration_months":pkg["duration_months"]})
    return {"ok":True,"user_id":user_id,"package_id":payload.package_id,"building_id":payload.building_id,"expires_at":expiry,"term":"MONTHS" if pkg["duration_months"] else "CUSTOM","duration_months":pkg["duration_months"]}


@app.post("/api/admin/users/{user_id}/subscription/renew")
def admin_renew_subscription(user_id:int,payload:dict,authorization: str = Header(default="")):
    actor=billing.staff(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    if payload.get('years',1)!=1:raise HTTPException(400,'Use Billing to review one renewal term at a time')
    with db() as c:
        query="SELECT * FROM user_subscriptions WHERE user_id=? AND status='ACTIVE'";params=[user_id]
        if payload.get('building_id'):query+=' AND building_id=?';params.append(str(payload['building_id']).strip())
        rows=c.execute(query,params).fetchall()
        if len(rows)!=1:raise HTTPException(409,'Select the exact subscription in Billing')
        row=rows[0]
        latest=c.execute('SELECT package_id FROM billing_terms WHERE subscription_id=? ORDER BY starts_at DESC,id DESC LIMIT 1',(row['id'],)).fetchone()
        plan=c.execute('SELECT * FROM subscription_packages WHERE id=?',(latest['package_id'] if latest else row['package_id'],)).fetchone()
    body=guardian_billing.RenewalBody(plan_id=plan['id'],expected_plan_version=plan['version'],expected_version=row['version'],request_id=str(uuid.uuid4()))
    return billing.renew(actor,row['id'],body)

@app.post("/api/admin/users/{user_id}/active")
def admin_set_active(user_id:int, payload:dict, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    active=bool(payload.get("active", True))
    if int(user_id)==int(actor["uid"]) and not active: raise HTTPException(400,"You cannot disable your own account")
    with db() as c:
        row=c.execute("SELECT id,email FROM users WHERE id=?",(user_id,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        c.execute("UPDATE users SET active=?, session_version=session_version+1 WHERE id=?",(1 if active else 0,user_id)); c.commit()
    _audit(actor,"USER_ACTIVE_CHANGED","user",str(user_id),{"active":active})
    return {"ok":True,"user_id":user_id,"active":active}

@app.post("/api/admin/users/{user_id}/force-logout")
def admin_force_logout(user_id:int, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    if int(user_id)==int(actor["uid"]): raise HTTPException(400,"You cannot force-logout your own admin session")
    with db() as c:
        row=c.execute("SELECT id,email FROM users WHERE id=?",(user_id,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        c.execute("UPDATE users SET session_version=session_version+1 WHERE id=?",(user_id,)); c.commit()
    _audit(actor,"USER_FORCE_LOGOUT","user",str(user_id),{})
    return {"ok":True,"user_id":user_id,"message":"All existing sign-in sessions for this account have been revoked."}


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id:int, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    if int(user_id)==int(actor["uid"]): raise HTTPException(400,"You cannot delete your own admin account")
    with db() as c:
        row=c.execute("SELECT id,email,display_name FROM users WHERE id=?",(user_id,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        c.execute("DELETE FROM password_reset_requests WHERE user_id=?",(user_id,))
        c.execute("DELETE FROM customer_facilities WHERE customer_id=?",(user_id,))
        c.execute("DELETE FROM user_subscriptions WHERE user_id=?",(user_id,))
        c.execute("DELETE FROM device_registry WHERE owner_user_id=?",(user_id,))
        c.execute("DELETE FROM users WHERE id=?",(user_id,)); c.commit()
    _audit(actor,"USER_DELETED","user",str(user_id),{"email":row["email"]})
    return {"ok":True,"user_id":user_id,"deleted":True,"email":row["email"]}


@app.post("/api/admin/users/{user_id}/password")
def admin_reset_password(user_id:int, payload:dict, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    password=str(payload.get("password") or "")
    if len(password)<8: raise HTTPException(400,"Password must be at least 8 characters")
    with db() as c:
        row=c.execute("SELECT id FROM users WHERE id=?",(user_id,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        ph,salt=_hash_password(password)
        c.execute("UPDATE users SET password_hash=?,password_salt=?,active=1,session_version=session_version+1 WHERE id=?",(ph,salt,user_id)); c.commit()
    _audit(actor,"USER_PASSWORD_RESET","user",str(user_id),{})
    return {"ok":True,"user_id":user_id,"active":True}

@app.get("/api/admin/password-reset-requests")
def admin_password_reset_requests(limit:int=50, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    limit=max(1,min(200,limit))
    with db() as c:
        rows=c.execute("""SELECT pr.*,u.email user_email,u.display_name user_name,u.active user_active
                         FROM password_reset_requests pr LEFT JOIN users u ON u.id=pr.user_id
                         WHERE pr.status='OPEN' ORDER BY pr.created_at DESC LIMIT ?""",(limit,)).fetchall()
    return {"items":[dict(r) for r in rows]}


@app.post("/api/admin/password-reset-requests/{request_id}/complete")
def admin_complete_password_reset(request_id:int,payload:dict,authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    password=str(payload.get("password") or "")
    if len(password)<8: raise HTTPException(400,"New password must be at least 8 characters")
    with db() as c:
        req=c.execute("SELECT * FROM password_reset_requests WHERE id=? AND status='OPEN'",(request_id,)).fetchone()
        if not req: raise HTTPException(404,"Open recovery request not found")
        uid=req["user_id"]
        if uid is None:
            # Allow admin to bind the request to a verified user ID when the customer forgot both ID and password.
            uid_val=payload.get("user_id")
            if uid_val is None or not str(uid_val).isdigit(): raise HTTPException(400,"Provide the verified Customer/User ID")
            uid=int(uid_val)
        else:
            uid=int(uid)
        row=c.execute("SELECT id,email FROM users WHERE id=?",(uid,)).fetchone()
        if not row: raise HTTPException(404,"User not found")
        ph,salt=_hash_password(password)
        now=time.time()
        c.execute("UPDATE users SET password_hash=?,password_salt=?,active=1,session_version=session_version+1 WHERE id=?",(ph,salt,uid))
        c.execute("UPDATE password_reset_requests SET status='COMPLETED',handled_at=?,handled_by=?,user_id=? WHERE id=?",(now,int(actor["uid"]),uid,request_id))
        c.commit()
    _audit(actor,"PASSWORD_RESET_REQUEST_COMPLETED","password_reset_request",str(request_id),{"user_id":uid})
    return {"ok":True,"request_id":request_id,"user_id":uid,"email":row["email"],"message":"Password reset completed and account enabled."}


@app.get("/api/admin/audit")
def admin_audit(limit:int=50, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    limit=max(1,min(200,limit))
    with db() as c:
        rows=c.execute("""SELECT a.*,u.email actor_email,u.display_name actor_name FROM audit_log a
                         LEFT JOIN users u ON u.id=a.actor_user_id ORDER BY a.created_at DESC LIMIT ?""",(limit,)).fetchall()
    return {"items":[dict(r) for r in rows]}

@app.post("/api/admin/buildings")
def admin_create_building(payload:dict, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    name=str(payload.get("name") or "").strip(); site_type=_site_type(payload.get("site_type"),strict=True)
    if len(name)<2: raise HTTPException(400,"Building/site name is required")
    building_id="BLD-"+uuid.uuid4().hex[:10].upper()
    config=_base_config(name,site_type,{"pages":1})
    config["building"]["id"]=building_id
    now=time.time()
    with db() as c:
        c.execute("INSERT INTO buildings(building_id,name,site_type,status,version,created_at,updated_at,config_json) VALUES(?,?,?,?,?,?,?,?)",
                  (building_id,name,site_type,"DRAFT",1,now,now,json.dumps(config)))
        c.commit()
    _building_dir(building_id).mkdir(parents=True,exist_ok=True)
    _audit(actor,"BUILDING_CREATED","building",building_id,{"name":name,"site_type":site_type})
    return {"ok":True,"building_id":building_id,"status":"DRAFT","config":config}

class FacilityTypeChange(BaseModel):
    site_type:str=Field(pattern='^(school|office|hospital|coaching|commercial|home|other)$')
    expected_version:int=Field(ge=1)

@app.patch('/api/admin/buildings/{building_id}/type')
def change_facility_type(building_id:str,body:FacilityTypeChange,authorization:str=Header(default='')):
    actor=_auth_user(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM buildings WHERE building_id=?',(building_id,)).fetchone()
        if not row:raise HTTPException(404,'Site not found')
        if row['version']!=body.expected_version:raise HTTPException(409,'Site changed. Refresh before saving.')
        config=json.loads(row['config_json'] or '{}');version=row['version']+1
        config.setdefault('building',{}).update(site_type=body.site_type,version=version)
        c.execute('UPDATE buildings SET site_type=?,version=?,config_json=?,updated_at=? WHERE building_id=?',(body.site_type,version,json.dumps(config),time.time(),building_id))
        _ops_audit(c,actor,'FACILITY_TYPE_CHANGED',building_id,{'previous':row['site_type'],'site_type':body.site_type})
    return {'ok':True,'building_id':building_id,'site_type':body.site_type,'version':version}

@app.get("/api/customer/overview")
def customer_overview(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if user.get("role") != "customer": raise HTTPException(403,"Customer account required")
    uid=int(user["uid"]); now=time.time()
    with db() as c:
        u=c.execute("SELECT id,email,display_name,role,active,created_at,last_login,customer_login_id FROM users WHERE id=?",(uid,)).fetchone()
        subs=c.execute("""SELECT us.id,us.building_id,us.status,us.started_at,us.expires_at,p.id package_id,p.name package_name,p.price_yearly,p.duration_months,p.description,p.features_json
                         FROM user_subscriptions us JOIN subscription_packages p ON p.id=us.package_id
                         WHERE us.user_id=? ORDER BY us.updated_at DESC""",(uid,)).fetchall()
    with db() as c:billing_rows={r['id']:r for r in billing.subscriptions(c,uid)}
    subs=[dict(r) for r in subs]
    for row in subs:
        term=billing_rows.get(row['id'],{}).get('current_term',{})
        row['package_name']=term.get('plan_name',row['package_name'])
        row['price_yearly']=(term.get('amount_minor') or 0)/100
        row['duration_months']=term.get('duration_months')
        row['price_reference_source']=term.get('source','LEGACY_CATALOG')
    active=[dict(r) for r in subs if r["status"]=="ACTIVE" and (r["expires_at"] is None or float(r["expires_at"] or 0)>now)]
    building_ids=sorted({r["building_id"] for r in active if r["building_id"]})
    devices=[]; buildings=[]
    _, permitted_devices = _active_customer_scope(user)
    for bid in building_ids:
        try:
            item=_load_building(bid); cfg=item["config"]; buildings.append({"building_id":bid,"name":item["name"],"site_type":item["site_type"],"status":item["status"],"version":item["version"]})
            for d in cfg.get("devices",[]) or []:
                if str(d.get("device_id") or "") in permitted_devices:
                    devices.append({"building_id":bid,**d})
        except HTTPException:
            continue
    # Newly paired HTTPS sensors are shown even before the admin places them on a reviewed floor plan.
    if building_ids:
        with db() as c:
            assigned=c.execute("""SELECT h.device_id,h.building_id,h.revoked,h.last_seen,d.name
                FROM hardware_credentials h LEFT JOIN device_registry d ON d.device_id=h.device_id
                WHERE h.owner_user_id=?""",(uid,)).fetchall()
        visible_ids={str(d.get("device_id") or "") for d in devices}
        for h in assigned:
            if h["building_id"] in building_ids and h["device_id"] in permitted_devices and h["device_id"] not in visible_ids:
                devices.append({"device_id":h["device_id"],"name":h["name"] or h["device_id"],
                                "building_id":h["building_id"],"status":"REVOKED" if h["revoked"] else "PAIRED_NOT_SURVEYED",
                                "last_seen":h["last_seen"],"placement":"REQUIRES_SITE_SURVEY"})
    devices=_response_devices(user)
    return {"ok":True,"user":dict(u) if u else user,"customer_id":uid,"customer_login_id":(u["customer_login_id"] if u else user.get("customer_login_id")),"subscriptions":active,"all_subscriptions":[dict(r) for r in subs],"buildings":buildings,"devices":devices,"latest":sensor(authorization=authorization),"server":{"online":True,"version":app.version,"time":now}}

@app.post("/api/devices/{device_id}/rename")
def rename_device(device_id:str,payload:RenameDevicePayload,authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        if device_id not in allowed:
            raise HTTPException(403, "Device is not assigned to this customer")
    name=payload.name.strip()[:80]
    if not name: raise HTTPException(400,"Device name is required")
    with db() as c:
        # Renaming must NEVER claim ownership of a device or alter its assigned customer.
        existing=c.execute("SELECT owner_user_id FROM device_registry WHERE device_id=?",(device_id,)).fetchone()
        if user.get("role")!="admin" and (not existing or existing["owner_user_id"]!=int(user["uid"])):
            raise HTTPException(403,"Only an assigned owner may rename this device")
        if existing:
            c.execute("UPDATE device_registry SET name=?,updated_at=? WHERE device_id=?",(name,time.time(),device_id))
        else:
            c.execute("INSERT INTO device_registry(device_id,name,owner_user_id,updated_at) VALUES(?,?,NULL,?)",(device_id,name,time.time()))
        c.commit()
        rows=c.execute("SELECT building_id,config_json FROM buildings").fetchall()
        changed=0
        for row in rows:
            cfg=json.loads(row["config_json"] or "{}")
            touched=False
            for d in cfg.get("devices",[]) or []:
                if d.get("device_id")==device_id: d["name"]=name; touched=True
            if touched:
                cfg["map"]=cfg.get("map",{}); cfg["map"]["device_names_updated_at"]=time.time()
                c.execute("UPDATE buildings SET config_json=?,updated_at=? WHERE building_id=?",(json.dumps(cfg),time.time(),row["building_id"])); changed+=1
        c.commit()
    _audit(user,"DEVICE_RENAMED","device",device_id,{"name":name,"buildings_updated":changed})
    return {"ok":True,"device_id":device_id,"name":name,"buildings_updated":changed}

@app.put("/api/admin/devices/{device_id}/owner")
def admin_assign_device_owner(device_id:str,payload:DeviceOwnerPayload,authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get('role')!='admin':raise HTTPException(403,'Admin role required')
    if payload.user_id is not None:
        with db() as c:r=c.execute('SELECT name,building_id FROM device_registry WHERE device_id=?',(device_id,)).fetchone()
        return assign_fleet(FleetAssignment(customer_id=payload.user_id,building_id=r['building_id'] if r else '',devices=[FleetDeviceInput(device_id=device_id,name=r['name'] if r else device_id)]),authorization)
    with db() as c:
        if c.execute('SELECT 1 FROM hardware_credentials WHERE device_id=?',(device_id,)).fetchone():raise HTTPException(409,'Review hardware provisioning before removing customer ownership')
        if c.execute('SELECT 1 FROM sensor_history WHERE device_id=? UNION ALL SELECT 1 FROM incidents WHERE device_id=? UNION ALL SELECT 1 FROM device_maintenance WHERE device_id=? LIMIT 1',(device_id,device_id,device_id)).fetchone():raise HTTPException(409,'Historical devices retain their owner; use a new ID for another customer')
        c.execute('UPDATE device_registry SET owner_user_id=NULL,building_id=?,updated_at=? WHERE device_id=?',('',time.time(),device_id));c.commit()
    _audit(actor,'DEVICE_OWNER_CLEARED','device',device_id,{})
    return {'ok':True,'device_id':device_id,'owner_user_id':None}


@app.get("/api/devices/registry")
def device_registry(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    with db() as c: rows=c.execute("SELECT * FROM device_registry ORDER BY device_id").fetchall()
    items=[dict(r) for r in rows]
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        items=[x for x in items if x.get("device_id") in allowed]
    return {"items":items}

# ---------------- V24: per-device provisioning / secure direct hardware ingest ----------------
class HardwareProvisionPayload(BaseModel):
    device_id: str = Field(min_length=3,max_length=64)
    building_id: str
    customer_user_id: Optional[int] = None
    name: str = ""


def _admin_authorized(authorization: str) -> dict:
    actor=_auth_user(authorization)
    if actor.get("role")!="admin": raise HTTPException(403,"Admin role required")
    return actor


def _hardware_rows():
    with db() as c:
        rows=c.execute("""SELECT h.device_id,h.building_id,h.owner_user_id,h.revoked,h.created_at,h.last_seen,
                      h.updated_at,d.name FROM hardware_credentials h LEFT JOIN device_registry d ON d.device_id=h.device_id
                      ORDER BY h.created_at DESC""").fetchall()
    now=time.time()
    return [{**dict(r),"online":bool(r["last_seen"] and now-float(r["last_seen"])<40),
             "last_seen_seconds":round(now-float(r["last_seen"]),1) if r["last_seen"] else None} for r in rows]

@app.get("/api/admin/hardware/devices")
def hardware_devices(authorization: str = Header(default="")):
    _admin_authorized(authorization)
    return {"items":_hardware_rows(),"note":"Secrets are displayed once at provisioning/rotation; never in this list"}

@app.post("/api/admin/hardware/provision")
def hardware_provision(body: HardwareProvisionPayload, authorization: str = Header(default="")):
    actor=_admin_authorized(authorization)
    device_id=body.device_id.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,63}",device_id):
        raise HTTPException(400,"Device ID must be 3–64 ASCII letters, numbers, dash or underscore")
    name=body.name.strip()[:80] or device_id
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute('SELECT owner_user_id,building_id FROM device_registry WHERE device_id=?',(device_id,)).fetchone()
        if existing and (existing['owner_user_id'] not in {None,body.customer_user_id} or (existing['building_id'] and existing['building_id']!=body.building_id)):
            raise HTTPException(409,'Device already has a different customer/site. Use a new device ID to preserve history ownership')
        building=c.execute("SELECT building_id FROM buildings WHERE building_id=?",(body.building_id,)).fetchone()
        if not building: raise HTTPException(404,"Site/building not found")
        if c.execute("SELECT 1 FROM hardware_credentials WHERE device_id=?",(device_id,)).fetchone():
            raise HTTPException(409,"Device already provisioned. Rotate its secret instead")
        if body.customer_user_id is not None:
            user=c.execute("SELECT id FROM users WHERE id=? AND role='customer' AND active=1",(body.customer_user_id,)).fetchone()
            if not user: raise HTTPException(404,"Active customer account not found")
            sub=c.execute("""SELECT 1 FROM user_subscriptions WHERE user_id=? AND building_id=?
                AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?) LIMIT 1""",
                (body.customer_user_id,body.building_id,time.time())).fetchone()
            if not sub: raise HTTPException(400,"Assign an active subscription for this site before linking customer hardware")
        raw=secrets.token_urlsafe(32)
        now=time.time()
        c.execute("INSERT INTO hardware_credentials(device_id,building_id,owner_user_id,token_hash,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                  (device_id,body.building_id,body.customer_user_id,hashlib.sha256(raw.encode()).hexdigest(),now,now))
        c.execute("INSERT INTO device_registry(device_id,name,owner_user_id,updated_at,building_id) VALUES(?,?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET name=excluded.name,owner_user_id=excluded.owner_user_id,updated_at=excluded.updated_at,building_id=excluded.building_id",
                  (device_id,name,body.customer_user_id,now,body.building_id))
        c.commit()
    _audit(actor,"HARDWARE_PROVISIONED","device",device_id,{"building_id":body.building_id,"owner_user_id":body.customer_user_id})
    return {"ok":True,"device_id":device_id,"building_id":body.building_id,"customer_user_id":body.customer_user_id,
            "device_token":raw,"ingest_path":"/api/hardware/ingest","header":"X-Device-Token",
            "warning":"Save this secret securely; it is shown only once. Use HTTPS and a trusted server certificate."}

@app.post("/api/admin/hardware/{device_id}/rotate")
def hardware_rotate(device_id: str, authorization: str = Header(default="")):
    actor=_admin_authorized(authorization)
    raw=secrets.token_urlsafe(32)
    with db() as c:
        exists=c.execute("SELECT device_id FROM hardware_credentials WHERE device_id=?",(device_id,)).fetchone()
        if not exists: raise HTTPException(404,"Device not provisioned")
        c.execute("UPDATE hardware_credentials SET token_hash=?,updated_at=?,revoked=0 WHERE device_id=?",
                 (hashlib.sha256(raw.encode()).hexdigest(),time.time(),device_id));c.commit()
    _audit(actor,"HARDWARE_KEY_ROTATED","device",device_id,{})
    return {"ok":True,"device_id":device_id,"device_token":raw,"warning":"Old token revoked immediately; update firmware secret"}

@app.post("/api/admin/hardware/{device_id}/revoke")
def hardware_revoke(device_id: str, authorization: str = Header(default="")):
    actor=_admin_authorized(authorization)
    with db() as c:
        cur=c.execute("UPDATE hardware_credentials SET revoked=1,updated_at=? WHERE device_id=?",(time.time(),device_id));c.commit()
        if not cur.rowcount: raise HTTPException(404,"Device not provisioned")
    _audit(actor,"HARDWARE_REVOKED","device",device_id,{})
    return {"ok":True,"device_id":device_id,"revoked":True}


def _verify_hardware_token(device_id: str, token: str) -> dict:
    if not token or len(token)>256: raise HTTPException(401,"X-Device-Token is required")
    with db() as c:
        row=c.execute("SELECT * FROM hardware_credentials WHERE device_id=?",(device_id,)).fetchone()
    if not row or row["revoked"] or not hmac.compare_digest(str(row["token_hash"]),hashlib.sha256(token.encode()).hexdigest()):
        raise HTTPException(401,"Invalid or revoked hardware token")
    return dict(row)

@app.post("/api/hardware/ingest")
def hardware_ingest(payload: SensorData, x_device_token: str = Header(default="")):
    dev=str(payload.device_id or "").strip().upper()
    _verify_hardware_token(dev,x_device_token)
    # Physical data must never be silently rewritten as a DEMO source.
    # Server time is authoritative; an ESP32 clock cannot spoof incident chronology.
    result=process(payload.model_copy(update={"device_id":dev,"timestamp":time.time()}),source="DEVICE")
    with db() as c:
        c.execute("UPDATE hardware_credentials SET last_seen=? WHERE device_id=?",(time.time(),dev));c.commit()
    record_heartbeat(dev,"DIRECT-HTTPS",None,None,time.time())
    return {**result,"hardware_authenticated":True}

class DeviceGsmStatusPayload(GsmGatewayReport):
    device_id: str = Field(min_length=1, max_length=64)


@app.post("/api/hardware/gsm/status")
def hardware_gsm_status(payload: DeviceGsmStatusPayload, x_device_token: str = Header(default="")):
    # A customer-provisioned device may update ONLY its own modem status.
    device_id=payload.device_id.strip().upper()
    _verify_hardware_token(device_id,x_device_token)
    record_gsm_report("DIRECT-ESP32",device_id,payload)
    return {"ok":True,"device_id":device_id,"note":"AT command acceptance does not confirm call answer or SMS delivery"}


@app.get("/api/hardware/check/{device_id}")
def hardware_check(device_id: str, x_device_token: str = Header(default="")):
    row=_verify_hardware_token(device_id.strip().upper(),x_device_token)
    return {"ok":True,"device_id":row["device_id"],"building_id":row["building_id"],
            "message":"Connected to GUARDIAN-X. This check does not create an emergency incident."}

# ---------------- Voice Evacuation Pack ----------------
VOICE_PROFILES = {
    "male": {"voice": "Orus", "label": "MALE · FIRM / AUTHORITATIVE"},
    "female": {"voice": "Kore", "label": "FEMALE · FIRM / AUTHORITATIVE"},
}


def voice_calls_today() -> int:
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with db() as c:
        row = c.execute("SELECT calls FROM voice_usage WHERE day=?", (day,)).fetchone()
    return int(row["calls"] if row else 0)


def _record_voice_call():
    day = time.strftime("%Y-%m-%d", time.gmtime())
    now = time.time()
    with db() as c:
        c.execute("""INSERT INTO voice_usage(day,calls,last_call) VALUES(?,?,?)
                     ON CONFLICT(day) DO UPDATE SET calls=calls+1,last_call=excluded.last_call""",
                  (day, 1, now))
        c.commit()


def _voice_scripts(config: dict, language: str = "en") -> list[dict]:
    """Generic drafts only. Map labels never become route or all-clear instructions."""
    emergency="Emergency alert reported. Follow the school's approved emergency procedure and instructions from authorised staff."
    status="Guardian X monitoring is running. Device reports do not confirm that the school is safe."
    if language.lower() in {"hi","hindi"}:
        emergency="आपातकालीन चेतावनी मिली है। स्कूल की स्वीकृत आपातकालीन प्रक्रिया और अधिकृत कर्मचारियों के निर्देशों का पालन करें।"
        status="गार्डियन एक्स मॉनिटरिंग चल रही है। डिवाइस की रिपोर्ट स्कूल के सुरक्षित होने की पुष्टि नहीं करती।"
    return [{"id":"emergency_general","filename":"0001_emergency","text":emergency},{"id":"monitoring_status","filename":"0002_monitoring_status","text":status}]


def _gemini_tts_wav(api_key: str, model: str, voice: str, text_value: str, language: str = "en") -> bytes:
    """Generate one WAV using Gemini TTS. Returned unary WAV is 24 kHz mono PCM."""
    style = ("Authoritative emergency public-address voice. Strict, loud, clear, urgent, calm under pressure. "
             "Speak slowly enough to understand in a noisy building. Strong articulation, short decisive pauses. "
             "No music, no sound effects, no conversational tone. Language: " + language + ".")
    payload = {
        "model": model,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": text_value,
            "annotations": [{"type": "speech_metadata", "style": style}]
        }]}],
        "response_format": {"type": "audio", "mime_type": "audio/wav"},
        "generation_config": {"speech_config": [{"voice": voice}]}
    }
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": api_key}, method="POST")
    with urllib.request.urlopen(req, timeout=max(20, GEMINI_TIMEOUT * 4)) as response:
        data = json.loads(response.read().decode("utf-8"))
    # Current Interactions REST shape: steps -> content -> audio -> data (base64).
    for step in reversed(data.get("steps", [])):
        for content in reversed(step.get("content", [])):
            if content.get("type") == "audio" and content.get("data"):
                return base64.b64decode(content["data"])
    # Defensive support for convenience/alternate response shapes.
    audio = data.get("output_audio") or {}
    if isinstance(audio, dict) and audio.get("data"):
        return base64.b64decode(audio["data"])
    raise ValueError("Gemini TTS returned no audio data")


def _windows_offline_tts_wav(text_value: str, gender: str, language: str = "en") -> bytes:
    """Optional no-cloud Windows SAPI synthesizer. Depends on installed OS voices.

    English Windows voices may be available; Hindi voice support is NOT bundled.
    This mode needs no Gemini token and cannot be silently mistaken for cloud TTS.
    """
    import sys, tempfile
    if os.name != "nt":
        raise ValueError("OFFLINE WINDOWS SAPI works on Windows only. Use Gemini TTS or a Windows PC.")
    with tempfile.TemporaryDirectory(prefix="guardianx-sapi-") as work:
        input_path=Path(work)/"words.txt";output_path=Path(work)/"voice.wav"
        input_path.write_text(text_value,encoding="utf-8")
        gender_hint="Male" if gender=="male" else "Female"
        script=(
          "Add-Type -AssemblyName System.Speech; "
          "$syn = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "try { "
          "try { $syn.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::"+gender_hint+") } catch {}; "
          "$syn.SetOutputToWaveFile($args[1]); "
          "$syn.Speak([System.IO.File]::ReadAllText($args[0], [System.Text.Encoding]::UTF8)); "
          "} finally { $syn.Dispose() }"
        )
        done=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script,
                    str(input_path),str(output_path)],capture_output=True,text=True,timeout=90)
        if done.returncode != 0 or not output_path.exists():
            raise ValueError("Windows SAPI voice generation failed. Check installed system voice and language: "+(done.stderr or done.stdout)[-300:])
        wav=output_path.read_bytes()
        if not wav.startswith(b"RIFF"): raise ValueError("Offline speech engine did not return WAV audio")
        return wav


def _wav_to_mp3(wav_bytes: bytes, mp3_path: Path):
    """Convert Gemini WAV to a DFPlayer-friendly MP3 when ffmpeg is available."""
    wav_path = mp3_path.with_suffix(".wav")
    wav_path.write_bytes(wav_bytes)
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path),
                        "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3_path)], check=True, timeout=30)
    except Exception:
        # WAV itself is supported by DFPlayer; preserve it if MP3 conversion is unavailable.
        return wav_path
    try: wav_path.unlink()
    except OSError: pass
    return mp3_path


def _voice_pack_dir(building_id: str) -> Path:
    folder = _building_dir(building_id) / "voice_pack"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


VOICE_GENERATION_LOCK=threading.Lock()

def generate_voice_pack(building_id: str, voices: list[str], language: str = "en", tts_model: str | None = None) -> dict:
    item = _load_building(building_id)
    cfg = get_ai_config()
    offline = (tts_model or "").strip()=="offline-windows-sapi"
    if not offline and not cfg["api_key"]:
        raise HTTPException(400, "Gemini API key is not configured. Choose offline-windows-sapi on Windows or add a Gemini key in AI ENGINE.")
    if language not in {"en","hi"}:raise HTTPException(400,"Choose English or Hindi")
    voices = list(dict.fromkeys(v for v in voices if v in VOICE_PROFILES))
    if not voices: raise HTTPException(400, "Choose at least one voice profile: male or female")
    tts_model = (tts_model or GEMINI_TTS_MODEL).strip()
    if not offline and not re.match(r"^gemini-[A-Za-z0-9._-]*tts[A-Za-z0-9._-]*$", tts_model):
        raise HTTPException(400, "Selected voice model is not a supported Gemini TTS model")
    scripts = _voice_scripts(item["config"], language)
    needed = len(scripts) * len(voices)
    remaining = max(0, GEMINI_TTS_DAILY_LIMIT - voice_calls_today())
    if not offline and needed > remaining:
        raise HTTPException(429, f"Voice pack needs {needed} TTS generations, but only {remaining} remain in today's local TTS budget. Increase GEMINI_TTS_DAILY_LIMIT or generate fewer voices.")
    root = _voice_pack_dir(building_id) / "runs" / uuid.uuid4().hex
    root.mkdir(parents=True,exist_ok=True)
    manifest = {"building_id": building_id, "building_name": item["name"], "generated_at": time.time(),
                "tts_model": tts_model, "language": language, "profiles": {}, "dfplayer": {"folder": "mp3", "numbered_files": True}}
    generated_files=[]
    errors=[]
    for profile in voices:
        profile_dir = root / profile / "mp3"
        profile_dir.mkdir(parents=True, exist_ok=True)
        manifest["profiles"][profile] = {"voice": VOICE_PROFILES[profile]["voice"], "label": VOICE_PROFILES[profile]["label"], "assets": []}
        for script in scripts:
            stem=script["filename"]
            out=profile_dir / f"{stem}.mp3"
            try:
                wav=(_windows_offline_tts_wav(script["text"],profile,language) if offline
                     else _gemini_tts_wav(cfg["api_key"], tts_model, VOICE_PROFILES[profile]["voice"], script["text"], language))
                if not offline: _record_voice_call()
                import wave
                with wave.open(io.BytesIO(wav),'rb') as audio:
                    duration=audio.getnframes()/audio.getframerate()
                    if duration<=0:raise ValueError('Empty synthesized audio')
                actual=_wav_to_mp3(wav,out)
                rel=str(actual.relative_to(root)).replace("\\","/")
                asset={"id":script["id"],"file":rel,"text":script["text"],"duration_seconds":round(duration,2),"sha256":hashlib.sha256(actual.read_bytes()).hexdigest(),"format":actual.suffix.lstrip(".")}
                manifest["profiles"][profile]["assets"].append(asset); generated_files.append(actual)
            except Exception as exc:
                errors.append({"profile":profile,"id":script["id"],"error":str(exc)})
                break
    manifest["complete"] = len(generated_files)==needed
    manifest["errors"] = errors
    (root / "VOICE_MANIFEST.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    readme=(root / "README_SD_CARD.txt")
    readme.write_text("GUARDIAN-X VOICE EVACUATION PACK\n\n1. Choose one profile folder: male or female.\n2. Copy its mp3 folder to the root of a FAT32 microSD card.\n3. Keep the numbered filenames unchanged.\n4. Insert the card into DFPlayer Mini.\n5. Gateway track 0001 is the generic emergency message. Review track mapping on site before playback.\n\nGeneric announcements need school authority review. No map-specific routes or all-clear instructions are generated. Replace old route packs during commissioning.\n",encoding="utf-8")
    if not manifest['complete']:
        return {'building_id':building_id,'profiles':manifest['profiles'],'scripts':len(scripts),'generated':len(generated_files),'complete':False,'errors':errors,'previous_pack_preserved':True}
    # Publish only a complete immutable run; failed runs never overwrite a working pack.
    zip_path=root / f"GUARDIAN-X_{building_id}_Voice_Pack.zip"
    with zipfile.ZipFile(zip_path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob("*")):
            if f.is_file() and f!=zip_path: z.write(f,f.relative_to(root))
    item["config"].setdefault("voice",{})["language"]=language
    item["config"]["voice"]["dynamic_tts"]=False
    item["config"]["voice"]["active_run"]=root.name
    item["config"]["voice"]["complete"]=len(generated_files)==needed
    item["config"]["voice"]["tts_model"]=tts_model
    item["config"]["voice"]["assets"]=manifest["profiles"]
    item["config"]["voice"]["last_generated_at"]=time.time()
    item["config"]["voice"]["review_required"]=True
    _save_building(building_id,item["config"],"DRAFT",item["version"])
    return {"building_id":building_id,"tts_model":tts_model,"profiles":manifest["profiles"],"scripts":len(scripts),"generated":len(generated_files),"complete":len(generated_files)==needed,"errors":errors,"zip":f"/api/deployment/buildings/{building_id}/voice-pack/download","manifest":manifest}


@app.get("/api/deployment/buildings/{building_id}/voice-pack/preview")
def preview_voice_scripts(building_id: str, language: str = "en"):
    item=_load_building(building_id)
    return {"building_id":building_id,"scripts":_voice_scripts(item["config"],language),"review_required":True,
            "note":"Human-approved evacuation wording, exits and assembly instructions are required before playback."}

@app.get("/api/ai/tts-models")
def list_ai_tts_models():
    cfg=get_ai_config()
    if not cfg["api_key"]:
        return {"configured":False,"models":[{"name":"offline-windows-sapi","display_name":"Windows offline voice (no cloud quota; installed voices only)"},{"name":GEMINI_TTS_MODEL,"display_name":"Gemini cloud voice (may be billable)"}]}
    try:
        url="https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
        req=urllib.request.Request(url,headers={"x-goog-api-key":cfg["api_key"]},method="GET")
        with urllib.request.urlopen(req,timeout=GEMINI_TIMEOUT) as response: data=json.loads(response.read().decode("utf-8"))
        items=[]
        for m in data.get("models",[]):
            name=m.get("name","").replace("models/","")
            if "tts" in name.lower(): items.append({"name":name,"display_name":m.get("displayName",name)})
        if not any(x["name"]==GEMINI_TTS_MODEL for x in items): items.append({"name":GEMINI_TTS_MODEL,"display_name":"Gemini cloud TTS"})
        items.insert(0,{"name":"offline-windows-sapi","display_name":"Windows offline voice (installed voices only)"})
        return {"configured":True,"models":items}
    except Exception as exc:
        return {"configured":True,"models":[{"name":"offline-windows-sapi","display_name":"Windows offline voice"},{"name":GEMINI_TTS_MODEL,"display_name":"Gemini cloud voice"}],"error":str(exc)}

@app.get("/api/deployment/buildings/{building_id}/voice-pack/status")
def voice_pack_status(building_id: str):
    item=_load_building(building_id)
    v=item["config"].get("voice",{})
    root=_voice_pack_dir(building_id)
    run=_load_building(building_id)['config'].get('voice',{}).get('active_run')
    if run and re.fullmatch(r'[a-f0-9]{32}',run):root=root/'runs'/run
    zip_path=(root if run else root.parent) / f"GUARDIAN-X_{building_id}_Voice_Pack.zip"
    return {"building_id":building_id,"configured":bool(v.get("assets")) and bool(v.get("complete",True)),"model":v.get("tts_model",GEMINI_TTS_MODEL),"language":v.get("language","en"),"last_generated_at":v.get("last_generated_at"),"profiles":v.get("assets",{}),"download_available":zip_path.exists() and bool(v.get("complete",True)),"tts_calls_today":voice_calls_today(),"tts_daily_budget":GEMINI_TTS_DAILY_LIMIT,"run_id":v.get("active_run"),"review_required":v.get("review_required",True)}


@app.post("/api/deployment/buildings/{building_id}/voice-pack")
def create_voice_pack(building_id: str, payload: dict):
    voices=payload.get("voices") or ["male","female"]
    language=str(payload.get("language") or "en")[:20]
    tts_model=str(payload.get("tts_model") or GEMINI_TTS_MODEL)
    if not VOICE_GENERATION_LOCK.acquire(blocking=False):raise HTTPException(409,'Another voice pack is generating. Retry when it finishes.')
    try:return generate_voice_pack(building_id,voices,language,tts_model)
    finally:VOICE_GENERATION_LOCK.release()


@app.get("/api/deployment/buildings/{building_id}/voice-pack/download")
def download_voice_pack(building_id: str):
    _load_building(building_id)
    root=_voice_pack_dir(building_id)
    run=_load_building(building_id)['config'].get('voice',{}).get('active_run')
    if run and re.fullmatch(r'[a-f0-9]{32}',run):root=root/'runs'/run
    zip_path=(root if run else root.parent) / f"GUARDIAN-X_{building_id}_Voice_Pack.zip"
    if not zip_path.exists(): raise HTTPException(404,"Voice pack has not been generated yet")
    from fastapi.responses import FileResponse
    return FileResponse(zip_path,media_type="application/zip",filename=zip_path.name)



def _device_incident_context(device_id):
    with db() as c:
        row=c.execute("""SELECT d.name,d.building_id,u.display_name,b.name site FROM device_registry d
            LEFT JOIN users u ON u.id=d.owner_user_id LEFT JOIN buildings b ON b.building_id=d.building_id
            WHERE d.device_id=?""",(device_id,)).fetchone()
    return {"customer":row["display_name"] or "Unassigned customer" if row else "Unassigned customer",
            "site":row["site"] or "Unassigned site" if row else "Unassigned site",
            "device_name":row["name"] or device_id if row else device_id,
            "building_id":row["building_id"] or "" if row else ""}


def _incident_context(item):
    try:context=json.loads(item.get("context_json") or "{}")
    except (ValueError,TypeError):context={}
    return context or _device_incident_context(item["device_id"])


def _evidence_state(item):
    return "AVAILABLE" if item.get("photo_count",0) else "AWAITING_UPLOAD" if item.get("camera_expected") else "NOT_REQUESTED"


def _incident_media_rows(incident_id: str) -> list[dict]:
    with db() as c:
        rows=c.execute("SELECT * FROM incident_media WHERE incident_id=? ORDER BY captured_at DESC,id DESC",(incident_id,)).fetchall()
    return [{k:v for k,v in dict(r).items() if k!="telegram_status"} for r in rows]


def _incident_allowed(user: dict, incident_row) -> bool:
    return guardian_safety.incident_allowed(db,user,incident_row)


def _create_demo_snapshot(incident_id: str, captured_at: float) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    out=INCIDENT_MEDIA_ROOT / f"{incident_id}_DEMO.png"
    img=Image.new("RGB",(1280,720),(5,12,23)); d=ImageDraw.Draw(img)
    d.rectangle((0,0,1280,110),fill=(10,28,48)); d.rectangle((0,610,1280,720),fill=(14,20,31))
    d.rectangle((70,150,1210,560),outline=(255,49,85),width=8)
    d.text((80,35),"GUARDIAN-X · SIMULATION CAMERA EVIDENCE",fill=(240,248,255))
    d.text((110,220),"FIRE DRILL / CAMERA VERIFICATION",fill=(255,80,100))
    d.text((110,295),f"Incident: {incident_id}",fill=(40,190,255))
    d.text((110,350),time.strftime("Captured: %d %b %Y %H:%M:%S",time.localtime(captured_at)),fill=(230,238,248))
    d.text((110,420),"DEMO IMAGE — NOT PHYSICAL CAMERA TELEMETRY",fill=(255,180,40))
    img.save(out,"PNG")
    return out


def _attach_media_record(incident_id: str, device_id: str, captured_at: float, path: Path, mime: str, source: str) -> int:
    with db() as c:
        cur=c.execute("INSERT INTO incident_media(incident_id,device_id,captured_at,filename,stored_path,mime_type,source,created_at) VALUES(?,?,?,?,?,?,?,?)",
                      (incident_id,device_id,captured_at,path.name,str(path),mime,source,time.time()))
        c.commit(); return int(cur.lastrowid)


def _camera_auth(device_id, token, shared):
    dev=device_id.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,63}",dev):raise HTTPException(400,"Valid linked node device_id required")
    if token:_verify_hardware_token(dev,token)
    else:
        valid=any(k and hmac.compare_digest(shared.strip(),k) for k in (SENSOR_INGEST_KEY,GATEWAY_INGEST_KEY))
        if not valid:raise HTTPException(401,"Valid linked-node credential required")
        _guard_shared_ingest(dev)
    return dev


@app.get("/api/camera/pending")
def camera_pending(device_id: str, local_event_id: str = "", x_guardian_key: str = Header(default=""), x_device_token: str = Header(default="")):
    dev=_camera_auth(device_id,x_device_token,x_guardian_key)
    with db() as c:
        if local_event_id:
            inc=c.execute("SELECT * FROM incidents WHERE device_id=? AND local_event_id=? AND data_source<>'DEMO'",(dev,local_event_id)).fetchone()
        else:
            inc=c.execute("SELECT * FROM incidents WHERE device_id=? AND status='CRITICAL' AND data_source<>'DEMO' AND timestamp>=? ORDER BY timestamp DESC LIMIT 1",(dev,time.time()-600)).fetchone()
        if not inc:return {"capture":False,"device_id":dev,"status":"AWAITING_EVENT"}
        media=c.execute("SELECT 1 FROM incident_media WHERE incident_id=? AND source='ESP32-CAM' LIMIT 1",(inc["incident_id"],)).fetchone()
    return {"capture":not bool(media),"device_id":dev,"incident_id":inc["incident_id"],"local_event_id":inc["local_event_id"],"event":inc["event"],"timestamp":inc["timestamp"]}


@app.post("/api/camera/event")
async def camera_event(file: UploadFile = File(...), incident_id: str = Form(default=""), device_id: str = Form(default=""),
        local_event_id: str = Form(default=""), capture_id: str = Form(default=""), captured_at: float = Form(default=0),
        capture_uptime_ms: int = Form(default=0), authorization: str = Header(default=""),
        x_guardian_key: str = Header(default=""), x_device_token: str = Header(default="")):
    actor=None
    if authorization.startswith("Bearer "):
        actor=_admin_authorized(authorization)
        dev=device_id.strip().upper()
    else:dev=_camera_auth(device_id,x_device_token,x_guardian_key)
    for value in (local_event_id,capture_id):
        if value and not re.fullmatch(r"[A-Za-z0-9_-]{1,96}",value):raise HTTPException(400,"Invalid event/capture identifier")
    if not incident_id and not local_event_id:raise HTTPException(400,"An exact incident_id or local_event_id is required")
    if not math.isfinite(captured_at) or captured_at<0 or captured_at>time.time()+300 or capture_uptime_ms<0:
        raise HTTPException(400,"Invalid capture time")
    if captured_at and captured_at<1577836800:raise HTTPException(400,"Unsynchronised camera clock: send captured_at=0")
    with db() as c:
        if incident_id:inc=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id.strip(),)).fetchone()
        else:inc=c.execute("SELECT * FROM incidents WHERE device_id=? AND local_event_id=?",(dev,local_event_id)).fetchone()
        if not inc:raise HTTPException(404,"Exact event not received yet; retain this frame and retry")
        if dev and inc["device_id"]!=dev:raise HTTPException(403,"Device does not match incident")
        dev=inc["device_id"]
        if not actor and inc["data_source"]=="DEMO":raise HTTPException(403,"Physical camera cannot attach to a simulation")
        if local_event_id and inc["local_event_id"]!=local_event_id:raise HTTPException(409,"Event does not match incident")
    mime=(file.content_type or "").lower();allowed={"image/jpeg":".jpg","image/png":".png","image/webp":".webp"}
    if mime not in allowed:raise HTTPException(400,"Camera evidence must be JPEG, PNG or WEBP")
    data=await file.read(MAX_INCIDENT_IMAGE_BYTES+1)
    if not data or len(data)>MAX_INCIDENT_IMAGE_BYTES:raise HTTPException(400,"Camera image is empty or too large")
    try:
        from PIL import Image as PILImage
        probe=PILImage.open(io.BytesIO(data));probe.verify()
        if probe.width*probe.height>32_000_000 or {"JPEG":"image/jpeg","PNG":"image/png","WEBP":"image/webp"}.get(probe.format)!=mime:raise ValueError()
    except Exception as exc:raise HTTPException(400,"Invalid image data or content-type") from exc
    digest=hashlib.sha256(data).hexdigest();iid=str(inc["incident_id"])
    # Old uploaders also become idempotent for byte-identical retries.
    capture_id=capture_id or hashlib.sha256((iid+digest).encode()).hexdigest()
    ts=captured_at or time.time();clock="DEVICE_CLOCK" if captured_at else "SERVER_RECEIVED"
    path=None
    try:
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT * FROM incident_media WHERE device_id=? AND capture_id=?",(dev,capture_id)).fetchone()
            if old:
                if old["incident_id"]!=iid or old["sha256"]!=digest:raise HTTPException(409,"Capture ID already belongs to different evidence")
                return {"ok":True,"duplicate":True,"incident_id":iid,"media_id":old["id"]}
            path=INCIDENT_MEDIA_ROOT/(secrets.token_hex(20)+allowed[mime]);path.write_bytes(data)
            cur=c.execute("""INSERT INTO incident_media(incident_id,device_id,captured_at,filename,stored_path,mime_type,source,created_at,capture_id,sha256,capture_time_source,capture_uptime_ms)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(iid,dev,ts,path.name,str(path),mime,"STAFF_UPLOAD" if actor else "ESP32-CAM",time.time(),capture_id,digest,clock,capture_uptime_ms))
            media_id=cur.lastrowid
    except Exception:
        if path:path.unlink(missing_ok=True)
        raise
    _push_incident_async(iid,photo=True)
    if actor:_audit(actor,"INCIDENT_PHOTO_UPLOADED","incident",iid,{"media_id":media_id,"device_id":dev})
    return {"ok":True,"duplicate":False,"incident_id":iid,"media_id":media_id,"captured_at":ts,"capture_time_source":clock,"app_alert":"UPDATED"}


@app.get("/api/incidents/{incident_id}/media")
def incident_media(incident_id: str, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    with db() as c: inc=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
    if not inc: raise HTTPException(404,"Incident not found")
    if not _incident_allowed(user,inc): raise HTTPException(403,"Incident is not assigned to this account")
    rows=_incident_media_rows(incident_id)
    return {"incident_id":incident_id,"items":[{k:v for k,v in r.items() if k!="stored_path"} for r in rows]}


@app.get("/api/incidents/{incident_id}/media/{media_id}")
def incident_media_file(incident_id: str, media_id: int, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    with db() as c:
        inc=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
        media=c.execute("SELECT * FROM incident_media WHERE id=? AND incident_id=?",(media_id,incident_id)).fetchone()
    if not inc or not media: raise HTTPException(404,"Incident media not found")
    if not _incident_allowed(user,inc): raise HTTPException(403,"Incident is not assigned to this account")
    path=Path(media["stored_path"])
    if not path.exists(): raise HTTPException(404,"Incident image file is missing")
    from fastapi.responses import FileResponse
    return FileResponse(path,media_type=media["mime_type"],headers={"Cache-Control":"no-store"})


def _incident_pdf_response(incident_id: str, user: dict):
    with db() as c:
        row=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
        if not row:raise HTTPException(404,"Incident not found")
        if not _incident_allowed(user,row):raise HTTPException(403,"Incident is not assigned to this account")
        if not safety.permission(user,row,'can_export'):raise HTTPException(403,"PDF export permission has not been granted for this customer")
        device=c.execute("SELECT d.name,d.building_id,u.display_name FROM device_registry d LEFT JOIN users u ON u.id=d.owner_user_id WHERE d.device_id=?",(row['device_id'],)).fetchone()
        hardware=c.execute("SELECT building_id FROM hardware_credentials WHERE device_id=?",(row['device_id'],)).fetchone()
        bid=(hardware['building_id'] if hardware else '') or (device['building_id'] if device else '')
        site=c.execute("SELECT name FROM buildings WHERE building_id=?",(bid,)).fetchone()
        updates=[dict(r) for r in c.execute("SELECT action,note,actor_name,created_at,version FROM incident_updates WHERE incident_id=? ORDER BY id",(incident_id,))]
    try:report=json.loads(row['report'] or '{}')
    except Exception:report={}
    from guardian_reports import build_incident_pdf
    context=_incident_context(dict(row))
    data=build_incident_pdf(dict(row),report,_incident_media_rows(incident_id),updates,context,time.time())
    from fastapi.responses import Response
    filename=re.sub(r'[^A-Za-z0-9_-]','_',incident_id)+'_GuardianX_Report.pdf'
    return Response(data,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{filename}"','Cache-Control':'no-store'})


def _push_ready() -> bool:
    return bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY and VAPID_CONTACT)

def _valid_push_endpoint(endpoint: str) -> bool:
    try:
        p=urlsplit(endpoint)
        if p.scheme!="https" or p.username or p.password or not p.hostname: return False
        host=p.hostname.lower()
        # Require known browser push providers; block SSRF/internal HTTP destinations.
        return host in {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com", "wns2-pn1p.notify.windows.com"} or host.endswith(".push.apple.com") or host.endswith(".notify.windows.com") or host.endswith(".push.services.mozilla.com")
    except Exception: return False

@app.get("/api/push/config")
def push_config(authorization: str = Header(default="")):
    _auth_user(authorization)
    return {"enabled":_push_ready(),"vapid_public_key":VAPID_PUBLIC_KEY,"requires_https":True,"note":"Background push needs HTTPS, valid VAPID keys, user permission and a supported browser"}

@app.post("/api/push/subscribe")
def push_subscribe(payload: dict, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if not _push_ready(): raise HTTPException(503,"Web Push is not configured on this server")
    endpoint=str(payload.get("endpoint") or "")
    keys=payload.get("keys") or {}
    p256dh=str(keys.get("p256dh") or "")
    auth=str(keys.get("auth") or "")
    if not _valid_push_endpoint(endpoint) or not 30<=len(p256dh)<=250 or not 10<=len(auth)<=250:
        raise HTTPException(400,"Invalid push subscription")
    with db() as c:
        c.execute("""INSERT INTO web_push_subscriptions(user_id,endpoint,p256dh,auth,updated_at)
                  VALUES(?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET
                  user_id=excluded.user_id,p256dh=excluded.p256dh,auth=excluded.auth,updated_at=excluded.updated_at""",
                  (int(actor["uid"]),endpoint,p256dh,auth,time.time()));c.commit()
    return {"ok":True,"message":"Phone/browser subscribed. Delivery depends on push provider, OS and network."}

@app.post("/api/push/unsubscribe")
def push_unsubscribe(payload: dict, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    with db() as c:
        c.execute("DELETE FROM web_push_subscriptions WHERE user_id=? AND endpoint=?",(int(actor["uid"]),str(payload.get("endpoint") or "")));c.commit()
    return {"ok":True}

def _push_incident_async(incident_id: str, photo: bool = False):
    _queue_native_push(incident_id,photo)
    if not _push_ready(): return
    def worker():
        try:
            from pywebpush import webpush, WebPushException
        except ImportError:
            return  # Optional dependency: install requirements + set VAPID keys.
        with db() as c:
            inc=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
            if not inc: return
            rows=c.execute("SELECT w.*,u.role FROM web_push_subscriptions w JOIN users u ON u.id=w.user_id WHERE u.active=1").fetchall()
        data=json.dumps({"title":"GUARDIAN-X · INCIDENT PHOTO" if photo else "GUARDIAN-X · SAFETY ALERT",
             "body":f"{inc['event']} · {inc['device_id']} · {round(float(inc['risk_score'] or 0))}% risk" + (" · Photo received" if photo else ""),
             "url":"/","incident_id":incident_id,"tag":f"gx-{incident_id}"})
        for row in rows:
            if not safety.permission({"uid":row["user_id"],"role":row["role"]},inc,'can_respond'):continue
            with db() as c:
                cur=c.execute("INSERT INTO web_alert_attempts(incident_id,recipient_id,stage,created_at) VALUES(?,?,'QUEUED',?)",(incident_id,row['user_id'],time.time()));attempt=cur.lastrowid
            try:
                webpush(subscription_info={"endpoint":row["endpoint"],"keys":{"p256dh":row["p256dh"],"auth":row["auth"]}},
                    data=data,vapid_private_key=VAPID_PRIVATE_KEY,vapid_claims={"sub":VAPID_CONTACT},ttl=180)
                with db() as c:c.execute("UPDATE web_alert_attempts SET stage='SUBMITTED',submitted_at=? WHERE id=?",(time.time(),attempt))
            except Exception as exc:
                with db() as c:c.execute("UPDATE web_alert_attempts SET stage='UNKNOWN' WHERE id=?",(attempt,))
                code=getattr(getattr(exc,"response",None),"status_code",None)
                if code in {404,410}:
                    with db() as c:
                        c.execute("DELETE FROM web_push_subscriptions WHERE id=?",(row["id"],));c.commit()
    threading.Thread(target=worker,daemon=True,name=f"gx-push-{incident_id}").start()

@app.get("/api/incidents/{incident_id}/pdf")
def incident_pdf(incident_id: str, authorization: str = Header(default="")):
    return _incident_pdf_response(incident_id,_auth_user(authorization))


@app.get("/api/report/latest/pdf")
def latest_report_pdf(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    where,params=guardian_safety.incident_filter(db,user)
    with db() as c:
        row=c.execute(f"SELECT * FROM incidents WHERE {where} ORDER BY timestamp DESC LIMIT 1",params).fetchone()
    if not row: raise HTTPException(404,"No incident report is available yet")
    return _incident_pdf_response(str(row["incident_id"]),user)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"ok": True, "status": "online", "service": APP_TITLE, "build": BUILD_ID}


@app.get("/api/system/contract")
def system_contract():
    return {
        "ok": True,
        "build": BUILD_ID,
        "api_version": app.version,
        "frontend_contract": 26,
        "auth_mode": "LOCAL_ADMIN_TEAM_CUSTOMER",
        "features": ["verified_incident_location_v41","accurate_delivery_receipts_v41","school_safety_readiness_v41","diagnostics_v41","emergency_service_policy_v41","customer_home_v39","facility_onboarding_v39","manual_billing_v38","role_insights_v38","spatial_explorer_v37","physical_trends_v37","multi_site_command_v36","action_queue_v36","incident_evidence_v35", "native_push_v35", "school_command_v34", "support_tickets_v34", "site_readiness_v34", "device_maintenance_v33", "scoped_fleet_v31", "incident_response_v30", "device_freshness_v30", "gsm_gateway_diagnostics_v26", "gsm_direct_device_status_v26", "single_esp32_gsm_firmware_v26", "hardware_provisioning_v24", "ai_provider_routing", "web_push_optional", "android_incident_photo_alerts", "map_upload_validation", "deployment_rbac", "local_auth", "admin_provisioned_customers", "staff_portal", "admin_center", "annual_subscriptions", "admin_recovery", "telemetry", "demo_stream", "incident_acknowledgement", "incident_photos", "photo_pdf_reports", "diagnostics", "ai_status"],
    }


@app.get("/api/system/diagnostics")
def system_diagnostics(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    now=time.time(); latest=sensor(authorization=authorization)
    age=None if latest.get("timestamp") is None else round(max(0.0,now-float(latest["timestamp"])),1)
    with DEMO_LOCK: demo_state=dict(DEMO_STATE)
    db_ok=True
    try:
        with db() as c: c.execute("SELECT 1").fetchone()
    except Exception: db_ok=False
    return {
        "ok":True,"build":BUILD_ID,"api_version":app.version,"auth_mode":"LOCAL_ADMIN_TEAM_CUSTOMER",
        "database":"OK" if db_ok else "ERROR","telemetry_live":bool(latest.get("telemetry_live")) and age is not None and age<=15,
        "telemetry_age_seconds":age,"data_source":latest.get("data_source","NONE"),"latest_device":latest.get("device_id","--"),
        "demo":demo_state if user.get("role")=="admin" else {},"gateway_key_configured":bool(GATEWAY_INGEST_KEY),"sensor_ingest_key_configured":bool(SENSOR_INGEST_KEY),
        "mobile_incident_feed":{"enabled":True,"poll_seconds":5},"web_push":{"configured":_push_ready()},
        "incident_media_root":str(INCIDENT_MEDIA_ROOT) if user.get("role")=="admin" else None,"gemini":ai_status_for_user(user),"user_role":user.get("role")
    }

def _sensor_snapshot_from_history(device_id: str) -> dict | None:
    with db() as c:
        row=c.execute("SELECT * FROM sensor_history WHERE device_id=? ORDER BY timestamp DESC LIMIT 1",(device_id,)).fetchone()
    if not row: return None
    age=max(0.0,time.time()-float(row["timestamp"] or 0)); live=age<=15
    d=SensorData(device_id=device_id,temperature=float(row["temperature"] or 0),humidity=row["humidity"],motion=bool(row["motion"]),emergency_button=bool(row["sos"]),smoke=float(row["smoke"] or 0),flame=bool(row["flame"]),timestamp=float(row["timestamp"] or time.time()),temperature_sensor_ok=None if row["temperature_sensor_ok"] is None else bool(row["temperature_sensor_ok"]))
    for key in ("smoke_sensor_ok","flame_sensor_ok","camera_ok","camera_fire","camera_smoke"):
        setattr(d,key,None if row[key] is None else bool(row[key]))
    result=compute_risk(d)
    return {**d.model_dump(),"smoke":float(row["smoke"] or 0),"flame":bool(row["flame"]),**result,"risk_score":row["risk_score"],"predictive_risk":row["predictive_risk"],"status":row["status"],"event":row["event"],"action":row["action"],"explanation":row["explanation"],"telemetry_live":live,"telemetry_age_seconds":round(age,1),"confidence":float(row["risk_score"] or 0)/100,"data_source":row["data_source"]}


@app.get("/sensor")
@app.get("/api/status")
def sensor(device_id: Optional[str] = None, authorization: str = Header(default="")):
    user = _auth_user(authorization)
    requested=(device_id or "").strip()
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        if not allowed:
            if requested: raise HTTPException(403,"Device is not assigned to this customer")
            return {"device_id":"--","status":"NO_ACTIVE_SUBSCRIPTION_OR_DEVICE","event":"ACCESS_REQUIRES_ACTIVE_PLAN","action":"CONTACT_ADMIN_OR_RENEW","telemetry_live":False,"temperature":None,"humidity":None,"smoke":None,"flame":None,"motion":None,"emergency_button":None,"timestamp":time.time(),"risk_score":None,"predictive_risk":None,"data_source":"NONE"}
        if requested and requested not in allowed: raise HTTPException(403,"Device is not assigned to this customer")
        if not requested:
            with db() as c:
                placeholders=','.join('?' for _ in allowed)
                row=c.execute(f"SELECT device_id,MAX(timestamp) t FROM sensor_history WHERE device_id IN ({placeholders}) GROUP BY device_id ORDER BY t DESC LIMIT 1",tuple(allowed)).fetchone() if allowed else None
            requested=str(row["device_id"]) if row else sorted(allowed)[0]
        snap=_sensor_snapshot_from_history(requested)
        if snap: return snap
        return {"device_id":requested,"status":"WAITING_FOR_TELEMETRY","event":"NO_LIVE_DATA","action":"WAIT_FOR_DEVICE","telemetry_live":False,"temperature":None,"humidity":None,"smoke":None,"flame":None,"motion":None,"emergency_button":None,"risk_score":None,"predictive_risk":None,"data_source":"NONE"}

    if requested:
        snap=_sensor_snapshot_from_history(requested)
        if snap: return snap
        return {"device_id":requested,"status":"WAITING_FOR_TELEMETRY","event":"NO_LIVE_DATA","telemetry_live":False,"risk_score":None,"data_source":"NONE"}
    data = dict(LATEST)
    age = None if data.get("timestamp") is None else max(0.0, time.time() - float(data["timestamp"]))
    live = bool(data.get("telemetry_live")) and age is not None and age <= 15
    data["telemetry_live"] = live; data["telemetry_age_seconds"] = None if age is None else round(age, 1)
    if not live:
        data.update({"device_id":"--","status":"WAITING_FOR_TELEMETRY","event":"NO_LIVE_DATA","risk_score":None,"predictive_risk":None,"confidence":None,"action":"WAITING_FOR_DEVICE","temperature":None,"humidity":None,"smoke":None,"flame":None,"motion":None,"emergency_button":None,"smoke_raw":None,"flame_raw":None,"timestamp":data.get("timestamp"),"explanation":"No live telemetry received in the last 15 seconds."})
    return data


@app.post("/sensor")
@app.post("/api/sensor")
def receive_sensor(d: SensorData, x_guardian_key: str = Header(default="")):
    if not SENSOR_INGEST_KEY:
        raise HTTPException(503,"Configure SENSOR_INGEST_KEY or provision a per-device token before receiving physical telemetry")
    if not hmac.compare_digest(x_guardian_key.strip(), SENSOR_INGEST_KEY):
        raise HTTPException(401, "Valid X-Guardian-Key required for device ingest")
    _guard_shared_ingest(d.device_id)
    return process(d.model_copy(update={"timestamp":time.time()}), source="DEVICE")



@app.post("/api/demo/{scenario}")
def demo(scenario: str, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if actor.get("role") not in {"admin","operator"}: raise HTTPException(403,"Staff access required")
    if PRODUCTION_MODE: raise HTTPException(403,"Legacy demo endpoint disabled in production. Use authenticated DEMO STREAM controls")
    scenarios = {
        "safe": SensorData(),
        "panic": SensorData(emergency_button=True, motion=True),
        "smoke": SensorData(smoke=72, temperature=32),
        "fire": SensorData(smoke=88, temperature=48, motion=True, flame=True, camera_fire=True),
        "temperature": SensorData(temperature=55, smoke=10),
        "flame": SensorData(flame=True, temperature=34, smoke=25),
    }
    return process(scenarios.get(scenario.lower(), scenarios["safe"]), source="DEMO")


@app.post("/demo_scenario")
def demo_legacy(scenario: str = "safe", authorization: str = Header(default="")):
    return demo(scenario, authorization)

@app.get("/api/demo/status")
def demo_stream_status(authorization: str = Header(default="")):
    _auth_user(authorization)
    with DEMO_LOCK:
        state=dict(DEMO_STATE)
    return {"ok":True,"demo":state,"label":"SIMULATION" if state.get("enabled") else "OFF"}

@app.post("/api/demo/stream/{scenario}/start")
def demo_stream_start(scenario: str, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if user.get("role") not in {"admin","operator"}: raise HTTPException(403,"Admin or operator role required")
    scenario=scenario.lower().strip()
    if scenario not in {"safe","rising","smoke","fire","panic"}: raise HTTPException(400,"Unsupported demo scenario")
    with DEMO_LOCK:
        DEMO_STATE.update({"enabled":True,"scenario":scenario,"started_at":time.time(),"last_tick":None})
    process(_demo_sensor_payload(scenario,0), source="DEMO")
    _audit(user,"DEMO_STREAM_STARTED","system",scenario,{"scenario":scenario})
    return {"ok":True,"demo":dict(DEMO_STATE),"warning":"SIMULATION DATA — not physical sensor telemetry"}

@app.post("/api/demo/stream/stop")
def demo_stream_stop(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if user.get("role") not in {"admin","operator"}: raise HTTPException(403,"Admin or operator role required")
    global LATEST
    with DEMO_LOCK:
        DEMO_STATE.update({"enabled":False,"last_tick":time.time()})
    if str(LATEST.get("data_source") or "").upper()=="DEMO":
        LATEST={**LATEST,"telemetry_live":False,"status":"WAITING_FOR_TELEMETRY","event":"NO_LIVE_DATA","action":"WAITING_FOR_DEVICE","explanation":"Demo simulation stopped. Waiting for physical device or gateway telemetry."}
    _audit(user,"DEMO_STREAM_STOPPED","system","demo",{})
    return {"ok":True,"demo":dict(DEMO_STATE)}


def _active_customer_scope(user: dict) -> tuple[set[str], set[str]]:
    if user.get("role")=="admin": return set(),set()
    if user.get("role")=="operator":
        # Internal support has fleet visibility across active customers, including expired plans.
        # Response and PDF grants remain separate and deny-by-default.
        with db() as c:
            devices={r[0] for r in c.execute("SELECT d.device_id FROM device_registry d JOIN users u ON u.id=d.owner_user_id WHERE u.role='customer' AND u.active=1")}
            buildings={r[0] for r in c.execute("SELECT DISTINCT s.building_id FROM user_subscriptions s JOIN users u ON u.id=s.user_id WHERE u.role='customer' AND u.active=1 AND s.building_id<>''")}
        return buildings,devices
    uid=int(user["uid"]); now=time.time(); building_ids=set(); device_ids=set()
    with db() as c:
        subs=c.execute("SELECT building_id FROM user_subscriptions WHERE user_id=? AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?)",(uid,now-guardian_safety.GRACE_DAYS*86400)).fetchall()
        # Customer operational access is subscription-gated. Device ownership alone does not
        # bypass an expired/missing annual plan; account/subscription pages remain available.
        owned=c.execute("SELECT device_id FROM device_registry WHERE owner_user_id=?",(uid,)).fetchall() if subs else []
    building_ids={str(r["building_id"]) for r in subs if r["building_id"]}
    device_ids={str(r["device_id"]) for r in owned if r["device_id"]}
    for bid in building_ids:
        try:
            cfg=_load_building(bid)["config"]
            device_ids.update(str(d.get("device_id") or "") for d in (cfg.get("devices",[]) or []) if d.get("device_id"))
        except Exception: pass
    # A shared site does not grant access to hardware explicitly owned by another customer.
    with db() as c:
        others=c.execute("SELECT device_id FROM device_registry WHERE owner_user_id IS NOT NULL AND owner_user_id<>?",(uid,)).fetchall()
        wrong_site=c.execute("SELECT device_id FROM hardware_credentials WHERE building_id NOT IN ("+(",".join("?" for _ in building_ids) or "''")+")",tuple(building_ids)).fetchall()
    device_ids.difference_update(str(r["device_id"]) for r in others)
    device_ids.difference_update(str(r["device_id"]) for r in wrong_site)
    with db() as c:
        assigned_sites=c.execute("SELECT device_id,building_id FROM device_registry WHERE owner_user_id=? AND building_id<>''",(uid,)).fetchall()
    device_ids.difference_update(r['device_id'] for r in assigned_sites if r['building_id'] not in building_ids)
    return building_ids,device_ids

@app.get("/api/devices")
def devices(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    return {"items": _response_devices(user)}


@app.get("/api/history")
def history(device_id: Optional[str] = None, limit: int = 50, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    selected=(device_id or "").strip()
    if user.get("role")!="admin":
        _,allowed=_active_customer_scope(user)
        if not selected:
            latest_device=str(LATEST.get("device_id") or "")
            selected = latest_device if latest_device in allowed else (sorted(allowed)[0] if allowed else "")
        if not selected or selected not in allowed: raise HTTPException(403,"Device is not assigned to this customer")
    elif not selected:
        selected=str(LATEST.get("device_id") or "LAB-01")
        if selected in {"", "--"}: selected="LAB-01"
    limit = max(1, min(500, limit))
    with db() as c:
        rows = c.execute("SELECT * FROM sensor_history WHERE device_id=? ORDER BY timestamp DESC LIMIT ?", (selected, limit)).fetchall()
    return {"device_id": selected, "items": [dict(r) for r in rows]}


@app.get("/api/incidents")
def incidents(limit: int = 25, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    limit = max(1, min(100, limit))
    where,params=guardian_safety.incident_filter(db,user)
    with db() as c:rows=c.execute(f"SELECT * FROM incidents WHERE {where} ORDER BY timestamp DESC LIMIT ?",(*params,limit)).fetchall()
    items=[dict(r) for r in rows]
    with db() as c:
        for item in items:
            media=c.execute("SELECT id,captured_at,mime_type,source FROM incident_media WHERE incident_id=? ORDER BY captured_at DESC,id DESC",(item["incident_id"],)).fetchall()
            item["media"]=[dict(m) for m in media]
            item["photo_count"]=len(media)
    return {"items":items[:limit]}

@app.get("/api/incidents/{incident_id}")
def incident_details(incident_id: str, authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    with db() as c:
        row=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
    if not row: raise HTTPException(404,"Incident not found")
    if not _incident_allowed(actor,row): raise HTTPException(403,"Incident is not assigned to this account")
    item=dict(row)
    media=_incident_media_rows(incident_id)
    item["media"]=[{k:v for k,v in m.items() if k not in {"stored_path","telegram_status"}} for m in media]
    item["photo_count"]=len(media)
    item["context"]=_incident_context(item)
    item["location"]=json.loads(item.get('location_json') or '{}')
    item["explanation"]=guardian_safety.explain(item)
    item["ai_assistance"]={"available":bool(item.get('ai_explanation') and item.get('facts_json')!='{}'),"text":item.get('ai_explanation','') if item.get('facts_json')!='{}' else '',"advisory_only":True}
    item["delivery"]=safety.delivery(actor,incident_id)
    item["camera_expected"]=bool(item.get("camera_expected"))
    item["evidence_status"]=_evidence_state(item)
    item.update(_response_detail_fields(incident_id))
    item["permissions"]={"can_respond":actor.get("role")=="admin" or (actor.get("role")=="operator" and safety.permission(actor,item,"can_respond")),"can_update":actor.get("role")!="operator" or safety.permission(actor,item,"can_respond"),"can_export":safety.permission(actor,item,"can_export")}
    return item

@app.post("/api/incidents/{incident_id}/acknowledge")
def acknowledge_incident(incident_id: str, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    # Backward-compatible, idempotent acknowledgement for older clients.
    return _response_change(incident_id,user,"ACKNOWLEDGE","",None,False)



class AIConfigPayload(BaseModel):
    provider: str = "gemini"
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4.1-mini"
    clear_openai_api_key: bool = False
    api_key: Optional[str] = None
    model: str = "gemini-3.8-flash"
    fallback_model: str = "gemini-3.5-flash-lite"
    thinking_level: str = "low"
    daily_limit: int = 4
    clear_api_key: bool = False
    free_tier_preferred: Optional[bool] = None
    allow_unverified_models: Optional[bool] = None
    enable_explanations: Optional[bool] = None
    enable_map_ai: Optional[bool] = None
    analysis_instructions: Optional[str] = None
    map_instructions: Optional[str] = None


def _gemini_list_models(api_key: str) -> list[dict[str, Any]]:
    """Live Google catalog (pagination supported). Catalog does not report billing tier."""
    models = {}
    page_token = ""
    for _ in range(12):
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100"
        if page_token:
            from urllib.parse import quote
            url += "&pageToken=" + quote(page_token, safe="")
        req = urllib.request.Request(url, headers={"x-goog-api-key": api_key}, method="GET")
        with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            name = m.get("name", "").removeprefix("models/")
            # Image, audio, live, and TTS endpoints cannot replace text/vision reporting models.
            non_report = any(suffix in name.lower() for suffix in
                 ("-tts", "-live", "-image", "nano-banana", "-transcribe", "-embedding", "-audio"))
            if name and not non_report and "generateContent" in methods and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}",name):
                models[name] = {"name": name, "display_name": m.get("displayName", name),
                    "description": m.get("description", "")[:240],
                    "free_tier_documented": name in GEMINI_DOCUMENTED_FREE_MODELS,
                    "billing_note": "Catalog cannot determine your project's billing status"}
        page_token = str(data.get("nextPageToken", "") or "")
        if not page_token: break
    return sorted(models.values(), key=lambda x: (not x["free_tier_documented"], x["name"]), reverse=False)


@app.get("/api/ai/models")
def list_ai_models():
    cfg = get_ai_config()
    documented = sorted(GEMINI_DOCUMENTED_FREE_MODELS, reverse=True)
    if not cfg["api_key"]:
        return {"configured": False, "models": [], "documented_free_models": documented,
                "message": "Save a Gemini API key, then refresh the live model catalog."}
    try:
        models = _gemini_list_models(cfg["api_key"])
        return {"configured": True, "models": models, "documented_free_models": documented,
                "auto_latest": "gemini-flash-latest",
                "note": "The Google model list does not verify billing, free-tier quotas or model pricing."}
    except Exception:
        return {"configured": True, "models": [], "documented_free_models": documented,
                "error": "Model catalog unavailable. Check the API key, network, and Google AI Studio.",
                "auto_latest": "gemini-flash-latest"}


@app.post("/api/ai/test-provider")
def test_selected_ai_provider(authorization: str = Header(default="")):
    _admin_authorized(authorization)
    cfg=get_ai_config()
    provider=cfg.get("provider","local")
    if provider=="local": return {"ok":True,"provider":"local","message":"Local safety engine enabled. No external AI configured or contacted."}
    if provider=="gemini":
        if not cfg["api_key"]: return {"ok":False,"provider":provider,"message":"Gemini API key missing"}
        try:
            models=_gemini_list_models(cfg["api_key"])
            names={x["name"] for x in models}
            selected=(cfg["model"] in names or cfg["model"]=="gemini-flash-latest")
            return {"ok":selected,"provider":provider,"models_found":len(models),"message":"Model listed/alias accepted; generation not tested" if selected else "Selected model absent; choose a listed stable model"}
        except (urllib.error.URLError,urllib.error.HTTPError,TimeoutError,ValueError) as exc:
            return {"ok":False,"provider":provider,"message":"Gemini API authentication/model lookup unavailable ("+type(exc).__name__+")"}
    if provider=="openai":
        if not cfg.get("openai_api_key"): return {"ok":False,"provider":provider,"message":"OpenAI API key missing"}
        req=urllib.request.Request("https://api.openai.com/v1/models/"+cfg["openai_model"],
           headers={"Authorization":"Bearer "+cfg["openai_api_key"]},method="GET")
        try:
            with urllib.request.urlopen(req,timeout=GEMINI_TIMEOUT) as response:
                result=json.loads(response.read().decode("utf-8"))
            return {"ok":result.get("id")==cfg["openai_model"],"provider":provider,"model":result.get("id"),"message":"Model metadata available; Responses generation not tested"}
        except (urllib.error.URLError,urllib.error.HTTPError,TimeoutError,ValueError) as exc:
            return {"ok":False,"provider":provider,"message":"OpenAI model lookup unavailable ("+type(exc).__name__+")"}
    return {"ok":False,"provider":provider,"message":"Unknown provider"}

@app.post("/api/ai/config")
def update_ai_config(payload: AIConfigPayload, authorization: str = Header(default="")):
    user = _admin_authorized(authorization)
    current = get_ai_config()
    key = "" if payload.clear_api_key else (payload.api_key.strip() if payload.api_key and payload.api_key.strip() else current["api_key"])
    model = payload.model.strip() or "gemini-3.8-flash"
    fallback = payload.fallback_model.strip() or "gemini-3.5-flash-lite"
    thinking = payload.thinking_level.strip().lower()
    if thinking not in {"low", "medium", "high"}: raise HTTPException(400, "Thinking must be low, medium or high")
    limit = int(payload.daily_limit)
    if not 1 <= limit <= 100: raise HTTPException(400, "Daily request budget must be between 1 and 100")
    provider=payload.provider.strip().lower()
    if provider not in {"local", "gemini", "openai"}: raise HTTPException(400, "Unsupported AI provider")
    openai_key="" if payload.clear_openai_api_key else (payload.openai_api_key.strip() if payload.openai_api_key and payload.openai_api_key.strip() else current.get("openai_api_key", ""))
    openai_model=payload.openai_model.strip()
    for candidate in (model, fallback, openai_model):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}", candidate):
            raise HTTPException(400, "Invalid model ID. Only provider model identifiers are supported.")
    free = current["free_tier_preferred"] if payload.free_tier_preferred is None else payload.free_tier_preferred
    allow_unknown = current["allow_unverified_models"] if payload.allow_unverified_models is None else payload.allow_unverified_models
    if provider == "gemini" and free and not allow_unknown:
        if model not in GEMINI_DOCUMENTED_FREE_MODELS or fallback not in GEMINI_DOCUMENTED_FREE_MODELS:
            raise HTTPException(400, "Selected model has no documented free-tier listing in this build. Choose a documented model or explicitly enable unverified models (may incur charges).")
    instructions = (current["analysis_instructions"] if payload.analysis_instructions is None else payload.analysis_instructions.strip())
    map_instructions = (current["map_instructions"] if payload.map_instructions is None else payload.map_instructions.strip())
    if len(instructions) > 1000 or len(map_instructions) > 1000:
        raise HTTPException(400, "Custom AI instructions cannot exceed 1000 characters")
    cfg = save_ai_config({
        "provider": provider, "openai_api_key": openai_key, "openai_model": openai_model,
        "api_key": key, "model": model, "fallback_model": fallback,
        "thinking_level": thinking, "daily_limit": limit,
        "free_tier_preferred": free, "allow_unverified_models": allow_unknown,
        "enable_explanations": current["enable_explanations"] if payload.enable_explanations is None else payload.enable_explanations,
        "enable_map_ai": current["enable_map_ai"] if payload.enable_map_ai is None else payload.enable_map_ai,
        "analysis_instructions": instructions, "map_instructions": map_instructions,
    })
    _audit(user, "AI_PROVIDER_CONFIG_UPDATED", "system", "ai", {
        "provider": provider, "model": cfg["openai_model"] if provider == "openai" else cfg["model"],
        "free_tier_preferred": free, "unverified_model_opt_in": allow_unknown})
    return {"ok": True, "status": ai_status(),
            "message": "AI settings saved; configuration applies to subsequent analysis requests."}

@app.post("/api/ai/test-key")
def test_ai_key():
    cfg = get_ai_config()
    if not cfg["api_key"]:
        return {"ok": False, "message": "No Gemini API key configured."}
    try:
        models = _gemini_list_models(cfg["api_key"])
        names = {m["name"] for m in models}
        return {"ok": True, "message": f"Gemini API key connected. {len(names)} compatible generateContent models discovered.", "models": models, "selected_model_available": cfg["model"] in names or cfg["model"] == "gemini-flash-latest"}
    except Exception as exc:
        return {"ok": False, "message": f"Gemini API check failed: {exc}"}

@app.get("/api/ai/status")
def get_ai_status():
    return ai_status()


def latest_incident_row():
    with db() as c:
        return c.execute("SELECT * FROM incidents ORDER BY id DESC LIMIT 1").fetchone()


@app.post("/api/ai/report")
def ai_report():
    """Explicit AI report request. One Gemini call max, then cached in the incident."""
    row = latest_incident_row()
    data = dict(LATEST)
    if row:
        try:
            stored = json.loads(row["report"] or "{}")
            data.update({k: v for k, v in stored.items() if v is not None})
        except Exception:
            pass

    # Reuse a cached explanation so repeated button clicks do not consume quota.
    if row and row["ai_explanation"]:
        report = generate_report(data)
        report["ai_explanation"] = row["ai_explanation"]
        report["ai"] = ai_status()
        return report

    d = SensorData(
        device_id=data.get("device_id", "LAB-01"),
        temperature=float(data.get("temperature", 26)),
        humidity=data.get("humidity"),
        motion=bool(data.get("motion", False)),
        emergency_button=bool(data.get("emergency_button", False)),
        smoke=float(data.get("smoke", 0)),
        flame=bool(data.get("flame", False)),
        camera_fire=data.get("camera_fire"),
        camera_smoke=data.get("camera_smoke"),
    )
    result = compute_risk(d)
    ai_text = external_ai_explanation(d, result)
    if ai_text is None:
        ai_text = local_explanation(d, result)
        ai_mode = "LOCAL_FALLBACK"
    else:
        ai_mode = get_ai_config().get("provider", "gemini").upper()

    if row:
        with db() as c:
            c.execute("UPDATE incidents SET ai_explanation=? WHERE id=?", (ai_text, row["id"]))
            c.commit()

    report = generate_report({**data, **result})
    report["ai_explanation"] = ai_text
    report["ai"] = {**ai_status(), "mode": ai_mode}
    return report


@app.get("/api/report/latest")
def latest_report(authorization: str = Header(default="")):
    user=_auth_user(authorization)
    where,params=guardian_safety.incident_filter(db,user)
    with db() as c:
        row=c.execute(f"SELECT * FROM incidents WHERE {where} ORDER BY timestamp DESC LIMIT 1",params).fetchone()
    if not row:
        if user.get("role")!="admin":raise HTTPException(404,"No incident report is available for this account")
        source=dict(LATEST); report=generate_report(source); report["ai"]=ai_status_for_user(user); return report
    try: source=json.loads(row["report"] or "{}")
    except Exception: source={}
    source.update({"incident_id":row["incident_id"],"time":row["timestamp"],"device":row["device_id"],"status":row["status"],"risk_score":row["risk_score"],"event":row["event"],"action":row["action"]})
    report=generate_report(source); report["incident_id"]=row["incident_id"]
    if row["ai_explanation"] and row["facts_json"]!="{}": report["ai_explanation"]=row["ai_explanation"]
    media=_incident_media_rows(str(row["incident_id"])); report["camera_evidence"]=[{k:v for k,v in m.items() if k!="stored_path"} for m in media]
    report["ai"]=ai_status_for_user(user); return report


@app.post("/api/escalation")
def escalation(level: int = 1, authorization: str = Header(default="")):
    user = _auth_user(authorization)
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        if str(LATEST.get("device_id") or "") not in allowed:
            raise HTTPException(403, "Device is not assigned to this customer")
    level = max(1, min(3, level))
    roles = {1: "SITE LEAD", 2: "SECURITY TEAM", 3: "SITE ADMIN"}
    with db() as c:
        if user.get("role")!="admin":
            _,allowed=_active_customer_scope(user)
            if not allowed: raise HTTPException(403,"No active subscribed device is assigned to this customer")
            placeholders=','.join('?' for _ in allowed)
            row=c.execute(f"SELECT id FROM incidents WHERE device_id IN ({placeholders}) ORDER BY id DESC LIMIT 1",tuple(allowed)).fetchone()
        else:
            row=c.execute("SELECT id FROM incidents ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            if user.get('role')=='operator':
                incident=c.execute('SELECT device_id FROM incidents WHERE id=?',(row['id'],)).fetchone()
                if not safety.permission(user,incident,'can_respond'):raise HTTPException(403,'Response permission required')
            c.execute("UPDATE incidents SET escalation_level=? WHERE id=?", (level, row["id"])); c.commit()
    return {"level": level, "role": roles[level], "status": "RECORDED_NOT_DISPATCHED", "note": "Escalation level is stored in the incident; no call or SMS was made by this endpoint. Local SIM800L acts independently."}


@app.get("/api/sensor-health")
def sensor_health(authorization: str = Header(default="")):
    user = _auth_user(authorization)
    safe_latest = sensor(authorization=authorization)
    if user.get("role") != "admin":
        _, allowed = _active_customer_scope(user)
        if str(safe_latest.get("device_id") or "") not in allowed:
            return {"healthy": False, "stale_seconds": 0, "sensors": {}, "status": "NO_SITE_ASSIGNED"}
    if safe_latest.get("timestamp") is None or not safe_latest.get("telemetry_live"):
        return {"healthy": False, "stale_seconds": None, "sensors": {}, "status": "WAITING_FOR_TELEMETRY"}
    ts = float(safe_latest.get("timestamp", 0))
    age = max(0, time.time() - ts)
    stale = age > 15
    values = {
        "ESP32": not stale,
        "Temperature": isinstance(safe_latest.get("temperature"), (int, float)) and safe_latest.get("temperature_sensor_ok") is not False and not stale,
        "Humidity": isinstance(safe_latest.get("humidity"), (int, float)) and not stale,
        "Smoke": isinstance(safe_latest.get("smoke"), (int, float)) and safe_latest.get("smoke_sensor_ok") is not False and not stale,
        "Flame": safe_latest.get("flame") is not None and safe_latest.get("flame_sensor_ok") is not False and not stale,
        "PIR Motion": safe_latest.get("motion") is not None and not stale,
    }
    optional = {
        "ESP32-CAM": safe_latest.get("camera_ok") is True and not stale,
        "Gateway": safe_latest.get("data_source") in {"GATEWAY","DEMO"} and not stale,
    }
    required_ok = all(values.values())
    return {"healthy": required_ok, "stale_seconds": round(age,1), "sensors": values, "optional_channels": optional, "source": safe_latest.get("data_source","DEVICE")}


@app.get("/api/evacuation")
def evacuation(building_id: str | None = None, blocked_zone: str | None = None, authorization: str = Header(default="")):
    user=_auth_user(authorization)
    if building_id and user['role']!='admin' and building_id not in guardian_safety.scope(db,user)[0]:raise HTTPException(403,'Site not assigned')
    if building_id:_load_building(building_id)
    return {"status":"HUMAN_PROCEDURE_REQUIRED","recommended_route":None,"blocked_exit":None,"voice_message":"Follow the school’s approved emergency procedure and authorised staff instructions.","production_ready":False,"note":"A reviewed map identifies locations; it cannot establish that a route is safe now."}


# ---------------- V30 Response Center ----------------
RESPONSE_OVERDUE_SECONDS = 120


def _response_devices(user: dict) -> list[dict]:
    """Latest reading per device, including never-seen provisioned devices. No MAX-risk mixing."""
    now=time.time()
    with db() as c:
        latest={r["device_id"]:dict(r) for r in c.execute("""SELECT s.* FROM sensor_history s
            JOIN device_latest x ON s.id=x.history_id""").fetchall()}
        heartbeats={r["device_id"]:dict(r) for r in c.execute("SELECT * FROM device_heartbeats").fetchall()}
        registry={r["device_id"]:dict(r) for r in c.execute("SELECT * FROM device_registry").fetchall()}
        hardware={r["device_id"]:dict(r) for r in c.execute("SELECT device_id,building_id,revoked,last_seen FROM hardware_credentials").fetchall()}
    ids=set(latest)|set(heartbeats)|set(registry)|set(hardware)
    if user.get("role")!="admin":
        _,allowed=_active_customer_scope(user);ids &= allowed
    result=[]
    for key in sorted(ids):
        reading=latest.get(key,{});hb=heartbeats.get(key,{});hw=hardware.get(key,{})
        observed=[float(t) for t in (reading.get("timestamp"),hb.get("last_seen"),hw.get("last_seen")) if t is not None and float(t)>0]
        last=max(observed) if observed else None
        age=round(max(0,now-last),1) if last is not None else None
        sensor_age=round(max(0,now-float(reading["timestamp"])),1) if reading.get("timestamp") else None
        diagnostics={k:None if reading.get(k) is None else bool(reading[k]) for k in ("temperature_sensor_ok","smoke_sensor_ok","flame_sensor_ok","camera_ok")}
        revoked=bool(hw.get("revoked"))
        status="REVOKED" if revoked else "NEVER_SEEN" if last is None else "OFFLINE" if age>30 else "ONLINE"
        fresh=not revoked and sensor_age is not None and sensor_age<=15
        result.append({"device_id":key,"name":registry.get(key,{}).get("name") or key,"owner_user_id":registry.get(key,{}).get("owner_user_id"),"building_id":hw.get("building_id") or registry.get(key,{}).get("building_id",""),
            "status":status,"last_seen":last,"age_seconds":age,"telemetry_age_seconds":sensor_age,"telemetry_live":fresh,
            "risk_score":reading.get("risk_score") if fresh else None,"last_risk_score":reading.get("risk_score"),
            "event":reading.get("event") if fresh else "NO_FRESH_TELEMETRY","data_source":reading.get("data_source","UNKNOWN"),
            "temperature_sensor_ok":None if reading.get("temperature_sensor_ok") is None else bool(reading["temperature_sensor_ok"]),
            **diagnostics,"sensor_fault":fresh and any(diagnostics[k] is False for k in ("temperature_sensor_ok","smoke_sensor_ok","flame_sensor_ok")),
            "signal_state":reading.get("status") if fresh else "UNKNOWN",
            "gateway_id":hb.get("gateway_id") if reading.get("data_source")=="GATEWAY" else None,
            "rssi":hb.get("rssi") if reading.get("data_source")=="GATEWAY" else None,
            "gateway_last_seen":hb.get("last_seen") if reading.get("data_source")=="GATEWAY" else None,"reading_received_at":reading.get("timestamp")})
    return result


def _response_detail_fields(incident_id: str) -> dict:
    with db() as c:
        rows=c.execute("SELECT action,note,actor_name,created_at,version FROM incident_updates WHERE incident_id=? ORDER BY id DESC LIMIT 200",(incident_id,)).fetchall()
    return {"timeline":[dict(r) for r in reversed(rows)],"timeline_limit":200}


class ResponseChange(BaseModel):
    action: str = Field(min_length=1,max_length=24)
    note: str = Field(default="",max_length=1500)
    expected_version: int = Field(ge=0)
    confirm_reviewed: bool = False


def _response_change(incident_id: str, actor: dict, action: str, note: str, expected_version: Optional[int], confirmed: bool) -> dict:
    action=action.upper().strip();note=note.strip()
    if action not in {"ACKNOWLEDGE","RESPOND","NOTE","RESOLVE","REOPEN"}:raise HTTPException(400,"Unknown response action")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM incidents WHERE incident_id=?",(incident_id,)).fetchone()
        if not row:raise HTTPException(404,"Incident not found")
        if not _incident_allowed(actor,row):raise HTTPException(403,"Incident is not assigned to this account")
        if actor.get("role")=="operator" and not safety.permission(actor,row,"can_respond"):raise HTTPException(403,"Response permission is not granted for this customer")
        state=row["response_state"];version=int(row["response_version"] or 0)
        if expected_version is not None and expected_version!=version:raise HTTPException(409,"Incident changed. Refresh its details before updating.")
        if action=="ACKNOWLEDGE" and state!="OPEN":return {"ok":True,"incident_id":incident_id,"response_state":state,"response_version":version,"acknowledged":bool(row["acknowledged"]),"changed":False}
        if action in {"RESPOND","RESOLVE","REOPEN"} and actor.get("role") not in {"admin","operator"}:raise HTTPException(403,"Staff role required for response and closure")
        if action=="NOTE" and not note:raise HTTPException(400,"Enter a response note")
        if action=="RESPOND" and state not in {"ACKNOWLEDGED","RESPONDING"}:raise HTTPException(409,"Acknowledge the incident before starting a response")
        if action=="RESPOND" and state=="RESPONDING":return {"ok":True,"incident_id":incident_id,"response_state":state,"response_version":version,"changed":False}
        if action=="RESOLVE":
            if state not in {"ACKNOWLEDGED","RESPONDING"}:raise HTTPException(409,"Acknowledge the incident before recording closure")
            if not confirmed or len(note)<10:raise HTTPException(400,"Confirm on-site review and enter a closure note of at least 10 characters")
            # A physical device may switch between direct and gateway transport.
            # Legacy UNKNOWN records also use physical readings; simulations stay separate.
            source_filter="data_source='DEMO'" if row["data_source"]=="DEMO" else "data_source<>'DEMO'"
            recent=c.execute(f"SELECT * FROM sensor_history WHERE device_id=? AND {source_filter} ORDER BY id DESC LIMIT 1",(row["device_id"],)).fetchone()
            if recent and time.time()-float(recent["timestamp"] or 0)<=15 and (float(recent["risk_score"] or 0)>=75 or recent["flame"] or recent["sos"] or recent["status"]=="CRITICAL"):
                raise HTTPException(409,"Fresh critical telemetry still exists for this device. Keep the response open.")
        if action=="REOPEN" and state!="RESOLVED":raise HTTPException(409,"Only a closed incident can be reopened")
        if action=="REOPEN" and len(note)<10:raise HTTPException(400,"Explain why this incident is being reopened")
        next_state={"ACKNOWLEDGE":"ACKNOWLEDGED","RESPOND":"RESPONDING","RESOLVE":"RESOLVED","REOPEN":"OPEN"}.get(action,state)
        now=time.time();uid=int(actor["uid"])
        person=c.execute("SELECT display_name FROM users WHERE id=?",(uid,)).fetchone();name=person[0] if person else "User "+str(uid)
        version+=1
        c.execute("UPDATE incidents SET response_state=?,response_version=? WHERE incident_id=?",(next_state,version,incident_id))
        if action=="ACKNOWLEDGE":c.execute("UPDATE incidents SET acknowledged=1,acknowledged_at=?,acknowledged_by=? WHERE incident_id=?",(now,uid,incident_id))
        elif action=="RESOLVE":c.execute("UPDATE incidents SET resolved_at=?,resolved_by=?,resolution_note=? WHERE incident_id=?",(now,uid,note,incident_id))
        elif action=="REOPEN":c.execute("UPDATE incidents SET acknowledged=0,acknowledged_at=NULL,acknowledged_by=NULL,resolved_at=NULL,resolved_by=NULL,resolution_note='' WHERE incident_id=?",(incident_id,))
        c.execute("INSERT INTO incident_updates(incident_id,action,note,actor_user_id,actor_name,created_at,version) VALUES(?,?,?,?,?,?,?)",(incident_id,action,note,uid,name,now,version))
        c.execute("INSERT INTO audit_log(actor_user_id,action,target_type,target_id,details_json,created_at) VALUES(?,?,?,?,?,?)",(uid,'INCIDENT_'+action,'incident',incident_id,json.dumps({'from':state,'to':next_state,'version':version}),now))
        c.commit()
    return {"ok":True,"incident_id":incident_id,"response_state":next_state,"response_version":version,"changed":True,
            "acknowledged":next_state!="OPEN","message":"Response record saved. This does not silence hardware or declare an all-clear."}


@app.post("/api/response/incidents/{incident_id}")
def response_update(incident_id: str, body: ResponseChange, authorization: str = Header(default="")):
    return _response_change(incident_id,_auth_user(authorization),body.action,body.note,body.expected_version,body.confirm_reviewed)


@app.get("/api/response/overview")
def response_overview(view: str = "active", source: str = "all", authorization: str = Header(default="")):
    actor=_auth_user(authorization)
    if view not in {"active","all","resolved"} or source not in {"all","physical","demo"}:raise HTTPException(400,"Invalid response filter")
    condition,params=guardian_safety.incident_filter(db,actor)
    filters=[condition]
    if source=="demo":filters.append("data_source='DEMO'")
    elif source=="physical":filters.append("data_source IN ('DEVICE','GATEWAY')")
    scope=" AND ".join(filters) or "1=1"
    now=time.time()
    with db() as c:
        counts={r["response_state"]:r["n"] for r in c.execute(f"SELECT response_state,COUNT(*) n FROM incidents WHERE {scope} GROUP BY response_state",params).fetchall()}
        overdue=c.execute(f"SELECT COUNT(*) n FROM incidents WHERE {scope} AND response_state='OPEN' AND timestamp<?",(*params,now-RESPONSE_OVERDUE_SECONDS)).fetchone()["n"]
        state_filter=" AND response_state<>'RESOLVED'" if view=="active" else " AND response_state='RESOLVED'" if view=="resolved" else ""
        total=c.execute(f"SELECT COUNT(*) n FROM incidents WHERE {scope}{state_filter}",params).fetchone()["n"]
        rows=c.execute(f"SELECT incident_id,timestamp,device_id,event,risk_score,data_source,response_state,response_version,acknowledged,acknowledged_at,resolved_at,camera_expected,context_json,local_event_id,gateway_id,(SELECT COUNT(*) FROM incident_media m WHERE m.incident_id=incidents.incident_id) photo_count FROM incidents WHERE {scope}{state_filter} ORDER BY (response_state='RESOLVED'),(response_state='OPEN') DESC,timestamp DESC LIMIT 100",params).fetchall()
    items=[]
    for row in rows:
        item=dict(row);item['age_seconds']=round(max(0,now-float(item['timestamp'] or now)),1)
        item['overdue']=item['response_state']=='OPEN' and item['age_seconds']>=RESPONSE_OVERDUE_SECONDS
        item['context']=_incident_context(item);item['evidence_status']=_evidence_state(item)
        item.pop('context_json',None)
        items.append(item)
    device_items=_response_devices(actor)
    return {"ok":True,"server_time":now,"items":items,"total":total,"limit":100,
        "counts":{"open":counts.get("OPEN",0),"acknowledged":counts.get("ACKNOWLEDGED",0),"responding":counts.get("RESPONDING",0),"resolved":counts.get("RESOLVED",0),"overdue":overdue},
        "devices":device_items,"device_counts":{key:sum(d['status']==key for d in device_items) for key in ['ONLINE','OFFLINE','NEVER_SEEN','REVOKED']},
        "permissions":{"can_respond":actor.get('role') in {'admin','operator'},"can_resolve":actor.get('role') in {'admin','operator'}},
        "overdue_after_seconds":RESPONSE_OVERDUE_SECONDS,
        "closure_notice":"Closure records staff review; it never silences hardware, sends an all-clear, or proves the area safe."}



@app.get('/api/deployment/buildings/{building_id}/voice-pack/audio/{profile}/{asset_id}')
def voice_audio(building_id:str,profile:str,asset_id:str):
    item=_load_building(building_id);v=item['config'].get('voice',{})
    assets=v.get('assets',{}).get(profile,{}).get('assets',[])
    asset=next((a for a in assets if a.get('id')==asset_id),None)
    if not asset:raise HTTPException(404,'Audio asset not found')
    root=_voice_pack_dir(building_id);run=v.get('active_run')
    if run and re.fullmatch(r'[a-f0-9]{32}',run):root=root/'runs'/run
    path=(root/asset['file']).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():raise HTTPException(404,'Audio file unavailable')
    from fastapi.responses import FileResponse
    return FileResponse(path,media_type='audio/mpeg' if path.suffix=='.mp3' else 'audio/wav',headers={'Cache-Control':'no-store'})


# ---------------- V31 Customer Fleet & Access ----------------
def _device_permission(actor: dict, device_id: str, capability: str) -> bool:
    if actor.get('role')=='admin':return True
    if actor.get('role')=='customer':return device_id in _active_customer_scope(actor)[1]
    if capability not in {'can_respond','can_export'}:return False
    with db() as c:
        rows=c.execute(f"SELECT a.customer_id FROM team_customer_access a JOIN users u ON u.id=a.customer_id WHERE a.user_id=? AND a.{capability}=1 AND u.active=1 AND u.role='customer'",(int(actor['uid']),)).fetchall()
    return any(device_id in _active_customer_scope({'uid':r['customer_id'],'role':'customer'})[1] for r in rows)

class TeamScopePayload(BaseModel):
    customer_ids: list[int] = Field(default_factory=list,max_length=500)
    can_respond: bool = False
    can_export: bool = False

@app.get('/api/admin/team-access')
def team_access(authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    with db() as c:
        users=[dict(r) for r in c.execute("SELECT id,display_name,customer_login_id,active,last_login FROM users WHERE role='operator' ORDER BY display_name")]
        customers=[dict(r) for r in c.execute("SELECT id,display_name,customer_login_id,active FROM users WHERE role='customer' ORDER BY display_name")]
        for u in users:u['grants']=[dict(r) for r in c.execute('SELECT customer_id,can_respond,can_export FROM team_customer_access WHERE user_id=?',(u['id'],))]
    return {'items':users,'customers':customers,'default':'Team can monitor all active customers and handle support. Response updates and PDF exports require explicit customer grants.'}

@app.put('/api/admin/team-access/{user_id}')
def update_team_access(user_id:int,body:TeamScopePayload,authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    ids=sorted(set(body.customer_ids))
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='operator'",(user_id,)).fetchone():raise HTTPException(404,'Team member not found')
        for uid in ids:
            if not c.execute("SELECT 1 FROM users WHERE id=? AND role='customer' AND active=1",(uid,)).fetchone():raise HTTPException(400,'Select active customer accounts only')
        c.execute('DELETE FROM team_customer_access WHERE user_id=?',(user_id,))
        c.executemany('INSERT INTO team_customer_access VALUES(?,?,?,?,?)',[(user_id,uid,int(body.can_respond),int(body.can_export),time.time()) for uid in ids]);c.commit()
    _audit(actor,'TEAM_ACCESS_UPDATED','user',str(user_id),body.model_dump())
    return {'ok':True,'message':'Privileged grants updated. Global fleet monitoring and support remain available to active team members.'}

class FleetDeviceInput(BaseModel):
    device_id:str = Field(pattern=r'^[A-Za-z0-9_-]{3,64}$')
    name:str = Field(default='',max_length=80)

class FleetAssignment(BaseModel):
    customer_id:int
    building_id:str = Field(default='',max_length=80)
    devices:list[FleetDeviceInput] = Field(min_length=1,max_length=100)

@app.post('/api/admin/fleet/assign')
def assign_fleet(body:FleetAssignment,authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    if actor['role']!='admin':raise HTTPException(403,'Admin role required')
    ids=[x.device_id.upper() for x in body.devices]
    if len(set(ids))!=len(ids):raise HTTPException(400,'Duplicate device IDs in this batch')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM users WHERE id=? AND role='customer' AND active=1",(body.customer_id,)).fetchone():raise HTTPException(400,'Choose an active customer')
        if body.building_id:
            if not c.execute("SELECT 1 FROM user_subscriptions WHERE user_id=? AND building_id=? AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?)",(body.customer_id,body.building_id,time.time())).fetchone():raise HTTPException(400,'Site must have an active subscription for this customer')
        for dev,key in zip(body.devices,ids):
            old=c.execute('SELECT owner_user_id FROM device_registry WHERE device_id=?',(key,)).fetchone()
            hw=c.execute('SELECT owner_user_id,building_id FROM hardware_credentials WHERE device_id=?',(key,)).fetchone()
            if old and old['owner_user_id'] not in {None,body.customer_id}:raise HTTPException(409,f'{key} already belongs to another customer; data ownership cannot be silently transferred')
            if hw and (hw['owner_user_id']!=body.customer_id or (body.building_id and hw['building_id']!=body.building_id)):raise HTTPException(409,f'{key} has a different hardware owner/site. Review provisioning first')
            c.execute('INSERT INTO device_registry(device_id,name,owner_user_id,updated_at,building_id) VALUES(?,?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET name=excluded.name,owner_user_id=excluded.owner_user_id,updated_at=excluded.updated_at,building_id=excluded.building_id',(key,dev.name.strip() or key,body.customer_id,time.time(),body.building_id or (hw['building_id'] if hw else '')))
        c.commit()
    _audit(actor,'FLEET_ASSIGNED','customer',str(body.customer_id),{'devices':ids,'building_id':body.building_id})
    return {'ok':True,'assigned':len(ids),'device_ids':ids,'message':'Devices registered. Hardware authentication must still be provisioned separately.'}

@app.get('/api/fleet')
def fleet_overview(authorization: str = Header(default='')):
    actor=_auth_user(authorization);uid=int(actor['uid'])
    with db() as c:
        if actor['role']=='admin':customers=[dict(r) for r in c.execute("SELECT id,display_name,customer_login_id,active FROM users WHERE role='customer' ORDER BY display_name")]
        elif actor['role']=='customer':customers=[dict(r) for r in c.execute('SELECT id,display_name,customer_login_id,active FROM users WHERE id=?',(uid,))]
        else:customers=[dict(r) for r in c.execute("SELECT id,display_name,customer_login_id,active FROM users WHERE role='customer' AND active=1 ORDER BY display_name")]
        registry=[dict(r) for r in c.execute('SELECT device_id,name,owner_user_id,building_id FROM device_registry')]
        sites={r['building_id']:{'name':r['name'],'site_type':_site_type(r['site_type'])} for r in c.execute('SELECT building_id,name,site_type FROM buildings')}
    with db() as c:maintenance={r['device_id']:dict(r) for r in c.execute("SELECT m.* FROM device_maintenance m JOIN (SELECT device_id,MAX(id) id FROM device_maintenance GROUP BY device_id) x ON m.id=x.id")}
    visible={d['device_id']:d for d in _response_devices(actor)}
    now=time.time()
    sites_by_owner={}
    with db() as c:
        for row in c.execute("SELECT DISTINCT user_id,building_id FROM user_subscriptions WHERE building_id<>'' AND status='ACTIVE' AND (expires_at IS NULL OR expires_at>?)",(now,)):
            sites_by_owner.setdefault(row['user_id'],[]).append({'building_id':row['building_id'],**sites.get(row['building_id'],{'name':row['building_id'],'site_type':'other'})})
    with db() as c:
        for row in c.execute('SELECT customer_id,building_id FROM customer_facilities'):
            entries=sites_by_owner.setdefault(row['customer_id'],[])
            if row['building_id'] in sites and not any(x['building_id']==row['building_id'] for x in entries):
                entries.append({'building_id':row['building_id'],**sites[row['building_id']]})
    registry_by_owner={}
    for reg in registry:registry_by_owner.setdefault(reg['owner_user_id'],[]).append(reg)
    for customer in customers:
        cid=customer['id']
        entries=[]
        for reg in registry_by_owner.get(cid,[]):
            d=visible.get(reg['device_id'])
            if not d:d={'device_id':reg['device_id'],'name':reg['name'],'status':'ACCESS_INACTIVE','telemetry_live':False,'risk_score':None,'last_seen':None,'building_id':reg['building_id']}
            else:d=dict(d)
            d['building_id']=d.get('building_id') or reg['building_id']
            site=sites.get(d['building_id'],{'name':'Unassigned site','site_type':'other'});d['site_name']=site['name'];d['site_type']=site['site_type']
            service=maintenance.get(reg['device_id'],{})
            d['maintenance']=_maintenance_summary(service,now)
            entries.append(d)
        customer['devices']=entries;customer['device_count']=len(entries)
        customer['service_due_count']=sum(d['maintenance']['overdue'] or d['maintenance']['needs_attention'] for d in entries)
        customer['counts']={state:sum(d['status']==state for d in entries) for state in ['ONLINE','OFFLINE','NEVER_SEEN','REVOKED','ACCESS_INACTIVE']}
        customer['sites']=list(sites_by_owner.get(cid,[]))
        known={x['building_id'] for x in customer['sites']}
        for d in entries:
            if d['building_id'] and d['building_id'] not in known:
                customer['sites'].append({'building_id':d['building_id'],'name':d['site_name'],'site_type':d['site_type']});known.add(d['building_id'])
    unassigned=[d for d in visible.values() if d.get('owner_user_id') is None] if actor['role']=='admin' else []
    return {'customers':customers,'unassigned':unassigned,'server_time':now,'can_manage':actor['role']=='admin','storage':'Independent device histories indexed by device_id; customer access checked on every API.'}

@app.post('/api/auth/sign-out-all')
def sign_out_all(authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    with db() as c:c.execute('UPDATE users SET session_version=session_version+1 WHERE id=?',(int(actor['uid']),));c.commit()
    _audit(actor,'SELF_SIGN_OUT_ALL','user',str(actor['uid']),{})
    return {'ok':True,'message':'All sessions have been revoked. Sign in again.'}


# V33: append-only maintenance record. Inspection never changes telemetry/incident state.
def _maintenance_summary(row: dict, now: float) -> dict:
    return {'last_checked_at':row.get('created_at'),'outcome':row.get('outcome','NOT_RECORDED'),
            'next_due_at':row.get('next_due_at'),'overdue':bool(row.get('next_due_at') and row['next_due_at']<now),
            'needs_attention':row.get('outcome')=='ATTENTION'}

def _maintenance_access(actor: dict, device_id: str):
    if actor['role']!='admin' and device_id not in _active_customer_scope(actor)[1]:
        raise HTTPException(403,'Device is not assigned to this account')
    with db() as c:
        if not c.execute('SELECT 1 FROM device_registry WHERE device_id=?',(device_id,)).fetchone():raise HTTPException(404,'Registered device not found')

class MaintenanceRecord(BaseModel):
    model_config = {'allow_inf_nan':False}
    outcome: str = Field(pattern='^(PASSED|ATTENTION|REPAIRED)$')
    note: str = Field(min_length=5,max_length=1500)
    next_due_at: Optional[float] = None
    request_id: str = Field(pattern=r'^[A-Za-z0-9_-]{8,80}$')

@app.get('/api/devices/{device_id}/maintenance')
def maintenance_history(device_id:str,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_maintenance_access(actor,device_id)
    with db() as c:rows=[dict(r) for r in c.execute('SELECT id,outcome,note,next_due_at,actor_name,created_at FROM device_maintenance WHERE device_id=? ORDER BY id DESC LIMIT 100',(device_id,))]
    return {'items':rows,'summary':_maintenance_summary(rows[0] if rows else {},time.time()),'can_manage':actor['role']=='admin','server_time':time.time()}

@app.post('/api/devices/{device_id}/maintenance')
def maintenance_record(device_id:str,body:MaintenanceRecord,authorization:str=Header(default='')):
    actor=_admin_authorized(authorization);_maintenance_access(actor,device_id)
    note=body.note.strip()
    if len(note)<5:raise HTTPException(400,'Describe the checks performed (at least 5 characters)')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM device_maintenance WHERE request_id=?',(body.request_id,)).fetchone()
        if old:
            if (old['device_id'],old['actor_user_id'],old['outcome'],old['note'],old['next_due_at'])!=(device_id,int(actor['uid']),body.outcome,note,body.next_due_at):raise HTTPException(409,'Request ID already used for a different record')
            return {'ok':True,'id':old['id'],'duplicate':True}
        if body.next_due_at is not None and body.next_due_at<=time.time():raise HTTPException(400,'Next service time must be in the future')
        person=c.execute('SELECT display_name FROM users WHERE id=?',(int(actor['uid']),)).fetchone()
        cur=c.execute('INSERT INTO device_maintenance(device_id,outcome,note,next_due_at,actor_user_id,actor_name,created_at,request_id) VALUES(?,?,?,?,?,?,?,?)',
            (device_id,body.outcome,note,body.next_due_at,int(actor['uid']),person['display_name'] if person else 'Administrator',time.time(),body.request_id))
        record_id=cur.lastrowid
        c.execute('INSERT INTO audit_log(actor_user_id,action,target_type,target_id,details_json,created_at) VALUES(?,?,?,?,?,?)',
            (int(actor['uid']),'MAINTENANCE_RECORDED','device',device_id,json.dumps({'record_id':record_id,'outcome':body.outcome}),time.time()))
        c.commit()
    return {'ok':True,'id':record_id,'duplicate':False}


# ---------------- V34 support, site readiness and fleet overview ----------------
def _customer_access(actor: dict, customer_id: int, write_plan: bool = False):
    role=actor.get('role')
    if role=='customer' and int(actor['uid'])!=customer_id:raise HTTPException(403,'Customer data belongs to another account')
    if write_plan and role=='operator':raise HTTPException(403,'Only the customer or an administrator can edit the site plan')
    with db() as c:
        row=c.execute("SELECT id,display_name,active FROM users WHERE id=? AND role='customer'",(customer_id,)).fetchone()
    if not row or (role=='operator' and not row['active']):raise HTTPException(404,'Customer not available')
    return dict(row)


def _actor_name(c, actor):
    row=c.execute('SELECT display_name FROM users WHERE id=?',(int(actor['uid']),)).fetchone()
    return row[0] if row else 'User'


def _ops_audit(c,actor,action,target,details):
    c.execute('INSERT INTO audit_log(actor_user_id,action,target_type,target_id,details_json,created_at) VALUES(?,?,?,?,?,?)',
              (int(actor['uid']),action,'operations',str(target),json.dumps(details),time.time()))


def _operations_action(c,d):
    if d.get('signal_state')=='CRITICAL':
        reason,category,severity,why,action='Critical sensor alert','urgent','URGENT','Fresh telemetry reports a critical condition. Follow the approved site response procedure.','Open response center'
    elif d.get('sensor_fault'):
        reason,category,severity,why,action='Sensor fault','fault','REVIEW','A sensor explicitly reports a fault in fresh telemetry. Review diagnostics and arrange an inspection.','Inspect this node'
    elif d.get('camera_ok') is False and d.get('telemetry_live'):
        reason,category,severity,why,action='Camera fault','fault','REVIEW','The camera reports a fault. Incident photographs may be unavailable. Inspect its connection.','Inspect this node'
    elif d['status'] in {'REVOKED','ACCESS_INACTIVE'}:
        reason,category,severity,why,action=('Device access revoked' if d['status']=='REVOKED' else 'Monitoring access inactive'),'access','ACCESS','Ask an administrator to review credentials or subscription access. Live health is unknown.','Review device access'
    elif d['maintenance']['overdue'] or d['maintenance']['needs_attention']:
        reason,category,severity,why,action=('Service overdue' if d['maintenance']['overdue'] else 'Service attention'),'service','SERVICE','The maintenance record needs follow-up. Open History & service in node details to review and arrange the next visit.','Open node service details'
    elif not d['telemetry_live']:
        reason,category,severity,why,action=('Awaiting first reading' if d['status']=='NEVER_SEEN' else 'No fresh readings'),'connectivity',('SETUP' if d['status']=='NEVER_SEEN' else 'REVIEW'),('No reading received yet. Check commissioning, node power and gateway pairing.' if d['status']=='NEVER_SEEN' else 'Current readings are unavailable. Check power and gateway connectivity; missing data does not prove sensor failure.'),'Check node connection'
    else:return None
    return {'customer_id':c['id'],'customer_name':c['display_name'],'device_id':d['device_id'],'site_name':d['site_name'],'site_type':d['site_type'],'reason':reason,'status':d['status'],'category':category,'severity':severity,'explanation':why,'next_action':action,'action_kind':'response' if category=='urgent' else 'device'}

# V37: read-only, tenant-scoped spatial and telemetry views.
def _explorer_scope(actor,building_id=None):
    if actor['role']=='admin':return None,None
    sites,devices=_active_customer_scope(actor)
    if building_id is not None and building_id not in sites:raise HTTPException(403,'Site is not assigned to this account')
    return sites,devices


@app.get('/api/operations/sites')
def explorer_sites(authorization:str=Header(default='')):
    actor=_auth_user(authorization);allowed,_=_explorer_scope(actor)
    with db() as c:rows=[dict(x) for x in c.execute('SELECT building_id,name,site_type,status FROM buildings ORDER BY name')]
    devices=_response_devices(actor)
    sites=[{**x,'site_type':_site_type(x['site_type']),'device_count':sum(d['building_id']==x['building_id'] for d in devices)} for x in rows if allowed is None or x['building_id'] in allowed]
    return {'server_time':time.time(),'sites':sites,'devices':devices}


def _explorer_point(item):
    if not isinstance(item,dict):return None
    pos=item.get('position')
    if not isinstance(pos,dict):return None
    try:x,y=float(pos['x']),float(pos['y']);page=int(pos.get('page') or item.get('page') or 1)
    except (ValueError,TypeError,KeyError,OverflowError):return None
    if not math.isfinite(x) or not math.isfinite(y) or not 0<=x<=1 or not 0<=y<=1 or not 1<=page<=30:return None
    return {'x':x,'y':y,'page':page}


@app.get('/api/operations/sites/{building_id}/map')
def explorer_map(building_id:str,page:int=1,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_explorer_scope(actor,building_id);item=_load_building(building_id);cfg=item['config']
    pages=max(1,min(30,int(cfg.get('map',{}).get('pages') or 1)))
    if not 1<=page<=pages:raise HTTPException(400,'Invalid floor-plan page')
    states={d['device_id']:d for d in _response_devices(actor) if d['building_id']==building_id}
    nodes=[];unplaced=[];placed=set()
    for entry in cfg.get('devices',[]):
        if not isinstance(entry,dict):continue
        key=str(entry.get('device_id') or '')
        if key not in states or key in placed:continue
        point=_explorer_point(entry)
        if not point:continue
        placed.add(key)
        if point['page']==page:nodes.append({**states[key],'position':point})
    unplaced=[d for key,d in states.items() if key not in placed]
    entities=[];all_positions={};duplicates=set()
    for kind in ('rooms','corridors','stairs','lifts','exits','entry_points','zones'):
        for entity in cfg.get(kind,[]) or []:
            if not isinstance(entity,dict):continue
            key=str(entity.get('id') or '')[:120];point=_explorer_point(entity)
            if not key or not point:continue
            if key in all_positions:duplicates.add(key);continue
            all_positions[key]=point
            if point['page']==page:entities.append({'id':key,'name':str(entity.get('name') or key)[:200],'kind':kind,'position':point})
    edges=[];omitted=0
    for link in cfg.get('connections',[]) or []:
        if not isinstance(link,dict):omitted+=1;continue
        a,b=str(link.get('from') or ''),str(link.get('to') or '')
        if a in duplicates or b in duplicates or a not in all_positions or b not in all_positions:omitted+=1;continue
        start,end=all_positions[a],all_positions[b]
        if start['page']==end['page']==page:edges.append({'from':a,'to':b,'start':start,'end':end})
        elif start['page']==page or end['page']==page:omitted+=1
    with db() as c:has_file=c.execute('SELECT 1 FROM building_files WHERE building_id=? LIMIT 1',(building_id,)).fetchone() is not None
    verified=item['status']=='PUBLISHED' and cfg.get('deployment',{}).get('human_verified_routes') is True
    return {'building_id':building_id,'name':item['name'],'site_type':_site_type(item['site_type']),'version':item['version'],
        'page':page,'pages':pages,'has_floorplan':has_file,'nodes':nodes[:500],'unplaced_devices':unplaced,
        'entities':entities[:500],'connections':edges[:1000],'omitted_connections':omitted,
        'truncated':len(nodes)>500 or len(entities)>500 or len(edges)>1000,
        'plan_state':'PUBLISHED_REVIEWED' if verified else 'DRAFT','server_time':time.time(),
        'route_notice':'Recorded plan connections, not live evacuation clearance. Follow the approved site procedure.'}


@app.get('/api/operations/sites/{building_id}/image')
def explorer_image(building_id:str,page:int=1,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_explorer_scope(actor,building_id)
    item=_load_building(building_id);pages=max(1,min(30,int(item['config'].get('map',{}).get('pages') or 1)))
    if not 1<=page<=pages:raise HTTPException(400,'Invalid floor-plan page')
    return map_preview(building_id,page)


@app.get('/api/operations/trends')
def explorer_trends(device_ids:str,minutes:int=60,points:int=120,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_,allowed=_explorer_scope(actor)
    ids=list(dict.fromkeys(x.strip() for x in device_ids.split(',') if x.strip()))
    if not 1<=len(ids)<=2 or any(len(x)>64 for x in ids):raise HTTPException(400,'Select one or two devices')
    if minutes not in {15,60,360,1440} or not 30<=points<=180:raise HTTPException(400,'Invalid trend window or resolution')
    if allowed is not None and any(key not in allowed for key in ids):raise HTTPException(403,'Device is not assigned to this account')
    end=time.time();start=end-minutes*60;width=minutes*60/points;series=[]
    with db() as c:
        for key in ids:
            # MAX preserves brief peaks; invalid sensor channels remain NULL, not zero.
            rows=c.execute('''SELECT CAST((timestamp-?)/? AS INTEGER) bucket,MAX(timestamp) timestamp,COUNT(*) samples,
                MAX(CASE WHEN temperature_sensor_ok IS NOT 0 THEN temperature END) temperature,
                MIN(CASE WHEN temperature_sensor_ok IS NOT 0 THEN temperature END) temperature_min,
                MAX(CASE WHEN temperature_sensor_ok IS NOT 0 THEN humidity END) humidity,
                MAX(CASE WHEN smoke_sensor_ok IS NOT 0 THEN smoke END) smoke,
                MIN(CASE WHEN smoke_sensor_ok IS NOT 0 THEN smoke END) smoke_min,
                MAX(CASE WHEN flame_sensor_ok IS NOT 0 THEN flame END) flame,
                MAX(motion) motion,MAX(sos) sos,MAX(risk_score) risk_score
                FROM sensor_history WHERE device_id=? AND timestamp>=? AND timestamp<=? AND data_source IN ('DEVICE','GATEWAY')
                GROUP BY bucket ORDER BY bucket''',(start,width,key,start,end)).fetchall()
            data=[dict(r) for r in rows]
            latest=c.execute("SELECT MAX(timestamp) FROM sensor_history WHERE device_id=? AND timestamp<=? AND data_source IN ('DEVICE','GATEWAY')",(key,end)).fetchone()[0]
            series.append({'device_id':key,'items':data,'last_received_at':latest,'fresh':latest is not None and end-latest<=15})
    return {'server_time':end,'start':start,'end':end,'minutes':minutes,'points':points,'bucket_seconds':width,
        'source':'PHYSICAL_ONLY','aggregation':'PEAK_PER_INTERVAL','series':series}


@app.get('/api/operations/overview')
def operations_overview(q:str='',offset:int=0,limit:int=12,site_type:str='all',attention_filter:str='all',attention_offset:int=0,attention_limit:int=6,authorization:str=Header(default='')):
    actor=_auth_user(authorization);all_customers=fleet_overview(authorization)['customers']
    priority={'urgent':0,'fault':1,'access':2,'service':3,'connectivity':4}
    if site_type!='all' and site_type not in SITE_TYPES:raise HTTPException(400,'Invalid site type filter')
    if attention_filter!='all' and attention_filter not in priority:raise HTTPException(400,'Invalid action filter')
    limit=max(1,min(50,limit));offset=max(0,offset);query=q.strip().lower()[:100]
    attention_limit=max(1,min(50,attention_limit));attention_offset=max(0,attention_offset)
    sectors=[]
    for key,label in SITE_TYPES.items():
        ds=[d for c in all_customers for d in c['devices'] if d['site_type']==key]
        sites={x['building_id'] for c in all_customers for x in c['sites'] if x['site_type']==key}
        sectors.append({'key':key,'label':label,'sites':len(sites),'devices':len(ds),'online':sum(d['status']=='ONLINE' for d in ds)})
    customers=[]
    for c in all_customers:
        if site_type=='all':customers.append(c);continue
        ds=[d for d in c['devices'] if d['site_type']==site_type];sites=[x for x in c['sites'] if x['site_type']==site_type]
        if not ds and not sites:continue
        customers.append({**c,'devices':ds,'sites':sites,'device_count':len(ds),'counts':{k:sum(d['status']==k for d in ds) for k in c['counts']},'service_due_count':sum(d['maintenance']['overdue'] or d['maintenance']['needs_attention'] for d in ds)})
    devices=[d for c in customers for d in c['devices']]
    matching=[c for c in customers if not query or query in (c['display_name']+' '+str(c.get('customer_login_id') or '')).lower() or any(query in (d['device_id']+' '+d['name']).lower() for d in c['devices']) or any(query in x['name'].lower() for x in c['sites'])]
    offset=min(offset,max(0,((len(matching)-1)//limit)*limit))
    summaries=[{k:v for k,v in c.items() if k!='devices'} for c in matching[offset:offset+limit]]
    attention=[a for c in customers for d in c['devices'] if (a:=_operations_action(c,d))]
    attention.sort(key=lambda a:(priority[a['category']],a['customer_name'],a['device_id']))
    counts={k:sum(a['category']==k for a in attention) for k in priority}
    actions=[a for a in attention if attention_filter=='all' or a['category']==attention_filter]
    attention_offset=min(attention_offset,max(0,((len(actions)-1)//attention_limit)*attention_limit))
    tickets=support_tickets(status='active',limit=1,authorization=authorization)
    return {'server_time':time.time(),'role':actor['role'],'customers':summaries,'total':len(matching),'offset':offset,'limit':limit,'site_type':site_type,'sectors':sectors,'action_counts':counts,
        'totals':{'customers':len(customers),'sites':len({x['building_id'] for c in customers for x in c['sites']}),'devices':len(devices),'online':sum(d['status']=='ONLINE' for d in devices),'fresh':sum(d['telemetry_live'] for d in devices),'attention':len(attention),'support_open':tickets['total']},
        'attention':actions[attention_offset:attention_offset+attention_limit],'attention_total':len(actions),'attention_offset':attention_offset,'attention_limit':attention_limit,'support_scope':'account','can_manage':actor['role']=='admin','can_support':actor['role'] in {'admin','operator'}}


@app.get('/api/operations/customers/{customer_id}')
def operations_customer(customer_id:int,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_customer_access(actor,customer_id)
    row=next((x for x in fleet_overview(authorization)['customers'] if x['id']==customer_id),None)
    if not row:raise HTTPException(404,'Customer not available')
    return row


class SupportCreate(BaseModel):
    customer_id:int = Field(gt=0)
    device_id:str = Field(default='',max_length=64)
    subject:str = Field(min_length=5,max_length=120)
    description:str = Field(min_length=10,max_length=2000)
    priority:str = Field(default='NORMAL',pattern='^(NORMAL|HIGH)$')
    request_id:str = Field(min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')


class SupportChange(BaseModel):
    expected_version:int = Field(ge=0)
    note:str = Field(min_length=2,max_length=2000)
    status:Optional[str] = Field(default=None,pattern='^(OPEN|IN_PROGRESS|WAITING_CUSTOMER|RESOLVED)$')
    claim:bool = False


@app.get('/api/support/tickets')
def support_tickets(customer_id:Optional[int]=None,status:str='active',offset:int=0,limit:int=25,authorization:str=Header(default='')):
    actor=_auth_user(authorization);where=["u.role='customer'"];args=[]
    if actor['role']=='customer':customer_id=int(actor['uid'])
    elif actor['role']=='operator':where.append('u.active=1')
    if customer_id is not None:_customer_access(actor,customer_id);where.append('t.customer_id=?');args.append(customer_id)
    if status=='active':where.append("t.status<>'RESOLVED'")
    elif status!='all':
        if status not in {'OPEN','IN_PROGRESS','WAITING_CUSTOMER','RESOLVED'}:raise HTTPException(400,'Invalid ticket status')
        where.append('t.status=?');args.append(status)
    limit=max(1,min(100,limit));offset=max(0,offset);scope=' AND '.join(where)
    with db() as c:
        total=c.execute('SELECT COUNT(*) FROM support_tickets t JOIN users u ON u.id=t.customer_id WHERE '+scope,args).fetchone()[0]
        rows=c.execute('SELECT t.*,u.display_name customer_name,(SELECT display_name FROM users WHERE id=t.assigned_to) assigned_name FROM support_tickets t JOIN users u ON u.id=t.customer_id WHERE '+scope+" ORDER BY (t.priority='HIGH') DESC,t.updated_at DESC,t.id DESC LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()
    return {'items':[dict(r) for r in rows],'total':total,'limit':limit,'offset':offset,'can_manage':actor['role'] in {'admin','operator'}}


@app.post('/api/support/tickets')
def support_create(body:SupportCreate,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_customer_access(actor,body.customer_id)
    subject=body.subject.strip();description=body.description.strip();device=body.device_id.strip()
    if len(subject)<5 or len(description)<10:raise HTTPException(400,'Describe the issue and the help needed')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if device and not c.execute('SELECT 1 FROM device_registry WHERE device_id=? AND owner_user_id=?',(device,body.customer_id)).fetchone():raise HTTPException(400,'Device does not belong to this customer')
        prior=c.execute('SELECT * FROM support_tickets WHERE created_by=? AND request_id=?',(int(actor['uid']),body.request_id)).fetchone()
        if prior:
            if any(prior[k]!=v for k,v in {'customer_id':body.customer_id,'device_id':device,'subject':subject,'description':description,'priority':body.priority}.items()):raise HTTPException(409,'Request ID was already used for a different issue')
            return {'ok':True,'id':prior['id'],'duplicate':True}
        now=time.time();cur=c.execute('INSERT INTO support_tickets(customer_id,device_id,subject,description,priority,created_by,created_at,updated_at,request_id) VALUES(?,?,?,?,?,?,?,?,?)',
             (body.customer_id,device,subject,description,body.priority,int(actor['uid']),now,now,body.request_id))
        ticket_id=cur.lastrowid
        c.execute('INSERT INTO support_updates(ticket_id,note,status,actor_name,created_at,version) VALUES(?,?,?,?,?,0)',(ticket_id,description,'OPEN',_actor_name(c,actor),now))
        _ops_audit(c,actor,'SUPPORT_CREATED',ticket_id,{'customer_id':body.customer_id})
    return {'ok':True,'id':ticket_id,'duplicate':False}


@app.get('/api/support/tickets/{ticket_id}')
def support_detail(ticket_id:int,authorization:str=Header(default='')):
    actor=_auth_user(authorization)
    with db() as c:
        row=c.execute('SELECT t.*,(SELECT display_name FROM users WHERE id=t.assigned_to) assigned_name FROM support_tickets t WHERE id=?',(ticket_id,)).fetchone()
        if not row:raise HTTPException(404,'Ticket not found')
        _customer_access(actor,row['customer_id'])
        updates=c.execute('SELECT note,status,actor_name,created_at,version FROM support_updates WHERE ticket_id=? ORDER BY id DESC LIMIT 100',(ticket_id,)).fetchall()
    return {**dict(row),'timeline':[dict(r) for r in reversed(updates)],'can_manage':actor['role'] in {'admin','operator'},'timeline_limit':100}


@app.post('/api/support/tickets/{ticket_id}')
def support_change(ticket_id:int,body:SupportChange,authorization:str=Header(default='')):
    actor=_auth_user(authorization);note=body.note.strip()
    if len(note)<2:raise HTTPException(400,'Enter a support update')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM support_tickets WHERE id=?',(ticket_id,)).fetchone()
        if not row:raise HTTPException(404,'Ticket not found')
        _customer_access(actor,row['customer_id'])
        if row['version']!=body.expected_version:raise HTTPException(409,'Ticket changed. Refresh before updating.')
        state=body.status or row['status']
        if actor['role']=='customer' and (body.claim or (state!=row['status'] and not(row['status']=='RESOLVED' and state=='OPEN'))):raise HTTPException(403,'Customers can add updates or reopen their resolved ticket')
        assigned=int(actor['uid']) if body.claim else row['assigned_to'];version=row['version']+1;now=time.time()
        c.execute('UPDATE support_tickets SET status=?,assigned_to=?,version=?,updated_at=? WHERE id=?',(state,assigned,version,now,ticket_id))
        c.execute('INSERT INTO support_updates(ticket_id,note,status,actor_name,created_at,version) VALUES(?,?,?,?,?,?)',(ticket_id,note,state,_actor_name(c,actor),now,version))
        _ops_audit(c,actor,'SUPPORT_UPDATED',ticket_id,{'status':state,'version':version,'assigned_to':assigned})
    return {'ok':True,'version':version,'status':state}


class EmergencyProfile(BaseModel):
    model_config={'allow_inf_nan':False}
    expected_version:int = Field(ge=0)
    assembly_point:str = Field(default='',max_length=200)
    contact_name:str = Field(default='',max_length=120)
    contact_phone:str = Field(default='',max_length=40)
    backup_contact:str = Field(default='',max_length=200)
    instructions:str = Field(default='',max_length=2000)
    next_drill_at:Optional[float] = Field(default=None,gt=0)


@app.get('/api/operations/customers/{customer_id}/readiness')
def readiness(customer_id:int,authorization:str=Header(default='')):
    actor=_auth_user(authorization);customer=_customer_access(actor,customer_id)
    with db() as c:
        row=c.execute('SELECT * FROM emergency_profiles WHERE customer_id=?',(customer_id,)).fetchone()
        records=c.execute('SELECT id,occurred_at,expected_count,accounted_count,note,actor_name,created_at FROM drill_records WHERE customer_id=? ORDER BY occurred_at DESC,id DESC LIMIT 50',(customer_id,)).fetchall()
    profile=dict(row) if row else {'customer_id':customer_id,'version':0,'assembly_point':'','contact_name':'','contact_phone':'','backup_contact':'','instructions':'','next_drill_at':None,'updated_at':None}
    return {'customer':customer,'profile':profile,'drills':[dict(r) for r in records],'can_edit':actor['role'] in {'admin','customer'},'drill_overdue':bool(profile['next_drill_at'] and profile['next_drill_at']<time.time())}


@app.put('/api/operations/customers/{customer_id}/readiness')
def readiness_save(customer_id:int,body:EmergencyProfile,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_customer_access(actor,customer_id,write_plan=True)
    values=[getattr(body,k).strip() for k in ['assembly_point','contact_name','contact_phone','backup_contact','instructions']]
    with db() as c:
        c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT version FROM emergency_profiles WHERE customer_id=?',(customer_id,)).fetchone()
        version=old['version'] if old else 0
        if version!=body.expected_version:raise HTTPException(409,'Readiness plan changed. Refresh before saving.')
        c.execute('INSERT OR REPLACE INTO emergency_profiles VALUES(?,?,?,?,?,?,?,?,?)',(customer_id,*values,body.next_drill_at,version+1,time.time()))
        _ops_audit(c,actor,'READINESS_UPDATED',customer_id,{'version':version+1})
    return {'ok':True,'version':version+1}


class DrillRecord(BaseModel):
    model_config={'allow_inf_nan':False}
    occurred_at:float = Field(gt=0)
    expected_count:int = Field(ge=0,le=100000)
    accounted_count:int = Field(ge=0,le=100000)
    note:str = Field(min_length=10,max_length=1500)
    request_id:str = Field(min_length=16,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')


@app.post('/api/operations/customers/{customer_id}/drills')
def record_drill(customer_id:int,body:DrillRecord,authorization:str=Header(default='')):
    actor=_auth_user(authorization);_customer_access(actor,customer_id,write_plan=True)
    if body.occurred_at>time.time()+60 or body.accounted_count>body.expected_count or len(body.note.strip())<10:raise HTTPException(400,'Enter a completed drill with valid headcounts and review notes')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');prior=c.execute('SELECT * FROM drill_records WHERE customer_id=? AND request_id=?',(customer_id,body.request_id)).fetchone()
        if prior:
            if any(prior[k]!=v for k,v in {'occurred_at':body.occurred_at,'expected_count':body.expected_count,'accounted_count':body.accounted_count,'note':body.note.strip()}.items()):raise HTTPException(409,'Request ID belongs to a different drill record')
            return {'ok':True,'id':prior['id'],'duplicate':True}
        cur=c.execute('INSERT INTO drill_records(customer_id,occurred_at,expected_count,accounted_count,note,actor_name,created_at,request_id) VALUES(?,?,?,?,?,?,?,?)',
            (customer_id,body.occurred_at,body.expected_count,body.accounted_count,body.note.strip(),_actor_name(c,actor),time.time(),body.request_id))
        record_id=cur.lastrowid;_ops_audit(c,actor,'DRILL_RECORDED',customer_id,{'id':record_id,'unaccounted':body.expected_count-body.accounted_count})
    return {'ok':True,'id':record_id,'duplicate':False,'unaccounted':body.expected_count-body.accounted_count}




# V35 native push registration is session-bound and rechecked against current tenant scope.
class MobilePushRegistration(BaseModel):
    token: str = Field(min_length=20,max_length=4096)
    binding: str = Field(min_length=24,max_length=80,pattern=r'^[a-f0-9]+$')

@app.post('/api/mobile/push/register')
def register_mobile_push(body: MobilePushRegistration,authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    with db() as c:
        c.execute('''INSERT INTO mobile_push_tokens(token,user_id,binding,session_version,expires_at,updated_at)
            VALUES(?,?,?,?,?,?) ON CONFLICT(token) DO UPDATE SET user_id=excluded.user_id,binding=excluded.binding,
            session_version=excluded.session_version,expires_at=excluded.expires_at,updated_at=excluded.updated_at''',
            (body.token,actor['uid'],body.binding,actor['sv'],actor['exp'],time.time()))
    with db() as c:
        pending=[r[0] for r in c.execute("SELECT i.incident_id FROM incidents i JOIN incident_recipients r ON r.incident_id=i.incident_id WHERE r.user_id=? AND i.response_state<>'RESOLVED'",(actor['uid'],))]
    for key in pending:safety.queue(key)
    return {'ok':True,'configured':_native_push_ready(),'expires_at':actor['exp']}

@app.post('/api/mobile/push/unregister')
def unregister_mobile_push(body: MobilePushRegistration,authorization: str = Header(default='')):
    actor=_auth_user(authorization)
    with db() as c:c.execute('DELETE FROM mobile_push_tokens WHERE token=? AND user_id=? AND binding=?',(body.token,actor['uid'],body.binding))
    return {'ok':True}

def _native_push_ready():
    return os.getenv('GUARDIAN_FCM_ENABLED','false').lower()=='true' and bool(os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))

def _queue_native_push(incident_id,photo=False):safety.queue(incident_id,photo)

def _dispatch_native_push_once(sender=None):safety.dispatch(sender)

@app.on_event('startup')
def start_native_push_worker():
    app.state.native_push_stop=threading.Event()
    def loop():
        while not app.state.native_push_stop.is_set():
            try:_dispatch_native_push_once()
            except Exception:pass
            app.state.native_push_stop.wait(2)
    threading.Thread(target=loop,daemon=True,name='gx-native-push').start()

@app.on_event('shutdown')
def stop_native_push_worker():
    stop=getattr(app.state,'native_push_stop',None)
    if stop:stop.set()

safety = guardian_safety.Service(sys.modules[__name__])
guardian_safety_routes.install(app,safety)
billing = guardian_billing.install(app, db, _auth_user)
guardian_customer.install(app, db, _auth_user, _active_customer_scope, _response_devices, fleet_overview, _base_config, _ops_audit)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
