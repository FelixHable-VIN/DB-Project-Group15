#!/usr/bin/env python3
"""Generate 02_sample_data.sql: a small, realistic, deterministic data set.

All organisation, vendor, product and person names are fictional.
Reference date ("today") = 2026-12-18. Re-run: python3 gen_sample_data.py > ../02_sample_data.sql
Bulk data (~50,000 surgeries) for performance tests is a separate generator.
"""
import random, hashlib
from datetime import date, datetime, timedelta

rnd = random.Random(15)            # group 15 -> reproducible
TODAY = date(2026, 12, 18)
out = []
def emit(s=""): out.append(s)
def q(v):
    if v is None: return "NULL"
    if isinstance(v, bool): return "TRUE" if v else "FALSE"
    if isinstance(v, (int,)): return str(v)
    if isinstance(v, datetime): return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(v, date): return "'" + v.isoformat() + "'"
    if isinstance(v, Raw): return v.s
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"
class Raw:
    def __init__(self, s): self.s = s
def insert(table, cols, rows):
    if not rows: return
    emit(f"INSERT INTO {table} ({', '.join(cols)}) VALUES")
    emit(",\n".join("  (" + ", ".join(q(v) for v in r) + ")" for r in rows) + ";")
    emit()

# ------------------------------------------------------------ departments
depts = [  # id, code, name, building, ext
 (1,"ORTH","Orthopaedics & Trauma","Building A",  "2101"),
 (2,"CARD","Interventional Cardiology","Building B","2201"),
 (3,"CTS","Cardiothoracic Surgery","Building B",  "2301"),
 (4,"NSURG","Neurosurgery & Spine","Building A",  "2401"),
 (5,"VASC","Vascular Surgery","Building B",       "2501"),
 (6,"ANES","Anaesthesiology","Building A",        "2601"),
]
# ------------------------------------------------------------ staff
LAST = ["Nguyen","Tran","Le","Pham","Hoang","Huynh","Phan","Vu","Vo","Dang","Bui","Do","Ho","Ngo","Duong","Ly"]
MID_F = ["Thi","Ngoc","Thu","Thanh","Minh"]; MID_M = ["Van","Duc","Quang","Minh","Huu","Thanh"]
GIV_F = ["Lan","Huong","Mai","Linh","Trang","Thao","Ha","Anh","Ngan","Vy","Yen","Phuong","Hanh"]
GIV_M = ["Hung","Tuan","Long","Nam","Khoa","Phuc","Dung","Son","Bao","Quan","Hieu","Tai","Cuong"]
def vn_name(sex):
    if sex == "F": return rnd.choice(MID_F) + " " + rnd.choice(GIV_F), rnd.choice(LAST)
    return rnd.choice(MID_M) + " " + rnd.choice(GIV_M), rnd.choice(LAST)
def ascii_slug(s): return s.lower().replace(" ", ".")

staff = []   # dicts
plan = {1:(4,1,3), 2:(3,0,2), 3:(2,1,2), 4:(2,0,2), 5:(2,0,2), 6:(0,0,0)}  # surgeons, assistants, nurses
used_emails = set()
def add_staff(dept, typ, sup):
    sid = len(staff) + 1
    sex = rnd.choice("FM")
    first, last = vn_name(sex)
    base = ascii_slug(first.split()[-1] + "." + last)
    email = base + "@hospital.example"; n = 2
    while email in used_emails: email = f"{base}{n}@hospital.example"; n += 1
    used_emails.add(email)
    prefix = {"SURGEON":"BS","ASSISTANT":"BS","ANAESTHETIST":"BS","NURSE":"DD"}[typ]
    staff.append(dict(id=sid, dept=dept, sup=sup, first=first, last=last, type=typ,
        lic=f"{prefix}-{rnd.randint(100000,999999)}", email=email,
        phone="09" + "".join(str(rnd.randint(0,9)) for _ in range(8)),
        hire=date(rnd.randint(2008,2023), rnd.randint(1,12), rnd.randint(1,28))))
    return sid
heads = {}
for d in depts:
    did = d[0]
    head = add_staff(did, "ANAESTHETIST" if did == 6 else "SURGEON", None)
    heads[did] = head
    s, a, n = plan[did]
    for _ in range(s): add_staff(did, "SURGEON", head)
    for _ in range(a): add_staff(did, "ASSISTANT", head)
    for _ in range(n): add_staff(did, "NURSE", head)
    if did == 6:
        for _ in range(5): add_staff(6, "ANAESTHETIST", head)
staff[-1]["active"] = False   # one former employee
def by(dept=None, typ=None):
    return [s["id"] for s in staff if (dept is None or s["dept"]==dept) and (typ is None or s["type"]==typ) and s.get("active", True)]

# ------------------------------------------------------------ operating rooms
ors = [ (1,"OR-01",1,3,False),(2,"OR-02",1,3,False),(3,"OR-03",3,4,True),
        (4,"OR-04",4,3,False),(5,"OR-05",5,4,True),(6,"CATH-01",2,2,True),(7,"OR-06",None,3,False) ]
dept_ors = {1:[1,2], 2:[6], 3:[3], 4:[4], 5:[5]}

# ------------------------------------------------------------ vendors / products
vendors = [ (1,"Helvetia Orthopaedics AG","CH","service@helvetia-ortho.example","+41 31 555 0101"),
            (2,"NovaPulse Cardiac Inc.","US","field.safety@novapulse.example","+1 612 555 0142"),
            (3,"Saigon MedTech JSC","VN","sales@saigonmedtech.example","+84 28 5555 0199"),
            (4,"Kyoto Spine Systems K.K.","JP","info@kyotospine.example","+81 75 555 0123"),
            (5,"Rhein Vascular GmbH","DE","vigilance@rheinvascular.example","+49 211 555 0177") ]
# id, vendor, catalog, gtin, name, category, class, shelf_life_years
products = [
 (1,1,"HX-STEM-12","07612345000012","HX Cementless Femoral Stem, size 12","HIP","III",5),
 (2,1,"HX-CUP-52", "07612345000029","HX Acetabular Cup with PE Liner, 52 mm","HIP","III",5),
 (3,1,"KN-FEM-3",  "07612345000036","Kinetix Total Knee Femoral Component, size 3","KNEE","III",5),
 (4,1,"KN-TIB-3",  "07612345000043","Kinetix Tibial Tray with Insert, size 3","KNEE","III",5),
 (5,3,"TR-PL-08",  "08931234000015","Locking Compression Plate, 8-hole","TRAUMA","IIb",5),
 (6,3,"TR-NL-936", "08931234000022","Intramedullary Tibial Nail 9 x 360 mm","TRAUMA","IIb",5),
 (7,2,"PM-DR200",  "00812345000017","DR200 Dual-Chamber Pacemaker","CARDIAC","III",2),
 (8,2,"LD-58",     "00812345000024","Bipolar Pacing Lead, 58 cm","CARDIAC","III",2),
 (9,2,"HV-AO23",   "00812345000031","Mechanical Aortic Heart Valve, 23 mm","CARDIAC","III",5),
 (10,4,"PS-6545",  "04912345000019","Pedicle Screw 6.5 x 45 mm","SPINE","IIb",5),
 (11,4,"CG-L10",   "04912345000026","Lumbar Interbody Cage, 10 mm","SPINE","IIb",5),
 (12,5,"DES-3018", "04012345000011","Drug-Eluting Coronary Stent 3.0 x 18 mm","VASCULAR","III",2),
 (13,5,"SG-AAA26", "04012345000028","Abdominal Aortic Stent Graft, 26 mm","VASCULAR","III",3),
]
P = {p[0]: p for p in products}
# ------------------------------------------------------------ lots
lots = []   # dict id, product, number, mfg, exp, rec
mfg_dates = [date(2024,3,4), date(2024,11,18), date(2025,2,10), date(2025,9,15), date(2026,4,20)]
for p in products:
    for i, m in enumerate(mfg_dates):
        m2 = m + timedelta(days=rnd.randint(0,20))
        years = p[7]
        exp = date(m2.year + years, m2.month, min(m2.day, 28))
        rec = m2 + timedelta(days=rnd.randint(30, 75))
        code = p[2].split("-")[0]
        lots.append(dict(id=len(lots)+1, product=p[0], number=f"{code}{m2:%y%m}-{rnd.randint(100,999)}{'ABCDE'[i]}",
                         mfg=m2, exp=exp, rec=rec, used=0, cap=0))
def lot_of(product, mfg_index): return lots[(product-1)*5 + mfg_index]

# recalls: id, vendor, ref, title, reason, class, issued, status, closed, [lot ids]
recalls = [
 (1,5,"RV-FSN-2025-07","DES-3018 stent: incorrect diameter on outer carton",
  "Outer carton of the affected lot is labelled 3.5 mm although the device is 3.0 mm. Device itself conforms to specification.",
  "III", date(2025,8,12), "CLOSED", date(2025,10,1), [lot_of(12,0)["id"]]),
 (2,1,"HX-FSCA-2026-03","HX Acetabular Cup: liner locking mechanism may disengage",
  "Increased reports of polyethylene liner dissociation from the HX cup shell, which can lead to dislocation and revision surgery.",
  "II", date(2026,10,6), "OPEN", None, [lot_of(2,2)["id"], lot_of(2,3)["id"]]),
 (3,2,"NP-URG-2026-11","DR200 pacemaker: premature battery depletion",
  "A capacitor defect can cause rapid battery depletion without prior elective replacement indicator. Patients must be checked within 30 days.",
  "I", date(2026,11,20), "OPEN", None, [lot_of(7,1)["id"]]),
]
recall_issue = {}   # lot_id -> issued date
for r in recalls:
    for l in r[9]: recall_issue[l] = r[6]

# ------------------------------------------------------------ patients
PROV = ["001","079","048","031","092","036","038","040"]   # province codes (CCCD)
STREETS = ["Tran Hung Dao","Le Loi","Nguyen Trai","Hai Ba Trung","Ly Thuong Kiet","Kim Ma","Lang Ha","Giai Phong"]
DIST = ["Hoan Kiem","Ba Dinh","Dong Da","Cau Giay","Hai Ba Trung","Long Bien","Gia Lam","Thanh Xuan"]
patients = []
nids = set()
for i in range(1, 71):
    sex = "F" if rnd.random() < 0.48 else "M"
    first, last = vn_name(sex)
    dob = date(rnd.randint(1938, 1996), rnd.randint(1,12), rnd.randint(1,28))
    century = (0 if sex=="M" else 1) + (0 if dob.year < 2000 else 2)
    while True:
        nid = rnd.choice(PROV) + str(century) + f"{dob.year%100:02d}" + f"{rnd.randint(0,999999):06d}"
        if nid not in nids: nids.add(nid); break
    iv = "".join(rnd.choice("0123456789ABCDEF") for _ in range(32))
    patients.append(dict(id=i, mrn=f"MRN{2400000+i*37:07d}", nid=nid, iv=iv, first=first, last=last, dob=dob, sex=sex,
        phone="09" + "".join(str(rnd.randint(0,9)) for _ in range(8)),
        addr=f"{rnd.randint(1,250)} {rnd.choice(STREETS)}, {rnd.choice(DIST)}, Ha Noi",
        created=datetime(2024,12,1) + timedelta(days=rnd.randint(0,700), minutes=rnd.randint(0,600))))

# ------------------------------------------------------------ procedures
# dept, name, code, hours, item spec [(product, qty, site)], weight
PROCS = [
 (1,"Total hip arthroplasty, left","0SR90J9",2.5,[(1,1,"left hip"),(2,1,"left hip")],3),
 (1,"Total hip arthroplasty, right","0SRB0J9",2.5,[(1,1,"right hip"),(2,1,"right hip")],3),
 (1,"Total knee arthroplasty, right","0SRC0J9",2.0,[(3,1,"right knee"),(4,1,"right knee")],3),
 (1,"ORIF distal radius fracture","0PSJ04Z",1.5,[(5,1,"left forearm")],2),
 (1,"Intramedullary nailing, tibial shaft","0QSG06Z",2.0,[(6,1,"right tibia")],2),
 (2,"Dual-chamber pacemaker implantation","0JH606Z",1.5,[(7,1,"left pectoral"),(8,2,"right atrium / right ventricle")],3),
 (2,"PCI with drug-eluting stent, LAD","02703DZ",1.5,[(12,1,"LAD")],4),
 (3,"Aortic valve replacement, mechanical","02RF0JZ",4.5,[(9,1,"aortic valve")],2),
 (4,"Lumbar spinal fusion L4-L5","0SG00AJ",4.0,[(10,4,"L4-L5"),(11,1,"L4-L5")],2),
 (5,"Endovascular aneurysm repair (EVAR)","04V03DZ",3.0,[(13,1,"infrarenal aorta")],2),
]
SLOTS = [(8,0),(13,0)]
qty_per_use = {}
for pr in PROCS:
    for prod, qty, _ in pr[4]: qty_per_use[prod] = max(qty_per_use.get(prod, 0), qty)
for l in lots:                             # delivery size of each lot
    l["cap"] = rnd.randint(12, 20) * qty_per_use[l["product"]]
# ------------------------------------------------------------ surgeries
surgeries, team, items, followups = [], [], [], []
busy_or, busy_staff, had_proc = set(), set(), set()
serial_counter = {}
def new_item(lot, status, surgery=None, site=None):
    serial_counter[lot["id"]] = serial_counter.get(lot["id"], 0) + 1
    sn = f"SN{lot['number'].split('-')[0]}{lot['id']:02d}{serial_counter[lot['id']]:04d}"
    it = dict(id=len(items)+1, lot=lot["id"], sn=sn, status=status, surgery=surgery, site=site)
    items.append(it); return it
def eligible_lot(product, day):
    c = [l for l in lots if l["product"]==product and l["rec"] < day and l["exp"] > day
         and not (l["id"] in recall_issue and recall_issue[l["id"]] <= day)]
    c.sort(key=lambda l: l["exp"])          # FEFO: first expiry, first out
    for l in c:                             # limited delivery size per lot
        if l["used"] < l["cap"]:
            l["used"] += 1; return l
    raise RuntimeError(f"no stock for product {product} on {day}")

def schedule(proc, day, status, patient=None, urgency="ELECTIVE", slot=None, or_id=None):
    dept = proc[0]
    for _ in range(200):
        s = slot or rnd.choice(SLOTS)
        o = or_id or rnd.choice(dept_ors[dept])
        if (o, day, s) in busy_or: slot = None; or_id = None; day += timedelta(days=1); continue
        lead_pool = [x for x in by(dept,"SURGEON") if (x,day,s) not in busy_staff]
        anes_pool = [x for x in by(6,"ANAESTHETIST") if (x,day,s) not in busy_staff]
        nurse_pool = [x for x in by(dept,"NURSE") if (x,day,s) not in busy_staff]
        if len(lead_pool) < 2 or not anes_pool or len(nurse_pool) < 2:
            day += timedelta(days=1); continue
        break
    start = datetime(day.year, day.month, day.day, *s) + timedelta(minutes=rnd.choice([0,15,30]))
    end = start + timedelta(minutes=int(proc[3]*60) + rnd.choice([-15,0,15,30]))
    # a patient gets each kind of implant procedure at most once (revision excepted)
    pid = patient or rnd.choice([p["id"] for p in patients
                                 if (p["id"], proc[2][:4]) not in had_proc])
    had_proc.add((pid, proc[2][:4]))
    sid = len(surgeries) + 1
    surgeries.append(dict(id=sid, patient=pid, or_id=o, dept=dept, name=proc[1], code=proc[2],
        urgency=urgency, status=status, start=start, end=end, proc=proc,
        created=start - timedelta(days=rnd.randint(3,30))))
    busy_or.add((o, day, s))
    lead = rnd.choice(lead_pool); lead_pool.remove(lead)
    members = [(lead,"LEAD_SURGEON"), (rnd.choice(lead_pool + by(dept,"ASSISTANT")),"ASSISTANT_SURGEON"),
               (rnd.choice(anes_pool),"ANAESTHETIST")]
    n1, n2 = rnd.sample(nurse_pool, 2)
    members += [(n1,"SCRUB_NURSE"), (n2,"CIRCULATING_NURSE")]
    seen = set()
    for m, role in members:
        if m in seen: continue
        seen.add(m); team.append((sid, m, role)); busy_staff.add((m, day, s))
    if status == "COMPLETED":
        for prod, qty, site in proc[4]:
            for _ in range(qty):
                lot = eligible_lot(prod, day)
                new_item(lot, "IMPLANTED", sid, site)
    return surgeries[-1]

weights = [p[5] for p in PROCS]
day = date(2025, 1, 6)
while day < TODAY:
    if day.weekday() < 5:
        for _ in range(rnd.choice([0,1,1])):
            proc = rnd.choices(PROCS, weights)[0]
            st = "CANCELLED" if rnd.random() < 0.03 else "COMPLETED"
            urg = rnd.choices(["ELECTIVE","URGENT","EMERGENCY"], [80,15,5])[0]
            if proc[2].startswith("0P") or proc[2].startswith("0Q"): urg = rnd.choice(["URGENT","EMERGENCY"])
            schedule(proc, day, st, urgency=urg)
    day += timedelta(days=rnd.choice([1,1,2]))

# Revision case for recall 2: a patient with a recalled HX cup dislocates
recalled_cup_lots = set(recalls[1][9])
cup_items = [it for it in items if it["lot"] in recalled_cup_lots and it["status"]=="IMPLANTED"]
rev_src = cup_items[0]
src_surg = surgeries[rev_src["surgery"]-1]
side = "left" if "left" in src_surg["name"] else "right"
rev_proc = (1, f"Revision total hip arthroplasty, acetabular component, {side}", "0SW90JZ" if side=="left" else "0SWB0JZ",
            2.5, [(2,1,f"{side} hip")], 0)
rev = schedule(rev_proc, date(2026,11,9), "COMPLETED", patient=src_surg["patient"], urgency="URGENT", slot=(8,0), or_id=7)
rev_src["status"] = "EXPLANTED"

# Upcoming scheduled surgeries (after "today")
for d in [date(2026,12,21), date(2026,12,22), date(2026,12,23), date(2026,12,28), date(2026,12,30), date(2027,1,5)]:
    schedule(rnd.choices(PROCS, weights)[0], d, "SCHEDULED")

# ------------------------------------------------------------ stock
# every lot received before today gets a few items still on the shelf
for l in lots:
    if l["rec"] >= TODAY: continue
    n = rnd.randint(1, 4)
    for _ in range(n):
        if l["id"] in recall_issue and recall_issue[l["id"]] <= TODAY:
            st = "QUARANTINED" if recalls[[r[0] for r in recalls if l["id"] in r[9]][0]-1][7] == "OPEN" else "DISCARDED"
        elif l["exp"] <= TODAY: st = "DISCARDED"
        else: st = "IN_STOCK"
        new_item(l, st)
# a lot that expires soon (for the "expiring within 90 days" view)
soon = lot_of(12, 1)   # DES stent manufactured Nov 2024, 2-year shelf life
for _ in range(3): new_item(soon, "IN_STOCK" if soon["exp"] > TODAY else "DISCARDED")

# ------------------------------------------------------------ complication types
ctypes = [ (1,"SSI","Surgical site infection",False),(2,"DVT","Deep vein thrombosis",False),
  (3,"BLEED","Postoperative bleeding",False),(4,"NERVE","Nerve injury",False),
  (5,"DISL","Dislocation / liner dissociation",True),(6,"LOOS","Aseptic loosening",True),
  (7,"LEAD","Pacing lead displacement",True),(8,"BATT","Premature battery depletion",True),
  (9,"RSTN","In-stent restenosis",True),(10,"PVL","Paravalvular leak",True),
  (11,"ENDO","Endoleak",True),(12,"HWF","Hardware failure / breakage",True) ]
device_ctypes = {"HIP":[5,6],"KNEE":[6],"TRAUMA":[12],"CARDIAC":[7,10],"SPINE":[12,6],"VASCULAR":[9,11]}
NOTE_OK = ["Wound healed, no signs of infection.","Mobilising well, pain controlled.",
           "Device functioning normally.","Routine check, no complaints.","Imaging shows correct implant position."]

# ------------------------------------------------------------ follow-ups
for s in surgeries:
    if s["status"] != "COMPLETED": continue
    lead = next(m for (sid,m,r) in team if sid==s["id"] and r=="LEAD_SURGEON")
    sitems = [it for it in items if it["surgery"]==s["id"]]
    for off in (14, 90, 365):
        vd = s["start"].date() + timedelta(days=off + rnd.randint(-3,7))
        if vd >= TODAY: break
        ct = sev = None; item = None; rev_req = False; note = rnd.choice(NOTE_OK)
        if rnd.random() < 0.08:
            if rnd.random() < 0.5 and sitems:
                item = rnd.choice(sitems)
                cat = P[lots[item["lot"]-1]["product"]][5]
                ct = rnd.choice(device_ctypes[cat])
            else:
                ct = rnd.choice([1,2,3,4] if off < 100 else [1])
            sev = rnd.choices(["MILD","MODERATE","SEVERE"], [60,30,10])[0]
            rev_req = sev == "SEVERE" and ct >= 5
            note = "Complication documented, see type and severity."
        followups.append([s["id"], item["id"] if item else None, lead, vd, ct, sev or "NONE", rev_req, note])
# the revision story: dislocation recorded on the recalled cup before the revision
followups.append([src_surg["id"], rev_src["id"], next(m for (sid,m,r) in team if sid==src_surg["id"] and r=="LEAD_SURGEON"),
                  date(2026,11,3), 5, "SEVERE", True,
                  "Recurrent dislocation; X-ray shows liner dissociation (cup lot under recall HX-FSCA-2026-03). Revision planned."])
# the DR200 recall: patients checked after the urgent notice
pm_lot = recalls[2][9][0]
for it in items:
    if it["lot"] == pm_lot and it["status"] == "IMPLANTED":
        s = surgeries[it["surgery"]-1]
        lead = next(m for (sid,m,r) in team if sid==s["id"] and r=="LEAD_SURGEON")
        vd = date(2026,11,24) + timedelta(days=rnd.randint(0,20))
        if rnd.random() < 0.25:
            followups.append([s["id"], it["id"], lead, vd, 8, "MODERATE", True,
                              "Recall check: battery voltage below expected value. Generator replacement scheduled."])
        else:
            followups.append([s["id"], it["id"], lead, vd, None, "NONE", False,
                              "Recall check (NP-URG-2026-11): battery status normal, remote monitoring enabled."])
followups.sort(key=lambda f: (f[3], f[0]))

# ------------------------------------------------------------ app users
def pw(password="Demo@2026"):
    salt = "".join(rnd.choice("0123456789abcdef") for _ in range(32))
    return hashlib.sha256((salt + password).encode()).hexdigest(), salt
users = []
def add_user(name, role, staff_id=None, active=True):
    h, s = pw(); users.append((len(users)+1, name, h, s, role, staff_id, active,
                               datetime(2026,12,16,9,0) + timedelta(minutes=len(users)*7), None))
add_user("admin", "admin")
for did in (1,2,3,4,5):
    st = staff[heads[did]-1]; add_user(ascii_slug(st["first"].split()[-1] + "." + st["last"]) + f".{did}", "surgeon", st["id"])
add_user("stock.clerk", "stock_clerk")
add_user("quality.officer", "quality_officer")
add_user("old.account", "stock_clerk", None, False)

# ================================================================= OUTPUT
emit("-- =====================================================================")
emit("-- Surgical Implant Traceability & OR Management System · Group 15")
emit("-- 02_sample_data.sql : small realistic demo data set (generated, deterministic)")
emit("-- Generated by tools/gen_sample_data.py. Do not edit by hand.")
emit("-- All hospital, vendor, product and person names are FICTIONAL.")
emit(f"-- Reference date: {TODAY}. Demo password of every app user: Demo@2026")
emit("-- Load AFTER 01_schema.sql and BEFORE creating validation triggers")
emit("-- (or keep triggers: the data respects all business rules).")
emit("-- =====================================================================")
emit("USE implant_tracking;")
emit()
emit("-- Encryption settings (DEMO ONLY: in production the key comes from the")
emit("-- Flask app's environment and is never stored in a script).")
emit("SET SESSION block_encryption_mode = 'aes-256-cbc';")
emit("SET @aes_key = UNHEX(SHA2('group15-demo-key-change-me', 256));")
emit("SET @nid_pepper = 'group15-demo-pepper';")
emit()
emit("START TRANSACTION;")
emit()
insert("department", ["department_id","code","name","building","phone_ext"], depts)
insert("staff", ["staff_id","department_id","supervisor_id","first_name","last_name","staff_type","license_no","email","phone","hire_date","is_active"],
       [(s["id"],s["dept"],s["sup"],s["first"],s["last"],s["type"],s["lic"],s["email"],s["phone"],s["hire"],s.get("active",True)) for s in staff])
insert("operating_room", ["or_id","room_code","department_id","floor_no","is_hybrid"], ors)
insert("patient", ["patient_id","mrn","national_id_enc","national_id_iv","national_id_hash","first_name","last_name","date_of_birth","sex","phone","address","created_at"],
       [(p["id"],p["mrn"],Raw(f"AES_ENCRYPT('{p['nid']}', @aes_key, UNHEX('{p['iv']}'))"),Raw(f"UNHEX('{p['iv']}')"),
         Raw(f"UNHEX(SHA2(CONCAT(@nid_pepper, '{p['nid']}'), 256))"),p["first"],p["last"],p["dob"],p["sex"],p["phone"],p["addr"],p["created"]) for p in patients])
insert("vendor", ["vendor_id","name","country","contact_email","phone"], vendors)
insert("product", ["product_id","vendor_id","catalog_no","gtin","name","category","risk_class"], [p[:7] for p in products])
insert("lot", ["lot_id","product_id","lot_number","manufacture_date","expiry_date","received_date"],
       [(l["id"],l["product"],l["number"],l["mfg"],l["exp"],l["rec"]) for l in lots])
insert("surgery", ["surgery_id","patient_id","or_id","department_id","procedure_name","procedure_code","urgency","status","start_time","end_time","notes","created_at"],
       [(s["id"],s["patient"],s["or_id"],s["dept"],s["name"],s["code"],s["urgency"],s["status"],s["start"],s["end"],
         ("Revision because of recalled cup lot (HX-FSCA-2026-03)." if s is rev else ("Cancelled: patient febrile on admission." if s["status"]=="CANCELLED" else None)),
         s["created"]) for s in surgeries])
insert("surgery_team", ["surgery_id","staff_id","team_role"], team)
insert("implant_item", ["item_id","lot_id","serial_number","status","surgery_id","implant_site"],
       [(i["id"],i["lot"],i["sn"],i["status"],i["surgery"],i["site"]) for i in items])
insert("complication_type", ["complication_type_id","code","name","is_device_related"], ctypes)
insert("follow_up", ["follow_up_id","surgery_id","recorded_by","visit_date","complication_type_id","severity","revision_required","notes"],
       [[n+1, f[0]] + f[2:] for n, f in enumerate(followups)])
insert("follow_up_item", ["follow_up_id","item_id"], [(n+1, f[1]) for n, f in enumerate(followups) if f[1] is not None])
insert("recall", ["recall_id","vendor_id","reference_no","title","reason","recall_class","issued_date","status","closed_date"], [r[:9] for r in recalls])
insert("recall_lot", ["recall_id","lot_id"], [(r[0], l) for r in recalls for l in r[9]])
insert("app_user", ["user_id","username","password_hash","password_salt","app_role","staff_id","is_active","created_at","last_login"], users)
emit("COMMIT;")
print("\n".join(out))
