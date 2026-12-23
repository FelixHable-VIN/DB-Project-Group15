#!/usr/bin/env python3
"""Generate the ERD (Graphviz .dot + Mermaid .mmd) from the LIVE schema.
Usage: mysql -N -B implant_tracking < erd_query.sql | python3 gen_erd.py  (see README)
Reads information_schema dump lines from stdin: kind<TAB>...
"""
import sys, collections
cols = collections.OrderedDict(); pk = collections.defaultdict(set); uq = collections.defaultdict(set)
fks = []  # (table, [cols], ref_table, [ref_cols], name)
nullable = {}
fkcols = collections.defaultdict(set)
tmp = collections.OrderedDict()
for line in sys.stdin:
    f = line.rstrip("\n").split("\t")
    if f[0] == "C":
        _, t, c, typ, nul = f; cols.setdefault(t, []).append((c, typ)); nullable[(t, c)] = nul == "YES"
    elif f[0] == "K":
        _, t, cname, ctype, c, rt, rc = f
        if ctype == "PRIMARY KEY": pk[t].add(c)
        elif ctype == "UNIQUE": uq[(t, cname)].add(c)
        elif ctype == "FOREIGN KEY":
            tmp.setdefault((t, cname, rt), []).append((c, rc)); fkcols[t].add(c)
for (t, name, rt), pairs in tmp.items():
    fks.append((t, [a for a, _ in pairs], rt, [b for _, b in pairs], name))
single_unique = {(t, next(iter(cs))) for (t, n), cs in uq.items() if len(cs) == 1}

def short(typ):
    if typ.startswith("enum("):
        vals = typ[5:-1].replace("'", "").split(",")
        return "enum(" + ",".join(vals) + ")" if len(typ) <= 34 else "enum(" + ",".join(vals[:2]) + ",...)"
    return typ.replace(" unsigned", " u")
GROUP = {  # colour by subject area
 "department":"#dbeafe","staff":"#dbeafe","operating_room":"#dbeafe",
 "patient":"#fee2e2","surgery":"#fef3c7","surgery_team":"#fef3c7",
 "vendor":"#dcfce7","product":"#dcfce7","lot":"#dcfce7","implant_item":"#dcfce7",
 "follow_up":"#fae8ff","follow_up_item":"#fae8ff","complication_type":"#fae8ff","recall":"#ffedd5","recall_lot":"#ffedd5",
 "app_user":"#e5e7eb","audit_log":"#e5e7eb"}
dot = ['digraph ERD {', '  graph [rankdir=LR, splines=true, nodesep=0.35, ranksep=0.9, fontname="Helvetica", pad=0.4,',
       '         label="Surgical Implant Traceability & OR Management - ERD (MySQL 8, 3NF) - Group 15\\nCrow\'s foot notation: | = exactly one, o| = zero or one, |< = one or many, o< = zero or many", labelloc=t, fontsize=20];',
       '  node [shape=plain, fontname="Helvetica", fontsize=11];', '  edge [dir=both, color="#475569", penwidth=1.2];']
for t, cl in cols.items():
    rows = [f'<tr><td colspan="3" bgcolor="#1e293b"><font color="white"><b>{t}</b></font></td></tr>']
    for c, typ in cl:
        key = ("PK " if c in pk[t] else "") + ("FK" if c in fkcols[t] else "")
        if not key.strip() and (t, c) in single_unique: key = "UQ"
        name = f"<b>{c}</b>" if c in pk[t] else c
        if nullable[(t, c)]: name += " ?"
        kcell = f'<font color="#b91c1c"><b>{key.strip()}</b></font>' if key.strip() else " "
        rows.append(f'<tr><td align="left" port="{c}">{kcell}</td>'
                    f'<td align="left">{name}</td><td align="left"><font color="#64748b">{short(typ)}</font></td></tr>')
    dot.append(f'  {t} [label=<<table border="1" cellborder="0" cellspacing="0" cellpadding="3" bgcolor="{GROUP.get(t,"white")}">{"".join(rows)}</table>>];')
mmd = ["erDiagram"]
for t, c, rt, rc, name in fks:
    opt = any(nullable[(t, x)] for x in c)              # child may exist without parent
    one_to_one = len(c) == 1 and (t, c[0]) in single_unique
    child_end = ("teeodot" if one_to_one else "crowodot")
    parent_end = "teeodot" if opt else "teetee"
    label = name.replace("fk_", "")
    dot.append(f'  {t} -> {rt} [arrowtail={child_end}, arrowhead={parent_end}, label="{", ".join(c)}", fontsize=9, fontcolor="#64748b"];')
    p_m = "|o" if opt else "||"; c_m = "o|" if one_to_one else "o{"
    mmd.append(f'    {rt} {p_m}--{c_m} {t} : "{label}"')
dot.append("}")
for t, cl in cols.items():
    mmd.append(f"    {t} {{")
    for c, typ in cl:
        base = typ.split("(")[0].split(" ")[0]
        k = ",".join(x for x in (("PK" if c in pk[t] else ""), ("FK" if c in fkcols[t] else ""),
                                 ("UK" if (t, c) in single_unique and c not in pk[t] else "")) if x)
        mmd.append(f"        {base} {c}{(' ' + k) if k else ''}")
    mmd.append("    }")
open(sys.argv[1] + ".dot", "w").write("\n".join(dot) + "\n")
open(sys.argv[1] + ".mmd", "w").write("\n".join(mmd) + "\n")
