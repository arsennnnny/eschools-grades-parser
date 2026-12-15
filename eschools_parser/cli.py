"""Кроссплатформенная точка входа (GUI / CLI / Web UI) для Windows, macOS и Linux."""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
import webbrowser
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

from .auth import (
    AuthTokens,
    ESchoolsAuthError,
    RoleType,
    load_tokens,
    login_auto,
    save_tokens,
)
from .client import ESchoolsAPIError, ESchoolsClient
from .demo import build_demo_report
from .exporters import (
    export_csv,
    export_html,
    export_json,
    export_xlsx,
    print_terminal_report,
)
from .models import DiaryReport, build_diary_report
from .paths import get_default_export_dir, get_session_path
from .web import start_web_server


def _has_gui_environment() -> bool:
    """Проверяет, можно ли запустить PyQt6 GUI в текущем окружении."""
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        return False
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="eschools-grades",
        description="Кроссплатформенный парсер оценок diary.e-schools.by (Windows / macOS / Linux).",
    )
    p.add_argument("--gui", action="store_true", help="Запустить графический интерфейс (PyQt6)")
    p.add_argument("--cli", action="store_true", help="Принудительно запустить в режиме терминала (CLI)")
    p.add_argument("--web", action="store_true", help="Запустить локальный веб-интерфейс в браузере")
    p.add_argument("--login", "-u", default=os.environ.get("ESCHOOLS_LOGIN", ""), help="Логин от diary.e-schools.by")
    p.add_argument("--password", "-p", default=os.environ.get("ESCHOOLS_PASSWORD", ""), help="Пароль (или ESCHOOLS_PASSWORD)")
    p.add_argument("--role", choices=("auto", "student", "parent"), default="auto", help="Тип аккаунта: auto, student или parent")
    p.add_argument("--token", default=os.environ.get("ESCHOOLS_TOKEN", ""), help="Готовый authToken из localStorage['e-school-auth-diary']")
    p.add_argument("--child", default="", help="Для аккаунта родителя: номер (1, 2…), имя или profile_id ребёнка")
    p.add_argument("--save-session", action="store_true", help="Сохранить токен сессии локально (без пароля)")
    p.add_argument("--use-session", action="store_true", help="Использовать сохранённый токен сессии")
    p.add_argument("--all-weeks", action="store_true", help="Загрузить все учебные недели года")
    p.add_argument("--formats", default="xlsx,html,csv", help="Форматы выгрузки: xlsx,html,csv,json или none")
    p.add_argument("--out-dir", type=Path, default=None, help="Папка сохранения таблиц")
    p.add_argument("--open", action="store_true", help="Открыть HTML-таблицу в браузере после выгрузки")
    p.add_argument("--port", type=int, default=8765, help="Порт для --web (по умолчанию: 8765)")
    p.add_argument("--no-browser", action="store_true", help="Не открывать браузер автоматически в --web")
    p.add_argument("--demo", action="store_true", help="Тестовый запуск с демо-данными без входа на сайт")
    p.add_argument("--debug", action="store_true", help="Подробный отладочный вывод (без паролей и токенов)")
    return p


def _prompt_credentials(login: str, password: str, console: Console) -> tuple[str, str]:
    if not login:
        console.print("[bold]Вход в diary.e-schools.by[/bold]")
        login = input("Логин: ").strip()
    if not password:
        password = getpass.getpass("Пароль (скрыт при вводе): ")
    return login, password


def _choose_child_interactive(client: ESchoolsClient, console: Console) -> str | None:
    me = client.get_me()
    is_parent, _, _, _, _, children = client.parse_me_profile(me)
    if is_parent and len(children) > 1:
        console.print("\n[bold]Найдено несколько учеников в аккаунте родителя:[/bold]")
        for i, ch in enumerate(children, 1):
            console.print(f"  [cyan]{i}.[/cyan] {ch.full_name}")
        while True:
            raw = input(f"Выберите номер ученика [1-{len(children)}] (по умолчанию 1): ").strip()
            if not raw:
                return children[0].profile_id
            if raw.isdigit() and 1 <= int(raw) <= len(children):
                return children[int(raw) - 1].profile_id
            console.print(f"[yellow]Введите число от 1 до {len(children)}[/yellow]")
    return None


def _save_outputs(report: DiaryReport, out_dir: Path, formats_str: str, console: Console) -> Path | None:
    raw_formats = [f.strip().lower() for f in formats_str.split(",") if f.strip()]
    if not raw_formats or raw_formats == ["none"]:
        return None

    saved: list[tuple[str, Path]] = []
    html_path: Path | None = None
    for fmt in raw_formats:
        if fmt == "xlsx":
            saved.append(("Excel (.xlsx)", export_xlsx(report, out_dir / "grades.xlsx")))
        elif fmt == "html":
            html_path = export_html(report, out_dir / "grades.html")
            saved.append(("HTML-таблица", html_path))
        elif fmt == "csv":
            saved.append(("CSV", export_csv(report, out_dir / "grades.csv")))
        elif fmt == "json":
            saved.append(("JSON", export_json(report, out_dir / "grades.json")))
        else:
            console.print(f"[yellow]Неизвестный формат '{fmt}' — пропущен.[/yellow]")

    if saved:
        console.print("\n[bold green]Файлы сохранены:[/bold green]")
        for label, path in saved:
            console.print(f"  • {label}: [underline]{path}[/underline]")
    return html_path


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(levelname)s [%(name)s] %(message)s",
    )

    if args.web:
        start_web_server(port=args.port, open_browser=not args.no_browser)
        return 0

    wants_cli = bool(
        args.cli
        or args.login
        or args.password
        or args.token
        or args.use_session
        or args.save_session
        or args.out_dir is not None
        or args.open
    )

    if args.gui or (not wants_cli and not args.demo and _has_gui_environment()):
        from .gui import launch_gui

        return launch_gui(start_demo=args.demo)

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    console = Console()
    out_dir = args.out_dir if args.out_dir is not None else get_default_export_dir()
    session_path = get_session_path()

    if args.demo:
        report = build_demo_report()
        print_terminal_report(report, console)
        html_path = _save_outputs(report, out_dir, args.formats, console)
        if args.open and html_path:
            webbrowser.open(html_path.resolve().as_uri())
        return 0

    tokens: AuthTokens | None = None
    if args.token:
        tokens = AuthTokens(access_token=args.token.strip())
    elif args.use_session:
        tokens = load_tokens(session_path)
        if tokens:
            console.print("[dim]Используется сохранённая сессия…[/dim]")

    if tokens is None:
        try:
            login, password = _prompt_credentials(args.login, args.password, console)
        except (KeyboardInterrupt, EOFError):
            console.print("\n[yellow]Ввод отменён.[/yellow]")
            return 130

        role: RoleType = args.role
        with console.status("[bold]Выполняем вход на diary.e-schools.by…[/bold]"):
            try:
                tokens = login_auto(login, password, role=role)
            except ESchoolsAuthError as exc:
                console.print(f"\n[bold red]Ошибка входа:[/bold red] {exc}")
                return 1

        if args.save_session:
            save_tokens(tokens, session_path)
            console.print(f"[dim]Токен сохранён в {session_path}[/dim]")

    def _on_tokens_updated(new_tokens: AuthTokens) -> None:
        if args.save_session or args.use_session:
            save_tokens(new_tokens, session_path)

    client = ESchoolsClient(tokens, on_tokens_updated=_on_tokens_updated)

    try:
        child_selector: str | None = args.child or None
        if not child_selector and sys.stdin.isatty():
            child_selector = _choose_child_interactive(client, console)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
            transient=True,
        ) as progress:
            task_id = progress.add_task("Подключение к дневнику…", total=1)

            def _progress_cb(done: int, total: int, msg: str) -> None:
                progress.update(task_id, completed=done, total=max(total, 1), description=msg)

            bundle = client.fetch_raw_diary_bundle(
                child_selector=child_selector,
                include_future_weeks=args.all_weeks,
                on_progress=_progress_cb,
            )

        report = build_diary_report(bundle)
    except (ESchoolsAuthError, ESchoolsAPIError) as exc:
        console.print(f"\n[bold red]Ошибка загрузки дневника:[/bold red] {exc}")
        return 1
    except KeyboardInterrupt:
        console.print("\n[yellow]Операция прервана пользователем.[/yellow]")
        return 130

    print_terminal_report(report, console)
    html_path = _save_outputs(report, out_dir, args.formats, console)
    if args.open and html_path:
        webbrowser.open(html_path.resolve().as_uri())
    return 0
