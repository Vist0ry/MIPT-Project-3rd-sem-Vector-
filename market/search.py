"""Поиск и кэш вакансий"""

import json
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from threading import Lock

from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert

from .analytics import DATA
from .database import SearchCache, db
from .providers import MSK, Job, ProviderError, fetch, valid_job

TTL = {"ru": 600, "remote": 3600}


@dataclass
class Listing:
    jobs: list[Job]
    origin: str
    timestamp: int
    warning: str = ""

    @property
    def when(self):
        return datetime.fromtimestamp(self.timestamp, MSK).strftime("%d.%m.%Y в %H:%M")


def unpack(rows):
    jobs = [Job(**row) for row in rows]
    return [job for job in jobs if valid_job(job)]


def demo(source):
    sample = json.loads((DATA / "demo.json").read_text(encoding="utf-8-sig"))
    info = sample[source]
    return Listing(unpack(info["jobs"]), "Учебный снимок", info["time"])


def cache_response(key, jobs, fetched):
    payload = json.dumps([asdict(job) for job in jobs], ensure_ascii=False)
    stmt = insert(SearchCache).values(key=key, fetched=fetched, payload=payload)
    db().execute(
        stmt.on_conflict_do_update(
            index_elements=["key"], set_={"fetched": fetched, "payload": payload}
        )
    )


def search(source, terms):
    now = int(time.time())
    merged, timestamps, warnings, origins = {}, [], [], set()

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = []
        for term in terms:
            key = f"v2/{source}/{term.casefold()}"
            cached = db().get(SearchCache, key)
            fresh = cached and cached.payload != "[]" and 0 <= now - cached.fetched < TTL[source]
            future = None if fresh else pool.submit(shared_fetch, source, term)
            pages.append((term, key, cached, future))

        for term, key, cached, future in pages:
            if future:
                try:
                    jobs = future.result()
                except ProviderError as error:
                    warnings.append(f"{term} — {error}")
                    if not cached:
                        continue
                    origins.add("Старый кэш")
                else:
                    timestamp = int(time.time())
                    cache_response(key, jobs, timestamp)
                    timestamps.append(timestamp)
                    origins.add("Ответ API")
                    merged.update((job.external_id, job) for job in jobs)
                    continue
            else:
                origins.add("Кэш")
            timestamps.append(cached.fetched)
            for job in unpack(json.loads(cached.payload)):
                merged[job.external_id] = job
    if "Ответ API" in origins:
        db().execute(delete(SearchCache).where(SearchCache.fetched < now - 30 * 86400))
        db().commit()
    ordered = sorted(merged.values(), key=lambda job: job.published, reverse=True)
    label = " + ".join(sorted(origins)) if origins else "Нет связи"
    return Listing(ordered, label, min(timestamps, default=0), " ".join(warnings))

_pending_lock = Lock()
_pending = {}


def shared_fetch(source, term):
    # Не отправляем одинаковые запросы одновременно
    key = (source, term.casefold())
    with _pending_lock:
        future = _pending.get(key)
        owner = future is None
        if owner:
            future = _pending[key] = Future()
    if not owner:
        return future.result()
    try:
        result = fetch(source, term)
        future.set_result(result)
        return result
    except Exception as error:
        future.set_exception(error)
        raise
    finally:
        with _pending_lock:
            _pending.pop(key, None)
