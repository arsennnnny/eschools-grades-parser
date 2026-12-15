"""HTTP-клиент API diary.e-schools.by для загрузки профиля, четвертей и оценок."""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable
from urllib.parse import quote

import requests

from .auth import (
    BASE_URL,
    USER_AGENT,
    AuthTokens,
    ESchoolsAuthError,
    NetworkError,
    refresh_access_token,
)

logger = logging.getLogger("eschools_parser.client")

ProgressCallback = Callable[[int, int, str], None]


class ESchoolsAPIError(Exception):
    """Ошибка при обращении к API diary.e-schools.by."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ChildProfile:
    profile_id: str
    school_id: str
    full_name: str
    class_uuid: str = ""


@dataclass
class StudentContext:
    user_full_name: str
    is_parent: bool
    profile_id: str
    school_id: str
    student_name: str
    school_name: str
    class_uuid: str
    class_label: str
    school_year_label: str
    school_year_uuid: str
    children: list[ChildProfile]


def _str_id(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_ts_ms(ts: Any) -> int | None:
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)):
        val = int(ts)
        return val * 1000 if 0 < val < 1_000_000_000_000 else val
    s = str(ts).strip()
    if s.isdigit():
        val = int(s)
        return val * 1000 if 0 < val < 1_000_000_000_000 else val
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue
    return None


def _current_academic_year(now: datetime | None = None) -> tuple[int, int]:
    now = now or datetime.now()
    start = now.year - 1 if now.month < 9 else now.year
    return start, start + 1


class ESchoolsClient:
    """Клиент API diary.e-schools.by с автообновлением токена."""

    def __init__(
        self,
        tokens: AuthTokens,
        *,
        timeout: float = 20.0,
        on_tokens_updated: Callable[[AuthTokens], None] | None = None,
    ):
        self.tokens = tokens
        self.timeout = timeout
        self.on_tokens_updated = on_tokens_updated

    def _headers(self, *, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Authorization": self.tokens.access_token.strip(),
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        retry_auth: bool = True,
        max_retries: int = 2,
    ) -> Any:
        if not path.startswith("/") or path.startswith("//"):
            raise ESchoolsAPIError(f"Некорректный путь API: {path}")
        url = f"{BASE_URL}{path}"
        content_type = "application/json" if json_body is not None else None

        last_exc: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                resp = requests.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=json_body,
                    headers=self._headers(content_type=content_type),
                    allow_redirects=False,
                    timeout=self.timeout,
                )
            except requests.Timeout as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise NetworkError(
                    f"Таймаут запроса к {path}. Проверьте соединение и отключите VPN для diary.e-schools.by."
                ) from exc
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise NetworkError(f"Сетевая ошибка при запросе {path}: {exc}") from exc

            if resp.status_code == 401 and retry_auth and self.tokens.refresh_token:
                logger.debug("HTTP 401 on %s — trying token refresh", path)
                try:
                    new_tokens = refresh_access_token(self.tokens.refresh_token, timeout=self.timeout)
                    new_tokens.role_hint = self.tokens.role_hint
                    self.tokens = new_tokens
                    if self.on_tokens_updated:
                        self.on_tokens_updated(new_tokens)
                    return self.request_json(
                        method,
                        path,
                        params=params,
                        json_body=json_body,
                        retry_auth=False,
                        max_retries=max_retries,
                    )
                except ESchoolsAuthError as refresh_exc:
                    raise ESchoolsAPIError(
                        "Сессия истекла и не удалось обновить токен — выполните вход заново.",
                        status_code=401,
                    ) from refresh_exc

            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(0.6 * (attempt + 1))
                continue

            if not (200 <= resp.status_code < 300):
                preview = (resp.text or "").strip()[:240]
                raise ESchoolsAPIError(
                    f"API {path} вернул HTTP {resp.status_code}" + (f": {preview}" if preview else ""),
                    status_code=resp.status_code,
                )

            if not resp.content:
                return None
            try:
                return resp.json()
            except ValueError as exc:
                raise ESchoolsAPIError(f"API {path} вернул невалидный JSON") from exc

        raise NetworkError(f"Не удалось выполнить запрос {path}: {last_exc}")

    def get_me(self) -> dict[str, Any]:
        data = self.request_json("GET", "/api/v1/admin/auth/me")
        if not isinstance(data, dict):
            raise ESchoolsAPIError("Неожиданный формат ответа /api/v1/admin/auth/me")
        return data

    def get_school_year(self) -> dict[str, Any] | None:
        try:
            data = self.request_json("GET", "/api/v1/education/diary/school_year")
            return data if isinstance(data, dict) else None
        except (ESchoolsAPIError, NetworkError) as exc:
            logger.debug("Failed to fetch school_year: %s", exc)
            return None

    def get_school_name(self, school_id: str) -> str:
        query = json.dumps(
            {
                "expr": {
                    "units": [{"field": "uuid", "operator": "EQUAL", "operands": [school_id]}],
                    "operator": "AND",
                }
            },
            ensure_ascii=False,
        )
        try:
            data = self.request_json("GET", "/api/v1/institution/schools", params={"q": query})
            if isinstance(data, list) and data and isinstance(data[0], dict):
                return str(data[0].get("short_name") or data[0].get("short_name_be") or "").strip()
        except (ESchoolsAPIError, NetworkError):
            pass
        return ""

    def get_classes(
        self,
        school_id: str,
        student_id: str,
        *,
        start_year: int,
        end_year: int,
        school_year_uuid: str = "",
    ) -> list[dict[str, Any]]:
        path = (
            f"/api/v1/education/diary/schools/{quote(school_id, safe='')}"
            f"/students/{quote(student_id, safe='')}/classes"
        )
        body: dict[str, Any] = {
            "from": f"01.09.{start_year:04d}",
            "to": f"31.05.{end_year:04d}",
        }
        if school_year_uuid:
            body["school_period"] = school_year_uuid

        def _extract_classes(payload: Any) -> list[dict[str, Any]]:
            if isinstance(payload, list):
                return [c for c in payload if isinstance(c, dict)]
            if isinstance(payload, dict):
                classes_list = payload.get("classes")
                if isinstance(classes_list, list) and classes_list:
                    return [c for c in classes_list if isinstance(c, dict)]
                by_date = payload.get("classes_by_date")
                if isinstance(by_date, dict):
                    seen: list[str] = []
                    for vals in by_date.values():
                        if isinstance(vals, list):
                            for cid in vals:
                                cid_s = _str_id(cid)
                                if cid_s and cid_s not in seen:
                                    seen.append(cid_s)
                    return [{"uuid": cid, "label": ""} for cid in seen]
            return []

        try:
            res = self.request_json("POST", path, json_body=body)
            classes = _extract_classes(res)
            if classes:
                return classes
        except ESchoolsAPIError as exc:
            logger.debug("POST classes with full year failed (%s), trying today/GET", exc)

        # Фолбэк 1: сегодняшняя дата
        today = datetime.now().strftime("%d.%m.%Y")
        try:
            res = self.request_json("POST", path, json_body={"from": today, "to": today})
            classes = _extract_classes(res)
            if classes:
                return classes
        except ESchoolsAPIError:
            pass

        # Фолбэк 2: GET
        res = self.request_json("GET", path)
        return _extract_classes(res)

    def get_time_activities(self) -> list[dict[str, Any]]:
        data = self.request_json("GET", "/api/v1/education/diary/time_activities")
        return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []

    def get_week_activities(self) -> list[dict[str, Any]]:
        data = self.request_json("GET", "/api/v1/education/diary/time_activities/week_activities")
        return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []

    def get_educational_subjects(self, school_id: str, class_id: str, student_id: str) -> list[dict[str, Any]]:
        path = (
            f"/api/v1/education/diary/schools/{quote(school_id, safe='')}"
            f"/classes/{quote(class_id, safe='')}"
            f"/students/{quote(student_id, safe='')}/educational_subjects"
        )
        try:
            data = self.request_json("GET", path)
            return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
        except (ESchoolsAPIError, NetworkError) as exc:
            logger.debug("educational_subjects failed: %s", exc)
            return []

    def get_subjects_with_teachers(self, school_id: str, class_id: str, student_id: str) -> list[dict[str, Any]]:
        path = (
            f"/api/v1/education/diary/schools/{quote(school_id, safe='')}"
            f"/students/{quote(student_id, safe='')}"
            f"/classes/{quote(class_id, safe='')}/subjects"
        )
        try:
            data = self.request_json("GET", path)
            return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
        except (ESchoolsAPIError, NetworkError) as exc:
            logger.debug("subjects_with_teachers failed: %s", exc)
            return []

    def get_final_marks(self, school_id: str, class_id: str, student_id: str) -> dict[str, Any]:
        path = (
            f"/api/v1/education/diary/schools/{quote(school_id, safe='')}"
            f"/classes/{quote(class_id, safe='')}"
            f"/students/{quote(student_id, safe='')}/final/whole"
        )
        try:
            data = self.request_json("GET", path)
            return data if isinstance(data, dict) else {}
        except (ESchoolsAPIError, NetworkError) as exc:
            logger.debug("final/whole failed: %s", exc)
            return {}

    def get_week_lessons(
        self,
        school_id: str,
        class_id: str,
        student_id: str,
        week_uuid: str,
    ) -> list[dict[str, Any]]:
        path = (
            f"/api/v1/education/diary/schools/{quote(school_id, safe='')}"
            f"/classes/{quote(class_id, safe='')}"
            f"/students/{quote(student_id, safe='')}/lessons"
        )
        data = self.request_json("GET", path, params={"week_activity_uuid": week_uuid})
        return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []

    @staticmethod
    def parse_me_profile(me: dict[str, Any]) -> tuple[bool, str, str, str, str, list[ChildProfile]]:
        """Разбирает ответ /api/v1/admin/auth/me (поддерживает плоский и вложенный формат)."""
        person = me.get("person") if isinstance(me.get("person"), dict) else {}
        school_obj = me.get("school") if isinstance(me.get("school"), dict) else {}

        person_kind = str(
            person.get("person_kind")
            or me.get("person_kind")
            or person.get("role")
            or me.get("role")
            or ""
        ).upper()

        raw_roles = person.get("roles") or me.get("roles") or []
        if isinstance(raw_roles, str):
            raw_roles = [raw_roles]
        roles = [str(r).upper() for r in raw_roles if r]

        is_parent = person_kind == "PARENT" or "PARENT" in roles
        full_name = str(person.get("full_name") or me.get("full_name") or "").strip()
        profile_id = _str_id(person.get("profile_id") or me.get("profile_id"))
        school_id = _str_id(
            me.get("school_id")
            or me.get("our_school_id")
            or school_obj.get("org_id")
            or school_obj.get("uuid")
            or school_obj.get("id")
        )
        school_name = str(
            me.get("school_name")
            or school_obj.get("short_name")
            or school_obj.get("name")
            or ""
        ).strip()

        raw_children = person.get("students_for_parent") or me.get("students_for_parent") or []
        children: list[ChildProfile] = []
        if isinstance(raw_children, list):
            for ch in raw_children:
                if not isinstance(ch, dict):
                    continue
                cid = _str_id(ch.get("profile_id"))
                sid = _str_id(ch.get("school_id") or school_id)
                cname = str(ch.get("full_name") or ch.get("name") or "").strip()
                cclass = _str_id(ch.get("class_uuid"))
                if cid:
                    children.append(
                        ChildProfile(
                            profile_id=cid,
                            school_id=sid,
                            full_name=cname or f"Ученик {cid}",
                            class_uuid=cclass,
                        )
                    )

        return is_parent, full_name, profile_id, school_id, school_name, children

    def resolve_context(self, *, child_selector: str | int | None = None) -> StudentContext:
        """Определяет школу, ученика, класс и учебный год."""
        me = self.get_me()
        is_parent, user_name, profile_id, school_id, school_name, children = self.parse_me_profile(me)
        class_uuid_hint = _str_id((me.get("person") or {}).get("class_uuid") if isinstance(me.get("person"), dict) else me.get("class_uuid"))

        if is_parent or (not profile_id and children):
            is_parent = True
            if not children:
                raise ESchoolsAPIError("К родительскому аккаунту не привязано ни одного ученика.")
            chosen = self._pick_child(children, child_selector)
            profile_id = chosen.profile_id
            school_id = chosen.school_id or school_id
            student_name = chosen.full_name
            if chosen.class_uuid:
                class_uuid_hint = chosen.class_uuid
            if school_id and not school_name:
                school_name = self.get_school_name(school_id)
        else:
            student_name = user_name or "Ученик"

        if not profile_id or not school_id:
            raise ESchoolsAPIError("Не удалось определить profile_id или school_id в ответе /auth/me.")

        year = self.get_school_year()
        if year and year.get("start_year") and year.get("end_year"):
            start_year = int(year["start_year"])
            end_year = int(year["end_year"])
            year_label = str(year.get("label") or f"{start_year}/{end_year}")
            year_uuid = _str_id(year.get("uuid"))
        else:
            start_year, end_year = _current_academic_year()
            year_label = f"{start_year}/{end_year}"
            year_uuid = ""

        classes = self.get_classes(
            school_id,
            profile_id,
            start_year=start_year,
            end_year=end_year,
            school_year_uuid=year_uuid,
        )
        chosen_class: dict[str, Any] | None = None
        if class_uuid_hint:
            chosen_class = next((c for c in classes if _str_id(c.get("uuid")) == class_uuid_hint), None)
        if not chosen_class and classes:
            active = [c for c in classes if not c.get("dt_disbanded")]
            chosen_class = active[0] if active else classes[0]

        if chosen_class:
            class_uuid = _str_id(chosen_class.get("uuid"))
            class_label = str(
                chosen_class.get("label")
                or chosen_class.get("class_number")
                or chosen_class.get("summary")
                or ""
            ).strip()
        elif class_uuid_hint:
            class_uuid = class_uuid_hint
            class_label = ""
        else:
            raise ESchoolsAPIError("Не удалось определить класс ученика за текущий учебный год.")

        return StudentContext(
            user_full_name=user_name or student_name,
            is_parent=is_parent,
            profile_id=profile_id,
            school_id=school_id,
            student_name=student_name,
            school_name=school_name,
            class_uuid=class_uuid,
            class_label=class_label,
            school_year_label=year_label,
            school_year_uuid=year_uuid,
            children=children,
        )

    @staticmethod
    def _pick_child(children: list[ChildProfile], selector: str | int | None) -> ChildProfile:
        if selector is None or selector == "":
            return children[0]
        if isinstance(selector, int):
            idx = selector - 1 if selector >= 1 else selector
            if 0 <= idx < len(children):
                return children[idx]
            raise ESchoolsAPIError(f"Номер ученика {selector} вне диапазона (1..{len(children)})")
        sel = str(selector).strip()
        if sel.isdigit():
            for ch in children:
                if ch.profile_id == sel:
                    return ch
            idx = int(sel) - 1
            if 0 <= idx < len(children):
                return children[idx]
        low = sel.lower()
        for ch in children:
            if ch.profile_id == sel or low in ch.full_name.lower():
                return ch
        raise ESchoolsAPIError(f"Ученик '{selector}' не найден среди привязанных к аккаунту.")

    def fetch_raw_diary_bundle(
        self,
        *,
        child_selector: str | int | None = None,
        include_future_weeks: bool = False,
        max_workers: int = 3,
        on_progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Загружает полный сырой пакет данных дневника для дальнейшей агрегации."""
        if on_progress:
            on_progress(0, 1, "Загрузка профиля и класса…")
        ctx = self.resolve_context(child_selector=child_selector)

        if on_progress:
            on_progress(0, 1, "Загрузка четвертей, предметов и итоговых оценок…")
        time_activities = self.get_time_activities()
        week_activities = self.get_week_activities()
        subjects_teachers = self.get_subjects_with_teachers(ctx.school_id, ctx.class_uuid, ctx.profile_id)
        edu_subjects = self.get_educational_subjects(ctx.school_id, ctx.class_uuid, ctx.profile_id)
        final_marks = self.get_final_marks(ctx.school_id, ctx.class_uuid, ctx.profile_id)

        now_ms = int(time.time() * 1000)
        horizon_ms = now_ms + 7 * 86_400_000
        if include_future_weeks:
            weeks_to_fetch = list(week_activities)
        else:
            weeks_to_fetch = [
                w
                for w in week_activities
                if (_normalize_ts_ms(w.get("start_ts")) or 0) <= horizon_ms
            ]
            if not weeks_to_fetch and week_activities:
                weeks_to_fetch = list(week_activities)

        lessons_by_week: dict[str, list[dict[str, Any]]] = {}
        failed_weeks: list[str] = []
        total_weeks = len(weeks_to_fetch)

        if on_progress:
            on_progress(0, max(total_weeks, 1), f"Загрузка оценок за {total_weeks} учебн. нед.…")

        def _load_one(week: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
            w_uuid = _str_id(week.get("uuid"))
            days = self.get_week_lessons(ctx.school_id, ctx.class_uuid, ctx.profile_id, w_uuid)
            return w_uuid, days

        done = 0
        workers = max(1, min(max_workers, total_weeks or 1))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_load_one, w): _str_id(w.get("uuid")) for w in weeks_to_fetch if _str_id(w.get("uuid"))}
            for fut in as_completed(futures):
                w_uuid = futures[fut]
                try:
                    uid, days = fut.result()
                    lessons_by_week[uid] = days
                except Exception as exc:
                    logger.warning("Failed to fetch week %s: %s", w_uuid, exc)
                    failed_weeks.append(w_uuid)
                done += 1
                if on_progress:
                    on_progress(done, max(total_weeks, 1), f"Загружено недель: {done}/{total_weeks}")

        return {
            "context": ctx,
            "time_activities": time_activities,
            "week_activities": week_activities,
            "subjects_teachers": subjects_teachers,
            "educational_subjects": edu_subjects,
            "final_marks": final_marks,
            "lessons_by_week": lessons_by_week,
            "failed_weeks": failed_weeks,
        }
