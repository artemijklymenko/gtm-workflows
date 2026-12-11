"""Generate the shop events, catalogue, stock, people resolutions, vendor fault plan and the answer key.

Everything comes from one seed. The pipeline never reads `answer/`."""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from .config import FMT, find_repo_root, iso

FIRST = ["Mara", "Joss", "Ilan", "Teo", "Nida", "Soren", "Kali", "Remy", "Odile", "Bram", "Yara", "Lio", "Anouk", "Dara", "Emre", "Fenna", "Gael", "Hana", "Isko", "Jory", "Kaia", "Lenz", "Mio", "Nell", "Oren", "Pia", "Quin", "Rika", "Sven", "Tilda", "Uma", "Vik", "Wren", "Xan", "Yuri", "Zoe"]
SYL = ["bel", "dor", "fen", "gar", "hal", "jun", "kes", "lun", "mor", "nar", "ost", "pel", "rav", "sel", "tor", "ul", "vek", "wen", "zar", "bry", "cal", "dun"]
ROLES = ["Warehouse operative", "Delivery driver", "Field technician", "Shift supervisor", "Care assistant", "Store associate", "Dispatcher", "Installer", "Site coordinator", "Fleet mechanic", "Night nurse", "Cashier", "Team leader", "Service engineer"]
STREETS = ["Industrial Way", "Station Road", "Depot Lane", "Market Street", "Canal Side", "Mill Road", "Harbour Street", "Park Avenue"]
CITIES = {"Germany": ["Hamburg", "Leipzig", "Bremen"], "France": ["Lyon", "Nantes", "Lille"], "Spain": ["Valencia", "Bilbao", "Sevilla"], "Netherlands": ["Utrecht", "Zwolle", "Breda"], "Italy": ["Turin", "Verona", "Bari"], "United Kingdom": ["Leeds", "Bristol", "Derby"], "Sweden": ["Malmo", "Uppsala", "Lund"], "Poland": ["Gdansk", "Lodz", "Poznan"], "Belgium": ["Ghent", "Namur", "Leuven"], "Portugal": ["Porto", "Braga", "Faro"], "Ireland": ["Cork", "Galway", "Limerick"], "Austria": ["Graz", "Linz", "Salzburg"], "Denmark": ["Aarhus", "Odense", "Aalborg"], "Switzerland": ["Basel", "Bern", "Lugano"], "Norway": ["Bergen", "Trondheim", "Stavanger"]}
UNSUPPORTED = ["Brazil", "Turkey", "Australia", "Japan"]
VARIANTS = {"United Kingdom": ["UK", "Great Britain", "england"], "Germany": ["Deutschland", "DE"], "Spain": ["Espana", "ES"], "Netherlands": ["Holland", "The Netherlands", "NL"], "Italy": ["Italia"], "Poland": ["Polska"], "Sweden": ["Sverige"], "Austria": ["Osterreich"], "Switzerland": ["Schweiz"], "Norway": ["Norge"]}
NON_EU = {"United Kingdom", "Switzerland", "Norway"}


def postcode(rng, country):
    d = lambda n: "".join(rng.choice("0123456789") for _ in range(n))
    L = lambda n: "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXY") for _ in range(n))
    return {"Germany": lambda: d(5), "France": lambda: d(5), "Spain": lambda: d(5), "Italy": lambda: d(5),
            "Netherlands": lambda: f"{d(4)} {L(2)}", "United Kingdom": lambda: f"{L(2)}{rng.randint(1, 9)} {rng.randint(1, 9)}{L(2)}",
            "Sweden": lambda: f"{d(3)} {d(2)}", "Poland": lambda: f"{d(2)}-{d(3)}", "Belgium": lambda: d(4),
            "Portugal": lambda: f"{d(4)}-{d(3)}", "Ireland": lambda: f"D0{rng.randint(1, 9)} {L(1)}{d(3)}", "Austria": lambda: d(4),
            "Denmark": lambda: d(4), "Switzerland": lambda: d(4), "Norway": lambda: d(4)}.get(country, lambda: d(5))()


def person(rng, target_len=None):
    first = rng.choice(FIRST)
    sur = "".join(rng.choice(SYL) for _ in range(rng.choice([2, 2, 3]))).capitalize()
    if target_len:
        while len(first) + 1 + len(sur) < target_len:
            sur += rng.choice(SYL)
        sur = sur[: target_len - len(first) - 1]
        if sur.endswith((" ", "-")) or len(sur) < 3:
            sur = sur.rstrip(" -") + "x"
        name = f"{first} {sur}"
        name = name + "n" * (target_len - len(name))
        return name
    return f"{first} {sur}"


class Gen:
    def __init__(self, cfg):
        self.cfg = cfg
        self.g = cfg["generator"]
        self.rng = random.Random(cfg["seed"])
        self.root = find_repo_root()
        self.plants = []          # (order_id, kind, expected_code, detail)
        self.events = []
        self.resolutions = []
        self.orders = []

    # ---- helpers
    def plant(self, order, kind, code="", detail=""):
        self.plants.append((order["id"], kind, code, detail))
        order["plants"].add(kind)

    def pick(self, n, pred, avoid=()):
        pool = [o for o in self.orders if pred(o) and not (o["plants"] & set(avoid))]
        self.rng.shuffle(pool)
        return pool[:n]

    def when(self):
        g = self.g
        d0 = datetime.strptime(g["order_window_start"], "%Y-%m-%d")
        d1 = datetime.strptime(g["order_window_end"], "%Y-%m-%d")
        day = d0 + timedelta(days=self.rng.randint(0, (d1 - d0).days))
        return day + timedelta(hours=self.rng.randint(7, 20), minutes=self.rng.randint(0, 59), seconds=self.rng.randint(0, 59))

    def zero_window(self):
        a, b = self.g["stock_zero_window"]
        return datetime.strptime(a, "%Y-%m-%d"), datetime.strptime(b, "%Y-%m-%d") + timedelta(days=1)

    # ---- orders
    def make_people(self, n, rows_start=1):
        out, used = [], set()
        for i in range(n):
            while True:
                no = f"{self.rng.randint(1, 99999):05d}"
                if no not in used:
                    used.add(no)
                    break
            out.append({"name": person(self.rng), "role_line": self.rng.choice(ROLES), "staff_no": no, "photo_ref": ""})
        return out

    def build_orders(self):
        g, rng = self.g, self.rng
        accts = {r["account_id"]: r for r in csv.DictReader(open(self.root / "data/out/accounts.csv", encoding="utf-8"))}
        custs = [r["account_id"] for r in csv.DictReader(open(self.root / "data/out/customers.csv", encoding="utf-8"))]
        zs, ze = self.zero_window()
        for i in range(1, g["orders"] + 1):
            oid = f"SO-{10000 + i}"
            t0 = self.when()
            guest = rng.random() < g["guest_share"]
            acc = None if guest else rng.choice(custs)
            country = "Germany" if guest else accts[acc]["country"]
            if guest or rng.random() < g["other_destination_share"]:
                if rng.random() < 0.5 or guest:
                    country = rng.choice(list(CITIES))
            company = f"Guest buyer G-{i:04d}" if guest else accts[acc]["name"]
            o = {"id": oid, "n": i, "t0": t0, "account": acc, "country": country, "plants": set(), "lines": [], "company": company}
            r = rng.random()
            kinds = []
            if r < g["share_badges_only"]:
                kinds = ["badge"]
            elif r < g["share_badges_only"] + g["share_with_terminals"] * 0.5:
                kinds = ["terminal"]
            else:
                kinds = ["badge", "terminal"]
            ln = 1
            for k in kinds:
                if k == "badge":
                    sku = rng.choice(["BADGE-STD", "BADGE-STD", "BADGE-PLUS"])
                    qty = rng.randint(g["badge_qty_min"], g["badge_qty_max"])
                    people = self.make_people(qty)
                    for j, p in enumerate(people, 1):
                        p["photo_ref"] = f"ph/{i:04d}/{ln * 100 + j:04d}.jpg"
                    o["lines"].append({"line_no": ln, "sku": sku, "qty": qty, "personalisation": people})
                else:
                    sku = rng.choice(["TERM-W1", "TERM-W1-POE"])
                    if sku == "TERM-W1-POE" and zs <= t0 < ze:
                        sku = "TERM-W1"
                    o["lines"].append({"line_no": ln, "sku": sku, "qty": rng.randint(1, g["terminal_qty_max"])})
                ln += 1
            o["ship_to"] = {"company": company, "line1": f"{rng.choice(STREETS)} {rng.randint(1, 140)}", "city": rng.choice(CITIES[country]), "postcode": postcode(rng, country), "country": country}
            o["customs"] = {"declared_value_eur": None, "tariff_code": "850219", "contact_role": "Facilities manager"} if country in NON_EU else None
            o["pay_delay"] = rng.randint(60, 600) if rng.random() < 0.9 else rng.randint(3600, 21600)
            o["create_lag"] = rng.randint(1, 90)
            self.orders.append(o)
        price = {k: v["unit_price_eur"] for k, v in self.cfg["catalogue"].items()}
        for o in self.orders:
            self.reprice(o, price)

    def reprice(self, o, price=None):
        price = price or {k: v["unit_price_eur"] for k, v in self.cfg["catalogue"].items()}
        o["total"] = round(sum(price[l["sku"]] * l["qty"] for l in o["lines"] if isinstance(l["qty"], int)), 2)
        if o["customs"] is not None:
            o["customs"]["declared_value_eur"] = o["total"]

    # ---- plants
    def apply_plants(self):
        g, rng, P = self.g, self.rng, self.g["planted"]
        has_badge = lambda o: any("personalisation" in l for l in o["lines"])
        badge_line = lambda o: next(l for l in o["lines"] if "personalisation" in l)
        free = lambda o: not o["plants"]
        late_ok = lambda o: o["t0"] < datetime(2026, 11, 18)
        res = self.resolutions

        def R(o, code, action, patch=None, hours_=None, **extra):
            res.append({"order_id": o["id"], "code": code, "action": action, "patch": patch or {}, "owner_hint": extra.pop("owner", ""), **extra, "delay_hours": hours_})

        # out of stock: dedicated orders inside the zero window
        zs, ze = self.zero_window()
        # re-purpose terminal-only free orders and move them into the window
        cands = [o for o in self.orders if free(o) and not has_badge(o)]
        rng.shuffle(cands)
        for o in cands[: P["out_of_stock"]]:
            o["t0"] = zs + timedelta(days=rng.randint(0, (ze - zs).days - 1), hours=rng.randint(8, 18), minutes=rng.randint(0, 59))
            o["lines"] = [{"line_no": 1, "sku": "TERM-W1-POE", "qty": rng.randint(2, 6)}]
            self.reprice(o)
            self.plant(o, "out_of_stock", "OUT_OF_STOCK", o["lines"][0]["sku"])
            R(o, "OUT_OF_STOCK", "stock_override", hours_=None)

        def go(kind, code, pred, fn, resolve=None, n=None, avoid=("out_of_stock",)):
            for o in self.pick(n if n is not None else P[kind], pred, avoid):
                detail = fn(o)
                self.plant(o, kind, code, detail or "")
                if resolve:
                    resolve(o)

        # postcode and photo can overlap on five orders
        def photo_missing(o):
            l = badge_line(o)
            k = rng.randrange(len(l["personalisation"]))
            l["personalisation"][k]["photo_ref"] = rng.choice(["", "  ", "TBC", "tbc"])
            return f"line {l['line_no']} row {k + 1}"
        def photo_res(o):
            l = badge_line(o)
            for k, p in enumerate(l["personalisation"]):
                if p["photo_ref"].strip().lower() in self.cfg["validation"]["photo_ref_placeholders"]:
                    R(o, "PHOTO_REF_MISSING", "patch", {f"lines.{o['lines'].index(l)}.personalisation.{k}.photo_ref": f"ph/{o['n']:04d}/{l['line_no'] * 100 + k + 1:04d}.jpg"}, owner="customer")
        go("photo_ref_missing", "PHOTO_REF_MISSING", lambda o: has_badge(o) and free(o), photo_missing, photo_res)

        def pc_missing(o):
            o["ship_to"]["postcode"] = rng.choice(["", " "])
            return "blank"
        both = [o for o in self.orders if "photo_ref_missing" in o["plants"]][:5]
        for o in both:
            o["ship_to"]["postcode"] = ""
            self.plant(o, "postcode_missing", "ADDR_POSTCODE_MISSING", "blank, with a second problem on the order")
            R(o, "ADDR_POSTCODE_MISSING", "patch", {"ship_to.postcode": postcode(rng, o["country"])}, owner="customer")
        go("postcode_missing", "ADDR_POSTCODE_MISSING", free, pc_missing, lambda o: R(o, "ADDR_POSTCODE_MISSING", "patch", {"ship_to.postcode": postcode(rng, o["country"])}, owner="customer"), n=P["postcode_missing"] - 5)

        def pc_ph(o):
            o["ship_to"]["postcode"] = rng.choice(["n/a", "-", "TBC"])
            return o["ship_to"]["postcode"]
        go("postcode_placeholder", "ADDR_POSTCODE_MISSING", free, pc_ph, lambda o: R(o, "ADDR_POSTCODE_MISSING", "patch", {"ship_to.postcode": postcode(rng, o["country"])}, owner="customer"))

        def pc_fmt(o):
            good = o["ship_to"]["postcode"]
            o["ship_to"]["postcode"] = good[:-1] if o["n"] % 2 else good + "0"
            o["good_postcode"] = good
            return f"postcode {o['ship_to']['postcode']!r} is not the shape of a {o['country']} postcode"
        go("postcode_wrong_format", "ADDR_POSTCODE_FORMAT", free, pc_fmt, lambda o: R(o, "ADDR_POSTCODE_FORMAT", "patch", {"ship_to.postcode": o["good_postcode"]}, owner="customer"))

        def c_ns(o):
            o["country"] = rng.choice(UNSUPPORTED)
            o["ship_to"]["country"] = o["country"]
            o["ship_to"]["city"] = "Capital"
            o["customs"] = None
            return o["country"]
        cns = [0]
        def cns_res(o):
            cns[0] += 1
            R(o, "COUNTRY_NOT_SHIPPED", "cancel" if cns[0] % 3 == 0 else "fail", owner="support")
        go("country_not_shipped", "COUNTRY_NOT_SHIPPED", free, c_ns, cns_res)

        def too_long(o):
            l = badge_line(o)
            k = rng.randrange(len(l["personalisation"]))
            l["personalisation"][k]["name"] = person(rng, rng.randint(29, 38))
            return f"line {l['line_no']} row {k + 1}"
        def long_res(o):
            l = badge_line(o)
            li = o["lines"].index(l)
            for k, p in enumerate(l["personalisation"]):
                if len(p["name"]) > 28:
                    R(o, "NAME_TOO_LONG", "patch", {f"lines.{li}.personalisation.{k}.name": p["name"].split()[0] + " " + p["name"].split()[-1][:12]}, owner="customer")
        go("name_too_long", "NAME_TOO_LONG", lambda o: has_badge(o) and free(o), too_long, long_res)

        def mismatch(o):
            l = badge_line(o)
            if rng.random() < 0.5 and len(l["personalisation"]) > 2:
                l["personalisation"].pop()
                d = "one row short"
            else:
                l["personalisation"] += self.make_people(2)
                for j, p in enumerate(l["personalisation"], 1):
                    p["photo_ref"] = p["photo_ref"] or f"ph/{o['n']:04d}/{l['line_no'] * 100 + j:04d}.jpg"
                d = "two rows too many"
            return d
        def mm_res(o):
            l = badge_line(o)
            R(o, "PERSONALISATION_COUNT", "patch", {f"lines.{o['lines'].index(l)}.qty": len(l["personalisation"])}, owner="customer")
        go("personalisation_mismatch", "PERSONALISATION_COUNT", lambda o: has_badge(o) and free(o), mismatch, mm_res)

        def dup_staff(o):
            l = badge_line(o)
            l["personalisation"][1]["staff_no"] = l["personalisation"][0]["staff_no"]
            return f"line {l['line_no']} rows 1 and 2"
        def dup_res(o):
            l = badge_line(o)
            R(o, "DUPLICATE_STAFF_NO", "patch", {f"lines.{o['lines'].index(l)}.personalisation.1.staff_no": f"{rng.randint(90000, 99999)}"}, owner="customer")
        go("duplicate_staff_no", "DUPLICATE_STAFF_NO", lambda o: has_badge(o) and free(o) and badge_line(o)["qty"] >= 3, dup_staff, dup_res)

        def staff_fmt(o):
            l = badge_line(o)
            l["personalisation"][0]["staff_no"] = rng.choice(["12 345", "A#1", "12345678901"])
            return f"line {l['line_no']} row 1"
        def sf_res(o):
            l = badge_line(o)
            R(o, "STAFF_NO_FORMAT", "patch", {f"lines.{o['lines'].index(l)}.personalisation.0.staff_no": "77001"}, owner="customer")
        go("staff_no_format", "STAFF_NO_FORMAT", lambda o: has_badge(o) and free(o), staff_fmt, sf_res)

        def qty_bad(o):
            l = badge_line(o)
            l["_true_qty"] = l["qty"]
            l["qty"] = rng.choice([0, "twelve", 900])
            return repr(l["qty"])
        def q_res(o):
            l = badge_line(o)
            R(o, "QTY_OUT_OF_RANGE", "patch", {f"lines.{o['lines'].index(l)}.qty": len(l["personalisation"])}, owner="support")
        go("qty_out_of_range", "QTY_OUT_OF_RANGE", lambda o: has_badge(o) and free(o), qty_bad, q_res)

        # customs
        def customs_missing(o):
            if rng.random() < 0.5:
                o["customs"] = None
                return "no customs block"
            o["customs"]["tariff_code"] = ""
            return "tariff code blank"
        def cu_res(o):
            R(o, "CUSTOMS_MISSING", "patch", {"customs": {"declared_value_eur": o["total"], "tariff_code": "850219", "contact_role": "Facilities manager"}}, owner="customer")
        def to_non_eu(o):
            o["country"] = rng.choice(sorted(NON_EU))
            o["ship_to"]["country"] = o["country"]
            o["ship_to"]["city"] = rng.choice(CITIES[o["country"]])
            o["ship_to"]["postcode"] = postcode(rng, o["country"])
            o["customs"] = {"declared_value_eur": o["total"], "tariff_code": "850219", "contact_role": "Facilities manager"}
        pool = self.pick(P["customs_missing"], free, ("out_of_stock",))
        for o in pool:
            if o["country"] not in NON_EU:
                to_non_eu(o)
            d = customs_missing(o)
            self.plant(o, "customs_missing", "CUSTOMS_MISSING", d)
            cu_res(o)

        # name look-alikes that must NOT alert
        for o in self.pick(P["name_at_limit"], lambda o: has_badge(o) and free(o), ()):
            l = badge_line(o)
            l["personalisation"][0]["name"] = person(rng, 28)
            self.plant(o, "name_at_limit", "", "name of exactly 28 characters, valid")
        for o in self.pick(P["name_padded_ok"], lambda o: has_badge(o) and free(o), ()):
            l = badge_line(o)
            l["personalisation"][0]["name"] = "   " + person(rng, 26) + "   "
            self.plant(o, "name_padded_ok", "", "26 characters plus padding, valid after trim")

        # autofix plants (orders stay otherwise clean)
        def ws(o):
            f = rng.choice(["city", "line1", "name"])
            if f == "name" and has_badge(o):
                badge_line(o)["personalisation"][0]["name"] = "  " + badge_line(o)["personalisation"][0]["name"] + " "
            else:
                o["ship_to"][f if f != "name" else "city"] = " " + o["ship_to"][f if f != "name" else "city"] + "  "
        for o in self.pick(P["fix_whitespace"], lambda o: free(o) or o["plants"] <= {"name_at_limit"}, ()):
            ws(o)
            self.plant(o, "fix_whitespace", "autofix:trim_whitespace")
        for o in self.pick(P["fix_country"], lambda o: o["country"] in VARIANTS and free(o), ()):
            o["ship_to"]["country"] = rng.choice(VARIANTS[o["country"]])
            self.plant(o, "fix_country", "autofix:normalise_country", o["ship_to"]["country"])
        for o in self.pick(P["fix_name_case"], lambda o: has_badge(o) and free(o), ()):
            l = badge_line(o)
            p = l["personalisation"][-1]
            p["name"] = p["name"].upper() if rng.random() < 0.5 else p["name"].lower()
            self.plant(o, "fix_name_case", "autofix:title_case_name", p["name"])
        for o in self.pick(P["fix_postcode_case"], lambda o: o["country"] in ("United Kingdom", "Netherlands", "Ireland") and free(o), ()):
            o["ship_to"]["postcode"] = o["ship_to"]["postcode"].lower()
            self.plant(o, "fix_postcode_case", "autofix:upper_postcode", o["ship_to"]["postcode"])
        for o in self.pick(P["skip_name_case"], lambda o: has_badge(o) and free(o), ()):
            l = badge_line(o)
            l["personalisation"][0]["name"] = rng.choice(["RUAIRI O'BRANDT", "KIRSTEN MCVALE", "ANNA MACLORE", "SEAN MCDORN", "MAEVE O'KESTER", "JOSS MACVEK"])
            self.plant(o, "skip_name_case", "autofix_skipped:title_case_name", l["personalisation"][0]["name"])

        # account not found
        def acc(o):
            o["account"] = rng.choice(["A9999", "A0000", "X0042", "A12345"])
            return o["account"]
        real = {r["account_id"] for r in csv.DictReader(open(self.root / "data/out/accounts.csv", encoding="utf-8"))}
        go("account_not_found", "ACCOUNT_NOT_FOUND", lambda o: o["account"] in real and free(o), acc, lambda o: R(o, "ACCOUNT_NOT_FOUND", "acknowledge", owner="support"), avoid=())

    def apply_payment_and_event_plants(self):
        g, rng, P = self.g, self.rng, self.g["planted"]
        free_pay = lambda o: not (o["plants"] - {"fix_whitespace", "fix_country", "fix_name_case", "fix_postcode_case", "name_at_limit", "name_padded_ok", "skip_name_case", "account_not_found"})
        late_ok = lambda o: o["t0"] < datetime(2026, 11, 16)
        R = lambda o, code, action, patch=None, **kw: self.resolutions.append({"order_id": o["id"], "code": code, "action": action, "patch": patch or {}, "delay_hours": None, **kw})
        for o in self.orders:
            o["payments"] = [("1", o["total"], o["pay_delay"])]
            o["edits"], o["cancel"] = [], None
        for o in self.pick(P["paid_twice"], lambda o: free_pay(o) and late_ok(o), ()):
            o["payments"].append(("2", o["total"], o["pay_delay"] + rng.randint(120, 1800)))
            self.plant(o, "paid_twice", "DOUBLE_PAYMENT", "same amount captured twice, different payment ids")
            R(o, "DOUBLE_PAYMENT", "acknowledge", owner="finance")
        for o in self.pick(P["payment_amount_mismatch"], lambda o: free_pay(o) and late_ok(o) and o["total"] > 50, ()):
            short = round(o["total"] - rng.choice([5.0, 12.5, 30.0]), 2)
            o["payments"] = [("1", short, o["pay_delay"])]
            self.plant(o, "payment_amount_mismatch", "PAYMENT_AMOUNT_MISMATCH", f"captured {short}, total {o['total']}")
            R(o, "PAYMENT_AMOUNT_MISMATCH", "add_payment", payment={"payment_id": f"PAY-{o['id']}-2", "amount_eur": round(o["total"] - short, 2)}, owner="finance")
        free_np = lambda o: free_pay(o) and late_ok(o) and not (o["plants"] & {"paid_twice", "payment_amount_mismatch"})
        for i, o in enumerate(self.pick(P["payment_not_captured"], free_np, ())):
            o["payments"] = []
            self.plant(o, "payment_not_captured", "PAYMENT_NOT_CAPTURED", "no capture event")
            if i < 7:
                R(o, "PAYMENT_NOT_CAPTURED", "cancel", owner="finance")
        for o in self.pick(P["late_payment"], free_np, ()):
            o["payments"] = [("1", o["total"], rng.randint(50, 70) * 3600)]
            self.plant(o, "late_payment", "", "captured 50 to 70 hours after the order, so the 48 hour flag is a false alarm")
        # edits and cancels
        noprob = lambda o: free_pay(o) and late_ok(o) and o["payments"] and not (o["plants"] & {"paid_twice", "payment_amount_mismatch", "payment_not_captured", "late_payment"})
        for o in self.pick(P["benign_edit"], noprob, ()):
            o["edits"].append({"rev": 2, "after": rng.randint(180, 1500), "changes": {"ship_to.line1": f"{rng.choice(STREETS)} {rng.randint(1, 140)}"}})
            self.plant(o, "benign_edit", "", "address line edited before the cut-off")
        for o in self.pick(P["stale_edit"], noprob, ("benign_edit",)):
            o["edits"].append({"rev": 3, "after": 300, "changes": {"ship_to.line1": f"{rng.choice(STREETS)} {rng.randint(1, 140)}"}, "recv_delay": 0})
            o["edits"].append({"rev": 2, "after": 240, "changes": {"ship_to.line1": f"{rng.choice(STREETS)} {rng.randint(1, 140)}"}, "recv_delay": 900})
            self.plant(o, "stale_edit", "", "edit rev 2 arrives after rev 3 and must be ignored")
        for o in self.pick(P["edit_after_submission"], noprob, ("benign_edit", "stale_edit")):
            o["edits"].append({"rev": 2, "after": rng.randint(4, 7) * 86400, "changes": {"ship_to.line1": f"{rng.choice(STREETS)} {rng.randint(1, 140)}"}})
            self.plant(o, "edit_after_submission", "EDIT_AFTER_SUBMISSION", "address edited days after paying")
            R(o, "EDIT_AFTER_SUBMISSION", "acknowledge", owner="support")
        for o in self.pick(P["cancel_before_submission"], noprob, ("benign_edit", "stale_edit", "edit_after_submission")):
            o["cancel"] = {"after": o["pay_delay"] + rng.randint(300, 3000)}
            self.plant(o, "cancel_before_submission", "", "cancelled shortly after payment")
        for o in self.pick(P["cancel_after_submission"], noprob, ("benign_edit", "stale_edit", "edit_after_submission", "cancel_before_submission")):
            o["cancel"] = {"after": o["pay_delay"] + rng.randint(26, 60) * 3600}
            self.plant(o, "cancel_after_submission", "CANCEL_TOO_LATE", "cancelled about 1 to 2 days after payment. The vendor decides, so either a refusal or an accepted cancel is correct")
            R(o, "CANCEL_TOO_LATE", "acknowledge", owner="finance")
        # event order plants
        n = P["out_of_order"]
        pools = {}
        for kind, share, pred in (("payment_before_create", 0.6, lambda o: bool(o["payments"])), ("edit_before_create", 0.24, lambda o: any(e["rev"] == 2 and "recv_delay" not in e for e in o["edits"]) and "stale_edit" not in o["plants"]), ("cancel_before_create", 0.16, lambda o: o["cancel"] is not None)):
            pools[kind] = [o for o in self.orders if pred(o)]
            rng.shuffle(pools[kind])
            for o in pools[kind][: round(n * share)]:
                o["delay_create"] = rng.randint(20, 60) * 60
                self.plant(o, "out_of_order", "", kind)
                o["ooo_kind"] = kind

    # ---- events
    def build_events(self):
        rng = self.rng
        seq = 0
        def ev(o, typ, occurred, payload, recv_lag=None):
            nonlocal seq
            seq += 1
            lag = recv_lag if recv_lag is not None else rng.randint(1, 90)
            self.events.append({"event_id": f"EV-{seq:06d}", "order_id": o["id"], "type": typ, "occurred_at": iso(occurred), "received_at": iso(occurred + timedelta(seconds=lag)), "payload": payload})
        for o in self.orders:
            payload = {"customer_ref": o["account"], "ship_to": o["ship_to"], "lines": o["lines"], "total_eur": o["total"], "customs": o["customs"], "rev": 1}
            payload["lines"] = [{k: v for k, v in l.items() if not k.startswith("_")} for l in o["lines"]]
            kind = o.get("ooo_kind")
            ev(o, "order_created", o["t0"], payload, recv_lag=o.get("delay_create", o["create_lag"]))
            for (pid, amt, delay) in o["payments"]:
                ev(o, "payment_captured", o["t0"] + timedelta(seconds=delay), {"payment_id": f"PAY-{o['id']}-{pid}", "amount_eur": amt})
            for e in o["edits"]:
                ch = e["changes"]
                ev(o, "order_edited", o["t0"] + timedelta(seconds=e["after"]), {"rev": e["rev"], "changes": ch}, recv_lag=e.get("recv_delay"))
            if o["cancel"]:
                ev(o, "order_cancelled", o["t0"] + timedelta(seconds=o["cancel"]["after"]), {"reason": "buyer request"})
        # duplicates
        base = list(self.events)
        for e in rng.sample(base, self.g["planted"]["duplicate_events"]):
            d = dict(e)
            d["received_at"] = iso(datetime.strptime(e["received_at"], FMT) + timedelta(seconds=rng.randint(5, 900)))
            self.events.append(d)
            self.plants.append((e["order_id"], "duplicate_event", "", e["event_id"]))
        self.events.sort(key=lambda e: (e["received_at"], e["event_id"]))

    # ---- people delay, vendor plan
    def finish_resolutions(self):
        rng, P = self.rng, self.cfg["people"]
        for r in self.resolutions:
            hint = r.pop("owner_hint", "")
            lo, hi = P[(hint or "support") + "_hours"]
            r["delay_hours"] = rng.randint(lo, hi)
            if r["code"] == "OUT_OF_STOCK":
                r["delay_hours"] = rng.randint(40, 330)
            if hint == "customer" and rng.random() < P["silent_share"]:
                r["action"] = "silent"
                r["patch"] = {}

    def vendor_plan(self):
        rng, P = self.rng, self.g["planted"]
        quiet = lambda o: not (o["plants"] - {"fix_whitespace", "fix_country", "fix_name_case", "fix_postcode_case", "name_at_limit", "name_padded_ok", "skip_name_case", "duplicate_event", "benign_edit", "account_not_found"}) and o["payments"] and o["t0"] < datetime(2026, 11, 10) and o["cancel"] is None and not o["edits"]
        plan = {"unreachable": [["2026-10-08T13:00:00", "2026-10-09T06:00:00"], ["2026-11-12T10:00:00", "2026-11-14T12:00:00"]],
                "file_truncated_days": ["2026-10-20"], "lost_response_days": [], "partial": {}, "overship": [], "dup_tracking": [], "dup_update_orders": [], "ghost_jobs": [], "unreadable_photo_refs": []}
        for kind, n, never in (("vendor_partial_complete", P["vendor_partial_complete"], False), ("vendor_partial_never", P["vendor_partial_never"], True)):
            for o in self.pick(n, lambda o: quiet(o) and any(l["qty"] >= 6 for l in o["lines"]), ()):
                plan["partial"][o["id"]] = {"first_share": 0.6, "complete": not never}
                self.plant(o, kind, "stuck_in_state" if never else "", "vendor ships 60 percent first" + (", the rest never arrives" if never else ", the rest follows"))
        for o in self.pick(P["vendor_overship"], lambda o: quiet(o) and any(l["qty"] >= 3 for l in o["lines"]) and o["id"] not in plan["partial"], ()):
            plan["overship"].append(o["id"])
            self.plant(o, "vendor_overship", "shipped_more_than_ordered", "vendor ships one more than ordered")
        pair = self.pick(2, lambda o: quiet(o) and o["id"] not in plan["partial"] and o["id"] not in plan["overship"], ())
        if len(pair) == 2:
            plan["dup_tracking"] = [pair[0]["id"], pair[1]["id"]]
            self.plant(pair[1], "vendor_dup_tracking", "TRACKING_CONFLICT", "vendor reuses a tracking number")
            self.plant(pair[0], "vendor_dup_tracking_first", "", "owner of the original tracking number")
            self.resolutions.append({"order_id": pair[1]["id"], "code": "TRACKING_CONFLICT", "action": "acknowledge", "patch": {}, "delay_hours": rng.randint(2, 30)})
        for o in self.pick(P["vendor_dup_update"], lambda o: quiet(o) and o["id"] not in plan["partial"] and o["id"] not in plan["dup_tracking"], ()):
            plan["dup_update_orders"].append(o["id"])
            self.plant(o, "vendor_dup_update", "", "vendor delivers one status update twice")
        plan["ghost_jobs"].append({"key": "SO-99001:1:r0", "qty": 3, "ship_at": "2026-10-30T10:00:00"})
        self.plants.append(("SO-99001", "vendor_ghost_job", "shipped_no_order", "vendor ships a job for an order the shop never had"))
        days = sorted({(o["t0"] + timedelta(days=1)).strftime("%Y-%m-%d") for o in self.orders if o["t0"] < datetime(2026, 11, 20)})
        plan["lost_response_days"] = sorted(rng.sample(days, P["vendor_lost_response_days"]))
        for d in plan["lost_response_days"]:
            self.plants.append(("", "vendor_lost_response", "", d))
        # unreadable photos: pick badge orders with a normal photo ref, to be seen only by the vendor
        for o in self.pick(P["photo_unreadable"], lambda o: has_badge_line(o) and quiet(o) and o["id"] not in plan["partial"] and o["id"] not in plan["overship"] and o["id"] not in plan["dup_tracking"], ()):
            l = next(x for x in o["lines"] if "personalisation" in x)
            k = rng.randrange(len(l["personalisation"]))
            ref = l["personalisation"][k]["photo_ref"]
            plan["unreadable_photo_refs"].append(ref)
            self.plant(o, "photo_unreadable", "VENDOR_REJECTED_LINE", ref)
            li = o["lines"].index(l)
            self.resolutions.append({"order_id": o["id"], "code": "VENDOR_REJECTED_LINE", "action": "patch", "patch": {f"lines.{li}.personalisation.{k}.photo_ref": ref.replace(".jpg", ".png")}, "delay_hours": rng.randint(12, 100)})
        for w in plan["unreachable"]:
            self.plants.append(("", "vendor_outage", "", f"{w[0]} to {w[1]}"))
        self.plants.append(("", "vendor_file_rejected", "", "file truncated on 2026-10-20, first attempt"))
        return plan

    def write(self, inputs, answer):
        inputs.mkdir(parents=True, exist_ok=True)
        answer.mkdir(parents=True, exist_ok=True)
        with open(inputs / "order_events.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for e in self.events:
                f.write(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n")
        with open(inputs / "catalogue.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["sku", "title", "kind", "unit_price_eur"])
            for k, v in self.cfg["catalogue"].items():
                w.writerow([k, v["title"], v["kind"], f"{v['unit_price_eur']:.2f}"])
        zs, ze = self.zero_window()
        with open(inputs / "stock_levels.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["sku", "from_date", "on_hand"])
            for sku, n in self.g["stock_start"].items():
                w.writerow([sku, self.g["order_window_start"], n])
            w.writerow(["TERM-W1-POE", zs.strftime("%Y-%m-%d"), 0])
            w.writerow(["TERM-W1-POE", ze.strftime("%Y-%m-%d"), self.g["stock_after_window"]["TERM-W1-POE"]])
        with open(inputs / "resolutions.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for r in sorted(self.resolutions, key=lambda r: (r["order_id"], r["code"])):
                f.write(json.dumps(r, sort_keys=True) + "\n")
        with open(inputs / "vendor_faults.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.fault_plan, f, indent=1, sort_keys=True)
            f.write("\n")
        with open(answer / "planted.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["order_id", "kind", "expected_code", "detail"])
            for row in sorted(self.plants, key=lambda r: (r[1], r[0], r[3])):
                w.writerow(row)


def has_badge_line(o):
    return any("personalisation" in l for l in o["lines"])


def generate(cfg, inputs_dir, answer_dir):
    g = Gen(cfg)
    g.build_orders()
    g.apply_plants()
    g.apply_payment_and_event_plants()
    g.build_events()
    g.fault_plan = g.vendor_plan()
    g.finish_resolutions()
    g.write(Path(inputs_dir), Path(answer_dir))
    return g
