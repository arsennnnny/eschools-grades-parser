"""Модели данных и агрегация оценок по предметам и четвертям."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any

from .client import ChildProfile, StudentContext, _normalize_ts_ms, _str_id

MINSK_TZ = timezone(timedelta(hours=3))

QUARTER_KEYS = ("FIRST_QUARTER", "SECOND_QUARTER", "THIRD_QUARTER", "FOURTH_QUARTER")
QUARTER_LABELS = {
    "FIRST_QUARTER": "I четверть",
    "SECOND_QUARTER": "II четверть",
    "THIRD_QUARTER": "III четверть",
    "FOURTH_QUARTER": "IV четверть",
}
QUARTER_SHORT = {
    "FIRST_QUARTER": "I ч.",
    "SECOND_QUARTER": "II ч.",
    "THIRD_QUARTER": "III ч.",
    "FOURTH_QUARTER": "IV ч.",
}

EXTRA_PERIOD_ALIASES: dict[str, str] = {
    "FIRST_HALF_YEAR": "FIRST_HALF",
    "FIRST_HALF": "FIRST_HALF",
    "SECOND_HALF_YEAR": "SECOND_HALF",
    "SECOND_HALF": "SECOND_HALF",
    "YEAR": "YEAR",
    "ANNUAL": "YEAR",
    "EXAM": "EXAM",
    "FINAL": "FINAL",
}

EXTRA_PERIOD_LABELS = {
    "FIRST_HALF": "I полуг.",
    "SECOND_HALF": "II полуг.",
    "YEAR": "Год",
    "EXAM": "Экзамен",
    "FINAL": "Итог",
}

ABSENT_MARKERS = {"н", "н.", "б", "б.", "у", "у.", "н/б", "н/у", "оп", "оп.", "отс", "отс."}


@dataclass
class QuarterInfo:
    index: int  # 0..3
    key: str  # FIRST_QUARTER .. FOURTH_QUARTER
    label: str
    short_label: str
    uuid: str = ""
    start_ts: int | None = None
    end_ts: int | None = None


@dataclass
class GradeEntry:
    date_iso: str  # YYYY-MM-DD
    date_ts: int
    quarter_index: int  # 0..3, or -1 if unknown
    quarter_key: str
    subject_name: str
    raw_mark: str
    numeric_values: list[float] = field(default_factory=list)
    is_absent: bool = False
    kind: str = ""
    comment: str = ""
    topic: str = ""
    lesson_number: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date_iso,
            "quarter": QUARTER_LABELS.get(self.quarter_key, "—"),
            "quarter_key": self.quarter_key,
            "subject": self.subject_name,
            "mark": self.raw_mark,
            "numeric_values": self.numeric_values,
            "is_absent": self.is_absent,
            "kind": self.kind,
            "comment": self.comment,
            "topic": self.topic,
            "lesson_number": self.lesson_number,
        }


@dataclass
class QuarterSubjectStats:
    quarter_index: int
    quarter_key: str
    entries: list[GradeEntry] = field(default_factory=list)
    numeric_values: list[float] = field(default_factory=list)
    absent_count: int = 0
    official_mark: str = ""

    @property
    def count(self) -> int:
        return len(self.numeric_values)

    @property
    def average(self) -> float | None:
        if not self.numeric_values:
            return None
        return sum(self.numeric_values) / len(self.numeric_values)

    @property
    def rounded_forecast(self) -> int | None:
        avg = self.average
        if avg is None:
            return None
        return int(math.floor(avg + 0.5))

    @property
    def tens_to_next(self) -> tuple[int, int] | None:
        """Возвращает (целевая_оценка, сколько_десяток_нужно) либо None, если уже 10 или нет оценок."""
        if not self.numeric_values:
            return None
        rounded = self.rounded_forecast
        if rounded is None or rounded >= 10:
            return None
        target = rounded + 1
        threshold = target - 0.5
        total = sum(self.numeric_values)
        cnt = len(self.numeric_values)
        if total / cnt >= threshold:
            return None
        needed = max(1, math.ceil((cnt * threshold - total) / (10.0 - threshold)))
        return target, needed

    @property
    def marks_display(self) -> str:
        """Компактный список всех выставленных отметок (без пропусков)."""
        vals = [e.raw_mark for e in self.entries if not e.is_absent and e.raw_mark]
        return ", ".join(vals)

    def to_dict(self) -> dict[str, Any]:
        t_next = self.tens_to_next
        return {
            "quarter_index": self.quarter_index,
            "quarter_key": self.quarter_key,
            "marks": [e.to_dict() for e in self.entries if not e.is_absent],
            "marks_text": self.marks_display,
            "numeric_values": self.numeric_values,
            "count": self.count,
            "average": round(self.average, 2) if self.average is not None else None,
            "rounded_forecast": self.rounded_forecast,
            "official_mark": self.official_mark or None,
            "absent_count": self.absent_count,
            "next_target": t_next[0] if t_next else None,
            "tens_needed": t_next[1] if t_next else None,
        }


@dataclass
class SubjectSummary:
    name: str
    teacher: str = ""
    quarters: dict[str, QuarterSubjectStats] = field(default_factory=dict)
    extra_finals: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for idx, qk in enumerate(QUARTER_KEYS):
            if qk not in self.quarters:
                self.quarters[qk] = QuarterSubjectStats(quarter_index=idx, quarter_key=qk)

    @property
    def all_numeric_values(self) -> list[float]:
        out: list[float] = []
        for qk in QUARTER_KEYS:
            out.extend(self.quarters[qk].numeric_values)
        return out

    @property
    def total_marks_count(self) -> int:
        return len(self.all_numeric_values)

    @property
    def total_absent_count(self) -> int:
        return sum(self.quarters[qk].absent_count for qk in QUARTER_KEYS)

    @property
    def year_current_average(self) -> float | None:
        vals = self.all_numeric_values
        return (sum(vals) / len(vals)) if vals else None

    @property
    def year_quarters_average(self) -> float | None:
        """Среднее арифметическое выставленных четвертных оценок."""
        nums: list[float] = []
        for qk in QUARTER_KEYS:
            om = self.quarters[qk].official_mark
            num = parse_single_numeric(om)
            if num is not None:
                nums.append(num)
        return (sum(nums) / len(nums)) if nums else None

    @property
    def year_mark(self) -> str:
        return self.extra_finals.get("YEAR", "")

    @property
    def exam_mark(self) -> str:
        return self.extra_finals.get("EXAM", "")

    @property
    def final_mark(self) -> str:
        return self.extra_finals.get("FINAL", "")

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.name,
            "teacher": self.teacher,
            "quarters": {qk: self.quarters[qk].to_dict() for qk in QUARTER_KEYS},
            "extra_finals": dict(self.extra_finals),
            "year_current_average": round(self.year_current_average, 2)
            if self.year_current_average is not None
            else None,
            "year_quarters_average": round(self.year_quarters_average, 2)
            if self.year_quarters_average is not None
            else None,
            "total_marks_count": self.total_marks_count,
            "total_absent_count": self.total_absent_count,
        }


@dataclass
class DiaryReport:
    student_name: str
    school_name: str
    class_label: str
    school_year: str
    generated_at: str
    active_quarter_index: int  # 0..3
    quarters: list[QuarterInfo]
    subjects: list[SubjectSummary]
    all_entries: list[GradeEntry]
    failed_weeks_count: int = 0
    is_demo: bool = False
    children: list[ChildProfile] = field(default_factory=list)

    @property
    def present_extra_periods(self) -> list[str]:
        order = ["FIRST_HALF", "SECOND_HALF", "YEAR", "EXAM", "FINAL"]
        return [
            p
            for p in order
            if any(s.extra_finals.get(p) for s in self.subjects)
        ]

    @property
    def overall_current_average(self) -> float | None:
        vals = [v for s in self.subjects for v in s.all_numeric_values]
        return (sum(vals) / len(vals)) if vals else None

    def quarter_overall_current_average(self, qk: str) -> float | None:
        vals = [v for s in self.subjects for v in s.quarters[qk].numeric_values]
        return (sum(vals) / len(vals)) if vals else None

    def quarter_overall_official_average(self, qk: str) -> float | None:
        vals: list[float] = []
        for s in self.subjects:
            n = parse_single_numeric(s.quarters[qk].official_mark)
            if n is not None:
                vals.append(n)
        return (sum(vals) / len(vals)) if vals else None

    @property
    def total_marks_count(self) -> int:
        return sum(s.total_marks_count for s in self.subjects)

    @property
    def total_absent_count(self) -> int:
        return sum(s.total_absent_count for s in self.subjects)

    def to_dict(self) -> dict[str, Any]:
        return {
            "meta": {
                "student_name": self.student_name,
                "school_name": self.school_name,
                "class_label": self.class_label,
                "school_year": self.school_year,
                "generated_at": self.generated_at,
                "active_quarter_index": self.active_quarter_index,
                "failed_weeks_count": self.failed_weeks_count,
                "is_demo": self.is_demo,
            },
            "quarters": [
                {
                    "index": q.index,
                    "key": q.key,
                    "label": q.label,
                    "short_label": q.short_label,
                    "start_ts": q.start_ts,
                    "end_ts": q.end_ts,
                }
                for q in self.quarters
            ],
            "summary": {
                "overall_current_average": round(self.overall_current_average, 2)
                if self.overall_current_average is not None
                else None,
                "quarter_current_averages": {
                    qk: (
                        round(avg, 2)
                        if (avg := self.quarter_overall_current_average(qk)) is not None
                        else None
                    )
                    for qk in QUARTER_KEYS
                },
                "quarter_official_averages": {
                    qk: (
                        round(avg, 2)
                        if (avg := self.quarter_overall_official_average(qk)) is not None
                        else None
                    )
                    for qk in QUARTER_KEYS
                },
                "total_marks_count": self.total_marks_count,
                "total_absent_count": self.total_absent_count,
                "present_extra_periods": self.present_extra_periods,
            },
            "subjects": [s.to_dict() for s in self.subjects],
            "entries": [e.to_dict() for e in self.all_entries],
        }


def parse_single_numeric(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip().replace(",", ".")
    if not s:
        return None
    try:
        v = float(s)
        if 0.0 <= v <= 10.0:
            return v
    except ValueError:
        pass
    return None


def parse_lesson_mark(mark_obj: dict[str, Any]) -> tuple[str, list[float], bool, str, str]:
    """Разбирает lesson_mark -> (raw_mark, numeric_values, is_absent, kind, comment)."""
    raw_val = mark_obj.get("mark")
    raw_str = "" if raw_val is None else str(raw_val).strip()
    kind = str(mark_obj.get("kind") or "").strip().upper()
    comment = str(mark_obj.get("comment") or "").strip()

    if kind == "ABSENT" or raw_str.lower() in ABSENT_MARKERS:
        return raw_str or "н", [], True, kind or "ABSENT", comment

    if not raw_str:
        return "", [], False, kind, comment

    nums: list[float] = []
    for part in re.split(r"[/,;\s()]+", raw_str):
        token = part.strip()
        if not token:
            continue
        try:
            val = float(token.replace(",", "."))
            if 0.0 <= val <= 10.0:
                nums.append(val)
        except ValueError:
            continue

    return raw_str, nums, False, kind, comment


def _ts_to_iso_date(ts_ms: int) -> str:
    dt = datetime.fromtimestamp((ts_ms + 3 * 3_600_000) / 1000.0, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def _extract_quarter_index_from_title(title: str) -> int | None:
    up = title.strip().upper()
    if up in QUARTER_KEYS:
        return QUARTER_KEYS.index(up)
    low = title.lower()
    if re.search(r"\b(1|i)\b|перв|first", low) and not re.search(r"\b(2|3|4|ii|iii|iv)\b", low):
        return 0
    if re.search(r"\b(2|ii)\b|втор|second", low) and not re.search(r"\b(3|4|iii|iv)\b", low):
        return 1
    if re.search(r"\b(3|iii)\b|трет|third", low) and not re.search(r"\b(4|iv)\b", low):
        return 2
    if re.search(r"\b(4|iv)\b|четверт[аоыя]|fourth", low):
        return 3
    return None


def build_quarters_and_week_map(
    time_activities: list[dict[str, Any]],
    week_activities: list[dict[str, Any]],
) -> tuple[list[QuarterInfo], dict[str, int]]:
    """Строит список 4 четвертей и отображение week_uuid -> quarter_index (0..3)."""
    quarter_acts: list[dict[str, Any]] = []
    for act in time_activities:
        act_type = str(act.get("type") or "").upper()
        title = str(act.get("title") or "")
        summary = str(act.get("summary") or "")
        combined = f"{title} {summary}".lower()
        if "VACATION" in act_type or "каникул" in combined:
            continue
        if (
            "QUARTER" in act_type
            or title.strip().upper() in QUARTER_KEYS
            or "четверт" in combined
            or "чвэрц" in combined
            or "quarter" in combined
        ):
            quarter_acts.append(act)

    def _act_start(act: dict[str, Any]) -> int:
        ts = _normalize_ts_ms(act.get("start_ts") or act.get("start_date"))
        if ts is not None:
            return ts
        act_uuid = _str_id(act.get("uuid"))
        week_starts = [
            _normalize_ts_ms(w.get("start_ts")) or 0
            for w in week_activities
            if _str_id(w.get("time_activity_id")) == act_uuid
        ]
        return min(week_starts) if week_starts else 10**18

    quarter_acts.sort(key=_act_start)

    quarters_by_idx: dict[int, QuarterInfo] = {}
    unassigned_acts: list[dict[str, Any]] = []
    for act in quarter_acts:
        idx = _extract_quarter_index_from_title(str(act.get("title") or ""))
        if idx is not None and idx not in quarters_by_idx:
            quarters_by_idx[idx] = QuarterInfo(
                index=idx,
                key=QUARTER_KEYS[idx],
                label=QUARTER_LABELS[QUARTER_KEYS[idx]],
                short_label=QUARTER_SHORT[QUARTER_KEYS[idx]],
                uuid=_str_id(act.get("uuid")),
                start_ts=_normalize_ts_ms(act.get("start_ts") or act.get("start_date")),
                end_ts=_normalize_ts_ms(act.get("end_ts") or act.get("end_date")),
            )
        else:
            unassigned_acts.append(act)

    for act in unassigned_acts:
        for idx in range(4):
            if idx not in quarters_by_idx:
                quarters_by_idx[idx] = QuarterInfo(
                    index=idx,
                    key=QUARTER_KEYS[idx],
                    label=QUARTER_LABELS[QUARTER_KEYS[idx]],
                    short_label=QUARTER_SHORT[QUARTER_KEYS[idx]],
                    uuid=_str_id(act.get("uuid")),
                    start_ts=_normalize_ts_ms(act.get("start_ts") or act.get("start_date")),
                    end_ts=_normalize_ts_ms(act.get("end_ts") or act.get("end_date")),
                )
                break

    for idx in range(4):
        if idx not in quarters_by_idx:
            quarters_by_idx[idx] = QuarterInfo(
                index=idx,
                key=QUARTER_KEYS[idx],
                label=QUARTER_LABELS[QUARTER_KEYS[idx]],
                short_label=QUARTER_SHORT[QUARTER_KEYS[idx]],
            )

    quarters = [quarters_by_idx[i] for i in range(4)]
    uuid_to_q = {q.uuid: q.index for q in quarters if q.uuid}

    if not uuid_to_q:
        parent_min: dict[str, int] = {}
        for w in week_activities:
            pid = _str_id(w.get("time_activity_id"))
            st = _normalize_ts_ms(w.get("start_ts")) or 0
            if pid:
                parent_min[pid] = min(parent_min.get(pid, st), st)
        sorted_parents = sorted(parent_min.items(), key=lambda kv: kv[1])
        for idx, (pid, _st) in enumerate(sorted_parents[:4]):
            uuid_to_q[pid] = idx
            quarters[idx].uuid = pid

    week_to_q: dict[str, int] = {}
    for w in week_activities:
        w_uuid = _str_id(w.get("uuid"))
        if not w_uuid:
            continue
        pid = _str_id(w.get("time_activity_id"))
        if pid in uuid_to_q:
            week_to_q[w_uuid] = uuid_to_q[pid]
            continue
        w_start = _normalize_ts_ms(w.get("start_ts"))
        if w_start is not None:
            for q in quarters:
                if q.start_ts is not None and q.end_ts is not None:
                    if q.start_ts - 86_400_000 <= w_start <= q.end_ts + 86_400_000:
                        week_to_q[w_uuid] = q.index
                        break

    return quarters, week_to_q


def _detect_active_quarter(quarters: list[QuarterInfo], now_ms: int | None = None) -> int:
    if now_ms is None:
        now_ms = int(datetime.now(tz=MINSK_TZ).timestamp() * 1000)
    for q in quarters:
        if q.start_ts is not None and q.end_ts is not None:
            if q.start_ts <= now_ms <= q.end_ts + 86_400_000:
                return q.index
    past = [q for q in quarters if q.start_ts is not None and q.start_ts <= now_ms]
    if past:
        return past[-1].index
    return 0


def build_diary_report(bundle: dict[str, Any]) -> DiaryReport:
    """Агрегирует сырой пакет API diary.e-schools.by в структурированный отчёт по предметам и четвертям."""
    ctx: StudentContext = bundle["context"]
    time_activities: list[dict[str, Any]] = bundle.get("time_activities") or []
    week_activities: list[dict[str, Any]] = bundle.get("week_activities") or []
    subjects_teachers: list[dict[str, Any]] = bundle.get("subjects_teachers") or []
    edu_subjects: list[dict[str, Any]] = bundle.get("educational_subjects") or []
    final_marks_doc: dict[str, Any] = bundle.get("final_marks") or {}
    lessons_by_week: dict[str, list[dict[str, Any]]] = bundle.get("lessons_by_week") or {}
    failed_weeks: list[str] = bundle.get("failed_weeks") or []

    quarters, week_to_q = build_quarters_and_week_map(time_activities, week_activities)

    uuid_to_title: dict[str, str] = {}
    title_to_teacher: dict[str, str] = {}
    canonical_titles: dict[str, str] = {}

    def _register_subject(subj_id: str, title: str, teacher: str = "") -> str:
        clean_title = " ".join(title.split()).strip()
        if not clean_title:
            return ""
        low = clean_title.lower()
        display = canonical_titles.setdefault(low, clean_title)
        if subj_id:
            uuid_to_title[subj_id] = display
        if teacher and display not in title_to_teacher:
            title_to_teacher[display] = teacher.strip()
        return display

    for st in subjects_teachers:
        _register_subject(
            _str_id(st.get("id") or st.get("uuid") or st.get("subject_id")),
            str(st.get("subject_title") or st.get("name") or ""),
            str(st.get("teacher") or ""),
        )
    for es in edu_subjects:
        _register_subject(
            _str_id(es.get("uuid") or es.get("id")),
            str(es.get("name") or es.get("title") or ""),
        )

    subjects_map: dict[str, SubjectSummary] = {}

    def _get_or_create_subject(title: str) -> SubjectSummary:
        display = _register_subject("", title)
        if display not in subjects_map:
            subjects_map[display] = SubjectSummary(
                name=display,
                teacher=title_to_teacher.get(display, ""),
            )
        elif not subjects_map[display].teacher and title_to_teacher.get(display):
            subjects_map[display].teacher = title_to_teacher[display]
        return subjects_map[display]

    for title in canonical_titles.values():
        _get_or_create_subject(title)

    all_entries: list[GradeEntry] = []
    seen_keys: set[tuple[Any, ...]] = set()

    for week_uuid, days in lessons_by_week.items():
        q_idx = week_to_q.get(week_uuid, -1)
        for day in days:
            day_ts = _normalize_ts_ms(day.get("date"))
            if day_ts is None:
                continue
            date_iso = _ts_to_iso_date(day_ts)

            eff_q_idx = q_idx
            if eff_q_idx < 0:
                for q in quarters:
                    if q.start_ts is not None and q.end_ts is not None:
                        if q.start_ts - 86_400_000 <= day_ts <= q.end_ts + 86_400_000:
                            eff_q_idx = q.index
                            break
            q_key = QUARTER_KEYS[eff_q_idx] if 0 <= eff_q_idx < 4 else ""

            for slot_idx, slot in enumerate(day.get("slots") or []):
                if not isinstance(slot, dict):
                    continue
                subj_id = _str_id(slot.get("subject_id"))
                raw_title = str(slot.get("subject_title") or "").strip()
                title = uuid_to_title.get(subj_id) or raw_title
                if not title:
                    continue
                display_title = _register_subject(subj_id, title)
                subj_summary = _get_or_create_subject(display_title)

                raw_marks = slot.get("lesson_mark")
                if not raw_marks:
                    continue
                mark_objs = raw_marks if isinstance(raw_marks, list) else [raw_marks]
                lesson_uuid = _str_id(slot.get("lesson_uuid") or slot.get("uuid") or slot.get("id"))
                try:
                    lesson_num = int(slot.get("number") or 0)
                except (TypeError, ValueError):
                    lesson_num = 0
                topic = str(slot.get("topic") or "").strip()

                for m_idx, m_obj in enumerate(mark_objs):
                    if not isinstance(m_obj, dict):
                        continue
                    raw_mark, num_vals, is_absent, kind, comment = parse_lesson_mark(m_obj)
                    if not raw_mark and not is_absent:
                        continue

                    mark_uuid = _str_id(m_obj.get("uuid"))
                    if mark_uuid:
                        dedup_key: tuple[Any, ...] = ("muuid", mark_uuid)
                    elif lesson_uuid:
                        dedup_key = ("luuid", lesson_uuid, m_idx, raw_mark)
                    else:
                        dedup_key = ("slot", date_iso, lesson_num, slot_idx, display_title, m_idx, raw_mark)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    entry = GradeEntry(
                        date_iso=date_iso,
                        date_ts=day_ts,
                        quarter_index=eff_q_idx,
                        quarter_key=q_key,
                        subject_name=display_title,
                        raw_mark=raw_mark,
                        numeric_values=num_vals,
                        is_absent=is_absent,
                        kind=kind,
                        comment=comment,
                        topic=topic,
                        lesson_number=lesson_num,
                    )
                    all_entries.append(entry)

                    if q_key:
                        q_stats = subj_summary.quarters[q_key]
                        q_stats.entries.append(entry)
                        if is_absent:
                            q_stats.absent_count += 1
                        else:
                            q_stats.numeric_values.extend(num_vals)

    raw_finals = final_marks_doc.get("marks") if isinstance(final_marks_doc, dict) else None
    if isinstance(raw_finals, dict):
        for subj_uuid, periods in raw_finals.items():
            if not isinstance(periods, dict):
                continue
            title = uuid_to_title.get(_str_id(subj_uuid), "")
            if not title:
                for cell in periods.values():
                    if isinstance(cell, dict):
                        alt_id = _str_id(cell.get("subject_id"))
                        if alt_id and alt_id in uuid_to_title:
                            title = uuid_to_title[alt_id]
                            break
                        alt_title = str(cell.get("subject_title") or cell.get("subject_name") or "").strip()
                        if alt_title:
                            title = alt_title
                            break
            if not title:
                continue

            subj_summary = _get_or_create_subject(title)
            for raw_period, cell in periods.items():
                mark_str = ""
                if isinstance(cell, dict):
                    val = cell.get("mark")
                    if val is not None:
                        mark_str = str(val).strip()
                elif cell is not None:
                    mark_str = str(cell).strip()
                if not mark_str:
                    continue

                p_upper = str(raw_period).strip().upper()
                if p_upper in QUARTER_KEYS:
                    subj_summary.quarters[p_upper].official_mark = mark_str
                elif p_upper in EXTRA_PERIOD_ALIASES:
                    canonical_extra = EXTRA_PERIOD_ALIASES[p_upper]
                    subj_summary.extra_finals[canonical_extra] = mark_str
                else:
                    idx = _extract_quarter_index_from_title(raw_period)
                    if idx is not None:
                        subj_summary.quarters[QUARTER_KEYS[idx]].official_mark = mark_str

    all_entries.sort(key=lambda e: (e.date_ts, e.lesson_number, e.subject_name))
    for s in subjects_map.values():
        for qk in QUARTER_KEYS:
            s.quarters[qk].entries.sort(key=lambda e: (e.date_ts, e.lesson_number))

    active_subjects = [
        s
        for s in subjects_map.values()
        if s.total_marks_count > 0
        or s.total_absent_count > 0
        or any(s.quarters[qk].official_mark for qk in QUARTER_KEYS)
        or bool(s.extra_finals)
    ]
    final_subjects = active_subjects if active_subjects else list(subjects_map.values())
    final_subjects.sort(key=lambda s: s.name.lower())

    return DiaryReport(
        student_name=ctx.student_name,
        school_name=ctx.school_name,
        class_label=ctx.class_label,
        school_year=ctx.school_year_label,
        generated_at=datetime.now(tz=MINSK_TZ).strftime("%d.%m.%Y %H:%M"),
        active_quarter_index=_detect_active_quarter(quarters),
        quarters=quarters,
        subjects=final_subjects,
        all_entries=all_entries,
        failed_weeks_count=len(failed_weeks),
        children=ctx.children,
    )
