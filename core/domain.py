from datetime import date, datetime, timedelta, time, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from django.conf import settings
from django.db.models import Sum
from django.forms.models import model_to_dict
from cryptography.fernet import Fernet
import base64, hmac, re
from .models import *
from .pickup import directions, allocations, beverage_report

TZ = timezone(timedelta(hours=8))
FIRMS = ["广西弘泰供应链有限公司", "广西海树物资有限公司"]
CRYPT = Fernet(base64.urlsafe_b64encode(sha256(settings.SECRET_KEY.encode()).digest()))


def now():
    return datetime.now(TZ)


def month(d):
    return d.strftime("%Y-%m")


def must(ok, msg):
    if not ok:
        raise ValueError(msg)


def clean(v, n=120):
    must(
        isinstance(v, str)
        and 0 < len(v.strip()) <= n
        and not re.search(r"[\x00-\x08\x0b-\x1f]", v),
        "请检查必填内容和长度",
    )
    return v.strip()


def amount(x):
    try:
        v = Decimal(str(x)) * 100
    except InvalidOperation:
        raise ValueError("金额无效")
    must(
        v.is_finite() and 0 <= v < 100000000 and int(v) == v,
        "金额须为非负数，最多两位小数",
    )
    return int(v)


def phash(s):
    return hmac.new(settings.SECRET_KEY.encode(), s.encode(), "sha256").hexdigest()


def phones(v):
    p = list(dict.fromkeys(re.split(r"[，,、;；\s]+", v.strip())))
    must(
        1 <= len(p) <= 8 and all(re.fullmatch("1[0-9]{10}", x) for x in p),
        "请核对 11 位手机号",
    )
    return p


def staff_save(data):
    obj = Staff.objects.get(pk=data["id"]) if data.get("id") else Staff()
    obj.name = clean(data["name"], 80)
    obj.dept = clean(data["dept"])
    if data.get("phone") or not obj.pk:
        p = phones(data.get("phone", ""))
        obj.phones = CRYPT.encrypt(",".join(p).encode()).decode()
        obj.suffix = list(set(phash(x[-4:]) for x in p))
        obj.epoch += 1
    for other in Staff.objects.filter(name=obj.name, archived=False).exclude(pk=obj.pk):
        must(
            not set(obj.suffix).intersection(other.suffix),
            "姓名与手机号尾号冲突，请核对",
        )
    obj.payer = data.get("payer", obj.payer)
    must(obj.payer in ["", *FIRMS], "付款公司无效")
    obj.remark = str(data.get("remark", obj.remark))[:300]
    obj.active = bool(
        data.get("active", obj.active if obj.pk else "抽调集团公司" not in obj.remark)
    )
    obj.save()
    if not obj.active:
        Meal.objects.filter(staff=obj, day__cutoff__gt=now()).exclude(choice="").update(
            choice="", personal=0, subsidy=0, version=m.F("version") + 1
        )
    else:
        sync_pending(Config.objects.get(), obj)
    return obj


def tell(s, msg):
    Notice.objects.create(staff=s, message=msg, at=now())


def cutoff(d, c):
    return datetime.combine(d - timedelta(days=1), time.fromisoformat(c.cutoff), TZ)


def price(d):
    p = Price.objects.filter(since__lte=d).order_by("-since").first()
    must(p, "请先设置生效价格")
    return p.cents


def default_menu():
    return [
        [
            dict(id=str(i + 1), text=x, drink=y, image="")
            for i, (x, y) in enumerate(
                [
                    ("海盐香肠蒜香面包、鸡蛋", "牛奶"),
                    ("海盐香肠蒜香面包、鸡蛋", "美式咖啡"),
                    ("炒面、鸡蛋、红薯、叉烧包", ""),
                ]
            )
        ],
        [dict(id="1", text="烧鸭、肉片炒西蓝花、清炒时蔬", drink="", image="")],
    ]


def slotname(t):
    return ["早餐", "午餐"][t]


def served(v):
    return v not in ["", "no", "credit"]


def lookup(day, t, code):
    return next((x for x in day.menu[t] if x["id"] == code), None)


def total(s, mo):
    return Entry.objects.filter(staff=s, month=mo).aggregate(v=Sum("value"))["v"] or 0


def flow(s, mo, value, kind, key, note=""):
    return Entry.objects.get_or_create(
        key=key,
        defaults=dict(staff=s, month=mo, value=value, kind=kind, note=note, at=now()),
    )


def sync_pending(c, s=None):
    q = Meal.objects.filter(
        day__cutoff__gt=now(), day__frozen__isnull=True
    ).select_related("staff", "day")
    if s:
        q = q.filter(staff=s)
    for a in q:
        route = (
            directions(c, a.staff.dept, a.slot, a.snapshot.get("set"))
            if served(a.choice)
            else []
        )
        if route and a.snapshot.get("route") != route:
            tell(
                a.staff,
                str(a.day.date)
                + slotname(a.slot)
                + "领取安排更新："
                + "；".join(site + " 领取 " + part for site, part in route),
            )
        a.snapshot.update(
            route=route, dept=a.staff.dept, company=a.staff.company, name=a.staff.name
        )
        a.save(update_fields=["snapshot"])


def kitchen(d):
    p = list(Meal.objects.filter(day=d).values_list("slot", "choice"))
    g = list(Guest.objects.filter(day=d, late=False, status="已报备"))
    rows = []
    drinks = {}
    for t, items in enumerate(d.menu):
        for x in items:
            staff = p.count((t, x["id"]))
            guests = sum(a.qty for a in g if a.slot == t and a.code == x["id"])
            rows.append([t, x["id"], staff, guests])
            if x["drink"]:
                drinks[x["drink"]] = drinks.get(x["drink"], 0) + staff + guests
    cfg = Config.objects.get()
    return dict(
        rows=rows,
        drinks=drinks,
        sites=[cfg.cafe, cfg.tea],
        distribution=allocations(Meal.objects.filter(day=d), Config.objects.get()),
    )


def tick():
    # Serialize stock, ledger, cutoff and idempotency checks on PostgreSQL.
    from django.db import connection

    if connection.vendor == "postgresql" and connection.in_atomic_block:
        Config.objects.select_for_update().get()
    stamp = now()
    mo = month(stamp)
    for d in Day.objects.filter(cutoff__lte=stamp, frozen__isnull=True):
        c = Config.objects.get()
        for meal in Meal.objects.filter(day=d):
            if "route" not in meal.snapshot:
                meal.snapshot["route"] = (
                    directions(
                        c, meal.snapshot["dept"], meal.slot, meal.snapshot.get("set")
                    )
                    if served(meal.choice)
                    else []
                )
                meal.save(update_fields=["snapshot"])
        d.frozen = kitchen(d)
        d.save(update_fields=["frozen"])
    for a in Meal.objects.select_related("staff", "day").filter(
        choice="credit",
        issued=False,
        day__cutoff__lte=stamp,
        day__date__lt=(stamp.date().replace(day=28) + timedelta(days=4)).replace(day=1),
    ):
        flow(
            a.staff,
            month(a.day.date),
            a.personal + a.subsidy,
            "转额度",
            "meal:" + str(a.pk),
            str(a.day.date) + slotname(a.slot),
        )
        a.issued = True
        a.save(update_fields=["issued"])
    for row in (
        Entry.objects.filter(month__lt=mo)
        .values("staff_id", "month")
        .annotate(v=Sum("value"))
        .filter(v__gt=0)
    ):
        flow(
            Staff.objects.get(pk=row["staff_id"]),
            row["month"],
            -row["v"],
            "到期清零",
            "expire:" + row["month"] + ":" + str(row["staff_id"]),
        )


def book(s, items):
    must(s.active and not s.archived, "当前已停餐")
    must(0 < len(items) <= 62, "请选择餐次")
    changes = []
    skipped = []
    for it in items:
        d = Day.objects.get(date=it["date"])
        t = int(it["slot"])
        v = str(it["choice"])
        must(t in (0, 1), "无效餐次")
        tag = str(d.date) + slotname(t)
        if d.cutoff <= now() or d.frozen or d.state != "开放":
            skipped.append(tag + " 已锁定或未开放")
            continue
        a = Meal.objects.filter(staff=s, day=d, slot=t).first()
        if (
            d.rev != it["rev"]
            or (a.version if a else 0) != it["version"]
            or (served(v) and not lookup(d, t, v))
        ):
            skipped.append(tag + " 菜单或订单有变化")
            continue
        if it.get("fill") and a and a.choice:
            continue
        cost = price(d.date)[t]
        must(it.get("cost") == cost, "价格已更新，请刷新后重新核对")
        old = a.choice if a else ""
        if old == v:
            continue
        snap = {
            "name": s.name,
            "dept": s.dept,
            "company": s.company,
            "set": lookup(d, t, v),
            "prices": cost,
            "route": directions(Config.objects.get(), s.dept, t, lookup(d, t, v)),
        }
        pay = cost if served(v) or v == "credit" else [0, 0]
        Meal.objects.update_or_create(
            staff=s,
            day=d,
            slot=t,
            defaults=dict(
                choice=v,
                personal=pay[0],
                subsidy=pay[1],
                snapshot=snap,
                version=it["version"] + 1,
            ),
        )
        changes.append([tag, old, v])
    return dict(
        message=f"已更新 {len(changes)} 餐 " + "；".join(skipped), changes=changes
    )


def menus(payload):
    c = Config.objects.get()
    changes = []
    for data in payload:
        dt = date.fromisoformat(data["date"])
        d = Day.objects.filter(date=dt).first()
        must((d.rev if d else 0) == data["rev"], "其他管理员已修改，请刷新")
        due = d.cutoff if d else cutoff(dt, c)
        must(due > now() and not (d and d.frozen), "已截单，不可修改")
        state = data["state"]
        must(state in ["开放", "休息", "未发布"], "状态无效")
        sets = data["menu"]
        must(isinstance(sets, list) and len(sets) == 2, "需早午两餐")
        for items in sets:
            must(
                1 <= len(items) <= 30 and len({x["id"] for x in items}) == len(items),
                "套餐重复或数量不符",
            )
            for x in items:
                must(re.fullmatch("[1-9][0-9]{0,5}", x["id"]), "套餐代码无效")
                x["text"] = clean(x["text"], 240)
                must(x["drink"] in ("", "牛奶", "美式咖啡", "咖啡"), "饮品无效")
                # Also handle free text such as 牛奶、鸡蛋 when no selector was used.
                parts = re.split("[、,，+·\\n]+", x["text"])
                matches = [
                    p.strip()
                    for p in parts
                    if p.strip() in ["牛奶", "美式咖啡", "咖啡"]
                ]
                if matches:
                    must(
                        len(set(matches)) == 1
                        and (not x["drink"] or matches[0] == x["drink"]),
                        "请用饮品栏指定一种牛奶或咖啡",
                    )
                    x["drink"] = matches[0]
                    x["text"] = "、".join(
                        p.strip()
                        for p in parts
                        if p.strip() and p.strip() != x["drink"]
                    )
                    must(x["text"], "请填写餐品内容，饮品在右侧选择")
                must(
                    not x.get("image") or re.fullmatch("[a-f0-9]{64}.jpg", x["image"]),
                    "图片无效",
                )
        old = d.menu if d else None
        d, _ = Day.objects.update_or_create(
            date=dt,
            defaults=dict(menu=sets, cutoff=due, state=state, rev=data["rev"] + 1),
        )
        for g in Guest.objects.filter(day=d):
            item = lookup(d, g.slot, g.code)
            must(state == "开放" and item, "已有客餐，请保留该套餐")
            site = ""
            if item["drink"]:
                site = g.drink_site or data.get("guestSites", {}).get(str(g.pk), "")
                must(site in (c.cafe, c.tea), f"请指定客餐 #{g.pk} 的饮品领取点")
            if site != g.drink_site:
                g.drink_site = site
                g.save(update_fields=["drink_site"])
        for a in (
            Meal.objects.select_related("staff")
            .filter(day=d)
            .exclude(choice__in=["", "no"])
        ):
            item = lookup(d, a.slot, a.choice)
            if state != "开放" or (served(a.choice) and not item):
                msg = "已取消，请在截单前重新选择"
                a.choice = ""
                a.personal = a.subsidy = 0
                a.snapshot["route"] = []
            elif served(a.choice) and a.snapshot["set"] != item:
                msg = "菜品调整，已保留原订单"
                a.snapshot["set"] = item
                a.snapshot["route"] = directions(c, a.staff.dept, a.slot, item)
            else:
                continue
            a.version += 1
            a.save()
            tell(a.staff, str(dt) + slotname(a.slot) + msg)
        changes.append([str(dt), old, sets, state])
    return dict(message="已保存菜单", changes=changes)


def checkout(s, data):
    from django.db import connection

    if connection.vendor == "postgresql" and connection.in_atomic_block:
        Config.objects.select_for_update().get()
    mo = month(now())
    balance = total(s, mo)
    lines = []
    amt = 0
    must(data["cart"] and len(data["cart"]) <= 100, "购物车为空或商品过多")
    for k, n in sorted(data["cart"].items()):
        p = Product.objects.get(pk=int(k))
        n = int(n)
        must(
            p.active and 0 < n <= 999 and (p.stock is None or p.stock >= n),
            "商品已下架或库存不足",
        )
        lines.append(dict(id=p.pk, name=p.name, n=n, price=p.price, note=p.pickup))
        amt += p.price * n
        if p.stock is not None:
            p.stock -= n
            p.save()
    used = min(balance, amt)
    must(data["total"] == amt and data["used"] == used, "价格或余额已变，请重新核对")
    o = Purchase.objects.create(
        staff=s,
        dept=s.dept,
        month=mo,
        lines=lines,
        total=amt,
        used=used,
        extra=amt - used,
        status="待确认收款" if used < amt else "待通知",
        at=now(),
    )
    if used:
        flow(s, mo, -used, "商品兑换", "spend:" + str(o.pk), "订单 #" + str(o.pk))
    return dict(message=f"订单 #{o.pk} 已提交", order=o.pk)


def process(data):
    op = data["op"]
    for i in data["ids"]:
        o = Purchase.objects.get(pk=i)
        if op == "收款":
            must(o.status == "待确认收款", "请刷新状态")
            o.paid = True
            o.status = "待通知"
        elif op == "通知":
            must(o.status == "待通知", "仅限待通知订单")
            o.note = clean(data["note"], 300)
            o.status = "已通知"
            tell(o.staff, f"订单 #{i} 请取货：" + o.note)
        elif op == "取货":
            must(o.status == "已通知", "请先通知")
            o.status = "已取货"
        elif op == "取消":
            must(o.status not in ("已取货", "已取消"), "不可取消")
            must(not o.paid or data.get("refunded"), "请先核实线下退款")
            o.note = clean(data["note"], 300)
            o.refund = o.extra if data.get("refunded") else 0
            o.status = "已取消"
            for x in o.lines:
                Product.objects.filter(pk=x["id"], stock__isnull=False).update(
                    stock=m.F("stock") + x["n"]
                )
            if o.used:
                flow(
                    o.staff,
                    o.month,
                    o.used if month(now()) == o.month else 0,
                    "取消返还" if month(now()) == o.month else "取消已过期",
                    "refund:" + str(i),
                    "订单 #" + str(i),
                )
            tell(o.staff, f"订单 #{i} 已取消：" + o.note)
        else:
            raise ValueError("状态无效")
        o.save()
    return {"message": "订单状态已更新"}
