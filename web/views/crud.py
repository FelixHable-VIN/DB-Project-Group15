"""List, search, filter, sort, add, edit and delete for every table in entities.py."""
import re

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request,
                   url_for)

from .. import db, forms, services
from ..db import RuleError
from ..entities import ENTITIES, options
from ..security import can, check, require
from ..ui import PAGE_SIZE, csv_response, like, page_number, sorting

bp = Blueprint("crud", __name__, url_prefix="/data")


def entity_or_404(slug, action):
    entity = ENTITIES.get(slug)
    if entity is None:
        abort(404)
    check(f"{entity.permission}.{action}")
    return entity


def filters_of(entity):
    """Filter dropdowns: (field, options, selected value)."""
    result = []
    for f in entity.fields:
        if not f.filter:
            continue
        if f.type == "ref":
            choices = [(str(o["id"]), o["text"]) for o in options(f.ref)]
        elif f.type == "bool":
            choices = [("1", "Yes"), ("0", "No")]
        else:
            choices = [(c, c) for c in f.choices]
        selected = request.args.get(f.name, "")
        if selected not in [c for c, _ in choices]:
            selected = ""
        result.append((f, choices, selected))
    return result


def where(entity, filters, search):
    parts, params = ["1 = 1"], []
    for f, _, selected in filters:
        if selected:
            parts.append(f"t.{f.name} = ?")
            params.append(selected)
    if search:
        terms = [f"{column} LIKE ?" for column in entity.search]
        params += [like(search)] * len(terms)
        if entity.slug == "patients" and search.isdigit() and len(search) == 12:
            terms.append("t.national_id_hash = UNHEX(SHA2(CONCAT(?, ?), 256))")
            params += [current_app.config["NID_PEPPER"], search]
        parts.append("(" + " OR ".join(terms) + ")")
    return " AND ".join(parts), params


@bp.get("/<slug>")
def index(slug):
    entity = entity_or_404(slug, "read")
    search = request.args.get("q", "").strip()
    filters = filters_of(entity)
    condition, params = where(entity, filters, search)
    sort, direction = sorting([c.key for c in entity.columns], entity.sort, entity.direction)
    select = ", ".join(
        [f"t.{entity.pk} AS id"] + [f"{c.sql} AS {c.key}" for c in entity.columns]
        + [f"{c.link_sql} AS {c.key}_id" for c in entity.columns if c.link])
    sql = (f"SELECT {select} FROM {entity.source} WHERE {condition} "
           f"ORDER BY {sort} {direction}, id")
    if request.args.get("format") == "csv":
        return csv_response(slug, [(c.key, c.label) for c in entity.columns],
                            db.query(sql, params))
    total = db.value(f"SELECT COUNT(*) FROM {entity.source} WHERE {condition}", params)
    page = page_number()
    rows = db.query(sql + " LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    return render_template("crud/list.html", entity=entity, rows=rows, total=total, page=page,
                           filters=filters, search=search, sort=sort, direction=direction,
                           can_write=can(f"{entity.permission}.write"))


def load(entity, row_id):
    row = db.one(f"SELECT t.*, {entity.title_sql} AS _title FROM {entity.table} t "
                 f"WHERE t.{entity.pk} = ?", (row_id,))
    if row is None:
        abort(404)
    return row


@bp.get("/<slug>/<int:row_id>")
def detail(slug, row_id):
    entity = entity_or_404(slug, "read")
    row = load(entity, row_id)
    texts = {}
    for f in entity.fields:
        if f.type == "ref" and row[f.name]:
            texts[f.name] = next((o["text"] for o in options(f.ref) if o["id"] == row[f.name]), "")
        elif f.type == "lookup" and row[f.name]:
            texts[f.name] = lot_text(row[f.name])
    related = [(r, db.query(r.sql, (row_id,))) for r in entity.related if can(r.permission)]
    return render_template("crud/detail.html", entity=entity, row=row, texts=texts,
                           related=related, national_id=None,
                           locked=entity.locked(row) if entity.locked else None,
                           can_write=can(f"{entity.permission}.write"),
                           can_delete=can(f"{entity.permission}.delete"))


@bp.post("/patients/<int:row_id>/national-id")
@require("patient.read")
def national_id(row_id):
    """Decrypt only when somebody asks for it."""
    db.set_encryption_key()
    row = db.one("SELECT CAST(AES_DECRYPT(national_id_enc, @aes_key, national_id_iv) AS CHAR) "
                 "AS nid FROM patient WHERE patient_id = ?", (row_id,))
    if row is None:
        abort(404)
    current_app.logger.info("user %s viewed the national ID of patient %s",
                            g.user["user_id"], row_id)
    if row["nid"]:
        flash(f"National ID: {row['nid']}", "info")
    else:
        flash("The national ID cannot be decrypted with the configured key.", "error")
    return redirect(url_for("crud.detail", slug="patients", row_id=row_id))


def lot_text(lot_id):
    return db.value("SELECT CONCAT(l.lot_number, ' · ', p.name) FROM lot l "
                    "JOIN product p ON p.product_id = l.product_id WHERE l.lot_id = ?",
                    (lot_id,)) or ""


def read_form(entity):
    values = {}
    for f in entity.fields:
        if f.type == "bool":
            values[f.name] = 1 if request.form.get(f.name) else 0
        elif f.type == "password":
            values[f.name] = request.form.get(f.name, "")
        elif f.type == "date":
            values[f.name] = forms.day(f.name, f.label, f.required)
        elif f.type in ("ref", "lookup", "number"):
            values[f.name] = forms.integer(f.name, f.label, f.required)
        elif f.type == "enum":
            values[f.name] = forms.choice(f.name, f.label, f.choices, f.required)
        else:
            values[f.name] = forms.text(f.name, f.label, f.required, f.maxlen or None)
            if f.pattern and values[f.name] and not re.fullmatch(f.pattern, values[f.name]):
                raise RuleError(f"{f.label} is not valid. {f.help}")
    return values


def save(entity, values, row_id=None):
    """values: column -> value, or (SQL expression, parameters)."""
    columns = list(values)
    marks, params = [], []
    for column in columns:
        value = values[column]
        if isinstance(value, tuple):
            marks.append(value[0])
            params += value[1]
        else:
            marks.append("?")
            params.append(value)
    with db.friendly_errors():
        if row_id:
            pairs = ", ".join(f"{c} = {m}" for c, m in zip(columns, marks))
            db.execute(f"UPDATE {entity.table} SET {pairs} WHERE {entity.pk} = ?",
                       params + [row_id])
            return row_id
        new_id, _ = db.execute(f"INSERT INTO {entity.table} ({', '.join(columns)}) "
                               f"VALUES ({', '.join(marks)})", params)
        return new_id


@bp.route("/<slug>/new", methods=["GET", "POST"])
@bp.route("/<slug>/<int:row_id>/edit", methods=["GET", "POST"])
def edit(slug, row_id=None):
    entity = entity_or_404(slug, "write")
    row = load(entity, row_id) if row_id else None
    if row and entity.locked and entity.locked(row):
        flash(entity.locked(row), "error")
        return redirect(url_for("crud.detail", slug=slug, row_id=row_id))
    if request.method == "POST":
        try:
            values = read_form(entity)
            if entity.prepare:
                entity.prepare(values, row_id)
            new_id = save(entity, values, row_id)
            flash(f"The {entity.singular} was saved.", "success")
            return redirect(url_for("crud.detail", slug=slug, row_id=new_id))
        except RuleError as exc:
            flash(str(exc), "error")
        current = request.form
    elif row:
        current = row
    else:
        # A link such as "New lot" on a product page fills in the product.
        current = {f.name: request.args.get(f.name, f.default) for f in entity.fields}
    lookups = {f.name: lot_text(current.get(f.name)) for f in entity.fields
               if f.type == "lookup" and str(current.get(f.name) or "").isdigit()}
    return render_template(
        "crud/form.html", entity=entity, row=row, current=current, lookups=lookups,
        refs={f.name: options(f.ref) for f in entity.fields if f.type == "ref"},
    ), 422 if request.method == "POST" else 200


@bp.post("/<slug>/<int:row_id>/delete")
def delete(slug, row_id):
    entity = entity_or_404(slug, "delete")
    row = load(entity, row_id)
    try:
        if entity.locked and entity.locked(row):
            raise RuleError(entity.locked(row))
        if slug == "users" and row_id == g.user["user_id"]:
            raise RuleError("You cannot delete your own account.")
        with db.friendly_errors():
            db.execute(f"DELETE FROM {entity.table} WHERE {entity.pk} = ?", (row_id,))
    except RuleError as exc:
        flash(str(exc), "error")
        return redirect(url_for("crud.detail", slug=slug, row_id=row_id))
    flash(f"The {entity.singular} was deleted.", "success")
    return redirect(url_for("crud.index", slug=slug))


@bp.post("/lots/<int:lot_id>/receive")
@require("stock.write")
def receive(lot_id):
    load(ENTITIES["lots"], lot_id)
    serials = list(dict.fromkeys(request.form.get("serials", "").replace(",", " ").split()))
    try:
        if not serials:
            raise RuleError("Enter at least one serial number.")
        if len(serials) > 200:
            raise RuleError("Enter at most 200 serial numbers at once.")
        status = services.receive_items(lot_id, serials)
        place = "stock" if status == "IN_STOCK" else "quarantine, because the lot is recalled"
        flash(f"{len(serials)} item{'s' if len(serials) > 1 else ''} added to {place}.", "success")
    except RuleError as exc:
        flash(f"{exc} No item was added.", "error")
    return redirect(url_for("crud.detail", slug="lots", row_id=lot_id))
