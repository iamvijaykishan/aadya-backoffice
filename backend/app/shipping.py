"""International shipping quotes (retail customers): courier rate sheets, settings and the quote maths.

Rate sheets are the India Post Excel layout: a "Rates" sheet with one row per country and the columns
Country, ..., Speed delivery (days), Normal first 250 g, Normal each extra 250 g, Speed first 250 g,
Speed each extra 250 g, Speed service running?, Speed max weight (kg). Read with the standard library only.
"""
import io
import math
import re
import zipfile
import xml.etree.ElementTree as ET

from . import db
from .util import HttpError, iso, now_ist

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

DEFAULT_SETTINGS = {"blouseGrams": 350, "packing": 100, "taxPct": 18, "normalMaxKg": 20}
STEP = 250


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_sheet(data, want="Rates"):
    """Rows of the named sheet (or the first one) as lists of strings/numbers."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HttpError(400, "That file isn't an Excel (.xlsx) file.")
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sheets = [(s.get("name"), rels[s.get(REL)]) for s in wb.find("m:sheets", NS)]
    name, target = next((s for s in sheets if s[0].strip().lower() == want.lower()), sheets[0])
    target = target.lstrip("/")
    path = target if target.startswith("xl/") else "xl/" + target
    rows = []
    for row in ET.fromstring(z.read(path)).iter("{%s}row" % NS["m"]):
        vals = {}
        for c in row.findall("m:c", NS):
            t, v = c.get("t"), c.find("m:v", NS)
            if t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
            elif v is None:
                continue
            elif t == "s":
                val = shared[int(v.text)]
            elif t in ("str", "e", "b"):
                val = v.text
            else:
                f = float(v.text)
                val = int(f) if f.is_integer() else f
            vals[_col(c.get("r"))] = val
        if vals:
            rows.append([vals.get(i) for i in range(max(vals) + 1)])
    return rows


def _num(v):
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def parse_rates(data):
    rows = read_sheet(data)
    hdr_i = next((i for i, r in enumerate(rows) if r and str(r[0] or "").strip().lower().startswith("country")), None)
    if hdr_i is None:
        raise HttpError(400, "Couldn't find the 'Country / territory' heading row in the Rates sheet.")
    hdr = [str(h or "").strip().lower() for h in rows[hdr_i]]

    def find(*words):
        for i, h in enumerate(hdr):
            if all(w in h for w in words):
                return i
        raise HttpError(400, "Missing column: " + " ".join(words))

    c = {"nf": find("normal", "first"), "ne": find("normal", "extra"), "sf": find("speed", "first"),
         "se": find("speed", "extra"), "run": find("running"), "smax": find("speed", "max"), "days": find("days")}
    out = []
    for r in rows[hdr_i + 1:]:
        r = r + [None] * (len(hdr) - len(r))
        name = str(r[0] or "").strip()
        nf, ne = _num(r[c["nf"]]), _num(r[c["ne"]])
        if not name or nf is None or ne is None:
            continue
        sf, se = _num(r[c["sf"]]), _num(r[c["se"]])
        run = str(r[c["run"]] or "").strip().lower() == "yes"
        out.append({"country": name, "normal": [nf, ne],
                    "speed": [sf, se] if (run and sf is not None and se is not None) else None,
                    "speedMaxKg": _num(r[c["smax"]]),
                    "days": (str(r[c["days"]]).strip() if r[c["days"]] not in (None, "") else "")})
    if len(out) < 10:
        raise HttpError(400, f"Only {len(out)} countries found. Check that this is the India Post rate sheet.")
    return sorted(out, key=lambda x: x["country"].lower())


def courier_cost(first, extra, grams):
    steps = max(0, math.ceil((grams - STEP) / STEP))
    return first + steps * extra


def get():
    item = db.get("CONFIG", "intlshipping") or {}
    settings = {**DEFAULT_SETTINGS, **(item.get("settings") or {})}
    return {"settings": settings, "couriers": item.get("couriers") or {}}


def save_settings(s):
    item = db.get("CONFIG", "intlshipping") or {}
    clean = {}
    for k, d in DEFAULT_SETTINGS.items():
        v = _num(s.get(k, d))
        if v is None or v < 0:
            raise HttpError(400, f"{k} must be a number")
        clean[k] = v
    db.put("CONFIG", "intlshipping", {**db.strip(item), "settings": clean})
    return get()


def save_rates(courier, data, filename, by):
    countries = parse_rates(data)
    item = db.get("CONFIG", "intlshipping") or {}
    couriers = dict(item.get("couriers") or {})
    couriers[courier] = {"countries": countries, "file": filename, "uploadedAt": iso(now_ist()), "by": by}
    db.put("CONFIG", "intlshipping", {**db.strip(item), "couriers": couriers})
    return {"courier": courier, "countries": len(countries), "file": filename}
