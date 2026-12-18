"""Маршруты Flask"""

import csv
from datetime import datetime
from io import StringIO

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .filters import EXPERIENCE, GROUPS, MAX_SKILLS, ROLES, SKILLS, matches
from .analytics import AREAS, CITIES, export_table, summarize
from .database import Bookmark, db
from .providers import MSK, NAMES, recent
from .search import demo, search

pages = Blueprint("pages", __name__)
STAGES = ("Сохранено", "Отклик", "Собеседование", "Оффер", "Отказ")


@pages.get("/")
def index():
    rows = current_app.config["HISTORY"]
    area = request.args.get("area", "russia")
    if area not in AREAS:
        area = "russia"
    return render_template(
        "analysis.html",
        area=area,
        areas=AREAS,
        cities=CITIES,
        history=rows,
        roles=current_app.config["ROLES"],
        reference=current_app.config["REFERENCE"],
        stats=summarize(rows, area),
    )


@pages.get("/history.csv")
def download():
    buffer = StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerows(export_table(current_app.config["HISTORY"]))
    return Response(
        "\ufeff" + buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=history.csv"},
    )


def signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="job-card")


def read_filters(args):
    source = args.get("source", "ru")
    days = args.get("days", "30")
    role = args.get("role", "")
    mode = args.get("mode", "any")
    if source not in NAMES or days not in ("7", "30", "90"):
        abort(400, "Проверьте источник и период поиска.")
    if role not in ROLES or mode not in ("any", "all"):
        abort(400, "Выберите профессию и правило поиска из списка.")
    chosen = list(dict.fromkeys(args.getlist("skill")))
    if not chosen and not role and "apply" not in args:
        chosen = ["Python"]
    if len(chosen) > MAX_SKILLS or not set(chosen).issubset(SKILLS):
        abort(400, "Выберите до четырёх навыков из меню.")
    experience = args.get("experience", "")
    if experience not in EXPERIENCE[source]:
        abort(400, "Проверьте стаж или уровень должности.")
    return dict(
        source=source,
        role=role,
        days=int(days),
        mode=mode,
        chosen=chosen,
        experience=experience,
        paid=args.get("paid") == "1",
        title_only=args.get("title") == "1",
        sample=args.get("demo") == "1",
    )


@pages.get("/jobs")
def jobs():
    f = read_filters(request.args)
    source, chosen, role = f["source"], f["chosen"], f["role"]
    if not chosen and not role and not f["sample"]:
        abort(400, "Выберите профессию или хотя бы один навык.")
    # В режиме «Все» ищем по первому навыку, остальные проверяем сами
    terms = chosen[:1] if f["mode"] == "all" else chosen
    terms = terms or [ROLES[role][int(source == "remote")]]
    if should_load_separately(f):
        return loading_page(f)
    listing = demo(source) if f["sample"] else search(source, terms)
    today = datetime.now(MSK).date()
    if f["sample"]:
        today = datetime.fromtimestamp(listing.timestamp, MSK).date()
    visible = recent(listing.jobs, f["days"], today, f["paid"])
    saved = set(
        db().scalars(select(Bookmark.external_id).where(Bookmark.source == source))
    )
    cards = []
    for job in visible:
        if matches(job, chosen, f["mode"], f["experience"], f["title_only"], role):
            cards.append((job, job.external_id in saved, signer().dumps(vars(job))))

    return render_template(
        "jobs.html",
        listing=listing,
        cards=cards,
        groups=GROUPS,
        roles=ROLES,
        experiences=EXPERIENCE,
        max_skills=MAX_SKILLS,
        terms=terms,
        **f,
    )


@pages.post("/save")
def save():
    try:
        # Подпись карточки действует сутки
        fields = signer().loads(request.form.get("token", ""), max_age=86400)
    except BadSignature:
        abort(400, "Карточка устарела. Повторите поиск.")
    db().add(Bookmark(**fields))
    try:
        db().commit()

    except IntegrityError:
        db().rollback()
        flash("Эта вакансия уже сохранена.")
    return redirect(url_for("pages.cabinet"))


@pages.get("/cabinet")
def cabinet():
    state = request.args.get("stage", "")
    if state not in STAGES:
        state = ""
    items = list(db().scalars(select(Bookmark).order_by(Bookmark.id.desc())))
    counts = {stage: sum(item.status == stage for item in items) for stage in STAGES}
    visible = [item for item in items if not state or item.status == state]
    return render_template(
        "cabinet.html",
        items=visible,
        stages=STAGES,
        counts=counts,
        state=state,
        total=len(items),
    )


def find_item(item_id):
    item = db().get(Bookmark, item_id)
    if item is None:
        abort(404)
    return item


@pages.post("/cabinet/<int:item_id>/edit")
def edit(item_id):
    item = find_item(item_id)
    status = request.form.get("status", "")
    note = request.form.get("note", "").strip()
    if status not in STAGES or len(note) > 500:
        abort(400, "Проверьте этап и длину заметки. Максимум 500 символов.")
    item.status = status
    item.note = note
    db().commit()

    return redirect(url_for("pages.cabinet", _anchor=f"item-{item_id}"))


@pages.post("/cabinet/<int:item_id>/delete")
def delete(item_id):
    db().delete(find_item(item_id))
    db().commit()

    return redirect(url_for("pages.cabinet"))

def should_load_separately(filters):
    return (
        request.headers.get("Sec-Fetch-Mode") == "navigate"
        and not filters["sample"]
        and "sync" not in request.args
    )


def loading_page(filters):
    keys = ("source", "skill", "days", "mode", "role", "experience", "paid", "apply", "title")

    params = {k: request.args.getlist(k) for k in keys if k in request.args}
    params["sync"] = ["1"]
    return render_template(
        "jobs.html",
        groups=GROUPS,
        roles=ROLES,
        experiences=EXPERIENCE,
        max_skills=MAX_SKILLS,
        load_url=url_for("pages.jobs", **params),
        **filters,
    )
