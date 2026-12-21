"""Local pilot on the single approved private interface. Run via python pilot.py."""
import sys,os,subprocess,time,webbrowser,threading,urllib.request,json
from pathlib import Path
root=Path(__file__).resolve().parent
os.chdir(root)
data=root/"private/pilot"
os.environ.update(HAISHU_DATA=str(data),DJANGO_SETTINGS_MODULE="pilot_settings",DEMO="0",PYTHONUTF8="1")
assert (data/"local.env").exists()
base="http://127.0.0.1:8880/"
def ready():
    try:
        with urllib.request.urlopen(base+"api/boot",timeout=1) as f:return json.load(f).get("office")==True
    except (OSError,ValueError):return False
if "--serve" in sys.argv:
    from server import app,worker,serve
    from django.conf import settings
    from core.models import Admin,Staff
    if not Admin.objects.filter(enabled=True).exists() or not Staff.objects.exists():raise RuntimeError("Not initialized")
    threading.Thread(target=worker,daemon=True).start()
    serve(app,listen="127.0.0.1:8880 "+settings.PILOT_HOST+":8880",threads=6,max_request_body_size=8100000)
elif not ready():
    subprocess.run([sys.executable,"manage.py","migrate","--noinput"],check=True)
    with (data/"server.log").open("a",encoding="utf8") as log:
        p=subprocess.Popen([sys.executable,"pilot.py","--serve"],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),stdin=subprocess.DEVNULL,stdout=log,stderr=log)
    (data/"server.pid").write_text(str(p.pid))
    for _ in range(50):
        if ready():break
        if p.poll() is not None:break
        time.sleep(.3)
    if not ready():raise RuntimeError("See private/pilot/server.log")
if "--serve" not in sys.argv:
    from core import settings
    print(f"Admin: "+base+f"   Staff: http://{os.environ['PILOT_HOST']}:8880/")
    if "--no-open" not in sys.argv:webbrowser.open(base)


