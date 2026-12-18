"""Запросы к «Работе России» и Jobicy"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import unescape
from urllib.parse import urlparse

import requests

from .filters import detect_skills, russian_experience, remote_experience

MSK = timezone(timedelta(hours=3))
NAMES = {"ru": "Работа России", "remote": "Jobicy"}
URLS = {
    "ru": "https://opendata.trudvsem.ru/api/v1/vacancies",
    "remote": "https://jobicy.com/api/jobs",
}
LIMITS = {"ru": 100, "remote": 50}


class ProviderError(Exception):
    pass


@dataclass(frozen=True)
class Job:
    source: str
    external_id: str
    title: str
    company: str
    location: str
    salary: str
    url: str
    published: str
    levels: str = "unknown"
    experience: str = "Опыт не указан"
    skills: str = ""


def clean(value):
    text = re.sub(r"<[^>]*>", " ", unescape(str(value or "")))
    return " ".join(text.split())[:300]


def jobicy_salary(item):
    low, high = item.get("salaryMin"), item.get("salaryMax")
    if not low and not high:
        return ""
    currency = clean(item.get("salaryCurrency"))
    if not currency:
        return ""
    period = clean(item.get("salaryPeriod"))
    unit = {
        "yearly": "в год",
        "monthly": "в месяц",
        "weekly": "в неделю",
        "hourly": "в час",
        "daily": "в день",
    }.get(period, period)
    if low and high and low != high:
        amount = f"{low}–{high}"
    elif low and high:
        amount = str(low)
    else:
        amount = f"от {low}" if low else f"до {high}"
    return f"{amount} {currency} {unit}".strip()


def parse_ru(record):
    item = record["vacancy"]
    salary = clean(item.get("salary"))
    if not re.search(r"[1-9]", salary):
        salary = ""
    if salary:
        currency = clean(item.get("currency")).strip("«»")
        if currency in {"руб.", "руб", "RUB", "RUR"}:
            currency = "₽"
        salary = f"{salary} {currency}".strip()
    return Job(
        "ru",
        str(item["id"]),
        clean(item["job-name"]),
        clean((item.get("company") or {}).get("name")),
        clean((item.get("region") or {}).get("name")),
        salary,
        item["vac_url"],
        date.fromisoformat(item["creation-date"][:10]).isoformat(),
        *russian_experience((item.get("requirement") or {}).get("experience")),
        detect_skills(
            item["job-name"],
            item.get("skills"),
            item.get("requirements"),
            item.get("duty"),
            item.get("qualification"),
            item.get("requirement"),
        ),
    )


def parse_remote(item):
    published = datetime.fromisoformat(item["pubDate"].replace("Z", "+00:00"))
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return Job(
        "remote",
        str(item["id"]),
        clean(item["jobTitle"]),
        clean(item["companyName"]),
        clean(item.get("jobGeo")) or "Удалённо",
        jobicy_salary(item),
        item["url"],
        published.astimezone(MSK).date().isoformat(),
        *remote_experience(item),
        detect_skills(
            item["jobTitle"], item.get("jobDescription"), item.get("jobExcerpt")
        ),
    )


def valid_job(job):
    address = urlparse(job.url)
    host = "trudvsem.ru" if job.source == "ru" else "jobicy.com"
    return (
        address.scheme == "https"
        and address.netloc in {host, "www." + host}
        and bool(address.path.strip("/"))
        and bool(job.title and job.external_id and job.external_id != "None")
    )


def normalize(source, payload):
    if source == "ru":
        if str(payload.get("status")) != "200":
            raise ProviderError("Портал вернул ошибку в теле ответа.")
        records = payload["results"]["vacancies"]
        parser = parse_ru
    else:
        records = payload["jobs"]
        parser = parse_remote
    if not isinstance(records, list):
        raise ProviderError("Вместо списка пришёл другой формат.")
    jobs = {}
    for item in records:
        try:
            job = parser(item)
            if valid_job(job):
                jobs[job.external_id] = job
        except (ValueError, KeyError, TypeError, AttributeError):
            continue

    if records and not jobs:
        raise ProviderError("У записей нет подходящих ссылок, названий или дат.")
    return sorted(jobs.values(), key=lambda job: job.published, reverse=True)


def fetch(source, query):
    params = (
        {"limit": LIMITS[source], "text": query}
        if source == "ru"
        else {"count": LIMITS[source], "tag": query}
    )

    try:
        response = requests.get(
            URLS[source],
            params=params,
            headers={"User-Agent": "ITMarketStudent/1.0", "Accept": "application/json"},
            timeout=(10, 70 if source == "ru" else 25),
        )
        if response.status_code != 200:
            raise ProviderError(f"Сервер ответил HTTP {response.status_code}.")
        return normalize(source, response.json())
    except requests.Timeout as error:
        raise ProviderError("Площадка не ответила вовремя. Повторите поиск позже.") from error
    except requests.exceptions.JSONDecodeError as error:
        raise ProviderError("Вместо вакансий площадка вернула непонятный ответ.") from error
    except requests.RequestException as error:
        raise ProviderError("Не удалось подключиться к площадке. Проверьте соединение.") from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ProviderError("Формат ответа источника изменился.") from error


def recent(jobs, days, today, paid=False):
    # Включаем последний день в отсчёт
    start = today - timedelta(days=days - 1)
    return [
        job
        for job in jobs
        if start <= date.fromisoformat(job.published) <= today
        and (not paid or job.salary)
    ]
