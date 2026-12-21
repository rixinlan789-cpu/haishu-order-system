from django.test import TransactionTestCase, Client
from unittest.mock import patch
from django.db import connections, transaction
from django.contrib.auth.hashers import make_password
from concurrent.futures import ThreadPoolExecutor
from .urls import *
from .domain import *
import json, io


class Business(TransactionTestCase):
    def setUp(self):
        self.stamp = datetime(2026, 3, 30, 17, 29, 59, tzinfo=TZ)
        for module in ["domain", "urls"]:
            p = patch("core." + module + ".now", side_effect=lambda: self.stamp)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = Config.objects.create()
        Price.objects.create(since=date(2000, 1, 1), cents=[[100, 400], [400, 600]])
        self.s = staff_save(
            dict(name="甲", dept="海树团队", phone="13900001234 13900005678")
        )
        self.d = self.day(31)

    def day(self, n):
        dt = date(2026, 3, 1) + timedelta(days=n - 1)
        return Day.objects.create(
            date=dt, state="开放", cutoff=cutoff(dt, self.cfg), menu=default_menu()
        )

    def choose(self, day, t, v, version=0):
        return book(
            self.s,
            [
                dict(
                    date=day.date.isoformat(),
                    slot=t,
                    choice=v,
                    cost=price(day.date)[t],
                    version=version,
                    rev=day.rev,
                )
            ],
        )

    def test_cutoff(self):
        self.choose(self.d, 0, "1")
        self.choose(self.d, 1, "credit")
        self.assertEqual(total(self.s, "2026-03"), 0)
        self.stamp += timedelta(seconds=1)
        self.assertFalse(self.choose(self.d, 0, "no", 1)["changes"])
        tick()
        tick()
        self.assertEqual(total(self.s, "2026-03"), 1000)
        self.assertEqual(kitchen(self.d)["rows"][0][2], 1)
        self.assertEqual(totals(snapshot("2026-03"))["all"], 1500)

    def test_month_and_stop(self):
        a = self.day(32)
        f = self.day(33)
        self.choose(a, 1, "credit")
        self.choose(f, 0, "1")
        self.stamp = datetime(2026, 3, 31, 17, 30, tzinfo=TZ)
        tick()
        self.assertFalse(Entry.objects.exists())
        staff_save(dict(id=self.s.pk, name="甲", dept="海树团队", active=False))
        self.assertEqual(Meal.objects.get(day=f).choice, "")
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        tick()
        self.assertEqual(total(self.s, "2026-04"), 1000)
        self.stamp = datetime(2026, 5, 1, tzinfo=TZ)
        tick()
        tick()
        self.assertEqual(total(self.s, "2026-04"), 0)
        self.assertEqual(totals(snapshot("2026-04"))["all"], 1000)

    def test_mixed_checkout(self):
        p = Product.objects.create(name="米", stock=1, price=5000)
        flow(self.s, "2026-03", 3500, "纠错", "init")
        with transaction.atomic():
            checkout(self.s, {"cart": {str(p.pk): 1}, "total": 5000, "used": 3500})
        o = Purchase.objects.get()
        self.assertEqual(o.extra, 1500)
        process(dict(ids=[o.id], op="收款"))
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        process(dict(ids=[o.id], op="取消", note="取消", refunded=True))
        self.assertEqual(total(self.s, "2026-04"), 0)
        p.refresh_from_db()
        self.assertEqual(p.stock, 1)
        with self.assertRaises(ValueError):
            process(dict(ids=[o.id], op="取消", note="再次取消"))

    def test_rollback(self):
        p = Product.objects.create(name="米", stock=2, price=500)
        with self.assertRaises(ValueError), transaction.atomic():
            checkout(self.s, dict(cart={str(p.pk): 1}, total=1, used=0))
        p.refresh_from_db()
        self.assertEqual(p.stock, 2)

    def test_contend(self):
        p = Product.objects.create(name="米", stock=1, price=500)
        flow(self.s, "2026-03", 500, "纠错", "init")

        def compete(_):
            try:
                with transaction.atomic():
                    checkout(self.s, dict(cart={str(p.pk): 1}, total=500, used=500))
                return True
            except ValueError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(compete, range(2))), 1)
        self.assertEqual(total(self.s, "2026-03"), 0)

    def test_settlement(self):
        self.choose(self.d, 0, "1")
        self.choose(self.d, 1, "credit")
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        settle(self.s, dict(month="2026-03", version=0))
        a = Closing.objects.get()
        self.assertEqual(totals(a.data)["personal"], 500)
        settle(
            self.s,
            dict(
                month="2026-03",
                version=1,
                staff=self.s.pk,
                company=FIRMS[0],
                reason="测试归属",
            ),
        )
        b = Closing.objects.get(version=2)
        self.assertEqual(totals(b.data)["companies"][FIRMS[0]], 1000)
        self.assertEqual(totals(a.data)["companies"][FIRMS[1]], 1000)
        w = xl.load_workbook(io.BytesIO(b.archive))
        self.assertEqual(len(w.sheetnames), 13)
        self.assertEqual(w["核对"]["B5"].value, 0)

    def test_import(self):
        w = xl.Workbook()
        s = w.active
        s.append(["部门", "姓名", "手机"])
        s.append(["综合", "甲一", "13000000001\n13000000002"])
        s.append([None, "乙", "13000000003"])
        s.merge_cells("A2:A3")
        from django.core.files.uploadedfile import SimpleUploadedFile

        r = parse_directory(SimpleUploadedFile("test.xlsx", blob(w)), -1)
        self.assertEqual(r["rows"][1]["dept"], "综合")
        self.assertFalse(r["rows"][0]["error"])

    def test_roles(self):
        c = Client()
        self.assertEqual(c.get("/api/state").status_code, 401)

        def post(act, **kw):
            return c.post(
                "/api/" + act, json.dumps(kw), content_type="application/json"
            )

        self.assertEqual(
            post("login", role="staff", name="甲", password="5678").status_code, 200
        )
        self.assertEqual(post("staff", token="x").status_code, 400)
        data = c.get("/api/state?week=2026-03-30").json()
        self.assertNotIn("roster", data)
        self.assertNotIn("requests", data)
        staff_save(dict(id=self.s.pk, name="甲", dept="综合办", active=False))
        self.s.refresh_from_db()
        self.assertEqual(
            post("login", role="staff", name="甲", password="1234").status_code, 200
        )
        with self.assertRaises(ValueError):
            self.choose(self.d, 0, "1")

    def test_menus(self):
        self.choose(self.d, 0, "1")
        self.choose(self.d, 1, "credit")
        items = default_menu()
        items[0].pop(0)
        menus([dict(date=str(self.d.date), rev=1, menu=items, state="开放")])
        self.assertEqual(Meal.objects.get(slot=0).choice, "")
        self.assertEqual(Meal.objects.get(slot=1).choice, "credit")
        self.assertEqual(Notice.objects.count(), 1)

    def test_guest(self):
        b = dict(
            date=str(self.d.date),
            slot=1,
            code="1",
            qty=2,
            price=10,
            host="综合办",
            reason="客户",
            company="第三公司",
        )
        guest(b)
        self.stamp += timedelta(seconds=2)
        tick()
        guest(b)
        self.assertEqual(totals(snapshot("2026-03"))["all"], 2000)
        action(
            None,
            Admin(name="admin", roles=["office"]),
            "resolve",
            dict(id=Guest.objects.last().pk, yes=True),
        )
        self.assertEqual(totals(snapshot("2026-03"))["all"], 4000)
        self.d.refresh_from_db()
        self.assertEqual(self.d.frozen["rows"][-1][3], 2)

    def test_routes(self):
        a = self.s
        b = staff_save(
            dict(name="乙", dept="综合办", phone="13900002001", payer=FIRMS[1])
        )
        a.payer = FIRMS[0]
        a.save()
        self.choose(self.d, 0, "2")
        self.s = b
        self.choose(self.d, 0, "2")
        self.assertEqual(
            Meal.objects.get(staff=a).snapshot["route"],
            [["公司饭堂", "海盐香肠蒜香面包、鸡蛋"], ["钦禧茶馆", "美式咖啡"]],
        )
        self.assertEqual(
            Meal.objects.get(staff=b).snapshot["route"],
            [["开投大厦海树咖啡", "美式咖啡及整份早餐"]],
        )
        self.assertEqual(kitchen(self.d)["rows"][1][2], 2)
        self.assertEqual(len(kitchen(self.d)["distribution"]), 3)
        self.assertEqual(totals(snapshot("2026-03"))["all"], 1000)
        self.assertEqual(
            directions(self.cfg, "海树团队", 0, self.d.menu[0][2]),
            [["公司饭堂", "整份早餐"]],
        )
        self.assertEqual(
            directions(self.cfg, "综合办", 0, self.d.menu[0][2]),
            [["公司饭堂", "整份早餐"]],
        )
        self.assertEqual(
            directions(self.cfg, "海树团队", 0, self.d.menu[0][0])[1][1], "牛奶"
        )
        self.stamp += timedelta(seconds=1)
        tick()
        self.cfg.tea = "临时茶水间"
        self.cfg.save()
        sync_pending(self.cfg)
        self.assertEqual(Meal.objects.get(staff=a).snapshot["route"][1][0], "钦禧茶馆")

    def test_request_to_meal(self):
        data = dict(
            org="集团",
            dept="业务部",
            agent="经办",
            contact="0000",
            applied="2026-03-30",
            visit="2026-03-31",
            category="商务",
            stay="否",
            which="午餐",
            diners=10,
            cause="业务来访",
            venue="饭堂",
            visitors=[["甲", "男", "示例", "主管"]] * 9,
        )
        rid = apply(data)["id"]
        r = Reception.objects.get(pk=rid)
        w = xl.load_workbook(io.BytesIO(approval(r)))
        self.assertEqual(len(w.worksheets), 2)
        self.assertEqual(w.worksheets[1]["B9"].value, "甲")
        g = dict(
            request=rid,
            date=data["visit"],
            slot=1,
            code="1",
            qty=10,
            price=10,
            host="业务部",
            reason="来访",
            company="集团",
        )
        with self.assertRaises(Reception.DoesNotExist):
            guest(g)
        r.status = "已获批"
        r.save()
        guest(g)
        with self.assertRaises(Reception.DoesNotExist):
            guest(g)
        self.assertEqual(totals(snapshot("2026-03"))["companies"]["集团"], 10000)

    def test_beverages_by_site(self):
        self.d.menu[0].append(dict(id="9", text="白粥", drink="咖啡", image=""))
        self.d.save()
        self.choose(self.d, 0, "9")
        self.choose(self.d, 1, "credit")
        self.s = staff_save(
            dict(name="乙", dept="综合办", payer=FIRMS[1], phone="13900003001")
        )
        self.choose(self.d, 0, "1")
        self.assertEqual(
            beverage_report(self.d, self.cfg)["sites"],
            [
                dict(
                    site="开投大厦海树咖啡",
                    coffee=0,
                    milk=1,
                    extraCoffee=0,
                    extraMilk=0,
                ),
                dict(site="钦禧茶馆", coffee=1, milk=0, extraCoffee=0, extraMilk=0),
            ],
        )
        self.stamp += timedelta(seconds=1)
        tick()
        g = dict(
            date=str(self.d.date),
            slot=0,
            code="2",
            qty=3,
            price=5,
            host="接待",
            reason="业务",
            company="集团",
            drink_site="开投大厦海树咖啡",
        )
        guest(g)
        self.assertEqual(beverage_report(self.d, self.cfg)["sites"][0]["coffee"], 0)
        action(
            None,
            Admin(name="A", roles=["office"]),
            "resolve",
            dict(id=Guest.objects.last().pk, yes=True),
        )
        data = snapshot("2026-03")
        self.assertEqual(data["beverages"][0][2:], [3, 1, 4, 3, 0])
        self.assertEqual(
            xl.load_workbook(io.BytesIO(report(data, 0, "测试", "预览")))[
                "饮品分点统计"
            ]["E6"].value,
            5,
        )
        self.assertEqual(sum(x[2] for x in kitchen(self.d)["rows"]), 2)

    def test_same_month_refund_and_duplicate(self):
        flow(self.s, "2026-03", 600, "纠错", "init")
        p = Product.objects.create(name="牛奶", stock=1, price=500)
        c = Client()

        def post(k, b):
            return c.post("/api/" + k, json.dumps(b), content_type="application/json")

        post("login", dict(role="staff", name="甲", password="1234"))
        for _ in range(2):
            self.assertEqual(
                post(
                    "buy",
                    dict(cart={str(p.pk): 1}, total=500, used=500, token="repeat"),
                ).status_code,
                200,
            )
        self.assertEqual(Purchase.objects.count(), 1)
        process(dict(ids=[Purchase.objects.get().pk], op="取消", note="测试退款"))
        self.assertEqual(total(self.s, "2026-03"), 600)

    def admin_client(self):
        cache.clear()
        c = Client()
        data = dict(role="admin", name="审核员", password="test-only-8888")
        Admin.objects.get_or_create(
            name=data["name"],
            defaults={"password": make_password(data["password"]), "roles": ["root"]},
        )
        self.assertEqual(self.send(c, "login", **data).status_code, 200)
        return c

    def send(self, c, key, **kw):
        kw.setdefault("token", secrets.token_hex(12))
        kw.setdefault("revision", Config.objects.get().revision)
        return c.post("/api/" + key, json.dumps(kw), content_type="application/json")

    def guest_data(self, code="1"):
        return dict(
            date=str(self.d.date),
            slot=0,
            code=code,
            qty=3,
            price="5.25",
            host="行政",
            reason="客户",
            company="集团",
            drink_site=self.cfg.tea,
        )

    def test_guest_site_change(self):
        guest(self.guest_data())
        self.choose(self.d, 0, "1")
        c = self.admin_client()
        settings_data = dict(
            cutoff="17:30",
            weekend=False,
            qr="",
            cafe="甲店",
            tea="乙店",
            dining="饭堂",
            payment="扫码",
        )
        self.assertEqual(self.send(c, "config", **settings_data).status_code, 200)
        self.cfg.refresh_from_db()
        self.assertEqual(Guest.objects.get().drink_site, "乙店")
        self.assertEqual(
            [r["milk"] for r in beverage_report(self.d, self.cfg)["sites"]], [0, 4]
        )
        self.stamp += timedelta(seconds=1)
        tick()
        self.assertEqual(
            self.send(c, "config", **(settings_data | dict(tea="丙店"))).status_code,
            200,
        )
        self.d.refresh_from_db()
        self.cfg.refresh_from_db()
        self.assertEqual(beverage_report(self.d, self.cfg)["sites"][1]["site"], "乙店")

    def test_guest_no_unassigned_drinks(self):
        guest(self.guest_data("3"))
        menu = default_menu()
        menu[0][2]["drink"] = "牛奶"
        data = dict(date=str(self.d.date), rev=1, state="开放", menu=menu)
        with self.assertRaises(ValueError), transaction.atomic():
            menus([data])
        self.assertEqual(Day.objects.get().rev, 1)
        data["guestSites"] = {str(Guest.objects.get().pk): self.cfg.cafe}
        menus([data])
        self.assertEqual(
            beverage_report(Day.objects.get(), self.cfg)["sites"][0]["milk"], 3
        )

    def test_menu_change_preserves_and_notifies(self):
        self.choose(self.d, 0, "1")
        menu = default_menu()
        menu[0][0].update(text="咖啡、粥、鸡蛋", drink="")
        menus([dict(date=str(self.d.date), rev=1, state="开放", menu=menu)])
        a = Meal.objects.get()
        self.assertEqual(
            (a.choice, a.version, a.snapshot["set"]["drink"]), ("1", 2, "咖啡")
        )
        self.assertEqual(a.snapshot["route"][-1], [self.cfg.tea, "咖啡"])
        self.assertTrue(
            Notice.objects.filter(staff=self.s, message__contains="保留").exists()
        )
        self.assertFalse(self.choose(self.d, 0, "3", 1)["changes"])

    def test_batch_skip_and_protect(self):
        self.choose(self.d, 0, "no")
        self.choose(self.d, 1, "1")
        f = self.day(32)

        def item(day, t, code, version):
            return dict(
                date=str(day.date),
                slot=t,
                choice=code,
                rev=1,
                version=version,
                cost=price(day.date)[t],
                fill=True,
            )

        r = book(
            self.s,
            [
                item(self.d, 0, "2", 1),
                item(self.d, 1, "credit", 1),
                item(f, 0, "99", 0),
                item(f, 1, "1", 0),
            ],
        )
        self.assertEqual(len(r["changes"]), 1)
        self.assertEqual(
            list(Meal.objects.order_by("id").values_list("choice", flat=True)),
            ["no", "1", "1"],
        )
        self.assertEqual(totals(snapshot("2026-03"))["all"], 1000)

    def test_unpublished_rest_and_close(self):
        self.choose(self.d, 0, "credit")
        for rev, state in enumerate(["未发布", "休息"], 1):
            menus(
                [dict(date=str(self.d.date), rev=rev, state=state, menu=default_menu())]
            )
            self.d.refresh_from_db()
            self.assertFalse(self.choose(self.d, 1, "1")["changes"])
        self.stamp += timedelta(seconds=1)
        tick()
        self.assertFalse(Entry.objects.exists())
        self.assertEqual(totals(snapshot("2026-03"))["all"], 0)
        with self.assertRaises(ValueError):
            menus(
                [dict(date=str(self.d.date), rev=3, state="开放", menu=default_menu())]
            )

    def test_admin_stale_and_rollback(self):
        c = self.admin_client()
        day = dict(date=str(self.d.date), rev=1, state="开放", menu=default_menu())
        bad = dict(day, date="2026-04-01", rev=7)
        self.assertEqual(self.send(c, "saveMenu", days=[day, bad]).status_code, 400)
        self.assertEqual(Day.objects.get().rev, 1)
        self.assertEqual(self.send(c, "saveMenu", days=[day]).status_code, 200)
        self.assertEqual(
            self.send(c, "saveMenu", days=[day | dict(rev=2)], revision=0).status_code,
            400,
        )
        self.assertEqual(Day.objects.get().rev, 2)
        self.assertEqual(Audit.objects.count(), 1)
        self.assertEqual(
            c.get("/api/audit?id=" + str(Audit.objects.get().pk)).status_code, 200
        )

    def test_full_credit_31_days(self):
        self.stamp = datetime(2026, 2, 25, tzinfo=TZ)
        for n in range(1, 32):
            day = self.day(n) if n != 31 else self.d
            for t in range(2):
                self.choose(day, t, "credit")
        self.stamp = datetime(2026, 3, 31, 20, tzinfo=TZ)
        tick()
        tick()
        self.assertEqual(total(self.s, "2026-03"), 46500)
        self.assertEqual(Entry.objects.count(), 62)
        self.assertEqual(sum(x[2] for x in kitchen(self.d)["rows"]), 0)
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        self.assertEqual(total(self.s, "2026-03"), 0)
        self.assertEqual(totals(snapshot("2026-03"))["all"], 46500)

    def test_pending_blocks_settlement_and_refusal(self):
        self.stamp += timedelta(seconds=1)
        tick()
        guest(self.guest_data())
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        close = dict(month="2026-03", version=0)
        with self.assertRaises(ValueError):
            settle(self.s, close)
        action(
            None,
            Admin(name="A", roles=["office"]),
            "resolve",
            dict(id=Guest.objects.get().pk, yes=False),
        )
        settle(self.s, close)
        self.assertEqual(totals(Closing.objects.get().data)["all"], 0)
        with self.assertRaises(ValueError):
            settle(self.s, close)

    def test_pending_purchase_rollover(self):
        p = Product.objects.create(name="大米", price=600, stock=2)
        flow(self.s, "2026-03", 900, "纠错", "test")
        checkout(self.s, dict(cart={str(p.pk): 1}, total=600, used=600))
        o = Purchase.objects.get()
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        self.assertEqual(Entry.objects.get(kind="到期清零").value, -300)
        self.assertEqual(Purchase.objects.get().status, "待通知")
        process(dict(ids=[o.pk], op="通知", note="楼下"))
        process(dict(ids=[o.pk], op="取货"))
        with self.assertRaises(ValueError):
            process(dict(ids=[o.pk], op="取消", note="已取货"))
        self.assertEqual(Product.objects.get().stock, 1)

    def test_staff_isolation_and_logout(self):
        other = staff_save(dict(name="乙", dept="综合办", phone="13900004001"))
        self.choose(self.d, 0, "1")
        tell(other, "仅乙")
        cache.clear()
        c = Client()
        self.assertEqual(
            self.send(c, "login", role="staff", name="乙", password="4001").status_code,
            200,
        )
        state = c.get("/api/state?week=2026-03-30").json()
        self.assertFalse(any(d["orders"] for d in state["days"]))
        self.assertNotIn("guests", state["days"][0])
        self.assertEqual(self.send(c, "read").status_code, 200)
        self.assertTrue(Notice.objects.get().seen)
        for k in ["report", "audit", "entries", "approval"]:
            self.assertEqual(c.get("/api/" + k).status_code, 400)
        self.send(c, "logout")
        self.assertEqual(c.get("/api/state").status_code, 401)

    def test_admin_password_invalidates_sessions(self):
        c = self.admin_client()
        old = self.admin_client()
        self.assertEqual(
            self.send(
                c, "password", old="test-only-8888", password="test-only-9999"
            ).status_code,
            200,
        )
        self.assertEqual(old.get("/api/state").status_code, 401)
        self.assertNotIn("test-only", str(Audit.objects.get().detail))

    def test_directory_preview_commit(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        c = self.admin_client()
        w = xl.Workbook()
        for row in [
            ["部门", "姓名", "手机号", "备注"],
            ["综合办", "乙", "13900002001", "抽调集团公司"],
            ["综合办", "乙", "13900002001", ""],
            ["", "丙", "13900002002", ""],
        ]:
            w.active.append(row)
        r = c.post(
            "/api/preview", {"file": SimpleUploadedFile("list.xlsx", blob(w))}
        ).json()
        self.assertNotIn("phone", r["rows"][0])
        self.assertTrue(r["rows"][1]["error"])
        self.assertEqual(
            self.send(c, "import", batch=r["batch"], fix={"4": "综合办"}).status_code,
            200,
        )
        self.assertFalse(Staff.objects.get(name="乙").active)
        self.assertEqual(Staff.objects.count(), 3)
        self.assertEqual(self.send(c, "import", batch=r["batch"]).status_code, 400)

    def test_admin_api_finance_and_download(self):
        c = self.admin_client()
        self.assertTrue(c.get("/api/boot").json()["signed"])
        self.assertEqual(c.get("/api/search?q=甲").json()["names"][0]["name"], "甲")
        self.assertEqual(
            self.send(
                c, "staff", name="乙", dept="财务", phone="13900002001"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.send(
                c, "price", since="2026-04-01", values=["1.5", 4, 4, 6]
            ).status_code,
            200,
        )
        self.assertEqual(price(date(2026, 4, 1))[0], [150, 400])
        self.assertEqual(
            self.send(
                c, "adjust", id=self.s.pk, value=2, minus=False, note="补账"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.send(
                c, "adjust", id=self.s.pk, value=3, minus=True, note="冲账"
            ).status_code,
            400,
        )
        self.assertEqual(
            c.get(f"/api/entries?id={self.s.pk}").json()["rows"][0]["value"], 200
        )
        entry = dict(
            date=str(self.d.date), slot=0, choice="2", version=0, rev=1, cost=[100, 400]
        )
        self.assertEqual(
            self.send(c, "book", staff=self.s.pk, items=[entry]).status_code, 200
        )
        self.assertEqual(self.send(c, "guest", **self.guest_data()).status_code, 200)
        state = c.get("/api/state?week=2026-03-30").json()
        self.assertEqual(
            state["days"][1]["orders"][0]["snapshot"]["set"]["drink"], "美式咖啡"
        )
        self.assertEqual(state["summary"]["all"], 2075)
        self.assertEqual(state["summary"]["personal"], 100)
        self.assertEqual(state["summary"]["companies"]["集团"], 1575)
        self.assertEqual(
            self.send(c, "close", month="2026-03", version=0).status_code, 400
        )
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        self.assertEqual(
            self.send(c, "close", month="2026-03", version=0).status_code, 200
        )
        arch = Closing.objects.get()
        for path in ["?month=2026-03", f"?id={arch.pk}"]:
            b = b"".join(c.get("/api/report" + path).streaming_content)
            if "id=" in path:
                self.assertEqual(sha256(b).hexdigest(), arch.digest)
            w = xl.load_workbook(io.BytesIO(b))
            self.assertEqual(w["核对"]["B4"].value, 0)
            self.assertEqual(w["核对"]["B5"].value, 0)
            self.assertEqual(w["行政收缴"]["H4"].value, 1)
            self.assertEqual(w["实业应收汇总"]["B8"].value, 20.75)

    def test_product_staff_api_and_rollback(self):
        c = self.admin_client()
        product = dict(
            name="茶",
            category="饮品",
            price=5,
            stock=2,
            pickup="前台",
            description="茶",
            active=True,
            image="",
        )
        self.assertEqual(self.send(c, "product", **product).status_code, 200)
        p = Product.objects.get()
        s = Client()
        self.send(s, "login", role="staff", name="甲", password="1234")
        self.assertEqual(self.send(s, "pref", choices=["2", "no"]).status_code, 200)
        entry = dict(
            date=str(self.d.date), slot=0, choice="2", version=0, rev=1, cost=[100, 400]
        )
        self.assertEqual(self.send(s, "book", items=[entry]).status_code, 200)
        self.assertEqual(
            s.get("/api/state?week=2026-03-30").json()["pref"], ["2", "no"]
        )
        self.assertEqual(
            self.send(s, "buy", cart={str(p.pk): 1}, total=500, used=0).status_code, 200
        )
        order = Purchase.objects.get()
        self.assertEqual(
            self.send(c, "order", ids=[order.pk], op="通知", note="来取货").status_code,
            400,
        )
        self.assertEqual(
            self.send(c, "order", ids=[order.pk], op="收款").status_code, 200
        )
        self.assertEqual(
            self.send(c, "order", ids=[order.pk], op="取消", note="退货").status_code,
            400,
        )
        self.assertEqual(
            self.send(
                c, "order", ids=[order.pk], op="取消", note="退款", refunded=True
            ).status_code,
            200,
        )
        self.assertEqual(Purchase.objects.get().refund, 500)
        self.assertEqual(Product.objects.get().stock, 2)
        self.send(c, "product", id=p.pk, **(product | dict(active=False)))
        self.assertEqual(
            self.send(s, "buy", cart={str(p.pk): 1}, total=500, used=0).status_code, 400
        )

    def test_public_request_late_guest(self):
        c = self.admin_client()
        data = dict(
            org="上级公司",
            dept="行政",
            agent="测试",
            contact="0000",
            applied="2026-03-30",
            visit="2026-03-31",
            category="商务",
            stay="是",
            hotel="宾馆",
            which="早餐",
            diners=3,
            cause="交流",
            venue="餐厅",
            visitors=[["来宾", "男", "公司", "主管"]],
        )
        r = self.send(Client(), "request", **data).json()
        self.assertEqual(c.get("/api/approval?id=" + str(r["id"])).status_code, 200)
        self.assertEqual(
            self.send(
                c, "approve", id=r["id"], yes=True, note="纸质审批通过"
            ).status_code,
            200,
        )
        self.stamp += timedelta(seconds=1)
        self.assertEqual(
            self.send(c, "guest", request=r["id"], **self.guest_data()).status_code, 200
        )
        self.assertEqual(Guest.objects.get().status, "待确认")
        self.assertEqual(
            self.send(c, "resolve", id=Guest.objects.get().pk, yes=True).status_code,
            200,
        )
        self.assertEqual(Reception.objects.get().status, "已转客餐")
        self.assertEqual(totals(snapshot("2026-03"))["all"], 1575)

    def test_image_and_home(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from tempfile import TemporaryDirectory
        from pathlib import Path

        c = self.admin_client()
        self.assertEqual(c.get("/").status_code, 200)
        buf = io.BytesIO()
        Image.new("RGB", (1500, 750)).save(buf, "PNG")
        with (
            TemporaryDirectory(dir=settings.DATA) as folder,
            patch("core.urls.MEDIA", Path(folder)),
        ):
            key = c.post(
                "/api/image", {"file": SimpleUploadedFile("test.png", buf.getvalue())}
            ).json()["image"]
            self.assertEqual(Client().get("/photos/" + key).status_code, 403)
            f = c.get("/photos/" + key)
            self.assertEqual(
                Image.open(io.BytesIO(b"".join(f.streaming_content))).size, (1400, 700)
            )

    def test_invalid_and_legacy(self):
        for val in ["bad", -1, 0.009]:
            with self.assertRaises(ValueError):
                amount(val)
        with self.assertRaises(ValueError):
            staff_save(dict(name="甲", dept="办公室", phone="13912341234"))
        self.choose(self.d, 0, "2")
        self.assertFalse(self.choose(self.d, 0, "2", 1)["changes"])
        m = Meal.objects.get()
        del m.snapshot["route"]
        m.save()
        self.stamp += timedelta(seconds=1)
        tick()
        self.assertEqual(Meal.objects.get().snapshot["route"][-1][0], "钦禧茶馆")
        with self.assertRaises(ValueError):
            process(
                dict(
                    ids=[
                        Purchase.objects.create(
                            staff=self.s,
                            month="2026-03",
                            lines=[],
                            total=500,
                            used=0,
                            extra=500,
                            status="待确认收款",
                            at=self.stamp,
                        ).pk
                    ],
                    op="无效",
                )
            )

    def test_xls_46_synthetic(self):
        import xlwt
        from django.core.files.uploadedfile import SimpleUploadedFile

        w = xlwt.Workbook()
        w.add_sheet("历史").visibility = 1
        tab = w.add_sheet("人员")
        for i, h in enumerate(["部门", "姓名", "手机", "备注"]):
            tab.write(0, i, h)
        tab.write_merge(1, 46, 0, 0, "综合办")
        for i in range(1, 47):
            tab.write(i, 1, "模拟" + str(i))
            tab.write(i, 2, 13910000000 + i)
            if i < 3:
                tab.write(i, 3, "抽调集团公司")
        b = io.BytesIO()
        w.save(b)

        def preview():
            return parse_directory(SimpleUploadedFile("list.xls", b.getvalue()), -1)

        r = preview()
        self.assertEqual(r["index"], 1)
        self.assertEqual(len(r["rows"]), 46)
        for item in r["rows"]:
            self.assertFalse(item["error"])
            staff_save(item)
        self.assertEqual(
            Staff.objects.exclude(pk=self.s.pk).filter(active=True).count(), 44
        )
        self.assertTrue(all(x["mode"] == "已存在，跳过" for x in preview()["rows"]))

    def test_finance_acceptance_418(self):
        people = [self.s] + [
            staff_save(
                dict(name="职工" + str(i), dept="海树团队", phone=str(13910000000 + i))
            )
            for i in range(1, 16)
        ]
        days = [self.day(i) for i in range(1, 21)]
        rows = []
        for t, n in enumerate([179, 239]):
            for j in range(n):
                s = people[j // 20]
                rows.append(
                    Meal(
                        staff=s,
                        day=days[j % 20],
                        slot=t,
                        choice="1",
                        personal=[100, 400][t],
                        subsidy=[400, 600][t],
                        snapshot=dict(
                            name=s.name,
                            dept=s.dept,
                            company=s.company,
                            set=default_menu()[t][0],
                            route=[],
                        ),
                    )
                )
        Meal.objects.bulk_create(rows)
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        settle(self.s, dict(month="2026-03", version=0))
        v1 = Closing.objects.get()
        a = totals(v1.data)
        self.assertEqual(
            (a["personal"], a["companies"][FIRMS[1]], a["all"]),
            (113500, 215000, 328500),
        )
        settle(
            self.s,
            dict(
                month="2026-03",
                version=1,
                staff=self.s.pk,
                company=FIRMS[0],
                reason="归属更正",
            ),
        )
        b = totals(Closing.objects.get(version=2).data)
        self.assertEqual(b["companies"], {FIRMS[0]: 20000, FIRMS[1]: 195000})
        self.assertEqual((b["personal"], b["all"]), (113500, 328500))
        self.assertEqual(Closing.objects.get(version=1).archive, v1.archive)
        w = xl.load_workbook(io.BytesIO(v1.archive))
        self.assertEqual(w["行政收缴"]["H16"].value, 1135)
        self.assertEqual(w["核对"]["B4"].value, 0)

    def test_credit_300_spend_220(self):
        self.stamp = datetime(2026, 2, 25, tzinfo=TZ)
        for i in range(1, 21):
            d = self.day(i)
            for t in [0, 1]:
                self.choose(d, t, "credit")
        self.stamp = datetime(2026, 3, 22, tzinfo=TZ)
        tick()
        self.assertEqual(total(self.s, "2026-03"), 30000)
        p = Product.objects.create(name="商品", price=11000, stock=2)
        checkout(self.s, dict(cart={str(p.pk): 2}, total=22000, used=22000))
        self.stamp = datetime(2026, 5, 1, tzinfo=TZ)
        tick()
        tick()
        self.assertEqual(Entry.objects.get(kind="到期清零").value, -8000)
        a = totals(snapshot("2026-03"))
        self.assertEqual(
            (a["personal"], a["companies"][FIRMS[1]], a["all"]), (10000, 20000, 30000)
        )

    def test_week_partial_missing_and_rebook(self):
        self.stamp = datetime(2026, 3, 1, 12, tzinfo=TZ)
        items = []
        for i in range(2, 7):
            d = self.day(i)
            if i == 5:
                d.menu[0].pop()
                d.save()
            for t in [0, 1]:
                items.append(
                    dict(
                        date=str(d.date),
                        slot=t,
                        choice=["3", "1"][t],
                        cost=price(d.date)[t],
                        version=0,
                        rev=1,
                        fill=True,
                    )
                )
        self.assertEqual(len(book(self.s, items)["changes"]), 9)
        a = totals(snapshot("2026-03"))
        self.assertEqual((a["personal"], a["companies"][FIRMS[1]]), (2400, 4600))
        self.choose(Day.objects.get(date="2026-03-05"), 0, "1")
        self.assertEqual(totals(snapshot("2026-03"))["all"], 7500)

    def test_leap_empty_month_and_guest_split(self):
        self.assertEqual(
            cutoff(date(2028, 3, 1), self.cfg), datetime(2028, 2, 29, 17, 30, tzinfo=TZ)
        )
        w = xl.load_workbook(
            io.BytesIO(report(snapshot("2028-02"), 0, "管理员", "测试"))
        )
        self.assertEqual(w["每日备餐"]["A32"].value, "2028-02-29")
        for i, n in enumerate([3, 2]):
            guest(
                self.guest_data()
                | dict(slot=1, qty=n, price=10, company=FIRMS[i], reason="=1+1")
            )
        self.assertEqual(kitchen(self.d)["rows"][-1][-1], 5)
        snap = snapshot("2026-03")
        self.assertEqual(totals(snap)["companies"], {FIRMS[0]: 3000, FIRMS[1]: 2000})
        w = xl.load_workbook(io.BytesIO(report(snap, 0, "管理员", "测试")))
        self.assertFalse(any(c.data_type == "f" for row in w["接待客餐"] for c in row))

    def test_limits_and_csrf(self):
        cache.clear()
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(
            self.send(c, "login", role="staff", name="甲", password="1234").status_code,
            403,
        )
        c = Client()
        for _ in range(45):
            self.assertEqual(c.get("/api/search?q=甲").status_code, 200)
        self.assertEqual(c.get("/api/search?q=甲").status_code, 400)
        cache.clear()
        self.assertEqual(self.send(c, "book", items=[]).status_code, 401)
        self.assertEqual(self.send(self.admin_client(), "invalid").status_code, 400)

    def test_roles_matrix_account_revoke(self):
        c = self.admin_client()
        for role, page, denied in [
            ("office", 4, ["saveMenu", "product", "close", "adjust"]),
            ("kitchen", 1, ["book", "resolve", "account", "close"]),
            ("shop", 5, ["book", "guest", "saveMenu", "backup"]),
            ("finance", 6, ["book", "staff", "approve", "config"]),
        ]:
            name = "role" + role
            pw = "temporary12345"
            self.assertEqual(
                self.send(
                    c, "account", name=name, password=pw, roles=[role], enabled=True
                ).status_code,
                200,
            )
            other = Client()
            self.assertEqual(
                self.send(
                    other, "login", role="admin", name=name, password=pw
                ).status_code,
                200,
            )
            a = other.get("/api/state?week=2026-03-30").json()
            self.assertIn(page, a["tabs"])
            self.assertNotIn("accounts", a)
            self.assertNotIn(9, a["tabs"])
            for k in denied:
                self.assertEqual(self.send(other, k).json()["error"], "无权操作")
            self.assertEqual(
                other.get("/api/report").status_code,
                200 if role in ("office", "finance") else 400,
            )
            self.assertEqual(other.get("/api/audit?id=1").status_code, 400)
            if role == "shop":
                self.assertFalse(a["roster"])
            if role == "kitchen":
                self.assertNotIn("cost", a["days"][1])
            self.assertEqual(
                self.send(
                    c,
                    "account",
                    id=Admin.objects.get(name=name).pk,
                    password="",
                    roles=[role],
                    enabled=False,
                ).status_code,
                200,
            )
            self.assertEqual(other.get("/api/state?week=2026-03-30").status_code, 401)
        self.assertNotIn(pw, str(list(Audit.objects.values("detail"))))

    def test_staff_login_without_activation(self):
        c = self.admin_client()
        for live in [False, True]:
            with self.settings(LIVE=live, DEMO=False):
                sessions = [Client(), Client()]
                for s, pw in zip(sessions, ["1234", "5678"]):
                    self.assertFalse(s.get("/api/search?q=甲").json()["names"])
                    self.assertFalse(s.get("/api/boot").json()["device"])
                    response = self.send(
                        s, "login", name="甲", password=pw, role="staff", remember=True
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn("hs_device", response.cookies)
                    self.assertEqual(s.session.get_expiry_age(), 604800)
                    self.assertEqual(
                        s.get("/api/state?week=2026-03-30").status_code, 200
                    )
                self.assertEqual(self.send(c, "device", id=self.s.pk).status_code, 410)
                self.assertEqual(
                    self.send(c, "revokeSessions", id=self.s.pk).status_code, 200
                )
                for s in sessions:
                    self.assertEqual(s.get("/api/state").status_code, 401)
                self.assertEqual(
                    self.send(
                        Client(), "login", name="甲", password="0000", role="staff"
                    ).status_code,
                    400,
                )
                self.assertEqual(
                    self.send(
                        Client(), "login", name="甲", password="1234", role="staff"
                    ).status_code,
                    200,
                )

    def test_encrypted_archive_roundtrip(self):
        from .operations import make_backup, restore
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from cryptography.exceptions import InvalidTag
        from django.core.management import call_command

        self.choose(self.d, 0, "2")
        self.stamp = datetime(2026, 4, 1, tzinfo=TZ)
        tick()
        settle(self.s, dict(month="2026-03", version=0))
        digest = Closing.objects.get().digest
        with (
            TemporaryDirectory(dir=settings.DATA) as td,
            self.settings(DATA=Path(td), BACKUP_DIR=Path(td) / "vault"),
        ):
            image = Path(td) / "photos" / (sha256(b"sample").hexdigest() + ".jpg")
            image.parent.mkdir()
            image.write_bytes(b"sample")
            path = make_backup("demo")
            with self.assertRaises(ValueError):
                restore(path)
            raw = path.read_bytes()
            path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            with self.assertRaises(InvalidTag):
                restore(path)
            path.write_bytes(raw)
            image.unlink()
            call_command("flush", verbosity=0, interactive=False)
            restore(path)
            self.assertEqual(image.read_bytes(), b"sample")
            self.assertEqual(Closing.objects.get().digest, digest)
            self.assertEqual(Meal.objects.get().snapshot["name"], "甲")
            self.assertEqual(
                staff_save(dict(name="乙", dept="综合", phone="13900000001")).pk,
                self.s.pk + 1,
            )

    def test_ops_and_queue(self):
        from .operations import cycle
        from pathlib import Path
        from tempfile import TemporaryDirectory

        c = self.admin_client()
        with (
            TemporaryDirectory(dir=settings.DATA) as td,
            self.settings(BACKUP_DIR=Path(td)),
        ):
            self.assertEqual(self.send(c, "backup").status_code, 200)
            cycle()
            self.assertEqual(c.get("/api/health").status_code, 200)
            self.assertEqual(len(list(Path(td).glob("*.hsbak"))), 2)
            self.assertFalse(ServiceState.objects.get().queued)
            cycle()
            self.assertEqual(len(list(Path(td).glob("*.hsbak"))), 2)

    def test_shared_network_and_failures(self):
        cache.clear()
        for i in range(46):
            p = staff_save(
                dict(name=f"职工{i}", dept="综合", phone=str(13912340000 + i))
            )
            self.assertEqual(
                self.send(
                    Client(),
                    "login",
                    role="staff",
                    name=p.name,
                    password=str(i).zfill(4),
                ).status_code,
                200,
            )
        for i in range(6):
            self.assertEqual(
                self.send(
                    Client(), "login", role="staff", name="甲", password="0000"
                ).status_code,
                400,
            )
        self.assertIn(
            "失败过多",
            self.send(
                Client(), "login", role="staff", name="甲", password="1234"
            ).json()["error"],
        )
        cache.clear()
