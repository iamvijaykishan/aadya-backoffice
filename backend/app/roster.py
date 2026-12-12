"""Roster engine. Pure functions: given staff, sites, rules, leave and day types,
build a week's plan that meets minimum staffing at the lowest travel cost.

Rules applied, in order:
1. A site is closed on Sunday unless the day is marked "openSunday" (or Sundays aren't off).
2. Each available person starts at their home site.
3. If a site is short, move someone from a site that has spare people,
   never moving "fixed site" staff, choosing the cheapest route,
   then the person moved least this week.
4. Anything still short is reported as a warning so Manju can act.
5. Working an open Sunday earns a comp-off to be taken within N days.
"""
import datetime as dt

from .defaults import WEEKDAYS


def week_dates(monday):
    return [monday + dt.timedelta(days=i) for i in range(7)]


def travel_cost(rules, a, b):
    if a == b:
        return 0
    for r in rules.get("travel", []):
        if {r["a"], r["b"]} == {a, b}:
            return int(r["cost"])
    return int(rules.get("defaultTravelCost", 400))


def day_type_for(date, site_id, day_marks, rules):
    """day_marks: {"YYYY-MM-DD#SITE" or "YYYY-MM-DD#ALL": type}."""
    ds = date.isoformat()
    mark = day_marks.get(f"{ds}#{site_id}") or day_marks.get(f"{ds}#ALL")
    if mark:
        return mark
    wd = WEEKDAYS[date.weekday()]
    if wd == "sun" and rules.get("sundayOff", True):
        return "closed"
    if wd in rules.get("quietWeekdays", []):
        return "quiet"
    return "normal"


def is_off(staff_id, date, leaves, compoffs_taken):
    ds = date.isoformat()
    for lv in leaves:
        if lv["staffId"] == staff_id and lv.get("status", "approved") == "approved" and lv["from"] <= ds <= lv["to"]:
            return lv.get("type", "leave")
    for c in compoffs_taken:
        if c["staffId"] == staff_id and c.get("takenOn") == ds:
            return "comp-off"
    return None


def site_open(site, date, dtype):
    if dtype == "closed":
        return False
    wd = WEEKDAYS[date.weekday()]
    return dtype == "openSunday" or bool(site.get("hours", {}).get(wd))


def generate(monday, staff, sites, rules, leaves=(), day_marks=None, compoffs=(), pinned=None):
    """Return a plan dict for the week starting `monday`.

    pinned: optional {"YYYY-MM-DD": {staffId: siteId}} manual choices to keep.
    """
    day_marks = day_marks or {}
    pinned = pinned or {}
    active = sorted([s for s in staff if s.get("active", True)], key=lambda s: s.get("order", 99))
    site_ids = [s["id"] for s in sites]
    moves_count = {s["id"]: 0 for s in active}
    days, warnings, moves, sunday_workers = {}, [], [], []
    sunday_count = {}  # past Sunday work, passed in via rules["_sundayCounts"] when known
    sunday_count.update(rules.get("_sundayCounts", {}))
    total_cost = 0

    for date in week_dates(monday):
        ds = date.isoformat()
        dtypes = {sid: day_type_for(date, sid, day_marks, rules) for sid in site_ids}
        def _need(sid):
            return int(rules["dayTypes"].get(dtypes[sid], rules["dayTypes"]["normal"])["min"].get(sid, 0))
        open_sites = [s for s in sites if site_open(s, date, dtypes[s["id"]])
                      and not (dtypes[s["id"]] == "openSunday" and _need(s["id"]) == 0)]
        need = {s["id"]: _need(s["id"]) for s in open_sites}
        assign = {s["id"]: [] for s in open_sites}
        off = {}
        where = {}

        for p in active:
            reason = is_off(p["id"], date, leaves, compoffs)
            if reason:
                off[p["id"]] = reason
                continue
            want = pinned.get(ds, {}).get(p["id"])
            if want == "off":
                off[p["id"]] = "off"
                continue
            target = want if want in assign else (p["home"] if p["home"] in assign else None)
            if target:
                assign[target].append(p["id"])
                where[p["id"]] = target

        # Fill shortages from sites with spare people.
        pinned_today = pinned.get(ds, {})
        for sid in sorted(need, key=lambda k: -need[k]):
            while len(assign[sid]) < need[sid]:
                best = None
                for other, people in assign.items():
                    if other == sid or len(people) <= need.get(other, 0):
                        continue
                    for pid in people:
                        p = next(x for x in active if x["id"] == pid)
                        if p.get("fixedSite") or pid in pinned_today:
                            continue
                        if p.get("canWork") and sid not in p["canWork"]:
                            continue
                        key = (travel_cost(rules, p["home"], sid), moves_count[pid], p.get("order", 99))
                        if best is None or key < best[0]:
                            best = (key, pid, other)
                if not best:
                    # Pull someone whose home site is closed today (e.g. warehouse on a holiday).
                    idle = [p for p in active if p["id"] not in where and p["id"] not in off
                            and not p.get("fixedSite") and (not p.get("canWork") or sid in p["canWork"])]
                    if idle:
                        p = min(idle, key=lambda x: (travel_cost(rules, x["home"], sid), moves_count[x["id"]]))
                        best = ((0,), p["id"], None)
                if not best:
                    break
                _, pid, src = best
                if src:
                    assign[src].remove(pid)
                assign[sid].append(pid)
                where[pid] = sid

        # On an open Sunday only the minimum comes in; the rest stay off (fewer comp-offs).
        for sid in list(assign):
            if dtypes[sid] == "openSunday" and len(assign[sid]) > need[sid]:
                ranked = sorted(assign[sid], key=lambda pid: (sunday_count.get(pid, 0), pid in pinned_today and -1 or 0))
                keep = [pid for pid in assign[sid] if pid in pinned_today]
                for pid in ranked:
                    if len(keep) >= need[sid]:
                        break
                    if pid not in keep:
                        keep.append(pid)
                for pid in assign[sid]:
                    if pid not in keep:
                        where.pop(pid, None)
                        off[pid] = "off"
                assign[sid] = keep

        for pid, sid in where.items():
            p = next(x for x in active if x["id"] == pid)
            if sid != p["home"]:
                c = travel_cost(rules, p["home"], sid)
                total_cost += c
                moves_count[pid] += 1
                moves.append({"date": ds, "staffId": pid, "from": p["home"], "to": sid, "cost": c})

        for sid, n in need.items():
            if len(assign[sid]) < n:
                warnings.append({"date": ds, "site": sid, "need": n, "have": len(assign[sid]),
                                 "message": f"{ds}: {sid} needs {n}, has {len(assign[sid])}"})

        if WEEKDAYS[date.weekday()] == "sun":
            for sid, people in assign.items():
                for pid in people:
                    sunday_workers.append({"staffId": pid, "date": ds, "site": sid})

        days[ds] = {"dayTypes": dtypes, "sites": assign, "off": off,
                    "need": need, "closed": [s for s in site_ids if s not in assign]}

    return {"weekStart": monday.isoformat(), "days": days, "moves": moves,
            "travelCost": total_cost, "warnings": warnings, "sundayWorkers": sunday_workers}


def staff_messages(plan, staff, sites):
    """Plain-text weekly schedule per person, for WhatsApp."""
    names = {s["id"]: s.get("short") or s["name"] for s in sites}
    out = {}
    for p in staff:
        if not p.get("active", True):
            continue
        lines = []
        for ds, day in plan["days"].items():
            d = dt.date.fromisoformat(ds)
            label = d.strftime("%a %d %b")
            site = next((sid for sid, ppl in day["sites"].items() if p["id"] in ppl), None)
            if site:
                extra = "" if site == p["home"] else " (auto paid)"
                lines.append(f"{label}: {names.get(site, site)}{extra}")
            elif p["id"] in day["off"]:
                lines.append(f"{label}: {day['off'][p['id']].replace('-', ' ').title()}")
            else:
                lines.append(f"{label}: Off")
        out[p["id"]] = f"Hi {p['name']}, your AADYA roster for the week of {plan['weekStart']}:\n" + "\n".join(lines)
    return out


def summary_text(plan, staff, sites):
    """One-line-per-day roster for a single WhatsApp message (no newlines allowed)."""
    names = {p["id"]: p["name"] for p in staff}
    short = {s["id"]: s.get("short") or s["name"] for s in sites}
    days = []
    for ds, day in plan["days"].items():
        if not day["sites"]:
            continue
        label = dt.date.fromisoformat(ds).strftime("%a %d")
        parts = [f"{short.get(sid, sid)} " + ", ".join(names.get(p, p) for p in ppl)
                 for sid, ppl in day["sites"].items() if ppl]
        off = [names.get(p, p) + ("" if r == "off" else f" ({r})") for p, r in day["off"].items()]
        if off:
            parts.append("Off " + ", ".join(off))
        days.append(f"{label}: " + " | ".join(parts))
    return "; ".join(days)
