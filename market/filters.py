"""Фильтры вакансий"""

import re
from html import unescape

GROUPS = {
    "Языки": (
        "Python",
        "Java",
        "JavaScript",
        "TypeScript",
        "C++",
        "C#",
        "Go",
        "PHP",
        "Kotlin",
        "1С",
    ),
    "Данные": (
        "SQL",
        "PostgreSQL",
        "MySQL",
        "Excel",
        "Power BI",
        "Pandas",
        "Spark",
        "Redis",
    ),
    "Веб-разработка": (
        "HTML",
        "CSS",
        "React",
        "Vue",
        "Angular",
        "Node.js",
        "Django",
        "Flask",
        "FastAPI",
    ),
    "Инструменты": ("Git", "Linux", "Docker", "Kubernetes", "AWS", "Figma"),
}
SKILLS = tuple(skill for group in GROUPS.values() for skill in group)
ALIASES = {
    "Python": ("Питон",),
    "JavaScript": ("JS",),
    "Go": ("Golang",),
    "1С": ("1C",),
    "C++": ("С++",),
    "C#": ("С#",),
    "PostgreSQL": ("Postgres",),
    "Power BI": ("PowerBI",),
    "Node.js": ("NodeJS", "Node JS"),
    "Kubernetes": ("K8s",),
    "React": ("ReactJS",),
}
ROLES = {
    "": ("Любая профессия", ""),
    "dev": ("Разработчик", "Developer"),
    "analyst": ("Аналитик", "Analyst"),
    "qa": ("Тестировщик", "QA"),
    "devops": ("DevOps", "DevOps"),
    "designer": ("Дизайнер", "Designer"),
    "admin": ("Системный администратор", "System Administrator"),
    "engineer": ("Инженер", "Engineer"),
}
ROLE_PATTERNS = {
    "dev": r"программист|разработчик|developer|software engineer",
    "analyst": r"аналитик|analyst|analytics",
    "qa": r"тестиров|тестирован|\bqa\b|quality assurance|test engineer",
    "devops": r"devops|dev ops",
    "designer": r"дизайнер|designer",
    "admin": r"системн\w* администратор|сисадмин|systems? admin",
    "engineer": r"инженер|engineer",
}
EXPERIENCE = {
    "ru": {
        "": "Любой опыт",
        "zero": "Без опыта",
        "one": "1–2 года",
        "three": "3–5 лет",
        "six": "6 лет и более",
        "unknown": "Не указан",
    },
    "remote": {
        "": "Любой уровень",
        "entry-level": "Начальный уровень",
        "junior": "Junior",
        "midweight": "Middle",
        "senior": "Senior",
        "director": "Руководитель",
        "unknown": "Не указан",
    },
}
MAX_SKILLS = 4


def skill_pattern(skill):
    variants = [skill, *ALIASES.get(skill, ())]
    body = "|".join(re.escape(term) for term in variants)
    # Для Go важен регистр
    if skill == "Go":
        return re.compile(r"(?<!\w)(?:Go|GO|(?i:golang))(?!\w)")
    return re.compile(r"(?<!\w)(?:" + body + r")(?!\w)", re.IGNORECASE)


PATTERNS = {name: skill_pattern(name) for name in SKILLS}


def detect_skills(*parts):
    text = " ".join(str(part) for part in parts if part)
    text = re.sub(r"<[^>]*>", " ", unescape(text))
    text = " ".join(text.split())
    return ", ".join(name for name, pattern in PATTERNS.items() if pattern.search(text))


def russian_experience(years):
    if not re.fullmatch(r"[0-9]{1,2}", str(years)):
        return "unknown", "Опыт не указан"
    years = int(years)
    if years == 0:
        return "zero", "Без опыта"
    code = "one" if years <= 2 else "three" if years <= 5 else "six"
    ending = "года" if years % 10 == 1 and years != 11 else "лет"
    return code, f"Опыт от {years} {ending}"


def remote_experience(item):
    levels = item.get("jobLevelSlugs") or []
    if not levels:
        levels = [
            v.strip().lower().replace(" ", "-")
            for v in str(item.get("jobLevel") or "").split(",")
        ]
    codes = [k for k in EXPERIENCE["remote"] if k and k != "unknown" and k in levels]
    if not codes:
        return "unknown", "Уровень не указан"
    return ",".join(codes), " / ".join(EXPERIENCE["remote"][k] for k in codes)


def matches(job, chosen, mode, experience, title_only, role):
    if experience and experience not in job.levels.split(","):
        return False
    if role and not re.search(ROLE_PATTERNS[role], job.title, re.I):
        return False
    if not chosen:
        return True
    found = detect_skills(job.title) if title_only else job.skills
    available = set(found.split(", "))
    if mode == "all":
        return available.issuperset(chosen)
    return bool(available.intersection(chosen))
