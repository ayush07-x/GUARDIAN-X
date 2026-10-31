# Server prerequisites

Windows Python 3.11–3.13 preferred; run `INSTALL_DEPENDENCIES.bat`. Confirm `python -c "import reportlab, PIL, fastapi"` succeeds. `START_WEBSITE.bat` starts the `uvicorn main:app` server on 127.0.0.1:8000.

If PDF reports show `No module named reportlab`, run `python -m pip install -r requirements.txt` using the SAME Python interpreter running Uvicorn; restart server. PDF requires `reportlab` and `Pillow`.

Android phone connectivity: use PC LAN IP on the same Wi-Fi for pilot, e.g. `http://192.168.x.x:8000`; do not use 127.0.0.1 on the phone. For LAN access change Uvicorn host to 0.0.0.0 and set firewall allow rules on your trusted private network. Use authenticated HTTPS before public access.

This server has no Telegram dependency. App notifications use an authenticated incident feed and require an actively running Android foreground monitor. Optional website Web Push uses pywebpush/VAPID keys.
