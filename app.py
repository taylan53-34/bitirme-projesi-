import csv, html, io, json, math, secrets, sqlite3, threading, urllib.parse, webbrowser
from datetime import date, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "tracker.db"
FLASH_LOCK = threading.Lock()
FLASH = {}

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS Courses (
  course_id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_code TEXT NOT NULL UNIQUE,
  course_name TEXT NOT NULL,
  credits REAL NOT NULL DEFAULT 3,
  total_hours INTEGER NOT NULL DEFAULT 42,
  max_absence_rate REAL NOT NULL DEFAULT 30,
  target_letter TEXT NOT NULL DEFAULT 'BB',
  target_score REAL NOT NULL DEFAULT 70
);
CREATE TABLE IF NOT EXISTS AttendanceLogs (
  log_id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_id INTEGER NOT NULL,
  session_date TEXT NOT NULL,
  hours_missed REAL NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('Absent','Late','Excused','Present')),
  notes TEXT DEFAULT '',
  FOREIGN KEY (course_id) REFERENCES Courses(course_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS Assessments (
  assessment_id INTEGER PRIMARY KEY AUTOINCREMENT,
  course_id INTEGER NOT NULL,
  title TEXT NOT NULL,
  weight_percent REAL NOT NULL,
  score_obtained REAL,
  max_score REAL NOT NULL DEFAULT 100,
  FOREIGN KEY (course_id) REFERENCES Courses(course_id) ON DELETE CASCADE
);
"""

CSS = """
:root{--bg:#f4f6f9;--card:#fff;--navy:#1b2a4a;--navy2:#2b4170;--txt:#1f2937;--muted:#64748b;--bd:#e2e8f0}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:var(--bg);color:var(--txt);font-size:14px}
a{color:var(--navy2);text-decoration:none}a:hover{text-decoration:underline}
.top{background:var(--navy);color:#fff;padding:12px 22px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
.top b{font-size:16px}.top span{color:#cbd5e1;font-size:12px;margin-left:6px}.nav a{color:#e2e8f0;margin-left:14px;font-size:13px}
.wrap{max-width:1060px;margin:22px auto;padding:0 16px 36px}
.flash{padding:10px 14px;border-radius:8px;margin-bottom:14px;font-weight:600}
.flash.ok{background:#e6f6ed;color:#146c43;border:1px solid #a7f3d0}.flash.err{background:#fee2e2;color:#991b1b;border:1px solid #fecaca}
.head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:16px}
h1{margin:0;font-size:21px;color:var(--navy)}h2{margin:0 0 12px;font-size:15px;color:var(--navy)}.sub,.muted{color:var(--muted);font-size:12.5px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px;margin-bottom:16px}
.kpi,.card{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.kpi small{color:var(--muted);text-transform:uppercase;font-size:11px;letter-spacing:.4px}.kpi div{font-size:24px;font-weight:700;color:var(--navy);margin-top:3px}
.twrap{overflow-x:auto}table{width:100%;border-collapse:collapse}th,td{padding:10px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:middle}
th{background:#f8fafc;color:#475569;font-size:11.5px;text-transform:uppercase}tr:last-child td{border-bottom:0}
.badge{display:inline-block;padding:3px 9px;border-radius:99px;font-size:11px;font-weight:700;text-transform:uppercase}
.SAFE,.SECURED{background:#e6f6ed;color:#146c43}.WARNING,.ATTAINABLE{background:#fef3c7;color:#92400e}.EXCEEDED,.UNATTAINABLE,.INVALID_WEIGHTS{background:#fee2e2;color:#991b1b}.INFO{background:#e0f2fe;color:#075985}
.bar{height:8px;background:#e2e8f0;border-radius:99px;overflow:hidden;margin-top:4px;min-width:95px}.fill{height:100%}.fill.SAFE{background:#16a34a}.fill.WARNING{background:#d97706}.fill.EXCEEDED{background:#dc2626}
.btn{display:inline-block;background:var(--navy);color:#fff;border:1px solid transparent;padding:7px 13px;border-radius:7px;font-size:13px;font-weight:600;cursor:pointer}
.btn:hover{background:var(--navy2);text-decoration:none}.btn2{background:#fff;color:var(--navy);border-color:var(--bd)}.btnd{background:#fff;color:#991b1b;border-color:#fecaca}.sm{padding:4px 9px;font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}.col{display:flex;flex-direction:column;gap:4px}
label{font-size:12px;font-weight:600;color:#334155}input,select{padding:7px 9px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;background:#fff}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end}.banner{margin-top:12px;padding:12px 14px;border-radius:8px;display:flex;justify-content:space-between;align-items:center;font-weight:600;flex-wrap:wrap;gap:8px}
footer{text-align:center;color:var(--muted);font-size:12px;padding:14px;border-top:1px solid var(--bd)}
"""

def esc(v): return html.escape("" if v is None else str(v), quote=True)

def conn_db():
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON;")
    return c

def seed_demo(c):
    demo = [
        ("RAI201", "Robotics Systems", 4, 42, 30, "BA", 75,
         [("2026-10-12", 3, "Absent", "Morning lecture"), ("2026-11-02", 3, "Absent", "Commute delay"),
          ("2026-11-23", 3, "Absent", "Personal errand"), ("2026-11-30", 2, "Excused", "Medical report")],
         [("Midterm Exam", 30, 68, 100), ("Lab Assignments", 20, 82, 100), ("Final Exam", 50, None, 100)]),
        ("RAI203", "Data Structures", 4, 42, 30, "AA", 85,
         [("2026-10-20", 3, "Absent", "Missed lab")],
         [("Midterm Exam", 30, 78, 100), ("Quizzes", 30, 88, 100), ("Final Exam", 40, None, 100)]),
        ("RAI205", "Electronics & Sensors", 5, 56, 20, "BB", 70,
         [("2026-10-08", 4, "Absent", "Circuit lab"), ("2026-11-05", 3, "Absent", "Unexcused"), ("2026-12-03", 3, "Absent", "Traffic")],
         [("Midterm Exam", 35, 58, 100), ("Lab Reports", 25, 72, 100), ("Final Exam", 40, None, 100)]),
        ("RAI207", "Wireless Comms", 3, 28, 30, "CC", 60,
         [("2026-10-15", 3, "Absent", "Lecture"), ("2026-10-29", 3, "Absent", "Lecture"), ("2026-11-19", 3, "Absent", "Over limit")],
         [("Midterm Exam", 40, 60, 100), ("Quizzes", 20, 65, 100), ("Final Exam", 40, None, 100)]),
    ]
    for code, name, cr, hrs, rate, letter, tscore, logs, items in demo:
        cid = c.execute(
            "INSERT INTO Courses(course_code,course_name,credits,total_hours,max_absence_rate,target_letter,target_score) VALUES(?,?,?,?,?,?,?)",
            (code, name, cr, hrs, rate, letter, tscore),
        ).lastrowid
        for d, h, st, nt in logs:
            c.execute("INSERT INTO AttendanceLogs(course_id,session_date,hours_missed,status,notes) VALUES(?,?,?,?,?)", (cid, d, h, st, nt))
        for ti, wt, sc, mx in items:
            c.execute("INSERT INTO Assessments(course_id,title,weight_percent,score_obtained,max_score) VALUES(?,?,?,?,?)", (cid, ti, wt, sc, mx))

def init_db():
    c = conn_db()
    try:
        c.executescript(SCHEMA)
        if c.execute("SELECT COUNT(*) FROM Courses").fetchone()[0] == 0:
            seed_demo(c)
        c.commit()
    finally:
        c.close()

def calc_attendance(total_hours, max_rate, logs):
    allowed = int(math.floor(total_hours * (max_rate / 100.0) + 1e-9))
    used = round(sum(r["hours_missed"] for r in logs if r["status"] in ("Absent", "Late") and r["hours_missed"] > 0), 2)
    excused = round(sum(r["hours_missed"] for r in logs if r["status"] == "Excused" and r["hours_missed"] > 0), 2)
    rem = round(allowed - used, 2)
    pct = (100.0 if used > 0 else 0.0) if allowed == 0 else round((used / allowed) * 100.0, 1)
    status = "EXCEEDED" if used > allowed else ("WARNING" if allowed > 0 and used / allowed >= 0.75 - 1e-9 else "SAFE")
    return {"allowed": allowed, "used": used, "excused": excused, "rem": rem, "pct": pct, "bar": min(100.0, max(0.0, pct)), "status": status}

def calc_grades(items, target):
    tot_w = gr_w = cur = 0.0
    out = []
    for it in items:
        w, mx, sc = float(it["weight_percent"]), float(it["max_score"]), it["score_obtained"]
        tot_w += w
        contrib = None
        if sc is not None:
            contrib = round((float(sc) / mx) * w, 2)
            gr_w += w
            cur += (float(sc) / mx) * w
        out.append({**it, "contrib": contrib})
    tot_w, gr_w, cur = round(tot_w, 2), round(gr_w, 2), round(cur, 2)
    valid = abs(tot_w - 100.0) < 0.01
    rem_w = round(max(0.0, 100.0 - gr_w), 2)
    req, st, msg = None, "INVALID_WEIGHTS", f"Total weight is {tot_w:.1f}% (must be 100%)."
    if valid:
        if rem_w <= 0.001:
            st = "SECURED" if cur + 1e-9 >= target else "UNATTAINABLE"
            msg = f"Course completed — final score is {cur:.2f} / 100."
        else:
            raw = (float(target) - cur) / (rem_w / 100.0)
            req = round(raw, 2)
            if raw <= 0:
                st, msg = "SECURED", "Target already secured with graded work."
            elif raw > 100 + 1e-9:
                st, msg = "UNATTAINABLE", f"Needs {req:.2f}/100 (max possible: {cur + rem_w:.2f})."
            else:
                st, msg = "ATTAINABLE", f"Needs {req:.2f} / 100 on remaining {rem_w:.1f}%."
    return {"items": out, "tot_w": tot_w, "gr_w": gr_w, "rem_w": rem_w, "valid": valid, "cur": cur,
            "pace": round((cur / gr_w) * 100.0, 1) if gr_w > 0 else 0.0, "req": req, "st": st, "msg": msg}

def load_bundle(c, cid):
    row = c.execute("SELECT * FROM Courses WHERE course_id=?", (cid,)).fetchone()
    if not row: return None
    course = dict(row)
    logs = [dict(r) for r in c.execute("SELECT * FROM AttendanceLogs WHERE course_id=? ORDER BY session_date DESC, log_id DESC", (cid,)).fetchall()]
    items = [dict(r) for r in c.execute("SELECT * FROM Assessments WHERE course_id=? ORDER BY assessment_id ASC", (cid,)).fetchall()]
    return {"c": course, "logs": logs, "att": calc_attendance(course["total_hours"], course["max_absence_rate"], logs), "grd": calc_grades(items, course["target_score"])}

def page(title, body, fl=None):
    fb = f'<div class="flash {fl[0]}">{esc(fl[1])}</div>' if fl else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} — AcademicTracker</title><style>{CSS}</style></head><body>
<header class="top"><a href="/" style="color:#fff"><b>AcademicTracker</b><span>Offline MVP</span></a>
<nav class="nav"><a href="/">Dashboard</a><a href="/new">+ Add Course</a><a href="/export/csv">CSV</a><a href="/export/json">JSON Backup</a></nav></header>
<main class="wrap">{fb}{body}</main>
<footer>AcademicTracker Local Prototype &bull; Python Stdlib + SQLite (tracker.db) &bull; ~0 TL cost</footer></body></html>""".encode("utf-8")

def set_flash(cat, msg):
    tok = secrets.token_urlsafe(6)
    with FLASH_LOCK:
        if len(FLASH) > 50: FLASH.clear()
        FLASH[tok] = (cat, msg)
    return tok

def pop_flash(tok):
    with FLASH_LOCK:
        return FLASH.pop(tok, None) if tok else None

def pnum(val, label, zero_ok=False):
    try: x = float(str(val).strip())
    except ValueError: raise ValueError(f"{label} must be a number.")
    if (zero_ok and x < 0) or (not zero_ok and x <= 0): raise ValueError(f"Invalid {label}.")
    return x

def csv_safe(v):
    s = "" if v is None else str(v)
    return "'" + s if s and s[0] in ("=", "+", "-", "@", "\t", "\r") else s

def view_dashboard(fl):
    c = conn_db()
    try:
        ids = [r[0] for r in c.execute("SELECT course_id FROM Courses ORDER BY course_code").fetchall()]
        bs = [load_bundle(c, i) for i in ids]
    finally:
        c.close()
    bs = [b for b in bs if b]
    warn = sum(1 for b in bs if b["att"]["status"] == "WARNING")
    exc = sum(1 for b in bs if b["att"]["status"] == "EXCEEDED")
    paces = [b["grd"]["pace"] for b in bs if b["grd"]["gr_w"] > 0]
    avg = round(sum(paces) / len(paces), 1) if paces else 0.0
    rows = []
    for b in bs:
        co, a, g = b["c"], b["att"], b["grd"]
        need = f'<span class="muted">Needs {g["req"]:.2f}/100 ({g["rem_w"]:.0f}% left)</span>' if g["st"] == "ATTAINABLE" else f'<span class="badge {g["st"]}">{g["st"]}</span>'
        rows.append(f"""<tr><td><b>{esc(co["course_code"])}</b><br><span class="muted">{esc(co["course_name"])} ({co["credits"]} cr)</span></td>
<td><b>{a["used"]} / {a["allowed"]} hrs</b> <span class="muted">({a["rem"]} left)</span><div class="bar"><div class="fill {a["status"]}" style="width:{a["bar"]}%"></div></div></td>
<td><span class="badge {a["status"]}">{a["status"]}</span></td>
<td><b>{g["cur"]:.2f}</b> <span class="muted">/ {g["gr_w"]:.0f}% graded</span></td>
<td><b>Target {co["target_score"]:.0f} ({esc(co["target_letter"])})</b><br>{need}</td>
<td style="white-space:nowrap"><a class="btn btn2 sm" href="/course/{co["course_id"]}">Attendance</a> <a class="btn sm" href="/course/{co["course_id"]}/grades">Grades</a></td></tr>""")
    tbl = f'<div class="twrap"><table><thead><tr><th>Course</th><th>Attendance</th><th>Status</th><th>Current</th><th>Target</th><th>Actions</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>' if rows else '<p class="muted">No courses yet. Click + Add Course.</p>'
    body = f"""<div class="head"><div><h1>Semester Overview</h1><div class="sub">Fall 2026 Demo Dataset (stored in tracker.db)</div></div>
<div class="row"><a class="btn" href="/new">+ Add Course</a>
<form method="post" action="/reset"><button class="btn btnd" type="submit">Reset Demo</button></form></div></div>
<section class="kpis">
<div class="kpi"><small>Active Courses</small><div>{len(bs)}</div></div>
<div class="kpi"><small>Warnings (&ge;75%)</small><div style="color:#92400e">{warn}</div></div>
<div class="kpi"><small>Limit Exceeded</small><div style="color:#991b1b">{exc}</div></div>
<div class="kpi"><small>Avg Graded Pace</small><div>{avg:.1f}%</div></div></section>
<section class="card"><h2>Course Attendance &amp; Grade Standing</h2>{tbl}</section>"""
    return page("Dashboard", body, fl)

def view_course(cid, fl):
    c = conn_db()
    try: b = load_bundle(c, cid)
    finally: c.close()
    if not b: return None
    co, a, logs = b["c"], b["att"], b["logs"]
    rows = [f"""<tr><td>{esc(r["session_date"])}</td><td>{r["hours_missed"]}</td>
<td><span class="badge {'WARNING' if r['status'] in ('Absent','Late') else 'INFO'}">{esc(r["status"])}</span></td>
<td class="muted">{esc(r["notes"] or "—")}</td>
<td style="text-align:right"><form method="post" action="/log/{r['log_id']}/delete" style="display:inline"><button class="btn btnd sm">Delete</button></form></td></tr>""" for r in logs]
    hist = f'<div class="twrap"><table><thead><tr><th>Date</th><th>Hours</th><th>Status</th><th>Notes</th><th></th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>' if rows else '<p class="muted">No entries yet.</p>'
    ex = f' &bull; {a["excused"]} hrs excused' if a["excused"] else ""
    body = f"""<div class="head"><div><div class="muted"><a href="/">&larr; Dashboard</a></div>
<h1>{esc(co["course_code"])} — {esc(co["course_name"])}</h1>
<div class="sub">{co["total_hours"]} hrs total &bull; {co["max_absence_rate"]}% limit = <b>{a["allowed"]} hrs allowed</b></div></div>
<div class="row"><a class="btn" href="/course/{cid}/grades">Grade Simulator</a>
<form method="post" action="/course/{cid}/delete"><button class="btn btnd">Delete Course</button></form></div></div>
<section class="card"><div class="row" style="justify-content:space-between"><h2 style="margin:0">Attendance Margin</h2><span class="badge {a["status"]}">{a["status"]}</span></div>
<p style="margin:8px 0"><b>{a["used"]} / {a["allowed"]} hrs used</b> ({a["pct"]}% &bull; {a["rem"]} hrs left{ex})</p>
<div class="bar" style="height:12px"><div class="fill {a["status"]}" style="width:{a["bar"]}%"></div></div></section>
<section class="card"><h2>Log Absence / Attendance</h2>
<form method="post" action="/course/{cid}/log" class="grid">
<div class="col"><label>Date</label><input type="date" name="session_date" value="{date.today().isoformat()}" required></div>
<div class="col"><label>Hours</label><input type="number" step="0.5" min="0" name="hours_missed" value="3" required></div>
<div class="col"><label>Status</label><select name="status"><option>Absent</option><option>Late</option><option>Excused</option><option>Present</option></select></div>
<div class="col"><label>Notes</label><input name="notes" placeholder="Optional"></div>
<div class="col" style="justify-content:flex-end"><button class="btn">+ Save Entry</button></div></form></section>
<section class="card"><h2>History ({len(logs)})</h2>{hist}</section>"""
    return page(co["course_code"], body, fl)

def view_grades(cid, fl):
    c = conn_db()
    try: b = load_bundle(c, cid)
    finally: c.close()
    if not b: return None
    co, g = b["c"], b["grd"]
    forms, rows, sim = [], [], []
    for it in g["items"]:
        aid = it["assessment_id"]
        forms.append(f'<form id="u{aid}" method="post" action="/assessment/{aid}/update"></form><form id="d{aid}" method="post" action="/assessment/{aid}/delete"></form>')
        sv = "" if it["score_obtained"] is None else it["score_obtained"]
        pt = f'<b>{it["contrib"]:.2f} pts</b>' if it["contrib"] is not None else '<span class="muted">Pending</span>'
        rows.append(f"""<tr><td><input form="u{aid}" name="title" value="{esc(it['title'])}" required style="width:155px"></td>
<td><input form="u{aid}" type="number" step="0.5" min="0" max="100" name="weight_percent" value="{it['weight_percent']}" required style="width:72px"></td>
<td style="white-space:nowrap"><input form="u{aid}" type="number" step="0.5" min="0" name="score_obtained" value="{esc(sv)}" placeholder="—" style="width:72px"> / <input form="u{aid}" type="number" step="1" min="1" name="max_score" value="{it['max_score']}" required style="width:62px"></td>
<td>{pt}</td><td style="white-space:nowrap"><button form="u{aid}" class="btn sm">Save</button> <button form="d{aid}" class="btn btnd sm">Del</button></td></tr>""")
        dv = it["score_obtained"] if it["score_obtained"] is not None else (g["req"] if g["req"] is not None and 0 <= g["req"] <= it["max_score"] else 75)
        sim.append(f'<tr><td>{esc(it["title"])}</td><td>{it["weight_percent"]}%</td><td><input type="number" step="0.5" min="0" max="{it["max_score"]}" class="si" data-w="{it["weight_percent"]}" data-m="{it["max_score"]}" value="{dv}" style="width:85px"> / {it["max_score"]}</td><td class="sp">—</td></tr>')
    wb = '<span class="badge SAFE">OK (100%)</span>' if g["valid"] else '<span class="badge INVALID_WEIGHTS">Must sum to 100%</span>'
    body = f"""<div class="head"><div><div class="muted"><a href="/">&larr; Dashboard</a></div>
<h1>{esc(co["course_code"])} — Grade &amp; What-If Calculator</h1>
<div class="sub">Total Weight: <b>{g["tot_w"]:.1f}%</b> {wb} &bull; Current: <b>{g["cur"]:.2f}</b> ({g["gr_w"]:.1f}% graded)</div></div>
<a class="btn btn2" href="/course/{cid}">Attendance Log</a></div>
<section class="card"><h2>Target Grade Solver</h2>
<form method="post" action="/course/{cid}/target" class="row">
<div class="col"><label>Letter</label><input name="target_letter" value="{esc(co['target_letter'])}" style="width:80px"></div>
<div class="col"><label>Target Score</label><input type="number" step="0.5" min="0" max="100" name="target_score" value="{co['target_score']}" style="width:120px" required></div>
<button class="btn">Update Target</button></form>
<div class="banner {g['st']}"><span>{esc(g['msg'])}</span><span class="badge {g['st']}">{g['st']}</span></div></section>
<section class="card"><h2>Official Assessments</h2>{"".join(forms)}
<div class="twrap"><table><thead><tr><th>Title</th><th>Weight %</th><th>Score / Max</th><th>Points</th><th>Actions</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<hr style="border:0;border-top:1px solid var(--bd);margin:14px 0">
<form method="post" action="/course/{cid}/assessment" class="grid">
<div class="col"><label>New Title</label><input name="title" placeholder="Quiz 1" required></div>
<div class="col"><label>Weight %</label><input type="number" step="0.5" min="0" max="100" name="weight_percent" placeholder="10" required></div>
<div class="col"><label>Score (blank if pending)</label><input type="number" step="0.5" min="0" name="score_obtained" placeholder="Optional"></div>
<div class="col"><label>Max</label><input type="number" step="1" min="1" name="max_score" value="100" required></div>
<div class="col" style="justify-content:flex-end"><button class="btn">+ Add Item</button></div></form></section>
<section class="card"><h2>Live What-If Simulator (Does Not Overwrite Saved Scores)</h2>
<div class="twrap"><table><thead><tr><th>Item</th><th>Weight</th><th>Hypothetical</th><th>Contribution</th></tr></thead><tbody>{"".join(sim)}</tbody></table></div>
<div class="banner INFO" id="sb"><span>Projected Total: <b id="st">—</b> / 100</span><span class="badge INFO" id="sv">Target: {co['target_score']}</span></div></section>
<script>(function(){{const tgt={float(co['target_score'])},ins=[...document.querySelectorAll('.si')];
function go(){{let tot=0;ins.forEach(i=>{{const p=((+i.value||0)/(+i.dataset.m||100))*(+i.dataset.w||0);tot+=p;i.closest('tr').querySelector('.sp').textContent=p.toFixed(2)+' pts';}});
document.getElementById('st').textContent=tot.toFixed(2);const v=document.getElementById('sv'),b=document.getElementById('sb');
if(tot>=tgt){{v.textContent='Meets Target ('+tgt+')';v.className='badge SECURED';b.className='banner SECURED';}}
else{{v.textContent=(tgt-tot).toFixed(2)+' pts below target';v.className='badge WARNING';b.className='banner ATTAINABLE';}}}}
ins.forEach(i=>i.addEventListener('input',go));go();}})();</script>"""
    return page(co["course_code"] + " Grades", body, fl)

def view_new_course(fl):
    body = """<div class="head"><div><div class="muted"><a href="/">&larr; Dashboard</a></div><h1>Add New Course</h1></div></div>
<section class="card"><form method="post" action="/new" class="grid">
<div class="col"><label>Course Code</label><input name="course_code" placeholder="RAI209" required></div>
<div class="col"><label>Course Name</label><input name="course_name" placeholder="Control Systems" required></div>
<div class="col"><label>Credits</label><input type="number" step="0.5" min="0.5" name="credits" value="3" required></div>
<div class="col"><label>Total Hours</label><input type="number" min="1" name="total_hours" value="42" required></div>
<div class="col"><label>Max Absence %</label><input type="number" min="1" max="100" name="max_absence_rate" value="30" required></div>
<div class="col"><label>Target Letter</label><input name="target_letter" value="BB"></div>
<div class="col"><label>Target Score</label><input type="number" step="0.5" min="0" max="100" name="target_score" value="70" required></div>
<div class="col" style="justify-content:flex-end"><button class="btn">Create Course</button></div></form>
<p class="muted" style="margin-top:10px">Starts with Midterm (40%) and Final (60%) — editable on the Grades screen.</p></section>"""
    return page("Add Course", body, fl)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def send_b(self, data, ctype, code=200, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if extra:
            for k, v in extra.items(): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)
    def redir(self, loc, fl=None):
        clean_path = urllib.parse.urlparse(loc).path or "/"
        if not clean_path.startswith("/"): clean_path = "/"
        if fl: clean_path += "?f=" + urllib.parse.quote(set_flash(*fl))
        self.send_response(HTTPStatus.SEE_OTHER); self.send_header("Location", clean_path); self.end_headers()
    def form(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        q = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"), keep_blank_values=True) if n else {}
        return {k: v[0] for k, v in q.items()}
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = [x for x in u.path.strip("/").split("/") if x]
        fl = pop_flash(urllib.parse.parse_qs(u.query).get("f", [None])[0])
        if not p: return self.send_b(view_dashboard(fl), "text/html; charset=utf-8")
        if p == ["new"]: return self.send_b(view_new_course(fl), "text/html; charset=utf-8")
        if len(p) in (2, 3) and p[0] == "course" and p[1].isdigit():
            cid = int(p[1])
            out = view_course(cid, fl) if len(p) == 2 else (view_grades(cid, fl) if p[2] == "grades" else None)
            return self.send_b(out, "text/html; charset=utf-8") if out else self.redir("/", ("err", "Course not found."))
        if p == ["export", "json"]:
            c = conn_db()
            try:
                data = {"exported_at": datetime.now().isoformat(timespec="seconds"),
                        "courses": [dict(r) for r in c.execute("SELECT * FROM Courses").fetchall()],
                        "attendance_logs": [dict(r) for r in c.execute("SELECT * FROM AttendanceLogs").fetchall()],
                        "assessments": [dict(r) for r in c.execute("SELECT * FROM Assessments").fetchall()]}
            finally: c.close()
            return self.send_b(json.dumps(data, indent=2).encode("utf-8"), "application/json", extra={"Content-Disposition": 'attachment; filename="tracker_backup.json"'})
        if p == ["export", "csv"]:
            c = conn_db(); buf = io.StringIO(); w = csv.writer(buf)
            w.writerow(["Code", "Name", "UsedHrs", "AllowedHrs", "Status", "CurrentWeighted", "Target", "Required"])
            try:
                for r in c.execute("SELECT course_id FROM Courses ORDER BY course_code").fetchall():
                    b = load_bundle(c, r[0])
                    if b: w.writerow([csv_safe(b["c"]["course_code"]), csv_safe(b["c"]["course_name"]), b["att"]["used"], b["att"]["allowed"], b["att"]["status"], b["grd"]["cur"], b["c"]["target_score"], "" if b["grd"]["req"] is None else b["grd"]["req"]])
            finally: c.close()
            return self.send_b(buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8", extra={"Content-Disposition": 'attachment; filename="tracker_summary.csv"'})
        self.send_b(page("404", '<div class="card"><h1>404 Not Found</h1><a href="/">Back</a></div>'), "text/html; charset=utf-8", 404)
    def do_POST(self):
        p = [x for x in urllib.parse.urlparse(self.path).path.strip("/").split("/") if x]
        f = self.form(); c = conn_db()
        try:
            if p == ["new"]:
                code, name = f.get("course_code", "").strip().upper(), f.get("course_name", "").strip()
                if not code or not name: raise ValueError("Code and name required.")
                cid = c.execute("INSERT INTO Courses(course_code,course_name,credits,total_hours,max_absence_rate,target_letter,target_score) VALUES(?,?,?,?,?,?,?)",
                    (code, name, pnum(f.get("credits"), "credits"), int(pnum(f.get("total_hours"), "total_hours")),
                     min(100, pnum(f.get("max_absence_rate"), "max_absence_rate")), (f.get("target_letter") or "BB").strip().upper(),
                     min(100, pnum(f.get("target_score"), "target_score", True)))).lastrowid
                c.executemany("INSERT INTO Assessments(course_id,title,weight_percent,score_obtained,max_score) VALUES(?,?,?,NULL,100)", [(cid, "Midterm Exam", 40), (cid, "Final Exam", 60)])
                c.commit(); return self.redir(f"/course/{cid}", ("ok", f"Created {code}."))
            if len(p) == 3 and p[0] == "course" and p[1].isdigit() and p[2] == "log":
                cid = int(p[1]); st = f.get("status", "Absent")
                if st not in ("Absent", "Late", "Excused", "Present"): raise ValueError("Invalid status.")
                c.execute("INSERT INTO AttendanceLogs(course_id,session_date,hours_missed,status,notes) VALUES(?,?,?,?,?)",
                    (cid, f.get("session_date") or date.today().isoformat(), pnum(f.get("hours_missed"), "hours", True), st, f.get("notes", "").strip()))
                c.commit(); return self.redir(f"/course/{cid}", ("ok", "Attendance saved."))
            if len(p) == 3 and p[0] == "log" and p[1].isdigit() and p[2] == "delete":
                row = c.execute("SELECT course_id FROM AttendanceLogs WHERE log_id=?", (int(p[1]),)).fetchone()
                if row:
                    c.execute("DELETE FROM AttendanceLogs WHERE log_id=?", (int(p[1]),)); c.commit()
                    return self.redir(f"/course/{row[0]}", ("ok", "Entry deleted."))
                return self.redir("/")
            if len(p) == 3 and p[0] == "course" and p[1].isdigit() and p[2] == "delete":
                c.execute("DELETE FROM Courses WHERE course_id=?", (int(p[1]),)); c.commit()
                return self.redir("/", ("ok", "Course deleted."))
            if len(p) == 3 and p[0] == "course" and p[1].isdigit() and p[2] == "target":
                cid = int(p[1]); ts = pnum(f.get("target_score"), "target_score", True)
                if ts > 100: raise ValueError("Target must be 0–100.")
                c.execute("UPDATE Courses SET target_letter=?, target_score=? WHERE course_id=?", ((f.get("target_letter") or "CC").strip().upper(), ts, cid))
                c.commit(); return self.redir(f"/course/{cid}/grades", ("ok", "Target updated."))
            if len(p) == 3 and p[0] == "course" and p[1].isdigit() and p[2] == "assessment":
                cid = int(p[1]); wt = pnum(f.get("weight_percent"), "weight", True)
                if wt > 100: raise ValueError("Weight must be 0–100.")
                sc = f.get("score_obtained", "").strip()
                c.execute("INSERT INTO Assessments(course_id,title,weight_percent,score_obtained,max_score) VALUES(?,?,?,?,?)",
                    (cid, f.get("title", "").strip() or "Item", wt,
                     None if sc == "" else pnum(sc, "score", True), pnum(f.get("max_score", "100"), "max_score")))
                c.commit(); return self.redir(f"/course/{cid}/grades", ("ok", "Assessment added."))
            if len(p) == 3 and p[0] == "assessment" and p[1].isdigit() and p[2] == "update":
                aid = int(p[1]); row = c.execute("SELECT course_id FROM Assessments WHERE assessment_id=?", (aid,)).fetchone()
                if not row: return self.redir("/")
                wt = pnum(f.get("weight_percent"), "weight", True)
                if wt > 100: raise ValueError("Weight must be 0–100.")
                sc = f.get("score_obtained", "").strip()
                c.execute("UPDATE Assessments SET title=?, weight_percent=?, score_obtained=?, max_score=? WHERE assessment_id=?",
                    (f.get("title", "").strip() or "Item", wt,
                     None if sc == "" else pnum(sc, "score", True), pnum(f.get("max_score", "100"), "max_score"), aid))
                c.commit(); return self.redir(f"/course/{row[0]}/grades", ("ok", "Assessment updated."))
            if len(p) == 3 and p[0] == "assessment" and p[1].isdigit() and p[2] == "delete":
                aid = int(p[1]); row = c.execute("SELECT course_id FROM Assessments WHERE assessment_id=?", (aid,)).fetchone()
                if row:
                    c.execute("DELETE FROM Assessments WHERE assessment_id=?", (aid,)); c.commit()
                    return self.redir(f"/course/{row[0]}/grades", ("ok", "Assessment deleted."))
                return self.redir("/")
            if p == ["reset"]:
                c.execute("DELETE FROM Courses"); seed_demo(c); c.commit()
                return self.redir("/", ("ok", "Demo data restored."))
            self.redir("/")
        except Exception as e:
            self.redir(self.headers.get("Referer") or "/", ("err", str(e)))
        finally:
            c.close()

if __name__ == "__main__":
    init_db()
    srv = None
    for port in range(5050, 5065):
        try: srv = ThreadingHTTPServer(("127.0.0.1", port), Handler); break
        except OSError: pass
    srv = srv or ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    print(f"AcademicTracker running at {url}  (Stop: Ctrl+C)\nDB: {DB_PATH}")
    threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nStopped.")
    finally: srv.server_close()
