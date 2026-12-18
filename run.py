"""Launch the local BI platform and open the user's browser after health check."""
from threading import Thread
import urllib.request,time,webbrowser
import uvicorn
from app.config import DB
if __name__=="__main__":
    if not DB.exists():
        raise SystemExit("Warehouse missing. Run python -m app.ingest data/raw/dld.zip first.")
    def open_browser():
        for _ in range(50):
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/api/status",timeout=1) as r:
                    if r.status==200: webbrowser.open("http://127.0.0.1:8000/");return
            except Exception: time.sleep(.2)
    Thread(target=open_browser,daemon=True).start()
    uvicorn.run("app.api:app",host="127.0.0.1",port=8000,log_level="info")
