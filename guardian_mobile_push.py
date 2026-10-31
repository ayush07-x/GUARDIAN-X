"""FCM transport. Credentials remain on the server; no photos use public URLs."""
import datetime
import threading
_lock=threading.Lock()
_app=None

def send(token, data):
    global _app
    import firebase_admin
    from firebase_admin import credentials, messaging
    with _lock:
        if _app is None:
            _app=firebase_admin.initialize_app(credentials.ApplicationDefault(),name='guardian-x-mobile')
    return messaging.send(messaging.Message(token=token,data=data,
        android=messaging.AndroidConfig(priority='high',ttl=datetime.timedelta(hours=1))),app=_app)
