"""Настройка Flask"""

import os
import re
import secrets
import sys
from pathlib import Path

from flask import Flask, abort, render_template, request, session

from . import analytics
from .database import init_database
from .providers import NAMES


def application_home():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


def create_app(test_config=None):
    app = Flask(__name__)
    folder = Path(os.environ.get("VECTOR_HOME") or application_home() / "instance")
    app.config.from_mapping(
        DATABASE_URL=f"sqlite:///{(folder / 'vector.db').as_posix()}",
        MAX_CONTENT_LENGTH=64_000,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)
    if not app.secret_key:
        folder.mkdir(parents=True, exist_ok=True)
        key_path = folder / "secret.key"
        if not key_path.exists():
            key_path.write_bytes(secrets.token_bytes(32))
        app.secret_key = key_path.read_bytes()
    init_database(app)

    history = analytics.load_history()
    roles, reference = analytics.load_roles(history)
    app.config.update(HISTORY=history, ROLES=roles, REFERENCE=reference)

    @app.before_request
    def protect_form():
        if request.endpoint == "static":
            return
        if request.method == "POST":
            expected = session.get("csrf")
            given = request.form.get("csrf", "")
            if not expected or not secrets.compare_digest(
                expected.encode(), given.encode()
            ):
                abort(400, "Сеанс изменился. Обновите страницу и повторите действие.")
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(24)

    @app.template_filter("number")
    def format_number(value):
        return f"{value:,}".replace(",", " ")

    @app.template_filter("salary")
    def format_salary(value):
        return re.sub(r"\b\d{4,}\b", lambda m: format_number(int(m[0])), value)

    @app.template_filter("pct")
    def format_percent(value):
        sign = "+" if value > 0 else ""
        return f"{sign}{value:.1f}".replace(".", ",").replace("-", "−") + "%"

    @app.template_filter("date_ru")
    def date_ru(value):
        return ".".join(reversed(value.split("-")))

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def bad_request(error):
        message = {
            404: "Страница или сохранённая вакансия не найдена.",
            413: "Слишком большой объём данных.",
        }.get(error.code, error.description)
        return render_template("error.html", message=message), error.code

    app.jinja_env.globals["providers"] = NAMES
    from .pages import pages

    app.register_blueprint(pages)
    return app
