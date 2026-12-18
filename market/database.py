"""База данных"""

from datetime import datetime, timezone

from flask import g
from sqlalchemy import UniqueConstraint, create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class Bookmark(Base):
    __tablename__ = "local_bookmarks"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str]
    external_id: Mapped[str]
    title: Mapped[str]
    company: Mapped[str]
    location: Mapped[str]
    salary: Mapped[str]
    url: Mapped[str]
    published: Mapped[str]
    levels: Mapped[str] = mapped_column(default="unknown")
    experience: Mapped[str] = mapped_column(default="Опыт не указан")
    skills: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="Сохранено")
    note: Mapped[str] = mapped_column(default="")
    saved_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc)
    )


class SearchCache(Base):
    __tablename__ = "search_cache"
    key: Mapped[str] = mapped_column(primary_key=True)
    fetched: Mapped[int]
    payload: Mapped[str]


def db():
    return g.database


def create_tables(engine):
    # Перенос из старой базы только для одного пользователя
    with engine.begin() as conn:
        old = set(inspect(conn).get_table_names())
        Base.metadata.create_all(conn)
        if "local_bookmarks" in old or not {"users", "bookmarks"} <= old:
            return
        if conn.exec_driver_sql("SELECT count(*) FROM users").scalar() == 1:
            conn.exec_driver_sql("""
                INSERT INTO local_bookmarks
                (source, external_id, title, company, location, salary, url, published,
                 status, note, saved_at, levels, experience, skills)
                SELECT source, external_id, title, company, location, salary, url, published,
                       status, note, saved_at, 'unknown', 'Опыт не указан', ''
                FROM bookmarks WHERE user_id IN (SELECT id FROM users) ORDER BY id
            """)


def init_database(app):
    engine = create_engine(app.config["DATABASE_URL"], connect_args={"timeout": 10})
    create_tables(engine)
    app.extensions["engine"] = engine

    @app.before_request
    def open_session():
        g.database = Session(engine)

    @app.teardown_request
    def close_session(error):
        session = g.pop("database", None)
        if session is not None:
            session.close()
