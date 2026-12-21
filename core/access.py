from .domain import *
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.http import JsonResponse

ROLES = {
    "office": "revokeSessions approval entries preview import staff book guest resolve approve report",
    "kitchen": "saveMenu image",
    "shop": "product order image",
    "finance": "report entries close",
}
TABS = {"office": [0, 8, 2, 3, 4, 6], "kitchen": [0, 8, 1], "finance": [6], "shop": [5]}


def allowed(u, k):
    return (
        isinstance(u, Admin)
        and u.enabled
        and (
            "root" in u.roles
            or k in ("password", "state")
            or any(k in ROLES.get(r, "").split() for r in u.roles)
        )
    )


def manage(u, b):
    r = b["roles"]
    must(isinstance(r, list) and r and set(r) <= set(ROLES) | {"root"}, "请选择角色")
    target = (
        Admin.objects.get(pk=b["id"])
        if b.get("id")
        else Admin(name=clean(b["name"], 50))
    )
    must(target.pk != u.pk, "不能修改自己的权限")
    if not target.pk or b.get("password"):
        target.password = make_password(strong(b["password"]))
    target.roles = r
    target.enabled = bool(b["enabled"])
    target.epoch += 1
    target.save()
    return {"message": "权限已保存，旧会话已失效"}


def strong(p):
    must(
        len(clean(p, 100)) >= 12
        and p == p.strip()
        and any(c.isalpha() for c in p)
        and any(c.isdigit() for c in p),
        "密码需至少12位，包含数字和字母，首尾不留空格",
    )
    return p


def login(req, b, auth):
    source = phash(req.META.get("REMOTE_ADDR", ""))[:12]
    who = phash(str(b.get("name", "")).strip())[:12]
    try:
        key = "signin:" + who
        must(cache.get(key, 0) < 6, "失败过多，5分钟后再试")
        res = JsonResponse(auth(req, b))
    except ValueError:
        if cache.add(key, 1, 300) or cache.incr(key) <= 6:
            LoginEvent.objects.create(
                at=now(), actor=who, result="验证失败", source=source
            )
        raise
    cache.delete(key)
    if req.session["role"] == "staff" and b.get("remember"):
        req.session.set_expiry(7 * 86400)
    LoginEvent.objects.create(
        at=now(),
        actor=("管理员" if req.session["role"] == "admin" else "职工")
        + str(req.session["uid"]),
        result="登录成功",
        source=source,
    )
    return res


def restrict(data, u):
    def has(role):
        return "root" in u.roles or role in u.roles

    data["roles"] = u.roles
    data["tabs"] = (
        [0, 8, 1, 2, 3, 4, 5, 6, 7, 9]
        if has("root")
        else [
            i
            for i in [0, 8, 1, 2, 3, 4, 5, 6]
            if any(i in TABS.get(r, []) for r in u.roles)
        ]
    )
    if has("root"):
        from .operations import status

        data.update(
            accounts=list(Admin.objects.values("id", "name", "roles", "enabled")),
            ops=status(),
            events=list(
                LoginEvent.objects.order_by("-id").values(
                    "actor", "at", "source", "result"
                )[:25]
            ),
        )
        return data
    data.update(logs=[], prices=[])
    if not has("shop"):
        data.update(products=[], orders=[])
    if not has("office"):
        data.update(requests=[], pending=[])
    if not allowed(u, "report"):
        data.update(summary={}, charges=[], versions=[])
    if not has("office"):
        data["roster"] = (
            [
                {k: s[k] for k in ["id", "name", "dept", "active"]}
                for s in data["roster"]
            ]
            if has("kitchen") or has("finance")
            else []
        )
    if not has("shop"):
        for key in ("payment", "qr"):
            data["config"].pop(key, None)
    for d in data["days"]:
        if not has("office"):
            d["guests"] = []
            if has("kitchen"):
                # Allow assigning drinks to existing guest orders without revealing costs.
                d["guests"] = list(
                    Guest.objects.filter(day__date=d["date"]).values(
                        "id", "slot", "code", "qty", "drink_site"
                    )
                )
                for a in d["orders"]:
                    for key in ("personal", "subsidy"):
                        a.pop(key, None)
                    for key in ("prices", "company"):
                        a["snapshot"].pop(key, None)
            d.pop("cost", None)
        if not (has("kitchen") or has("office")):
            d.update(orders=[], beverages={}, kitchen={}, menu=[])
    return data
