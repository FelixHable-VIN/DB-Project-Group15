#!/usr/bin/env python3
"""Gantt chart for the design document (Activities 1-5)."""
import sys
from datetime import date, timedelta
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates

OWN = {"Felix": "#2563eb", "Lai": "#16a34a", "Dang": "#d97706", "Hippolyte": "#9333ea", "All": "#64748b"}
NAMES = {"Felix": "Hable Felix Lukas", "Lai": "Lai Duc Minh", "Dang": "Dang Dang Minh",
         "Hippolyte": "Cornu Thenard Hippolyte", "All": "Whole team"}
d = lambda m, dd: date(2026, m, dd)
tasks = [  # activity, task, owner, start, end (inclusive)
 ("A1", "Topic, requirements, README", "All", d(12,13), d(12,15)),
 ("A1", "ERD, normalization to 3NF, DDL", "Felix", d(12,16), d(12,23)),
 ("A1", "Design document (PDF)", "All", d(12,22), d(12,25)),
 ("A2", "Deploy schema, load demo data", "Felix", d(12,18), d(12,23)),
 ("A2", "Procedures, triggers, further views", "Lai", d(12,21), d(12,25)),
 ("A2", "Indexing, partitioning", "Lai", d(12,23), d(12,25)),
 ("A2", "MySQL roles, privileges, encryption", "Dang", d(12,22), d(12,25)),
 ("A2", "Flask backend, authentication", "Dang", d(12,21), d(12,26)),
 ("A2", "Web UI, CRUD, dashboards", "Hippolyte", d(12,21), d(12,26)),
 ("A3", "Constraint and integrity tests", "Felix", d(12,22), d(12,26)),
 ("A3", "End-to-end tests of all functions", "Hippolyte", d(12,25), d(12,27)),
 ("A4", "50k bulk data, EXPLAIN before/after", "Lai", d(12,24), d(12,27)),
 ("A5", "Report, slides, demo rehearsal", "All", d(12,26), d(12,28)),
]
ACT = {"A1": "Conceptual & Logical Design", "A2": "Physical Implementation", "A3": "Verification & Validation",
       "A4": "Performance Testing", "A5": "Final Presentation"}
miles = [(d(12,15), "Topic + repo"), (d(12,20), "Peer review"), (d(12,25), "Design doc"),
         (d(12,27), "Final submission"), (d(12,28), "Presentation")]

fig, ax = plt.subplots(figsize=(11, 5.6), dpi=200)
labels = []
for i, (act, t, o, s, e) in enumerate(tasks):
    y = len(tasks) - 1 - i
    ax.barh(y, (e - s).days + 1, left=mdates.date2num(s), height=0.6, color=OWN[o], edgecolor="white")
    labels.append((y, f"{act}  {t}"))
ax.set_yticks([y for y, _ in labels]); ax.set_yticklabels([l for _, l in labels], fontsize=8.5)
for k, (m, txt) in enumerate(miles):
    x = mdates.date2num(m) + 0.5  # middle of the deadline day = its tick
    ax.axvline(x, color="#dc2626", lw=1, ls="--")
    ax.text(x, len(tasks) - 0.5 + 0.4 * (k % 3), f"{txt} ({m:%d.%m})", rotation=0, fontsize=7.5, color="#dc2626", ha="center", va="bottom", bbox=dict(facecolor="white", edgecolor="none", pad=1.2))
days = [d(12,13) + timedelta(days=k) for k in range(17)]   # tick in the middle of each day cell
ax.set_xticks([mdates.date2num(x) + 0.5 for x in days]); ax.set_xticklabels([x.strftime("%d.%m") for x in days])
for x in days: ax.axvline(mdates.date2num(x), color="#f1f5f9", lw=0.6, zorder=0)  # day boundaries
plt.setp(ax.get_xticklabels(), fontsize=7.5)
ax.set_xlim(mdates.date2num(d(12,13)), mdates.date2num(d(12,30)))
ax.set_xlabel("Bars cover whole days (start of first day to end of last day); dashed line = deadline day", fontsize=7.5, color="#475569")
ax.set_ylim(-0.7, len(tasks) + 0.9)
ax.set_axisbelow(True)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in OWN.values()]
ax.legend(handles, [NAMES[k] for k in OWN], loc="lower left", fontsize=7.5, frameon=False, ncol=5, bbox_to_anchor=(0, -0.16))
plt.tight_layout()
plt.savefig(sys.argv[1])
