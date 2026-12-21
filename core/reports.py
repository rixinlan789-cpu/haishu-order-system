from .domain import *
import io, calendar, zipfile
import openpyxl as xl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter as col


def blob(w):
    b = io.BytesIO()
    w.save(b)
    return b.getvalue()


def put(c, v):
    c.value = v
    if isinstance(v, str):
        c.data_type = "s"


def approval(r):
    w = xl.load_workbook(settings.BASE / "assets/reception.xlsx")
    s = w.active
    info = r.info
    people = info["visitors"]
    pages = [s] + [w.copy_worksheet(s) for _ in range(8, len(people), 8)]
    for j, p in enumerate(pages):
        p.title = "接待审批表" + str(j + 1)
        p.merge_cells("A3:F3")
        p.merge_cells("E18:F18")
        vals = {
            "A1": info["org"],
            "A3": f"JD-{r.pk}  经办人 {info['agent']}  {info['contact']}  {info['which']} {info['diners']} 人   {j + 1}/{len(pages)}",
            "B4": info["dept"],
            "F4": info["applied"],
            "B5": info["visit"],
            "B7": info["cause"],
            "B17": info["escort"],
            "B18": info["venue"],
            "E18": info["hotel"],
            "F9": len(people),
            "F6": "☑是 □否" if info["stay"] == "是" else "□是 ☑否",
        }
        for k, t in enumerate(["外事", "商务", "业务需要"]):
            vals["BCD"[k] + "6"] = ("☑" if t == info["category"] else "□") + t
        for i, v in enumerate(people[j * 8 : j * 8 + 8], 9):
            for k, x in enumerate([j * 8 + i - 8, *v], 1):
                vals[col(k) + str(i)] = x
        for addr, value in vals.items():
            c = p[addr]
            put(c, value)
            c.alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )
        p["A3"].font = Font(size=10)
        p.row_dimensions[7].height = max(50, 18 * ((len(info["cause"]) + 35) // 36))
        p.sheet_view.topLeftCell = "A1"
        p.print_area = "A1:F20"
        p.sheet_properties.pageSetUpPr.fitToPage = True
        p.page_setup.fitToWidth = p.page_setup.fitToHeight = 1
    return blob(w)


def parse_directory(f, idx):
    must(f.size < 5000000, "文件过大")
    if f.name.lower().endswith(".xlsx"):
        with zipfile.ZipFile(f) as z:
            must(sum(i.file_size for i in z.infolist()) < 40000000, "文件展开后过大")
        f.seek(0)
        w = xl.load_workbook(f, data_only=True)
        sheets = w.worksheets
        meta = [{"name": s.title, "hidden": s.sheet_state != "visible"} for s in sheets]
        i = (
            idx
            if idx >= 0
            else next((i for i, m in enumerate(meta) if not m["hidden"]), 0)
        )
        s = sheets[i]
        must(s.max_row <= 10000 and s.max_column <= 120, "表格范围过大")
        rows = [list(r) for r in s.values]
        merged = [
            (m.min_row - 1, m.max_row, m.min_col - 1) for m in s.merged_cells.ranges
        ]
    else:
        import xlrd

        w = xlrd.open_workbook(file_contents=f.read(), formatting_info=True)
        meta = [{"name": s.name, "hidden": bool(s.visibility)} for s in w.sheets()]
        i = (
            idx
            if idx >= 0
            else next((i for i, m in enumerate(meta) if not m["hidden"]), 0)
        )
        s = w.sheet_by_index(i)
        must(s.nrows <= 10000 and s.ncols <= 120, "表格范围过大")
        rows = [s.row_values(i) for i in range(s.nrows)]
        merged = [(a, b, c) for a, b, c, _ in s.merged_cells]

    def fmt(x):
        return (
            str(int(x))
            if isinstance(x, float) and x.is_integer()
            else str(x or "").strip()
        )

    for a, b, c in merged:
        if b <= len(rows) and a < b and c < len(rows[a]):
            for y in range(a + 1, b):
                rows[y][c] = rows[a][c]
    result = {"sheets": meta, "index": i, "rows": []}
    seen = set()
    for j, row in enumerate(rows):
        headers = [re.sub(r"\s", "", fmt(x)) for x in row]
        if (
            "姓名" in headers
            and "部门" in headers
            and any(k in headers for k in ["手机号", "手机", "手机号码"])
        ):
            break
    else:
        return dict(result, error="找不到姓名、部门和手机表头")
    for n, row in enumerate(rows[j + 1 :], j + 2):
        rec = dict(zip(headers, map(fmt, row)))
        name = rec["姓名"]
        dept = rec["部门"]
        raw = rec.get("手机") or rec.get("手机号") or rec.get("手机号码")
        if not (name or raw):
            continue
        err = ""
        mode = "新增"
        try:
            must(dept and name, "姓名或部门为空")
            p = phones(raw)
            keys = {(name, phash(x[-4:])) for x in p}
            must(not seen.intersection(keys), "表内冲突")
            seen.update(keys)
            matches = [
                x
                for x in Staff.objects.filter(name=name)
                if set(CRYPT.decrypt(x.phones.encode()).decode().split(",")) == set(p)
            ]
            must(
                not Staff.objects.filter(name=name).exists() or len(matches) == 1,
                "同名人员请人工核对",
            )
            if matches:
                mode = "已存在，跳过"
        except ValueError as e:
            err = str(e)
        result["rows"].append(
            dict(
                row=n,
                name=name,
                dept=dept,
                phone=raw,
                remark=rec.get("备注", ""),
                error=err,
                mode=mode,
            )
        )
    return result


def snapshot(mo):
    start = date.fromisoformat(mo + "-01")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)

    def select(cls):
        return cls.objects.filter(
            day__date__gte=start, day__date__lt=end
        ).select_related("day")

    meals = [
        [
            a.staff_id,
            str(a.day.date),
            a.slot,
            a.choice,
            a.personal,
            a.subsidy,
            a.snapshot["name"],
            a.snapshot["dept"],
            a.snapshot["company"],
            a.issued,
        ]
        for a in select(Meal)
        if a.choice not in ("", "no")
    ]
    guests = [
        [
            str(g.day.date),
            slotname(g.slot),
            g.code,
            g.qty,
            g.price,
            g.company,
            g.host,
            g.reason,
            g.request_id,
            "追加" if g.late else "原单",
        ]
        for g in select(Guest).filter(status__in=["已报备", "已确认"])
    ]
    ledger = [
        [
            e.staff_id,
            e.staff.name,
            e.kind,
            e.value,
            e.at.astimezone(TZ).isoformat(),
            e.note,
        ]
        for e in Entry.objects.filter(month=mo).select_related("staff")
    ]
    mall = [
        [
            o.pk,
            o.staff.name,
            o.dept,
            "、".join(f"{x['name']} × {x['n']}" for x in o.lines),
            o.total,
            o.used,
            o.extra,
            o.status,
            o.note,
            o.at.astimezone(TZ).isoformat(),
            o.refund,
        ]
        for o in Purchase.objects.filter(month=mo).select_related("staff")
    ]
    routes = []
    beverages = []
    cfg = Config.objects.get()
    for day in Day.objects.filter(date__gte=start, date__lt=end).order_by("date"):
        for row in beverage_report(day, cfg)["sites"]:
            beverages.append(
                [
                    str(day.date),
                    row["site"],
                    row["coffee"],
                    row["milk"],
                    row["coffee"] + row["milk"],
                    row["extraCoffee"],
                    row["extraMilk"],
                ]
            )
        for t, site, v, part, n in (day.frozen or kitchen(day)).get("distribution", []):
            routes.append([str(day.date), slotname(t), site, "套餐" + v, part, n])
    return dict(
        month=mo,
        beverages=beverages,
        routes=routes,
        meals=meals,
        guests=guests,
        ledger=ledger,
        mall=mall,
    )


def totals(data):
    pay = {k: 0 for k in FIRMS}
    me = 0
    extra = {}
    for r in data["meals"]:
        me += r[4]
        pay[r[8]] = pay.get(r[8], 0) + r[5]
    for r in data["guests"]:
        pay[r[5]] = pay.get(r[5], 0) + r[3] * r[4]
        extra[r[5]] = extra.get(r[5], 0) + r[3] * r[4]
    return dict(personal=me, companies=pay, guest=extra, all=me + sum(pay.values()))


def report(data, version, actor, reason):
    w = xl.Workbook()
    w.remove(w.active)
    mo = data["month"]
    ms = data["meals"]
    gs = data["guests"]
    a = totals(data)
    ids = sorted({r[0] for r in ms})
    info = {r[0]: r[6:8] for r in ms}
    label = "V" + str(version) if version else "预览"

    def sheet(title, head, rows, freeze="B4"):
        s = w.create_sheet(title)
        s.merge_cells(
            start_row=1, start_column=1, end_row=1, end_column=max(3, len(head))
        )
        for i, row in enumerate(
            [
                [mo + "  " + title + "  " + label],
                ["制表人", actor, reason],
                head,
                *rows,
            ],
            1,
        ):
            for k, x in enumerate(row, 1):
                c = s.cell(i, k)
                put(c, x)
                if i in (1, 3) or row[0] == "合计":
                    c.fill = PatternFill(
                        "solid", fgColor="A33F13" if i == 1 else "FFE7CE"
                    )
                    c.font = Font(bold=True, color="FFFFFF" if i == 1 else "603315")
                c.alignment = Alignment(vertical="center", wrap_text=True)
                if isinstance(x, float):
                    c.number_format = "#,##0.00"
            s.row_dimensions[i].height = 32 if i != 2 else 38
        for k, h in enumerate(head, 1):
            s.column_dimensions[col(k)].width = 16 if len(h) < 7 else 26
        s.column_dimensions["A"].width = 30
        s.freeze_panes = freeze
        s.print_title_rows = "1:3"
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.page_setup.orientation = "landscape"
        s.page_setup.fitToWidth = 1
        s.page_setup.fitToHeight = 0
        if len(head) > 30:
            s.page_setup.fitToWidth = 0
            s.print_title_cols = "A:A"
        return s

    sheet(
        "实业应收汇总",
        ["来源", "应付（元）", "其中客餐"],
        [["行政应转", a["personal"] / 100, 0]]
        + [[n, v / 100, a["guest"].get(n, 0) / 100] for n, v in a["companies"].items()]
        + [
            ["合计", a["all"] / 100, sum(a["guest"].values()) / 100],
            ["收款方", "广西海树实业有限公司"],
        ],
    )

    def detail(i, company=None):
        rows = [r for r in ms if r[0] == i and (not company or r[8] == company)]
        b, l = ([r for r in rows if r[2] == t] for t in (0, 1))

        def calc(q):
            u = sum(r[5] for r in q) / 100
            p = sum(r[4] for r in q) / 100
            return [u, p, u + p]

        return [
            i,
            rows[0][7],
            rows[0][6],
            len(b),
            len(l),
            *calc(b),
            *calc(l),
            *calc(rows),
            sum(r[4] + r[5] for r in rows if r[3] == "credit" and r[9]) / 100,
        ]

    def addtotal(rows, n):
        return rows + [
            ["合计", "", "", *[sum(r[k] for r in rows) for k in range(3, n)]]
        ]

    sheet(
        "行政收缴",
        [
            "编号",
            "部门",
            "姓名",
            "早餐次",
            "午餐次",
            "早餐个人",
            "午餐个人",
            "应缴",
            "签字",
        ],
        addtotal([[*r[:5], r[6], r[9], r[12]] for r in map(detail, ids)], 8),
        "D4",
    )
    for j, n in enumerate(FIRMS):
        rows = [detail(i, n) for i in ids if any(r[0] == i and r[8] == n for r in ms)]
        sheet(
            ["弘泰供应链", "海树物资"][j],
            [
                "编号",
                "部门",
                "姓名",
                "早次数",
                "午次数",
                "早单位",
                "早个人",
                "早小计",
                "午单位",
                "午个人",
                "午小计",
                "总单位",
                "总个人",
                "总计",
                "发放额度",
                "签字",
                "备注",
            ],
            addtotal(rows, 15)
            + [
                ["客餐", a["guest"].get(n, 0) / 100],
                ["公司应付", a["companies"][n] / 100],
            ],
            "D4",
        )
    matrix = []
    daily = []
    slots = sorted(
        {(r[2], r[3]) for r in ms if served(r[3])}
        | {(types == "午餐", code) for _, types, code, *_ in gs}
    )
    for j in range(1, calendar.monthrange(*map(int, mo.split("-")))[1] + 1):
        d = f"{mo}-{j:02}"
        dt = date.fromisoformat(d)
        rows = {(r[0], r[2]): r[3] for r in ms if r[1] == d}
        g = [r for r in gs if r[0] == d]
        cells = [rows.get((i, t), "") for i in ids for t in (0, 1)]
        counts = [
            sum(v == code and k[1] == t for k, v in rows.items())
            + sum(
                r[3]
                for r in g
                if r[1] == slotname(t) and r[2] == code and r[9] == "原单"
            )
            for t, code in slots
        ]
        base = [
            sum(counts[k] for k, z in enumerate(slots) if z[0] == t) for t in (0, 1)
        ]
        ext = [
            sum(r[3] for r in g if r[1] == slotname(t) and r[9] == "追加")
            for t in (0, 1)
        ]
        matrix.append(
            [
                d + " 周" + "一二三四五六日"[dt.weekday()],
                *["转" if v == "credit" else 1 if v else "" for v in cells],
                base[0] + ext[0],
                base[1] + ext[1],
            ]
        )
        daily.append(
            [
                d,
                *counts,
                *base,
                sum(r[3] for r in g if r[9] == "原单"),
                *ext,
                cells.count("credit"),
            ]
        )
    matrix.append(
        [
            "合计",
            *[
                sum(r[k] in (1, "转") for r in matrix)
                for k in range(1, 1 + len(ids) * 2)
            ],
            sum(r[-2] for r in matrix),
            sum(r[-1] for r in matrix),
        ]
    )
    sheet(
        "报餐矩阵",
        [
            "日期",
            *[info[i][0] + " " + t for i in ids for t in ["早", "午"]],
            "早餐含追加",
            "午餐含追加",
        ],
        matrix,
    )
    sheet(
        "每日备餐",
        [
            "日期",
            *[slotname(t) + "套餐" + v for t, v in slots],
            "原单早",
            "原单午",
            "其中客餐",
            "追加早",
            "追加午",
            "转额度",
        ],
        daily,
    )
    drinkrows = data.get("beverages", [])
    sheet(
        "饮品分点统计",
        [
            "日期",
            "领取点",
            "咖啡（杯）",
            "牛奶（份）",
            "合计",
            "其中追加咖啡",
            "其中追加牛奶",
        ],
        drinkrows
        + [["合计", "", *[sum(r[k] for r in drinkrows) for k in range(2, 7)]]],
        "C4",
    )
    sheet(
        "职工领餐分配",
        ["用餐日期", "餐次", "领取地点", "套餐", "领取内容", "份数（分点非餐数）"],
        data.get("routes", []),
    )
    sheet(
        "接待客餐",
        [
            "日期",
            "餐次",
            "套餐",
            "人数",
            "单价",
            "公司",
            "接待方",
            "事由",
            "申请号",
            "来源",
            "金额",
        ],
        [[*r[:4], r[4] / 100, *r[5:], r[3] * r[4] / 100] for r in gs],
    )
    ledger = data["ledger"]
    balances = []
    for i in sorted({r[0] for r in ledger} | set(ids)):
        sub = [r for r in ledger if r[0] == i]
        vals = [
            sum(r[3] for r in sub if r[2] == k)
            for k in ["转额度", "商品兑换", "取消返还", "纠错", "到期清零"]
        ]
        balances.append(
            [
                i,
                sub[0][1] if sub else info[i][0],
                *[x / 100 for x in vals],
                sum(vals[:4]) / 100,
                sum(vals) / 100,
            ]
        )
    sheet(
        "额度统计",
        ["编号", "职工", "已发", "抵扣", "退回", "调账", "清零", "清零前", "期末余额"],
        balances,
    )
    sheet(
        "额度流水",
        ["编号", "职工", "类型", "变动", "时间", "说明"],
        [[*r[:3], r[3] / 100, *r[4:]] for r in ledger],
    )
    sheet(
        "商品兑换",
        [
            "单号",
            "职工",
            "部门",
            "明细",
            "总金额",
            "抵扣",
            "差价",
            "状态",
            "取货或退款备注",
            "下单时间",
            "已退款",
        ],
        [
            [*r[:4], *[x / 100 for x in r[4:7]], *r[7:10], r[10] / 100]
            for r in data["mall"]
        ],
    )
    sheet(
        "核对",
        ["核对项目", "差额", "应为零"],
        [
            ["矩阵和订单次数", sum(matrix[-1][1:-2]) - len(ms), 0],
            [
                "应收与逐餐及客餐金额",
                (a["all"] - sum(r[4] + r[5] for r in ms) - sum(r[3] * r[4] for r in gs))
                / 100,
                0,
            ],
        ],
    )
    return blob(w)
