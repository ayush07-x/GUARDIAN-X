"""Guardian X local setup. Generates strong, private secrets without shipping credentials."""
from pathlib import Path
import getpass
import secrets
import sys

root=Path(__file__).resolve().parent
out=root/'.env.local'
if out.exists():
    print('[INFO] .env.local already exists; not overwriting credentials or device tokens.')
    sys.exit(0)
print('\nGUARDIAN-X FIRST RUN - PRIVATE LOCAL SETUP')
print('Your password is only stored on your own computer; do not upload .env.local.')
username=input('Admin username [ayush]: ').strip() or 'ayush'
if not username.replace('_','').replace('-','').isalnum():
    sys.exit('Use only letters, digits, underscore or hyphen for username.')
password=getpass.getpass('Choose a NEW admin password (12+ chars): ')
if len(password)<12 or password.lower() in {'ayush158','password1234','123456789012'} or password!=password.strip() or password.startswith(('\"',"'")):
    sys.exit('Password rejected: use a stronger password of at least 12 characters.')
again=getpass.getpass('Confirm admin password: ')
if password!=again:
    sys.exit('Passwords do not match.')
values={
    'GUARDIAN_PRODUCTION':'false',
    'GUARDIAN_BOOTSTRAP_USERNAME':username,
    'GUARDIAN_BOOTSTRAP_EMAIL':'admin@guardianx.local',
    'GUARDIAN_BOOTSTRAP_PASSWORD':password,
    'GUARDIAN_AUTH_SECRET':secrets.token_urlsafe(48),
    'GATEWAY_INGEST_KEY':secrets.token_urlsafe(32),
    'SENSOR_INGEST_KEY':secrets.token_urlsafe(32),
    'GUARDIAN_AI_PROVIDER':'local',
    'GUARDIAN_CORS_ORIGINS':'http://127.0.0.1:8000,http://localhost:8000',
}
if any('\n' in v or '\r' in v for v in values.values()):
    sys.exit('Newlines are not permitted in credentials.')
out.write_text('# Guardian X LOCAL configuration - PRIVATE. Never commit or share.\n' + ''.join(f'{k}={v}\n' for k,v in values.items()),encoding='utf-8')
try:out.chmod(0o600)
except OSError:pass
print('[OK] Local settings created. Admin username:',username)
print('[NEXT] Start START_WEBSITE.bat; sign in using your newly chosen password.')
