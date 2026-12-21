from .reports import *
from . import access
import json, secrets, threading
from django.contrib.auth.hashers import make_password, check_password
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction, IntegrityError
from django.http import JsonResponse, FileResponse, HttpResponse
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.views.static import serve
from django.core.cache import cache
from django.utils import timezone as djtime
from PIL import Image, ImageOps

MEDIA = settings.DATA / "photos"
MEDIA.mkdir(exist_ok=True)


def obj(x):
    return dict(model_to_dict(x), id=x.pk)


def many(q):
    return [obj(x) for x in q]


def user(req):
    role = req.session.get("role")
    if role not in ("admin", "staff"):
        return None
    cls = Admin if role == "admin" else Staff
    u = cls.objects.filter(
        pk=req.session.get("uid"), epoch=req.session.get("epoch")
    ).first()
    return (
        u
        if u and getattr(u, "enabled", True) and not getattr(u, "archived", False)
        else None
    )


def limited(req, key, limit):
    k = phash(req.META.get("REMOTE_ADDR", "") + key)
    cache.add(k, 0, 60)
    must(cache.incr(k) <= limit, "请求过多，请稍后重试")


def auth(req, data):
    limited(req, "login", 150)
    name = clean(data["name"])
    pw = clean(data["password"])
    if data["role"] == "admin":
        u = Admin.objects.filter(name=name).first()
        must(u and u.enabled and check_password(pw, u.password), "账号或密码不匹配")
    else:
        matches = [
            s
            for s in Staff.objects.filter(name=name, archived=False)
            if phash(pw) in s.suffix
        ]
        must(
            len(matches) == 1 and re.fullmatch("[0-9]{4}", pw),
            "姓名或尾号不匹配，请联系管理员核实",
        )
        u = matches[0]
    req.session.flush()
    req.session.update(
        dict(role="admin" if isinstance(u, Admin) else "staff", uid=u.pk, epoch=u.epoch)
    )
    return {}


def apply(data):
    v = {
        k: clean(data[k], n)
        for k, n in dict(
            org=100,
            dept=100,
            agent=50,
            contact=40,
            visit=10,
            applied=10,
            cause=300,
            category=16,
            stay=2,
            which=12,
        ).items()
    }
    date.fromisoformat(v["visit"])
    date.fromisoformat(v["applied"])
    must(
        v["which"] in ["早餐", "午餐", "其他", "不安排用餐"]
        and v["category"] in ["外事", "商务", "业务需要"]
        and v["stay"] in ["是", "否"],
        "申请类型不符",
    )
    v["diners"] = int(data["diners"]) if v["which"] != "不安排用餐" else 0
    must(v["which"] == "不安排用餐" or 0 < v["diners"] <= 9999, "请核实用餐人数")
    v["hotel"] = clean(data["hotel"]) if v["stay"] == "是" else ""
    v["escort"] = str(data.get("escort", ""))[:150]
    v["venue"] = clean(data["venue"]) if v["diners"] else ""
    must(0 < len(data["visitors"]) <= 100, "请填写 1 至 100 名来宾")
    v["visitors"] = [
        [clean(a, 40), str(b)[:6], clean(c, 120), str(d)[:60]]
        for a, b, c, d in data["visitors"]
    ]
    r = Reception.objects.create(info=v, at=now())
    return dict(message=f"接待申请 JD-{r.pk} 已提交给管理员", id=r.pk)


def viewstate(u, start, mo):
    admin = isinstance(u, Admin)
    c = Config.objects.get()
    ds = [start + timedelta(days=i) for i in range(7)]
    days = []
    for dt in ds:
        d = Day.objects.filter(date=dt).first()
        state = (
            d.state if d else "休息" if dt.weekday() > 4 and not c.weekend else "未发布"
        )
        due = d.cutoff if d else cutoff(dt, c)
        entry = dict(
            date=str(dt),
            state=state,
            cutoff=due.astimezone(TZ).isoformat(),
            locked=now() >= due,
            rev=d.rev if d else 0,
            cost=price(dt),
            menu=(d.menu if d else default_menu()) if admin or state == "开放" else [],
        )
        if admin:
            entry["beverages"] = beverage_report(d, c)
            entry["kitchen"] = (
                (d.frozen or kitchen(d)) if d else {"rows": [], "drinks": {}}
            )
            entry["orders"] = many(Meal.objects.filter(day=d)) if d else []
            entry["guests"] = many(Guest.objects.filter(day=d)) if d else []
        else:
            entry["orders"] = many(Meal.objects.filter(day=d, staff=u)) if d else []
            entry["routes"] = [
                {x["id"]: directions(c, u.dept, t, x) for x in items}
                for t, items in enumerate(entry["menu"])
            ]
            for o in entry["orders"]:
                if (
                    o["choice"].isdigit()
                    and "route" in o["snapshot"]
                    and entry["routes"]
                ):
                    entry["routes"][o["slot"]][o["choice"]] = o["snapshot"]["route"]
        days.append(entry)
    purchases = Purchase.objects.select_related("staff").order_by("-pk")
    if not admin:
        purchases = purchases.filter(staff=u)
    data = dict(
        acting=("管理员" if admin else "职工") + str(u.pk),
        role="admin" if admin else "staff",
        name=u.name,
        config=obj(c),
        days=days,
        today=str(now().date()),
        time=now().isoformat(),
        demo=settings.DEMO,
        products=many(
            Product.objects.all() if admin else Product.objects.filter(active=True)
        ),
        orders=[dict(obj(o), person=o.staff.name) for o in purchases],
    )
    if admin:
        roster = [
            {
                k: v
                for k, v in obj(s).items()
                if k not in ["phones", "suffix", "epoch", "pref"]
            }
            | dict(company=s.company, balance=total(s, month(now())))
            for s in Staff.objects.filter(archived=False)
        ]
        snap = snapshot(mo)
        closed = Closing.objects.filter(month=mo).order_by("-version").first()
        shown = closed.data if closed else snap
        charge = {}
        for row in shown["meals"]:
            rec = charge.setdefault(
                row[0], dict(name=row[6], dept=row[7], personal=0, subsidy=0, b=0, l=0)
            )
            rec["personal"] += row[4]
            rec["subsidy"] += row[5]
            rec["l" if row[2] else "b"] += 1
        data.update(
            charges=list(charge.values()),
            roster=roster,
            requests=many(Reception.objects.order_by("-id")),
            pending=many(Guest.objects.filter(status="待确认")),
            summary=totals(shown),
            versions=list(
                Closing.objects.filter(month=mo).values(
                    "id", "version", "reason", "actor", "at", "digest"
                )
            ),
            prices=many(Price.objects.order_by("-since")),
            logs=list(
                Audit.objects.order_by("-id").values("actor", "at", "action", "id")[
                    :100
                ]
            ),
        )
    else:
        data.update(
            active=u.active,
            dept=u.dept,
            pref=u.pref,
            balance=total(u, month(now())),
            pending=sum(
                a.personal + a.subsidy
                for a in Meal.objects.filter(staff=u, choice="credit", issued=False)
            ),
            notices=many(Notice.objects.filter(staff=u).order_by("-id")[:100]),
            ledger=many(Entry.objects.filter(staff=u, month=mo).order_by("-id")),
            history=[
                dict(obj(a), date=a.day.date)
                for a in Meal.objects.filter(staff=u, day__date__startswith=mo)
                .select_related("day")
                .order_by("day__date", "slot")
            ],
        )
    return access.restrict(data, u) if admin else data


def guest(data):
    d = Day.objects.get(date=data["date"], state="开放")
    t = int(data["slot"])
    code = data["code"]
    must(
        d.date >= now().date() and t in [0, 1] and lookup(d, t, code),
        "日期或套餐不可用",
    )
    r = None
    if data.get("request"):
        r = Reception.objects.get(pk=data["request"], status="已获批")
        must(
            r.info["visit"] == str(d.date) and r.info["which"] == slotname(t),
            "与申请日期或餐次不符",
        )
    late = d.cutoff <= now()
    qty = int(data["qty"])
    p = amount(data["price"])
    must(0 < qty <= 9999 and p > 0, "请核对人数和单价")
    site = ""
    if lookup(d, t, code)["drink"]:
        c = Config.objects.get()
        site = data.get("drink_site", "")
        must(site in [c.cafe, c.tea], "请指定客餐饮品领取点")
    g = Guest.objects.create(
        day=d,
        drink_site=site,
        request=r,
        slot=t,
        code=code,
        qty=qty,
        price=p,
        host=clean(data["host"], 160),
        reason=clean(data["reason"], 300),
        company=clean(data["company"], 150),
        late=late,
        status="待确认" if late else "已报备",
        at=now(),
    )
    if r:
        r.status = "加餐待确认" if late else "已转客餐"
        r.save()
    return {"message": f"客餐 #{g.pk} " + g.status}


def settle(u, data):
    mo = data["month"]
    last = Closing.objects.filter(month=mo).order_by("-version").first()
    must(mo < month(now()), "当月未结束，当前仅支持预览")
    must(
        not Guest.objects.filter(day__date__startswith=mo, status="待确认").exists(),
        "有未核实的加餐",
    )
    v = (last.version if last else 0) + 1
    must(int(data["version"]) == v - 1, "版本已改变，刷新后再操作")
    if last:
        snap = last.data
        reason = clean(data["reason"], 300)
        matches = [
            r
            for r in snap["meals"]
            if r[0] == int(data["staff"]) and r[8] != data["company"]
        ]
        must(data["company"] in FIRMS and matches, "请选择需更正归属的职工和新付款公司")
        for row in matches:
            row[8] = data["company"]
    else:
        snap = snapshot(mo)
        reason = "首次确认"
    binary = report(snap, v, u.name, reason)
    Closing.objects.create(
        month=mo,
        version=v,
        reason=reason,
        data=snap,
        archive=binary,
        digest=sha256(binary).hexdigest(),
        actor=u.name,
        at=now(),
    )
    return {"message": f"已保存 {mo} V{v}"}


def action(req, u, key, b):
    if key == "request":
        limited(req, "public", 15)
        return apply(b)
    must(u, "请重新登录")
    if isinstance(u, Staff):
        if key == "book":
            return book(u, b["items"])
        if key == "buy":
            return checkout(u, b)
        if key == "pref":
            must(
                len(b["choices"]) == 2
                and all(
                    re.fullmatch("no|credit|[1-9][0-9]{0,5}", x) for x in b["choices"]
                ),
                "偏好无效",
            )
            u.pref = b["choices"]
            u.save()
        elif key == "read":
            Notice.objects.filter(staff=u).update(seen=True)
        else:
            raise ValueError("无权限")
        return {}
    must(access.allowed(u, key), "无权操作")
    if key == "account":
        return access.manage(u, b)
    if key == "backup":
        ServiceState.objects.update_or_create(pk=1, defaults={"queued": True})
        return {"message": "备份已排队，稍后刷新查看"}
    if key == "saveMenu":
        return menus(b["days"])
    if key == "book":
        return book(Staff.objects.get(pk=b["staff"]), b["items"])
    if key == "revokeSessions":
        target = Staff.objects.get(pk=b["id"])
        target.epoch += 1
        target.save(update_fields=["epoch"])
        return {"message": "已退出该职工的所有登录会话"}
    if key == "staff":
        s = staff_save(b)
        return {"message": "已保存 " + s.name}
    if key == "approve":
        r = Reception.objects.get(pk=b["id"], status="待处理")
        r.status = "已获批" if b["yes"] else "未通过"
        r.decision = u.name + " · " + clean(b["note"], 250)
        r.save()
    elif key == "guest":
        return guest(b)
    elif key == "resolve":
        g = Guest.objects.get(pk=b["id"], status="待确认")
        g.status = "已确认" if b["yes"] else "未接单"
        g.save()
        if g.request:
            g.request.status = "已转客餐" if b["yes"] else "加餐未接单"
            g.request.save()
    elif key == "product":
        g = Product.objects.get(pk=b["id"]) if b.get("id") else Product()
        g.name = clean(b["name"])
        g.category = clean(b["category"], 40)
        g.price = amount(b["price"])
        g.stock = None if b["stock"] == "" else int(b["stock"])
        must(
            g.price > 0 and (g.stock is None or 0 <= g.stock <= 999999),
            "核对库存或价格",
        )
        g.pickup = str(b["pickup"])[:180]
        g.description = str(b["description"])[:500]
        g.active = bool(b["active"])
        g.image = str(b["image"])[:100]
        must(not g.image or re.fullmatch("[a-f0-9]{64}\\.jpg", g.image), "无效图片")
        g.save()
    elif key == "order":
        return process(b)
    elif key == "close":
        return settle(u, b)
    elif key == "password":
        must(
            check_password(b["old"], u.password) and len(b["password"]) >= 12,
            "核对原密码，新密码至少12位",
        )
        u.password = make_password(access.strong(b["password"]))
        u.epoch += 1
        u.save()
        req.session.flush()
    elif key == "price":
        dt = date.fromisoformat(b["since"])
        must(
            dt > now().date() and not Meal.objects.filter(day__date__gte=dt).exists(),
            "请选择尚无订单的未来日期",
        )
        must(len(b["values"]) == 4, "请填写四项费用")
        x = list(map(amount, b["values"]))
        Price.objects.update_or_create(since=dt, defaults={"cents": [x[:2], x[2:]]})
    elif key == "config":
        c = Config.objects.get()
        must(re.fullmatch("[0-2][0-9]:[0-5][0-9]", b["cutoff"]), "请核对时间")
        time.fromisoformat(b["cutoff"])
        c.cutoff = b["cutoff"]
        c.weekend = bool(b["weekend"])
        c.qr = str(b["qr"])[:100]
        old_sites = (c.cafe, c.tea)
        c.cafe = clean(b["cafe"])
        c.tea = clean(b["tea"])
        must(c.cafe != c.tea, "两个饮品领取点请分开填写")
        c.dining = clean(b["dining"])
        c.payment = clean(b["payment"], 280)
        for d in Day.objects.filter(cutoff__gt=now(), frozen__isnull=True):
            due = cutoff(d.date, c)
            must(due > now(), "新时间会立即锁单，暂不能修改")
            d.cutoff = due
            d.rev += 1
            d.save()
        renamed = dict(zip(old_sites, (c.cafe, c.tea)))
        if old_sites != (c.cafe, c.tea):
            for g in Guest.objects.filter(
                day__cutoff__gt=now(),
                day__frozen__isnull=True,
                drink_site__in=old_sites,
            ):
                g.drink_site = renamed[g.drink_site]
                g.save(update_fields=["drink_site"])
        c.save()
        sync_pending(c)
    elif key == "adjust":
        s = Staff.objects.get(pk=b["id"])
        v = amount(b["value"]) * (-1 if b["minus"] else 1)
        must(v and total(s, month(now())) + v >= 0, "调整额无效")
        flow(s, month(now()), v, "纠错", "admin:" + b["token"], clean(b["note"]))
    elif key == "import":
        preview = req.session.get("preview")
        must(preview and b["batch"] == preview["batch"], "请重新预览")
        n = 0
        for item in preview["rows"]:
            if (
                item["error"] == "姓名或部门为空"
                and item["name"]
                and not item["dept"]
                and b.get("fix", {}).get(str(item["row"]))
            ):
                item["dept"] = clean(b["fix"][str(item["row"])])
                item["error"] = ""
            if not item["error"] and item["mode"] == "新增":
                staff_save(item)
                n += 1
        del req.session["preview"]
        return {"message": f"成功导入 {n} 人"}
    else:
        raise ValueError("操作无效")
    return {"message": "操作成功"}


def xfile(name, data):
    return FileResponse(io.BytesIO(data), as_attachment=True, filename=name + ".xlsx")


def media(req, name):
    if not user(req) or not re.fullmatch("[a-f0-9]{64}\\.jpg", name):
        return HttpResponse(status=403)
    return serve(req, name, document_root=MEDIA)


def upload(req, u, key):
    must(isinstance(u, Admin), "仅管理员")
    f = req.FILES["file"]
    must(f.size < 6000000, "文件超过限制")
    if key == "preview":
        result = parse_directory(f, int(req.POST.get("index", -1)))
        result["batch"] = secrets.token_hex(12)
        req.session["preview"] = result
        return JsonResponse(
            {
                **result,
                "rows": [
                    {k: v for k, v in r.items() if k != "phone"} for r in result["rows"]
                ],
            }
        )
    im = Image.open(f)
    must(
        im.format in ("PNG", "JPEG", "WEBP") and im.width * im.height < 20000000,
        "仅支持常规图片",
    )
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    path = sha256(buf.getvalue()).hexdigest() + ".jpg"
    (MEDIA / path).write_bytes(buf.getvalue())
    return JsonResponse(dict(image=path))


@never_cache
def api(req, key):
    try:
        u = user(req)
        admin = isinstance(u, Admin)
        if req.method == "GET":
            if key == "boot":
                return JsonResponse(
                    dict(
                        device=False,
                        demo=settings.DEMO,
                        today=str(now().date()),
                        signed=bool(u),
                    )
                )
            if key == "health":
                from .operations import healthy

                ok = healthy()
                return JsonResponse({"ok": ok}, status=200 if ok else 503)
            if key == "search":
                limited(req, "search", 45)
                if not access.allowed(u, "staff"):
                    return JsonResponse({"names": []})
                q = clean(req.GET["q"], 30)
                return JsonResponse(
                    {
                        "names": list(
                            Staff.objects.filter(
                                name__startswith=q, archived=False
                            ).values("name", "dept")[:6]
                        )
                    }
                )
            if not u:
                return JsonResponse({"error": "请登录"}, status=401)
            mo = req.GET.get("month", month(now()))
            date.fromisoformat(mo + "-01")
            with transaction.atomic():
                tick()
                if key == "state":
                    return JsonResponse(
                        viewstate(u, date.fromisoformat(req.GET["week"]), mo)
                    )
                must(admin and access.allowed(u, key), "无权访问")
                if key == "approval":
                    r = Reception.objects.get(pk=req.GET["id"])
                    return xfile(f"接待审批表-JD{r.pk}", approval(r))
                if key == "report":
                    if req.GET.get("id"):
                        c = Closing.objects.get(pk=req.GET["id"])
                        return xfile(f"海树{c.month}-V{c.version}", bytes(c.archive))
                    return xfile(
                        f"海树{mo}-预览", report(snapshot(mo), 0, u.name, "未归档")
                    )
                if key == "entries":
                    return JsonResponse(
                        {
                            "rows": many(
                                Entry.objects.filter(staff_id=req.GET["id"], month=mo)
                            )
                        }
                    )
                if key == "audit":
                    return JsonResponse(
                        {"row": obj(Audit.objects.get(pk=req.GET["id"]))}
                    )
                raise ValueError("无此接口")
        must(req.method == "POST", "请求方式不符")
        if key in ["image", "preview"]:
            must(access.allowed(u, key), "无权限")
            return upload(req, u, key)
        b = json.loads(req.body)
        if key == "login":
            return access.login(req, b, auth)
        if key == "device":
            return JsonResponse({"error": "此功能已停用"}, status=410)
        if key == "logout":
            req.session.flush()
            return JsonResponse({})
        if key != "request" and not u:
            return JsonResponse({"error": "请重新登录"}, status=401)
        token = clean(b["token"], 70)
        actor = (
            "外部申请"
            if key == "request"
            else ("管理员" if admin else "职工") + str(u.pk)
        )
        uid = actor + ":" + token
        with transaction.atomic():
            tick()
            if key != "request":
                u = user(req)
                must(u, "会话已失效")
                must(b.get("acting", actor) == actor, "登录身份已变化，请重新载入")
            prev = Audit.objects.filter(token=uid).first()
            if prev:
                must(prev.action == key, "请求编号冲突")
                return JsonResponse(prev.result)
            conf = Config.objects.get()
            if admin and key != "request":
                must(b.get("revision") == conf.revision, "数据已变化，请刷新后核对")
            before = {}
            if admin and key != "request":
                model = {
                    "staff": Staff,
                    "product": Product,
                    "approve": Reception,
                    "resolve": Guest,
                }.get(key)
                if model and b.get("id"):
                    before = {
                        k: v
                        for k, v in obj(model.objects.get(pk=b["id"])).items()
                        if k not in ["phones", "suffix", "info", "pref", "at"]
                    }
                elif key == "config":
                    before = obj(conf)
                elif key == "order":
                    before = list(
                        Purchase.objects.filter(id__in=b["ids"]).values(
                            "id", "status", "paid", "refund"
                        )
                    )
            result = action(req, u, key, b)
            if key not in ["request", "read"]:
                conf.revision += 1
                conf.save(update_fields=["revision"])
            detail = (
                {
                    k: v
                    for k, v in b.items()
                    if k not in ["password", "old", "phone", "token"]
                }
                if key != "request"
                else {"id": result["id"]}
            )
            if before:
                detail["before"] = before
            Audit.objects.create(
                actor=actor,
                action=key,
                at=now(),
                detail=detail,
                token=uid,
                result=result,
            )
            return JsonResponse(result)
    except ValueError as e:
        return JsonResponse({"error": str(e)[:160]}, status=400)
    except (
        ObjectDoesNotExist,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OverflowError,
        IntegrityError,
    ):
        return JsonResponse(
            {"error": "数据无效、重复或状态已改变，请刷新核对"}, status=409
        )
    except Exception:
        import logging

        logging.exception("请求失败 %s", key)
        return JsonResponse({"error": "操作失败，请核对输入或文件格式"}, status=400)


@never_cache
@ensure_csrf_cookie
def home(req):
    r = HttpResponse((settings.BASE / "web/index.html").read_text(encoding="utf-8-sig"))
    r["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    )
    return r


urlpatterns = [
    path("", home),
    path("api/<str:key>", api),
    path("photos/<str:name>", media),
    path("web/<str:path>", serve, {"document_root": settings.BASE / "web"}),
]
