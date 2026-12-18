"""Статистика зарплат"""

import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
AREAS = {
    "russia": "Вся Россия",
    "moscow": "Москва",
    "petersburg": "Санкт-Петербург",
    "regions": "Остальные регионы",
}
CITIES = tuple(AREAS)[1:]


def read_rows(filename):
    with (DATA / filename).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def load_history():
    """Проверяем, что нет пропусков между полугодиями"""
    rows = []
    previous = None
    for raw in read_rows("history.csv"):
        row = {name: int(value) for name, value in raw.items()}
        year, half = row["year"], row["half"]
        number = 2 * year + half
        if half not in (1, 2) or (previous is not None and number != previous + 1):
            raise ValueError(f"Нарушена последовательность периодов в {year} году")
        if min(row[key] for key in (*AREAS, "sample")) <= 0:
            raise ValueError("Зарплаты и объём исследования должны быть положительными")
        row["label"] = f"{'I' if half == 1 else 'II'} {year}"
        row["url"] = f"https://habr.com/ru/specials/{row['report']}/"
        rows.append(row)
        previous = number
    if len(rows) < 3:
        raise ValueError("Для сравнения с прошлым годом нужно три полугодия")
    return rows


def load_roles(history):
    records = read_rows("roles.csv")
    by_report = {row["report"]: row for row in history}
    report = int(records[0]["report"])
    for row in records:
        if int(row["report"]) != report or not row["role"]:
            raise ValueError("Нужны специальности из одного отчёта")
        for key in CITIES:
            row[key] = int(row[key])
            if row[key] <= 0:
                raise ValueError("Зарплата должна быть положительной")
    return records, by_report[report]


def percent(current, previous):
    return round((current - previous) * 100 / previous, 1)


def summarize(rows, area):
    series = [row[area] for row in rows]
    changes = [percent(b, a) for a, b in zip(series, series[1:])]
    peak = changes.index(max(changes))
    low = changes.index(min(changes))

    latest = rows[-1]
    return {
        "labels": [row["label"] for row in rows],
        "series": series,
        "changes": changes,
        "total": percent(series[-1], series[0]),
        "year": percent(series[-1], series[-3]),
        "half": changes[-1],
        "peak": (rows[peak + 1]["label"], changes[peak]),
        "low": (rows[low + 1]["label"], changes[low]),
        "gap": latest["moscow"] - latest["regions"],
        "gap_pct": percent(latest["moscow"], latest["regions"]),
        "places": [AREAS[key] for key in CITIES],
        "values": [latest[key] for key in CITIES],
    }


def export_table(rows):
    yield ["Полугодие", *AREAS.values(), "Число зарплат", "Источник"]

    for row in rows:
        yield [row["label"], *(row[key] for key in AREAS), row["sample"], row["url"]]
