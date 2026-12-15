"""Авторизация на diary.e-schools.by (ученик через RIOS OAuth и родитель)."""

from __future__ import annotations

import base64
import html as html_lib
import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("eschools_parser.auth")

BASE_URL = "https://diary.e-schools.by"
OAUTH_HOST = "oauth.rios.unibel.by"
DIARY_HOST = "diary.e-schools.by"
OAUTH_ORIGIN = f"https://{OAUTH_HOST}"

LOGIN_STUDENT_PATH = "/api/v1/admin/auth/login/student"
LOGIN_PARENT_PATH = "/api/v1/auth/login/parent"
DATA_FOR_LOGIN_PATH = "/api/v1/admin/auth/data_for_login/{uuid}"
AUTH_LOGIN_PATH = "/api/v1/auth/login"
AUTH_REFRESH_PATH = "/api/v1/auth/refresh"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

RoleType = Literal["auto", "student", "parent"]


class ESchoolsAuthError(Exception):
    """Ошибка авторизации на diary.e-schools.by."""

    def __init__(self, message: str, *, code: str = "auth_error", retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class InvalidCredentialsError(ESchoolsAuthError):
    """Неверный логин или пароль."""

    def __init__(self, message: str = "Неверный логин или пароль"):
        super().__init__(message, code="invalid_credentials", retryable=False)


class NetworkError(ESchoolsAuthError):
    """Сетевая ошибка / таймаут (часто из-за включённого VPN)."""

    def __init__(self, message: str):
        super().__init__(message, code="network_error", retryable=True)


@dataclass
class AuthTokens:
    access_token: str
    refresh_token: str = ""
    role_hint: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "role_hint": self.role_hint,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuthTokens:
        token = str(data.get("access_token") or data.get("auth_token") or data.get("authToken") or "").strip()
        refresh = str(data.get("refresh_token") or data.get("refreshToken") or "").strip()
        return cls(
            access_token=token,
            refresh_token=refresh,
            role_hint=str(data.get("role_hint") or ""),
        )


def _validate_https_host(url: str, allowed_hosts: set[str]) -> str:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in allowed_hosts
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ESchoolsAuthError(
            f"Неожиданный редирект на сторонний домен: {parsed.hostname or url}",
            code="unexpected_redirect",
        )
    return url


def _resolve_url(base_url: str, location: str) -> str:
    clean = html_lib.unescape(location.strip())
    return urljoin(base_url, clean)


def extract_meta_refresh(html_text: str) -> str | None:
    """Извлекает URL из тега <meta http-equiv='refresh' content='...;url=...'>."""
    if not html_text:
        return None
    soup = BeautifulSoup(html_text, "html.parser")
    for meta in soup.find_all("meta"):
        http_equiv = str(meta.get("http-equiv") or "").strip().lower()
        if http_equiv != "refresh":
            continue
        content = str(meta.get("content") or "")
        match = re.search(r"url\s*=\s*['\"]?([^'\";\s>]+)", content, flags=re.IGNORECASE)
        if match:
            return html_lib.unescape(match.group(1).strip())

    # Фолбэк регуляркой на случай нестандартного HTML
    match = re.search(
        r"<meta[^>]+http-equiv=['\"]?refresh['\"]?[^>]+content=['\"][^'\"]*url=([^'\"]+)['\"]",
        html_text,
        flags=re.IGNORECASE,
    )
    if match:
        return html_lib.unescape(match.group(1).strip())
    return None


def extract_login_form(html_text: str) -> tuple[str, str, str]:
    """Извлекает (action_path, csrf_token, return_url) со страницы входа RIOS OAuth."""
    soup = BeautifulSoup(html_text, "html.parser")
    form = soup.find("form")
    action = str(form.get("action") or "/Account/Login") if form else "/Account/Login"

    csrf = ""
    return_url = ""

    csrf_input = soup.find("input", attrs={"name": "__RequestVerificationToken"})
    if csrf_input and csrf_input.get("value"):
        csrf = str(csrf_input["value"])

    return_input = soup.find("input", attrs={"name": "Input.ReturnUrl"})
    if return_input and return_input.get("value") is not None:
        return_url = str(return_input["value"])

    # Регулярный фолбэк, если верстка нестандартная
    if not csrf:
        m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', html_text)
        if m:
            csrf = html_lib.unescape(m.group(1))
    if not return_url:
        m = re.search(r'name="Input\.ReturnUrl"[^>]*value="([^"]+)"', html_text)
        if m:
            return_url = html_lib.unescape(m.group(1))

    return action, csrf, return_url


def extract_login_error(html_text: str) -> str | None:
    """Извлекает текст ошибки входа со страницы RIOS OAuth."""
    if not html_text:
        return None
    soup = BeautifulSoup(html_text, "html.parser")
    for selector in (
        ".validation-summary-errors li",
        ".alert-danger li",
        ".alert-danger",
        ".validation-summary-errors",
    ):
        el = soup.select_one(selector)
        if el:
            text = " ".join(el.get_text(" ", strip=True).split())
            if text:
                return text
    return None


def extract_preauth_uuid(url: str) -> str | None:
    """Извлекает параметр data из редиректа preauthorized?data=<uuid>."""
    match = re.search(r"preauthorized\?data=([^&#]+)", url)
    if not match:
        return None
    decoded = unquote(match.group(1))
    if not decoded or any(ord(ch) < 32 for ch in decoded):
        return None
    return decoded


def _extract_tokens_from_json(payload: dict[str, Any], context: str) -> AuthTokens:
    access = str(
        payload.get("auth_token")
        or payload.get("access_token")
        or payload.get("authToken")
        or ""
    ).strip()
    refresh = str(
        payload.get("refresh_token")
        or payload.get("refreshToken")
        or ""
    ).strip()
    if not access:
        raise ESchoolsAuthError(f"{context}: сервер не вернул токен авторизации", code="missing_token")
    return AuthTokens(access_token=access, refresh_token=refresh)


def _wrap_request_error(context: str, exc: requests.RequestException) -> NetworkError:
    if isinstance(exc, requests.Timeout):
        return NetworkError(
            f"{context}: превышено время ожидания ответа от diary.e-schools.by. "
            "Если у вас включён VPN, добавьте diary.e-schools.by и oauth.rios.unibel.by "
            "в исключения или временно отключите VPN."
        )
    if isinstance(exc, requests.ConnectionError):
        return NetworkError(
            f"{context}: не удалось подключиться к серверу ({exc.__class__.__name__}). "
            "Проверьте интернет-соединение и отключите VPN для доменов .by."
        )
    return NetworkError(f"{context}: сетевая ошибка ({exc.__class__.__name__})")


def _next_redirect_target(resp: requests.Response) -> str | None:
    loc = resp.headers.get("Location") or resp.headers.get("location")
    if loc:
        return loc
    if resp.text:
        return extract_meta_refresh(resp.text)
    return None


def login_student(
    username: str,
    password: str,
    *,
    timeout: float = 20.0,
    session: requests.Session | None = None,
) -> AuthTokens:
    """Авторизация ученика через OAuth (oauth.rios.unibel.by)."""
    sess = session or requests.Session()
    sess.headers.update({"User-Agent": USER_AGENT})

    # Шаг 1: старт OAuth-цепочки
    step1_url = f"{BASE_URL}{LOGIN_STUDENT_PATH}"
    logger.debug("Student login step 1: GET %s", LOGIN_STUDENT_PATH)
    try:
        resp1 = sess.get(step1_url, allow_redirects=False, timeout=timeout)
    except requests.RequestException as exc:
        raise _wrap_request_error("Шаг 1 (старт входа ученика)", exc) from exc

    loc1 = _next_redirect_target(resp1)
    if not loc1:
        raise ESchoolsAuthError(
            f"Шаг 1: сервер не вернул редирект на страницу входа (HTTP {resp1.status_code})"
        )

    # Шаг 2: получение страницы входа на oauth.rios.unibel.by (с поддержкой внутренних редиректов)
    current_url = _validate_https_host(_resolve_url(OAUTH_ORIGIN, loc1), {OAUTH_HOST})
    login_html = ""
    for hop in range(5):
        logger.debug("Student login step 2.%d: GET oauth host", hop)
        try:
            resp2 = sess.get(current_url, allow_redirects=False, timeout=timeout)
        except requests.RequestException as exc:
            raise _wrap_request_error("Шаг 2 (открытие формы входа RIOS)", exc) from exc

        loc2 = resp2.headers.get("Location") or resp2.headers.get("location")
        if resp2.is_redirect and loc2:
            current_url = _validate_https_host(_resolve_url(current_url, loc2), {OAUTH_HOST})
            continue
        login_html = resp2.text
        break

    action, csrf, return_url = extract_login_form(login_html)
    if not csrf or not return_url:
        raise ESchoolsAuthError(
            "Шаг 2: не удалось найти CSRF-токен или ReturnUrl на странице входа oauth.rios.unibel.by"
        )

    parsed_oauth = urlparse(current_url)
    oauth_origin = f"{parsed_oauth.scheme}://{parsed_oauth.netloc}"
    post_url = _validate_https_host(_resolve_url(oauth_origin, action), {OAUTH_HOST})

    # Шаг 3: отправка логина и пароля
    form_data = {
        "Input.ReturnUrl": return_url,
        "Input.Username": username,
        "Input.Password": password,
        "Input.Button": "login",
        "Input.RememberLogin": "false",
        "__RequestVerificationToken": csrf,
    }
    logger.debug("Student login step 3: POST credentials to oauth host")
    try:
        resp3 = sess.post(
            post_url,
            data=form_data,
            headers={"Referer": current_url},
            allow_redirects=False,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise _wrap_request_error("Шаг 3 (отправка логина и пароля)", exc) from exc

    next_url_raw = _next_redirect_target(resp3)
    if not next_url_raw:
        err_text = extract_login_error(resp3.text)
        if err_text:
            raise InvalidCredentialsError(err_text)
        if "Input.Password" in resp3.text or "__RequestVerificationToken" in resp3.text:
            raise InvalidCredentialsError("Неверный логин или пароль ученика")
        raise ESchoolsAuthError(
            f"Шаг 3: неожиданный ответ сервера входа (HTTP {resp3.status_code})"
        )

    # Шаги 4–5: прохождение OAuth callback -> diary.e-schools.by callback -> preauthorized?data=<uuid>
    follow_url = _validate_https_host(
        _resolve_url(oauth_origin, next_url_raw),
        {OAUTH_HOST, DIARY_HOST},
    )
    preauth_uuid = extract_preauth_uuid(follow_url)
    referer = f"{oauth_origin}/"

    for hop in range(6):
        if preauth_uuid:
            break
        logger.debug("Student login redirect hop %d -> host=%s", hop + 1, urlparse(follow_url).hostname)
        try:
            resp_hop = sess.get(
                follow_url,
                headers={"Referer": referer},
                allow_redirects=False,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise _wrap_request_error(f"Шаг {4 + hop} (OAuth callback)", exc) from exc

        target_raw = _next_redirect_target(resp_hop)
        if not target_raw:
            raise ESchoolsAuthError(
                f"Шаг {4 + hop}: не найден следующий редирект OAuth (HTTP {resp_hop.status_code})"
            )

        preauth_uuid = extract_preauth_uuid(target_raw)
        if preauth_uuid:
            break

        resolved = _resolve_url(follow_url, target_raw)
        preauth_uuid = extract_preauth_uuid(resolved)
        if preauth_uuid:
            break

        follow_url = _validate_https_host(resolved, {OAUTH_HOST, DIARY_HOST})
        referer = follow_url

    if not preauth_uuid:
        raise ESchoolsAuthError("Шаг 5: не удалось получить preauthorized UUID после OAuth")

    # Шаг 6: получение данных профиля для входа
    data_url = f"{BASE_URL}{DATA_FOR_LOGIN_PATH.format(uuid=quote(preauth_uuid, safe=''))}"
    logger.debug("Student login step 6: GET data_for_login")
    try:
        resp6 = sess.get(data_url, allow_redirects=False, timeout=timeout)
    except requests.RequestException as exc:
        raise _wrap_request_error("Шаг 6 (получение данных профиля)", exc) from exc

    if not resp6.ok:
        raise ESchoolsAuthError(f"Шаг 6: ошибка data_for_login (HTTP {resp6.status_code})")

    try:
        login_data = resp6.json()
    except ValueError as exc:
        raise ESchoolsAuthError("Шаг 6: некорректный JSON от data_for_login") from exc

    profile_id = login_data.get("profile_id")
    if profile_id is None or str(profile_id).strip() == "":
        raise ESchoolsAuthError("Шаг 6: в ответе отсутствует profile_id")
    profile_id_str = str(profile_id)

    schools = login_data.get("schools") or []
    school_id = None
    if isinstance(schools, list) and schools:
        first_school = schools[0]
        if isinstance(first_school, dict):
            school_id = first_school.get("id") or first_school.get("uuid")
    if school_id is None or str(school_id).strip() == "":
        raise ESchoolsAuthError("Шаг 6: в ответе отсутствует school_id")
    school_id_str = str(school_id)

    kinds = login_data.get("kinds") or []
    kind = "student"
    if isinstance(kinds, list) and kinds:
        lowered = [str(k).lower() for k in kinds if k]
        if "student" in lowered:
            kind = "student"
        elif "pupil" in lowered:
            kind = "pupil"
        elif lowered:
            kind = lowered[0]

    # Шаг 7: обмен base64(profile_id:school_id:kind) на auth_token + refresh_token
    token_payload = f"{profile_id_str}:{school_id_str}:{kind}"
    token_b64 = base64.b64encode(token_payload.encode("utf-8")).decode("ascii")
    step7_url = f"{BASE_URL}{AUTH_LOGIN_PATH}?token={quote(token_b64, safe='')}"
    logger.debug("Student login step 7: GET /api/v1/auth/login")
    try:
        resp7 = sess.get(step7_url, allow_redirects=False, timeout=timeout)
    except requests.RequestException as exc:
        raise _wrap_request_error("Шаг 7 (получение токена дневника)", exc) from exc

    if not resp7.ok:
        raise ESchoolsAuthError(f"Шаг 7: ошибка выдачи токена (HTTP {resp7.status_code})")

    try:
        auth_json = resp7.json()
    except ValueError as exc:
        raise ESchoolsAuthError("Шаг 7: некорректный JSON ответа auth/login") from exc

    tokens = _extract_tokens_from_json(auth_json, "Шаг 7 (ученик)")
    tokens.role_hint = "student"
    return tokens


def login_parent(
    username: str,
    password: str,
    *,
    timeout: float = 20.0,
    session: requests.Session | None = None,
) -> AuthTokens:
    """Авторизация родителя через POST /api/v1/auth/login/parent."""
    sess = session or requests.Session()
    url = f"{BASE_URL}{LOGIN_PARENT_PATH}"
    logger.debug("Parent login: POST %s", LOGIN_PARENT_PATH)
    try:
        resp = sess.post(
            url,
            json={"login": username, "password": password},
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            allow_redirects=False,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise _wrap_request_error("Вход родителя", exc) from exc

    if not resp.ok:
        server_msg = ""
        try:
            err_json = resp.json()
            if isinstance(err_json, dict):
                server_msg = (
                    err_json.get("detail")
                    or err_json.get("message")
                    or (err_json.get("non_field_errors") or [None])[0]
                    or ""
                )
        except ValueError:
            pass
        if resp.status_code in (400, 401):
            raise InvalidCredentialsError(server_msg or "Неверный логин или пароль родителя")
        if resp.status_code == 403:
            raise ESchoolsAuthError(server_msg or "Доступ запрещён (HTTP 403)", code="forbidden")
        raise ESchoolsAuthError(
            server_msg or f"Ошибка входа родителя (HTTP {resp.status_code})"
        )

    try:
        auth_json = resp.json()
    except ValueError as exc:
        raise ESchoolsAuthError("Вход родителя: некорректный JSON ответа") from exc

    tokens = _extract_tokens_from_json(auth_json, "Вход родителя")
    tokens.role_hint = "parent"
    return tokens


def login_auto(
    username: str,
    password: str,
    *,
    role: RoleType = "auto",
    timeout: float = 20.0,
) -> AuthTokens:
    """Универсальный вход: student, parent или автоопределение."""
    username = username.strip()
    if not username or not password:
        raise InvalidCredentialsError("Логин и пароль не могут быть пустыми")

    if role == "student":
        return login_student(username, password, timeout=timeout)
    if role == "parent":
        return login_parent(username, password, timeout=timeout)

    # Автоопределение: числовые логины чаще у родителей, буквенные — у учеников
    if username.isdigit():
        try:
            return login_parent(username, password, timeout=timeout)
        except NetworkError:
            raise
        except ESchoolsAuthError as parent_err:
            logger.debug("Parent login failed (%s), trying student OAuth", parent_err)
            try:
                return login_student(username, password, timeout=timeout)
            except NetworkError:
                raise
            except ESchoolsAuthError:
                raise parent_err

    try:
        return login_student(username, password, timeout=timeout)
    except NetworkError:
        raise
    except ESchoolsAuthError as student_err:
        logger.debug("Student OAuth failed (%s), trying parent login", student_err)
        try:
            return login_parent(username, password, timeout=timeout)
        except NetworkError:
            raise
        except ESchoolsAuthError:
            raise student_err


def refresh_access_token(
    refresh_token: str,
    *,
    timeout: float = 20.0,
    session: requests.Session | None = None,
) -> AuthTokens:
    """Обновляет access_token через PUT /api/v1/auth/refresh."""
    if not refresh_token.strip():
        raise ESchoolsAuthError("Отсутствует refresh_token для обновления сессии")

    sess = session or requests.Session()
    url = f"{BASE_URL}{AUTH_REFRESH_PATH}"
    try:
        resp = sess.put(
            url,
            data=refresh_token.strip().encode("utf-8"),
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "text/plain",
                "Accept": "application/json",
            },
            allow_redirects=False,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise _wrap_request_error("Обновление токена", exc) from exc

    if not resp.ok:
        raise ESchoolsAuthError(
            f"Не удалось обновить токен (HTTP {resp.status_code})",
            code="refresh_failed",
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise ESchoolsAuthError("Обновление токена: некорректный JSON") from exc

    tokens = _extract_tokens_from_json(data, "Обновление токена")
    if not tokens.refresh_token:
        tokens.refresh_token = refresh_token.strip()
    return tokens


def save_tokens(tokens: AuthTokens, path: Path) -> None:
    """Сохраняет токены в локальный файл (на POSIX с правами 0600)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tokens.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if os.name != "nt":
        try:
            path.chmod(0o600)
        except OSError:
            pass


def load_tokens(path: Path) -> AuthTokens | None:
    """Читает сохранённые токены, если файл существует."""
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        tokens = AuthTokens.from_dict(raw)
        return tokens if tokens.access_token else None
    except (OSError, ValueError, TypeError):
        return None
