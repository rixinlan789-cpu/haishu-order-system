from core.settings import *
from ipaddress import ip_network,ip_address
PILOT_HOST=os.environ["PILOT_HOST"]
PILOT_NET=ip_network(os.environ["PILOT_NET"])
if ip_address(PILOT_HOST) not in PILOT_NET or not any(PILOT_NET.subnet_of(ip_network(n)) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
    raise RuntimeError("Invalid office subnet")
assert not LIVE and not DEMO and DATA.resolve()==(BASE/"private/pilot").resolve() and not os.environ.get("PGHOST")
ALLOWED_HOSTS=[PILOT_HOST,"127.0.0.1"]
SESSION_COOKIE_NAME="hs_pilot_session"
CSRF_COOKIE_NAME="hs_pilot_csrf"
MIDDLEWARE=MIDDLEWARE+["pilot_settings.ProtectPilot"]
import json
from django.http import JsonResponse

class ProtectPilot:
    def __init__(self,get_response):
        self.respond=get_response
    def __call__(self,request):
        addr=ip_address(request.META["REMOTE_ADDR"])
        host=request.get_host()
        local=addr.is_loopback and host=="127.0.0.1:8880"
        def forbidden():
            return JsonResponse({"error":"内测管理仅在服务电脑本机开放"},status=403)
        if not local:
            if addr not in PILOT_NET or host!=PILOT_HOST+":8880" or request.session.get("role")=="admin":
                return forbidden()
            if request.path=="/api/login" and request.method=="POST":
                try:
                    if json.loads(request.body).get("role")!="staff":return forbidden()
                except (ValueError,AttributeError):return forbidden()
        if request.path == "/api/search":
            return JsonResponse({"names":[]})
        if request.path == "/api/device":
            return JsonResponse({"error":"内测版已停用设备激活码"},status=403)
        result=self.respond(request)
        if request.path=="/api/boot" and result.status_code==200:
            result=JsonResponse({**json.loads(result.content),"pilot":True,"office":local})
            result["Cache-Control"]="no-store"
        if request.path=="/" and result.status_code==200:
            result.content=result.content.replace(b"<body>",'<body data-pilot="true"><div style="padding:8px 12px;background:#863508;color:white;font:600 14px/1.5 sans-serif;text-align:center">海树内测 · 仅供试用，不备餐、不收费</div>'.encode())
        return result

