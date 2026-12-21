from core.domain import *
from django.core.management.base import BaseCommand
from django.contrib.auth.hashers import make_password
from django.db import transaction
import os


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **kw):
        c, _ = Config.objects.get_or_create(pk=1)
        Price.objects.get_or_create(
            since=date(2000, 1, 1), defaults=dict(cents=[[100, 400], [400, 600]])
        )
        for i in ("1",) if settings.LIVE else ("1", "2"):
            name = os.environ["ADMIN" + i]
            pw = os.environ["PASS" + i]
            must(len(pw) >= 12, "初始口令不能少于 12 位")
            if settings.LIVE and Admin.objects.exists():
                break
            if settings.LIVE:
                from core.access import strong

                strong(pw)
            Admin.objects.get_or_create(
                name=name,
                defaults=dict(
                    password=make_password(pw), roles=["root" if i == "1" else "office"]
                ),
            )
        if not settings.DEMO or Staff.objects.exists():
            return
        users = []
        for i, n in enumerate(
            ["林小满", "陆宁", "周晨", "程静", "许海", "黎安", "苏晓", "唐兰"]
        ):
            users.append(
                staff_save(
                    dict(
                        name=n,
                        dept=["海树团队", "综合办", "供应链团队"][i % 3],
                        phone="13900001234 13900005678" if not i else f"1390000200{i}",
                        active=i != 7,
                    )
                )
            )
        today = now().date()
        for k in range(-45, 22):
            dt = today + timedelta(days=k)
            if dt.weekday() > 4:
                continue
            l = default_menu()
            if dt.weekday() != 2:
                for x in l[0][:2]:
                    x["text"] = [
                        "全麦馒头",
                        "布理欧修包",
                        "海盐香肠蒜香面包",
                        "香蕉牛奶燕麦馒头",
                        "南瓜椰蓉馒头",
                    ][dt.weekday()] + "、鸡蛋"
                l[1][0]["text"] = [
                    "剁椒鱼、肉片炒莲藕、时蔬",
                    "豉汁排骨、番茄炒蛋、时蔬",
                    "烧鸭、肉片炒西蓝花、时蔬",
                    "肉丸焖杂菇、腊肠炒兰豆、时蔬",
                    "牛肉炒芦笋、红烧豆腐、时蔬",
                ][dt.weekday()]
            d = Day.objects.create(date=dt, state="开放", menu=l, cutoff=cutoff(dt, c))
            for i, s in enumerate(users[:7]):
                if (not i and d.cutoff > now()) or (k > 7) or (i + k) % 9 == 2:
                    continue
                for t in [0, 1]:
                    v = (
                        "credit"
                        if (i + t + k) % 4 == 0
                        else "1"
                        if t
                        else str(1 + (i + k) % 3)
                    )
                    cost = price(dt)[t]
                    Meal.objects.create(
                        staff=s,
                        day=d,
                        slot=t,
                        choice=v,
                        personal=cost[0],
                        subsidy=cost[1],
                        snapshot=dict(
                            name=s.name,
                            dept=s.dept,
                            company=s.company,
                            set=lookup(d, t, v),
                            prices=cost,
                            route=directions(c, s.dept, t, lookup(d, t, v)),
                        ),
                    )
        for n, p, qty in [
            ("五常大米 · 5kg", 5000, 6),
            ("鲜牛奶 · 250ml", 500, 18),
            ("挂耳咖啡 · 8袋", 2800, 10),
            ("每日坚果 · 7袋", 2500, None),
        ]:
            Product.objects.create(name=n, price=p, stock=qty, category="海树商城")
        tick()
