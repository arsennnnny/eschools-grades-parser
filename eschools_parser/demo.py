"""Генератор реалистичных демо-данных для предпросмотра таблиц без входа на сайт."""

from __future__ import annotations

from datetime import datetime, timezone

from .client import StudentContext
from .models import DiaryReport, build_diary_report


def _ms(year: int, month: int, day: int) -> int:
    return int(datetime(year, month, day, 9, 0, tzinfo=timezone.utc).timestamp() * 1000)


def build_demo_report() -> DiaryReport:
    """Создаёт реалистичный пример белорусского дневника за 2026/2027 учебный год (10-балльная система)."""
    ctx = StudentContext(
        user_full_name="Иванов Алексей Сергеевич",
        is_parent=False,
        profile_id="demo-student-1",
        school_id="demo-school-1",
        student_name="Иванов Алексей Сергеевич",
        school_name="ГУО «Гимназия № 1 г. Фаниполя»",
        class_uuid="demo-class-10a",
        class_label="10 «А»",
        school_year_label="2026/2027",
        school_year_uuid="demo-year-2026",
        children=[],
    )

    time_activities = [
        {"uuid": "q1", "type": "QUARTER", "title": "FIRST_QUARTER", "start_date": _ms(2026, 9, 1), "end_date": _ms(2026, 10, 31)},
        {"uuid": "q2", "type": "QUARTER", "title": "SECOND_QUARTER", "start_date": _ms(2026, 11, 9), "end_date": _ms(2026, 12, 24)},
        {"uuid": "q3", "type": "QUARTER", "title": "THIRD_QUARTER", "start_date": _ms(2027, 1, 11), "end_date": _ms(2027, 3, 20)},
        {"uuid": "q4", "type": "QUARTER", "title": "FOURTH_QUARTER", "start_date": _ms(2027, 3, 29), "end_date": _ms(2027, 5, 31)},
    ]

    week_activities = [
        {"uuid": "w1", "time_activity_id": "q1", "start_ts": _ms(2026, 9, 14), "end_ts": _ms(2026, 9, 19)},
        {"uuid": "w2", "time_activity_id": "q1", "start_ts": _ms(2026, 10, 12), "end_ts": _ms(2026, 10, 17)},
        {"uuid": "w3", "time_activity_id": "q2", "start_ts": _ms(2026, 11, 16), "end_ts": _ms(2026, 11, 21)},
        {"uuid": "w4", "time_activity_id": "q2", "start_ts": _ms(2026, 12, 7), "end_ts": _ms(2026, 12, 12)},
    ]

    subjects_teachers = [
        {"id": "s-phys", "subject_title": "Физика", "teacher": "Ковалёва Е. В."},
        {"id": "s-math", "subject_title": "Математика", "teacher": "Сидорова Т. Н."},
        {"id": "s-inf", "subject_title": "Информатика", "teacher": "Морозов А. П."},
        {"id": "s-ru", "subject_title": "Русский язык", "teacher": "Петрова И. И."},
        {"id": "s-be", "subject_title": "Беларуская мова", "teacher": "Казлоўская Н. А."},
        {"id": "s-en", "subject_title": "Английский язык", "teacher": "Громова О. В."},
        {"id": "s-chem", "subject_title": "Химия", "teacher": "Волкова С. М."},
        {"id": "s-hist", "subject_title": "История Беларуси", "teacher": "Давыдов И. К."},
    ]

    lessons_by_week = {
        "w1": [
            {
                "day_of_week": 1,
                "date": _ms(2026, 9, 14),
                "slots": [
                    {"lesson_uuid": "l1", "number": 1, "subject_id": "s-phys", "subject_title": "Физика", "topic": "Кинематика материальной точки", "lesson_mark": {"mark": "10", "kind": "SINGLE", "comment": "Лабораторная №1"}},
                    {"lesson_uuid": "l2", "number": 2, "subject_id": "s-math", "subject_title": "Математика", "topic": "Тригонометрические функции", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                    {"lesson_uuid": "l3", "number": 3, "subject_id": "s-ru", "subject_title": "Русский язык", "topic": "Орфография и пунктуация", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                ],
            },
            {
                "day_of_week": 3,
                "date": _ms(2026, 9, 16),
                "slots": [
                    {"lesson_uuid": "l4", "number": 1, "subject_id": "s-inf", "subject_title": "Информатика", "topic": "Алгоритмы на графах", "lesson_mark": {"mark": "10", "kind": "SINGLE"}},
                    {"lesson_uuid": "l5", "number": 2, "subject_id": "s-en", "subject_title": "Английский язык", "topic": "Reported Speech", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                    {"lesson_uuid": "l6", "number": 3, "subject_id": "s-chem", "subject_title": "Химия", "topic": "Органические соединения", "lesson_mark": {"mark": "7", "kind": "SINGLE"}},
                ],
            },
        ],
        "w2": [
            {
                "day_of_week": 2,
                "date": _ms(2026, 10, 13),
                "slots": [
                    {"lesson_uuid": "l7", "number": 1, "subject_id": "s-phys", "subject_title": "Физика", "topic": "Законы Ньютона", "lesson_mark": {"mark": "9/10", "kind": "DOUBLE", "comment": "Контрольная + ответ"}},
                    {"lesson_uuid": "l8", "number": 2, "subject_id": "s-math", "subject_title": "Математика", "topic": "Уравнения", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                    {"lesson_uuid": "l9", "number": 3, "subject_id": "s-be", "subject_title": "Беларуская мова", "topic": "Складаны сказ", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                    {"lesson_uuid": "l10", "number": 4, "subject_id": "s-hist", "subject_title": "История Беларуси", "topic": "XIX век", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                ],
            },
            {
                "day_of_week": 5,
                "date": _ms(2026, 10, 16),
                "slots": [
                    {"lesson_uuid": "l11", "number": 1, "subject_id": "s-chem", "subject_title": "Химия", "topic": "Алканы", "lesson_mark": {"mark": "н", "kind": "ABSENT"}},
                    {"lesson_uuid": "l12", "number": 2, "subject_id": "s-en", "subject_title": "Английский язык", "topic": "Listening", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                    {"lesson_uuid": "l13", "number": 3, "subject_id": "s-ru", "subject_title": "Русский язык", "topic": "Диктант", "lesson_mark": {"mark": "7/8", "kind": "DOUBLE"}},
                ],
            },
        ],
        "w3": [
            {
                "day_of_week": 1,
                "date": _ms(2026, 11, 16),
                "slots": [
                    {"lesson_uuid": "l14", "number": 1, "subject_id": "s-phys", "subject_title": "Физика", "topic": "Закон сохранения импульса", "lesson_mark": {"mark": "10", "kind": "SINGLE"}},
                    {"lesson_uuid": "l15", "number": 2, "subject_id": "s-math", "subject_title": "Математика", "topic": "Производная", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                    {"lesson_uuid": "l16", "number": 3, "subject_id": "s-inf", "subject_title": "Информатика", "topic": "Динамическое программирование", "lesson_mark": {"mark": "10", "kind": "SINGLE"}},
                    {"lesson_uuid": "l17", "number": 4, "subject_id": "s-chem", "subject_title": "Химия", "topic": "Алкены", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                ],
            },
        ],
        "w4": [
            {
                "day_of_week": 4,
                "date": _ms(2026, 12, 10),
                "slots": [
                    {"lesson_uuid": "l18", "number": 1, "subject_id": "s-phys", "subject_title": "Физика", "topic": "Механические колебания", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                    {"lesson_uuid": "l19", "number": 2, "subject_id": "s-math", "subject_title": "Математика", "topic": "Самостоятельная работа", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                    {"lesson_uuid": "l20", "number": 3, "subject_id": "s-be", "subject_title": "Беларуская мова", "topic": "Пераказ", "lesson_mark": {"mark": "9", "kind": "SINGLE"}},
                    {"lesson_uuid": "l21", "number": 4, "subject_id": "s-en", "subject_title": "Английский язык", "topic": "Essay", "lesson_mark": {"mark": "10", "kind": "SINGLE"}},
                    {"lesson_uuid": "l22", "number": 5, "subject_id": "s-hist", "subject_title": "История Беларуси", "topic": "Тест", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                    {"lesson_uuid": "l23", "number": 6, "subject_id": "s-ru", "subject_title": "Русский язык", "topic": "Изложение", "lesson_mark": {"mark": "8", "kind": "SINGLE"}},
                ],
            },
        ],
    }

    final_marks = {
        "marks": {
            "s-phys": {"FIRST_QUARTER": {"mark": "10"}},
            "s-math": {"FIRST_QUARTER": {"mark": "9"}},
            "s-inf": {"FIRST_QUARTER": {"mark": "10"}},
            "s-ru": {"FIRST_QUARTER": {"mark": "8"}},
            "s-be": {"FIRST_QUARTER": {"mark": "8"}},
            "s-en": {"FIRST_QUARTER": {"mark": "9"}},
            "s-chem": {"FIRST_QUARTER": {"mark": "7"}},
            "s-hist": {"FIRST_QUARTER": {"mark": "9"}},
        }
    }

    report = build_diary_report(
        {
            "context": ctx,
            "time_activities": time_activities,
            "week_activities": week_activities,
            "subjects_teachers": subjects_teachers,
            "educational_subjects": [],
            "final_marks": final_marks,
            "lessons_by_week": lessons_by_week,
            "failed_weeks": [],
        }
    )
    report.is_demo = True
    return report
