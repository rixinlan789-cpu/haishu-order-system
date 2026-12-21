"""Concurrent login and booking with synthetic accounts in a dedicated test database."""

from pathlib import Path
import os, sys, tempfile, sqlite3, time, threading, json, secrets, io, logging
from concurrent.futures import ThreadPoolExecutor
from collections import Counter, defaultdict
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import date, datetime, timedelta

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

tmp = tempfile.TemporaryDirectory(dir=root / "private/temp", ignore_cleanup_errors=True)
work = Path(tmp.name)
os.environ.update(
    HAISHU_DATA=str(work), DJANGO_SETTINGS_MODULE="core.settings", DEMO="0"
)
os.environ.update(
    SECRET_KEY=secrets.token_urlsafe(50),
    ADMIN1="qa1",
    ADMIN2="qa2",
    PASS1=secrets.token_hex(15),
    PASS2=secrets.token_hex(15),
)
if os.environ.get("PGHOST"):
    assert os.environ["PGHOST"] == "127.0.0.1" and os.environ["PGDATABASE"] == "hspeak"
from django.core.wsgi import get_wsgi_application

app = get_wsgi_application()
from core import domain as D, urls as U
from core.models import Staff, Day, Meal, Admin, Config, Entry, Closing, Guest
from django.test import Client
from django.contrib.sessions.backends.db import SessionStore
from django.db import connections
from waitress import create_server
from django.middleware.csrf import get_token
from django.test import RequestFactory
import openpyxl

assert D.settings.DATA == work
from django.core.management import call_command

call_command("migrate", verbosity=0, interactive=False)
assert not Config.objects.exists()
call_command("initlocal")
for row in range(5, 51):
    D.staff_save(
        dict(
            name="测试职工" + str(row),
            dept="海树团队" if 33 <= row <= 48 else "综合办",
            active=row not in (10, 24),
            phone=str(13900000000 + row),
        )
    )

assert not any(m.objects.exists() for m in [Day, Meal, Entry, Guest, Closing])
people = list(Staff.objects.order_by("pk"))
assert len(people) == 46 and sum(p.active for p in people) == 44
assert {i for i, p in enumerate(people, 5) if not p.active} == {10, 24}
assert {i for i, p in enumerate(people, 5) if p.dept == "海树团队"} == set(
    range(33, 49)
)
stamp = datetime(2026, 12, 18, 12, tzinfo=D.TZ)
D.now = U.now = lambda: stamp
dates = [date(2026, 12, 21) + timedelta(days=n) for n in range(5)]
admin = Client()
u = Admin.objects.first()
session = admin.session
session.update(dict(role="admin", uid=u.pk, epoch=u.epoch))
session.save()


def post(key, **data):
    data.update(token=secrets.token_hex(12), revision=Config.objects.get().revision)
    res = admin.post("/api/" + key, json.dumps(data), content_type="application/json")
    assert res.status_code == 200, (key, res.status_code)


post(
    "saveMenu",
    days=[dict(date=str(d), rev=0, state="开放", menu=D.default_menu()) for d in dates],
)
# Independent expectation, using the source row ranges, rather than the app's company resolver.
firms = ["广西弘泰供应链有限公司", "广西海树物资有限公司"]
sites = ["开投大厦海树咖啡", "钦禧茶馆"]
tot = Counter()
personal = Counter()
credit = Counter()
subsidy = Counter()
counts = Counter()
drink = Counter()
expected = {}
jobs = []
for row, p in enumerate(people, 5):
    items = []
    team = int(33 <= row <= 48)
    for j, d in enumerate(dates):
        breakfast = (
            ["1", "2", "3"][(row + j) % 3]
            if not j
            else ["1", "2", "3", "credit", "no"][(row + j) % 5]
        )
        lunch = "1" if not j else ["1", "1", "1", "credit", "no"][(row * 3 + j) % 5]
        for t, v in enumerate([breakfast, lunch]):
            a, b = [(100, 400), (400, 600)][t]
            items.append(
                dict(date=str(d), slot=t, choice=v, version=0, rev=1, cost=[a, b])
            )
            if row in (10, 24):
                continue
            expected[p.pk, str(d), t] = v
            counts[str(d), t, v] += 1
            if v == "no":
                continue
            personal[p.pk] += a
            subsidy[p.pk] += b
            tot[firms[team]] += b
            if v == "credit":
                credit[p.pk] += a + b
            elif not t and v in ["1", "2"]:
                drink[str(d), sites[team], v] += 1
    req = RequestFactory().get("/")
    csrf = get_token(req)
    cookie = f"hs_csrf={req.META['CSRF_COOKIE']}"
    login = json.dumps(
        dict(role="staff", name=p.name, password=str(row).zfill(4))
    ).encode()
    jobs.append(
        [
            login,
            p.active,
            cookie,
            csrf,
            json.dumps(dict(items=items, token=secrets.token_hex(12))).encode(),
        ]
    )
logging.getLogger("waitress.queue").setLevel(logging.ERROR)
srv = create_server(app, host="127.0.0.1", port=0, threads=6)
base = "http://127.0.0.1:" + str(srv.effective_port)
thread = threading.Thread(target=srv.run, daemon=True)
thread.start()


def wave(signin=False):
    gate = threading.Barrier(len(jobs))

    def send(job):
        uid, active, cookie, csrf, body = job
        req = Request(
            base + ("/api/login" if signin else "/api/book"),
            uid if signin else body,
            headers={
                "Cookie": cookie,
                "X-CSRFToken": csrf,
                "Content-Type": "application/json",
            },
        )
        gate.wait(timeout=20)
        start = time.perf_counter()
        try:
            with urlopen(req, timeout=45) as res:
                result = json.load(res)
                if signin:
                    job[2] = (
                        cookie
                        + "; "
                        + next(
                            h.split(";")[0]
                            for h in res.headers.get_all("Set-Cookie")
                            if h.startswith("hs_session=")
                        )
                    )
                else:
                    assert active and len(result["changes"]) == 10
        except HTTPError as e:
            assert (
                not signin
                and not active
                and e.code == 400
                and "停餐" in json.load(e)["error"]
            )
        return start, time.perf_counter()

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        timings = list(pool.map(send, jobs))
    return dict(
        total_ms=round(
            1000 * (max(e for s, e in timings) - min(s for s, e in timings))
        ),
        p95_ms=round(1000 * sorted(e - s for s, e in timings)[43]),
        max_ms=round(1000 * max(e - s for s, e in timings)),
    )


try:
    signin = wave(True)
    first = wave()
    assert Meal.objects.count() == 440
    replay = wave()
    assert Meal.objects.count() == 440
finally:
    srv.close()
    thread.join(timeout=2)
assert {
    (m.staff_id, str(m.day.date), m.slot): m.choice
    for m in Meal.objects.select_related("day")
} == expected


def state():
    return admin.get("/api/state?week=2026-12-21&month=2026-12").json()


assert not Entry.objects.exists()
stamp = datetime(2026, 12, 26, 12, tzinfo=D.TZ)
data = state()
assert all(D.total(p, "2026-12") == credit[p.pk] for p in people)
daily = []
for d in data["days"][:5]:
    dt = d["date"]
    assert d["locked"]
    for t, code, n, g in d["kitchen"]["rows"]:
        assert n == counts[dt, t, code] and g == 0
    for r in d["beverages"]["sites"]:
        assert (
            r["milk"] == drink[dt, r["site"], "1"]
            and r["coffee"] == drink[dt, r["site"], "2"]
        )
    daily.append(
        [
            dt,
            *[sum(counts[dt, t, v] for v in ["1", "2", "3"]) for t in [0, 1]],
            *[sum(counts[dt, t, v] for t in [0, 1]) for v in ["credit", "no"]],
            *[drink[dt, site, v] for site in sites for v in ["2", "1"]],
        ]
    )
assert data["summary"]["personal"] == sum(personal.values())
assert data["summary"]["companies"] == tot
stamp = datetime(2027, 1, 1, 0, 0, tzinfo=D.TZ)
post("close", month="2026-12", version=0)
assert all(D.total(p, "2026-12") == 0 for p in people)
archive = Closing.objects.get()
raw = b"".join(admin.get("/api/report?id=" + str(archive.pk)).streaming_content)
w = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
assert len(w.sheetnames) == 13 and w["核对"]["B4"].value == w["核对"]["B5"].value == 0


def rows(sheet):
    return list(w[sheet].values)[3:]


assert {r[0]: round(r[7] * 100) for r in rows("行政收缴")[:-1]} == personal
for i, name in enumerate(["弘泰供应链", "海树物资"]):
    records = rows(name)
    assert round(records[-1][1] * 100) == tot[firms[i]]
    assert len(records[:-3]) == [28, 16][i]
    for r in records[:-3]:
        assert (
            round(r[11] * 100) == subsidy[r[0]] and round(r[14] * 100) == credit[r[0]]
        )
for r in rows("饮品分点统计")[:-1]:
    assert r[2] == drink[r[0], r[1], "2"] and r[3] == drink[r[0], r[1], "1"]
for r in rows("每日备餐")[20:25]:
    day = daily[int(r[0][-2:]) - 21]
    assert list(r[-6:-4]) == day[1:3] and r[-1] == day[3]
for r in rows("额度统计"):
    assert r[8] == 0 and round(r[2] * 100) == credit[r[0]]
result = dict(
    login=signin,
    first=first,
    replay=replay,
    daily=daily,
    company=dict(tot),
    personal=sum(personal.values()),
    credit=sum(credit.values()),
    all=data["summary"]["all"],
)
print(result)

(root / ("qa/peak-" + connections["default"].vendor + ".json")).write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
)
connections.close_all()
tmp.cleanup()
