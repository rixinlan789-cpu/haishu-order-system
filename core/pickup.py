"""Physical hand-off points are independent of the company paying the bill."""

from collections import Counter


def directions(cfg, dept, slot, item):
    if not item:
        return []
    meal = "午餐" if slot else "早餐"
    drink = item.get("drink", "")
    if not drink:
        return [[cfg.dining, "整份" + meal]]
    if dept.strip() != "海树团队" and slot == 0:
        return [[cfg.cafe, drink + "及整份早餐"]]
    beverage_site = cfg.tea if dept.strip() == "海树团队" else cfg.cafe
    return [[cfg.dining, item["text"]], [beverage_site, drink]]


def allocations(meals, cfg):
    totals = Counter()
    for a in meals:
        if not a.choice.isdigit():
            continue
        snap = a.snapshot
        for site, content in snap.get(
            "route", directions(cfg, snap["dept"], a.slot, snap["set"])
        ):
            totals[(a.slot, site, a.choice, content)] += 1
    return [[*key, n] for key, n in sorted(totals.items())]


def beverage_report(day, config):
    """One serving per booked beverage. Extra meals are kept separate from cutoff."""
    from .models import Meal, Guest

    sites = (
        list(dict.fromkeys((day.frozen or {}).get("sites", [config.cafe, config.tea])))
        if day
        else list(dict.fromkeys([config.cafe, config.tea]))
    )
    lines = []
    if day and day.state == "开放":
        for meal in Meal.objects.filter(day=day).exclude(
            choice__in=["no", "credit", ""]
        ):
            snap = meal.snapshot
            item = snap["set"]
            if not item or not item.get("drink"):
                continue
            route = snap.get("route") or directions(
                config, snap["dept"], meal.slot, item
            )
            lines.append(
                dict(
                    site=route[-1][0],
                    drink=item["drink"],
                    person=snap["name"],
                    dept=snap["dept"],
                    qty=1,
                    late=False,
                    slot=meal.slot,
                    code=meal.choice,
                )
            )
        for guest in Guest.objects.filter(day=day, status__in=["已报备", "已确认"]):
            item = next(
                (x for x in day.menu[guest.slot] if x["id"] == guest.code), None
            )
            if not item or not item["drink"]:
                continue
            lines.append(
                dict(
                    site=guest.drink_site or "客餐待分配",
                    drink=item["drink"],
                    person="客餐 #" + str(guest.pk),
                    dept=guest.host,
                    qty=guest.qty,
                    late=guest.late,
                    slot=guest.slot,
                    code=guest.code,
                )
            )
    rows = {
        site: dict(site=site, coffee=0, milk=0, extraCoffee=0, extraMilk=0)
        for site in sites
    }
    for row in lines:
        dest = rows.setdefault(
            row["site"],
            dict(site=row["site"], coffee=0, milk=0, extraCoffee=0, extraMilk=0),
        )
        key = "milk" if row["drink"] == "牛奶" else "coffee"
        dest[key] += row["qty"]
        if row["late"]:
            dest["extra" + key.capitalize()] += row["qty"]
    return dict(sites=list(rows.values()), lines=lines)
