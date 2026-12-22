"""Оценка успеваемости в стиле Duolingo («Ты красава», «Нормулб», «Иди доучивайся», «Ты лох»)."""

from __future__ import annotations

from dataclasses import dataclass

from .models import DiaryReport


@dataclass(frozen=True)
class GradeVerdict:
    key: str  # "high" | "good" | "mid" | "low"
    title: str
    subtitle: str
    badge: str
    range_label: str
    bg_key: str
    fg_key: str
    min_score: float


VERDICT_TIERS: tuple[GradeVerdict, ...] = (
    GradeVerdict(
        key="high",
        title="Ты красава",
        subtitle="Ударный режим! Сова жмёт тебе крыло — средний балл держится на топ-уровне.",
        badge="СТРИК НА МАКСИМУМЕ",
        range_label="8.50 – 10.00",
        bg_key="high_bg",
        fg_key="high_fg",
        min_score=8.5,
    ),
    GradeVerdict(
        key="good",
        title="Нормулб",
        subtitle="Ровный полёт без паники. Ещё пару десяток — и перейдёшь в лигу красав.",
        badge="СТАБИЛЬНЫЙ ХОД",
        range_label="6.50 – 8.49",
        bg_key="good_bg",
        fg_key="good_fg",
        min_score=6.5,
    ),
    GradeVerdict(
        key="mid",
        title="Иди доучивайся",
        subtitle="Сова уже постучала в окно. Самое время открыть конспект и закрыть хвосты.",
        badge="СОВА ПРЕДУПРЕЖДАЕТ",
        range_label="4.50 – 6.49",
        bg_key="mid_bg",
        fg_key="mid_fg",
        min_score=4.5,
    ),
    GradeVerdict(
        key="low",
        title="Ты лох",
        subtitle="Стрик сгорел дотла. Бери учебник прямо сейчас, пока сова не выехала за тобой.",
        badge="ТРЕВОГА · СТРИК СГОРЕЛ",
        range_label="0.00 – 4.49",
        bg_key="low_bg",
        fg_key="low_fg",
        min_score=0.0,
    ),
)

VERDICT_BY_KEY: dict[str, GradeVerdict] = {v.key: v for v in VERDICT_TIERS}


def classify_average(avg: float | None) -> GradeVerdict | None:
    """Возвращает вердикт Duolingo для числового среднего балла (10-балльная шкала)."""
    if avg is None:
        return None
    for tier in VERDICT_TIERS:
        if avg >= tier.min_score:
            return tier
    return VERDICT_TIERS[-1]


def summarize_subject_verdicts(report: DiaryReport) -> dict[str, list[tuple[str, float]]]:
    """Распределяет предметы отчёта по 4 категориям вердикта."""
    buckets: dict[str, list[tuple[str, float]]] = {t.key: [] for t in VERDICT_TIERS}
    for subj in report.subjects:
        avg = subj.year_current_average
        verdict = classify_average(avg)
        if verdict is not None and avg is not None:
            buckets[verdict.key].append((subj.name, avg))
    for items in buckets.values():
        items.sort(key=lambda pair: (-pair[1], pair[0].lower()))
    return buckets
