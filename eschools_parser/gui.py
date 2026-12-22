"""Минималистичный кроссплатформенный интерфейс (PyQt6) в чёрных тонах с бургер-меню."""

from __future__ import annotations

import html as html_lib
import os
import sys
import webbrowser
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEasingCurve, Qt, QThread, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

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
from .exporters import export_csv, export_html, export_xlsx
from .models import (
    EXTRA_PERIOD_LABELS,
    QUARTER_KEYS,
    QUARTER_LABELS,
    QUARTER_SHORT,
    DiaryReport,
    SubjectSummary,
    build_diary_report,
    parse_single_numeric,
)
from .paths import get_default_export_dir, get_icon_path, get_session_path
from .widgets import (
    AnimatedBackdropWidget,
    AnimatedBurgerButton,
    DuolingoVerdictPage,
    FlashlightOverlay,
    FlashlightPage,
    RailwayPage,
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#000000",
        "surface": "#0a0a0c",
        "surface2": "#121215",
        "surface3": "#1c1c21",
        "border": "#202026",
        "border_strong": "#303038",
        "text": "#fafafa",
        "text2": "#d4d4d8",
        "muted": "#71717a",
        "primary_bg": "#fafafa",
        "primary_fg": "#09090b",
        "primary_hover": "#e4e4e7",
        "row_alt": "#070709",
        "row_sel": "#18181d",
        "total_bg": "#0e0e11",
        "danger_bg": "#240a0a",
        "danger_border": "#5c1a1a",
        "danger_fg": "#fca5a5",
        "high_bg": "#072614",
        "high_fg": "#4ade80",
        "good_bg": "#0b1c36",
        "good_fg": "#7dd3fc",
        "mid_bg": "#291a06",
        "mid_fg": "#fbbf24",
        "low_bg": "#2b0c0c",
        "low_fg": "#f87171",
        "abs_bg": "#151519",
        "abs_fg": "#71717a",
        "backdrop": "rgba(0, 0, 0, 175)",
    },
    "light": {
        "bg": "#ffffff",
        "surface": "#fafafa",
        "surface2": "#f4f4f5",
        "surface3": "#e4e4e7",
        "border": "#e4e4e7",
        "border_strong": "#d4d4d8",
        "text": "#09090b",
        "text2": "#27272a",
        "muted": "#71717a",
        "primary_bg": "#09090b",
        "primary_fg": "#fafafa",
        "primary_hover": "#27272a",
        "row_alt": "#fafafa",
        "row_sel": "#ececef",
        "total_bg": "#f4f4f5",
        "danger_bg": "#fef2f2",
        "danger_border": "#fecaca",
        "danger_fg": "#991b1b",
        "high_bg": "#dcfce7",
        "high_fg": "#15803d",
        "good_bg": "#e0f2fe",
        "good_fg": "#0369a1",
        "mid_bg": "#fef3c7",
        "mid_fg": "#b45309",
        "low_bg": "#fee2e2",
        "low_fg": "#b91c1c",
        "abs_bg": "#f4f4f5",
        "abs_fg": "#71717a",
        "backdrop": "rgba(9, 9, 11, 110)",
    },
}

NAV_TITLES = [
    "Сводка по четвертям",
    "Текущие оценки",
    "Журнал по датам",
    "Вердикт",
    "Фонарик",
    "Железная дорога",
]


def _build_qss(p: dict[str, str]) -> str:
    return f"""
    QMainWindow, QWidget#root {{
        background-color: {p['bg']};
        color: {p['text']};
        font-family: "Inter", "SF Pro Text", "Segoe UI", "Noto Sans", sans-serif;
        font-size: 13px;
    }}
    QLabel {{
        color: {p['text']};
        background: transparent;
    }}
    QLabel#muted {{
        color: {p['muted']};
    }}
    QLabel#sectionLbl {{
        color: {p['muted']};
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.08em;
        padding-left: 4px;
    }}
    QLabel#h1 {{
        font-size: 20px;
        font-weight: 700;
        color: {p['text']};
    }}
    QLabel#navTitle {{
        font-size: 15px;
        font-weight: 650;
        color: {p['text']};
    }}
    QFrame#loginCard {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 16px;
    }}
    QFrame#topBar {{
        background-color: {p['surface']};
        border: none;
        border-bottom: 1px solid {p['border']};
    }}
    QFrame#drawerPanel {{
        background-color: {p['surface']};
        border: none;
        border-right: 1px solid {p['border']};
    }}
    QFrame#profileMini {{
        background-color: {p['surface2']};
        border: 1px solid {p['border']};
        border-radius: 12px;
    }}
    QFrame#detailSheet {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 14px;
    }}
    QFrame#detailSubCard {{
        background-color: {p['surface2']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}
    QFrame#hLine {{
        background-color: {p['border']};
        max-height: 1px;
        min-height: 1px;
    }}
    QLabel#errorBanner {{
        background-color: {p['danger_bg']};
        border: 1px solid {p['danger_border']};
        color: {p['danger_fg']};
        border-radius: 10px;
        padding: 9px 12px;
        font-size: 12.5px;
    }}
    QLineEdit, QComboBox {{
        background-color: {p['surface2']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 8px 12px;
        min-height: 18px;
        selection-background-color: {p['primary_bg']};
        selection-color: {p['primary_fg']};
    }}
    QLineEdit:focus, QComboBox:focus {{
        border: 1px solid {p['border_strong']};
    }}
    QLineEdit#topSearch {{
        background-color: {p['bg']};
        border: 1px solid {p['border']};
        border-radius: 9px;
        padding: 6px 11px;
        font-size: 12.5px;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        selection-background-color: {p['surface3']};
        selection-color: {p['text']};
    }}
    QCheckBox {{
        color: {p['muted']};
        spacing: 8px;
        font-size: 12.5px;
    }}
    QPushButton {{
        background-color: {p['surface2']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 8px 13px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {p['surface3']};
        border-color: {p['border_strong']};
    }}
    QPushButton:disabled {{
        color: {p['muted']};
    }}
    QPushButton#primaryBtn {{
        background-color: {p['primary_bg']};
        color: {p['primary_fg']};
        border: none;
        padding: 10px 16px;
        font-size: 13.5px;
        font-weight: 700;
    }}
    QPushButton#primaryBtn:hover {{
        background-color: {p['primary_hover']};
    }}
    QPushButton#ghostBtn {{
        background-color: transparent;
        border: 1px solid {p['border']};
        color: {p['muted']};
        font-weight: 600;
    }}
    QPushButton#ghostBtn:hover {{
        color: {p['text']};
        background-color: {p['surface2']};
    }}
    QPushButton#iconBtn {{
        background-color: transparent;
        border: 1px solid {p['border']};
        border-radius: 9px;
        padding: 0;
        font-size: 16px;
        color: {p['text']};
    }}
    QPushButton#iconBtn:hover {{
        background-color: {p['surface2']};
        border-color: {p['border_strong']};
    }}
    QPushButton#menuItem {{
        background-color: transparent;
        border: none;
        border-radius: 9px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 550;
        color: {p['text2']};
    }}
    QPushButton#menuItem:hover {{
        background-color: {p['surface2']};
        color: {p['text']};
    }}
    QPushButton#menuItemActive {{
        background-color: {p['surface3']};
        border: 1px solid {p['border_strong']};
        border-radius: 9px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 700;
        color: {p['text']};
    }}
    QPushButton#menuToggleOn {{
        background-color: {p['high_bg']};
        border: 1px solid {p['border_strong']};
        border-radius: 9px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 700;
        color: {p['high_fg']};
    }}
    QPushButton#menuToggleOn:hover {{
        background-color: {p['surface3']};
        color: {p['high_fg']};
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {p['surface3']};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p['primary_bg']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p['primary_bg']};
        border: 2px solid {p['surface']};
        width: 14px;
        height: 14px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    QSlider::handle:horizontal:hover {{
        background: {p['primary_hover']};
    }}
    QPushButton#chipBtn {{
        background-color: transparent;
        border: 1px solid {p['border']};
        border-radius: 12px;
        padding: 5px 13px;
        font-size: 12px;
        font-weight: 600;
        color: {p['muted']};
    }}
    QPushButton#chipBtn:hover {{
        color: {p['text']};
        border-color: {p['border_strong']};
    }}
    QPushButton#chipBtnActive {{
        background-color: {p['primary_bg']};
        border: 1px solid {p['primary_bg']};
        border-radius: 12px;
        padding: 5px 13px;
        font-size: 12px;
        font-weight: 700;
        color: {p['primary_fg']};
    }}
    QProgressBar {{
        background-color: {p['surface2']};
        border: none;
        border-radius: 2px;
        height: 3px;
    }}
    QProgressBar::chunk {{
        background-color: {p['primary_bg']};
        border-radius: 2px;
    }}
    QTableWidget {{
        background-color: {p['bg']};
        alternate-background-color: {p['row_alt']};
        color: {p['text']};
        gridline-color: {p['border']};
        border: 1px solid {p['border']};
        border-radius: 12px;
        outline: 0;
        selection-background-color: {p['row_sel']};
        selection-color: {p['text']};
    }}
    QTableWidget::item {{
        padding: 6px 10px;
    }}
    QTableWidget::item:selected {{
        background-color: {p['row_sel']};
        color: {p['text']};
    }}
    QHeaderView::section {{
        background-color: {p['surface']};
        color: {p['muted']};
        border: none;
        border-bottom: 1px solid {p['border']};
        border-right: 1px solid {p['border']};
        padding: 10px 10px;
        font-weight: 700;
        font-size: 11.5px;
        text-transform: uppercase;
    }}
    QScrollArea, QWidget#detailGridHost, QWidget#drawerScrollHost {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border_strong']};
        border-radius: 3px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p['muted']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 7px;
        margin: 0 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p['border_strong']};
        border-radius: 3px;
        min-width: 24px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0;
    }}
    """


def _tone_colors(val: float | None, palette: dict[str, str]) -> tuple[str, str]:
    if val is None:
        return palette["surface2"], palette["muted"]
    if val >= 8.5:
        return palette["high_bg"], palette["high_fg"]
    if val >= 6.5:
        return palette["good_bg"], palette["good_fg"]
    if val >= 4.5:
        return palette["mid_bg"], palette["mid_fg"]
    return palette["low_bg"], palette["low_fg"]


class FetchWorker(QThread):
    """Фоновая загрузка авторизации и оценок."""

    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(
        self,
        *,
        mode: str,
        username: str = "",
        password: str = "",
        role: RoleType = "auto",
        save_session: bool = False,
        existing_client: ESchoolsClient | None = None,
        saved_tokens: AuthTokens | None = None,
        child_selector: str | None = None,
    ) -> None:
        super().__init__()
        self.mode = mode
        self.username = username
        self.password = password
        self.role = role
        self.save_session = save_session
        self.existing_client = existing_client
        self.saved_tokens = saved_tokens
        self.child_selector = child_selector

    def run(self) -> None:
        try:
            if self.mode == "demo":
                self.progress.emit(1, 1, "Загрузка демо…")
                self.finished_ok.emit(build_demo_report(), None)
                return

            session_path = get_session_path()
            client = self.existing_client
            if client is None:
                tokens = self.saved_tokens
                if tokens is None:
                    self.progress.emit(0, 0, "Вход на diary.e-schools.by…")
                    tokens = login_auto(self.username, self.password, role=self.role)
                    if self.save_session:
                        save_tokens(tokens, session_path)

                def _on_refresh(new_tokens: AuthTokens) -> None:
                    if self.save_session or self.saved_tokens is not None:
                        save_tokens(new_tokens, session_path)

                client = ESchoolsClient(tokens, on_tokens_updated=_on_refresh)

            def _cb(done: int, total: int, msg: str) -> None:
                self.progress.emit(done, total, msg)

            bundle = client.fetch_raw_diary_bundle(
                child_selector=self.child_selector,
                on_progress=_cb,
            )
            report = build_diary_report(bundle)
            self.finished_ok.emit(report, client)
        except (ESchoolsAuthError, ESchoolsAPIError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Непредвиденная ошибка: {exc}")


class DiaryMainWindow(QMainWindow):
    def __init__(self, *, start_demo: bool = False) -> None:
        super().__init__()
        self.theme_name = "dark"
        self.report: DiaryReport | None = None
        self.client: ESchoolsClient | None = None
        self.worker: FetchWorker | None = None
        self.filtered_subjects: list[SubjectSummary] = []
        self.selected_subject_name: str = ""
        self.active_nav_index: int = 0
        self.active_log_quarter: str = "ALL"
        self.drawer_open: bool = False
        self._drawer_progress: float = 0.0
        self._suppress_child_signal = False

        self.setWindowTitle("e-schools.by — Оценки")
        self.resize(1120, 740)
        self.setMinimumSize(780, 520)

        icon_path = get_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(str(icon_path)))

        self.root = QWidget(objectName="root")
        self.setCentralWidget(self.root)
        root_lay = QVBoxLayout(self.root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        self.stack = QStackedWidget()
        root_lay.addWidget(self.stack)

        self.login_page = self._build_login_page()
        self.dashboard_page = self._build_dashboard_page()
        self.stack.addWidget(self.login_page)
        self.stack.addWidget(self.dashboard_page)

        self.flashlight_overlay = FlashlightOverlay(self.root)
        self._build_drawer_overlay()

        self.drawer_anim = QVariantAnimation(self)
        self.drawer_anim.setDuration(260)
        self.drawer_anim.valueChanged.connect(self._on_drawer_anim_value)
        self.drawer_anim.finished.connect(self._on_drawer_anim_finished)

        QShortcut(QKeySequence("Escape"), self).activated.connect(self._on_escape)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(self._toggle_drawer_if_logged_in)
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self._toggle_flashlight)

        self.apply_theme("dark")
        self._refresh_saved_session_button()

        if start_demo:
            self._start_worker(mode="demo")

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)

        card = QFrame(objectName="loginCard")
        card.setFixedWidth(390)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(28, 28, 28, 24)
        lay.setSpacing(11)

        title = QLabel("e-schools.by", objectName="h1")
        subtitle = QLabel("Электронный дневник · Оценки по четвертям", objectName="muted")
        lay.addWidget(title)
        lay.addWidget(subtitle)
        lay.addSpacing(4)

        self.login_error = QLabel("", objectName="errorBanner")
        self.login_error.setWordWrap(True)
        self.login_error.hide()
        lay.addWidget(self.login_error)

        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("Логин")
        self.login_input.returnPressed.connect(lambda: self.pass_input.setFocus())
        lay.addWidget(self.login_input)

        pass_row = QHBoxLayout()
        pass_row.setSpacing(6)
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_input.setPlaceholderText("Пароль")
        self.pass_input.returnPressed.connect(self._on_login_clicked)
        self.toggle_pass_btn = QPushButton("Показать", objectName="ghostBtn")
        self.toggle_pass_btn.setFixedWidth(98)
        self.toggle_pass_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_pass_btn.clicked.connect(self._toggle_password_visibility)
        pass_row.addWidget(self.pass_input, 1)
        pass_row.addWidget(self.toggle_pass_btn)
        lay.addLayout(pass_row)

        self.role_combo = QComboBox()
        self.role_combo.addItem("Автоопределение роли", "auto")
        self.role_combo.addItem("Ученик (RIOS OAuth)", "student")
        self.role_combo.addItem("Родитель", "parent")
        lay.addWidget(self.role_combo)

        self.save_session_chk = QCheckBox("Запомнить сессию (токен без пароля)")
        self.save_session_chk.setChecked(True)
        lay.addWidget(self.save_session_chk)

        self.login_progress = QProgressBar()
        self.login_progress.setTextVisible(False)
        self.login_progress.hide()
        self.login_status = QLabel("", objectName="muted")
        self.login_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.login_status.hide()
        lay.addWidget(self.login_progress)
        lay.addWidget(self.login_status)

        lay.addSpacing(2)
        self.login_btn = QPushButton("Войти", objectName="primaryBtn")
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self._on_login_clicked)
        lay.addWidget(self.login_btn)

        self.saved_session_btn = QPushButton("Продолжить с сохранённой сессией", objectName="ghostBtn")
        self.saved_session_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.saved_session_btn.clicked.connect(self._on_saved_session_clicked)
        self.saved_session_btn.hide()
        lay.addWidget(self.saved_session_btn)

        self.demo_btn = QPushButton("Открыть демо-таблицу", objectName="ghostBtn")
        self.demo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.demo_btn.clicked.connect(lambda: self._start_worker(mode="demo"))
        lay.addWidget(self.demo_btn)

        note = QLabel("Для входа отключите VPN или добавьте diary.e-schools.by в исключения.", objectName="muted")
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 11px; margin-top: 4px;")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(note)

        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        return page

    def _build_dashboard_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        topbar = QFrame(objectName="topBar")
        topbar.setFixedHeight(54)
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(14, 0, 14, 0)
        tb.setSpacing(10)

        self.burger_btn = AnimatedBurgerButton()
        self.burger_btn.setToolTip("Меню (Ctrl+M)")
        self.burger_btn.clicked.connect(self.toggle_drawer)
        tb.addWidget(self.burger_btn)

        self.nav_title_lbl = QLabel(NAV_TITLES[0], objectName="navTitle")
        tb.addWidget(self.nav_title_lbl)

        self.header_sep_lbl = QLabel("·", objectName="muted")
        tb.addWidget(self.header_sep_lbl)

        self.header_student_lbl = QLabel("", objectName="muted")
        tb.addWidget(self.header_student_lbl)

        tb.addStretch(1)

        self.search_input = QLineEdit(objectName="topSearch")
        self.search_input.setPlaceholderText("Поиск…")
        self.search_input.setFixedWidth(210)
        self.search_input.textChanged.connect(self._render_views)
        tb.addWidget(self.search_input)

        self.gpa_pill = QLabel("—")
        self.gpa_pill.setFixedHeight(34)
        self.gpa_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gpa_pill.setToolTip("Общий средний балл")
        tb.addWidget(self.gpa_pill)

        self.top_refresh_btn = QPushButton("↻", objectName="iconBtn")
        self.top_refresh_btn.setFixedSize(34, 34)
        self.top_refresh_btn.setToolTip("Обновить оценки")
        self.top_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.top_refresh_btn.clicked.connect(self._on_refresh_clicked)
        tb.addWidget(self.top_refresh_btn)

        lay.addWidget(topbar)

        self.dash_progress = QProgressBar()
        self.dash_progress.setTextVisible(False)
        self.dash_progress.setFixedHeight(3)
        self.dash_progress.hide()
        lay.addWidget(self.dash_progress)

        content_wrap = QWidget()
        c_lay = QVBoxLayout(content_wrap)
        c_lay.setContentsMargins(16, 14, 16, 16)
        c_lay.setSpacing(12)

        self.view_stack = QStackedWidget()

        page_matrix = QWidget()
        pm_lay = QVBoxLayout(page_matrix)
        pm_lay.setContentsMargins(0, 0, 0, 0)
        pm_lay.setSpacing(12)

        self.matrix_table = QTableWidget()
        self.matrix_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.matrix_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.matrix_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.matrix_table.setAlternatingRowColors(True)
        self.matrix_table.setShowGrid(False)
        self.matrix_table.verticalHeader().setVisible(False)
        self.matrix_table.cellClicked.connect(self._on_matrix_row_clicked)
        pm_lay.addWidget(self.matrix_table, 1)

        self.detail_sheet = QFrame(objectName="detailSheet")
        self.detail_sheet.setMinimumHeight(175)
        self.detail_sheet.setMaximumHeight(230)
        ds_lay = QVBoxLayout(self.detail_sheet)
        ds_lay.setContentsMargins(14, 12, 14, 14)
        ds_lay.setSpacing(10)

        ds_top = QHBoxLayout()
        self.detail_title = QLabel("", objectName="navTitle")
        self.detail_close_btn = QPushButton("✕", objectName="iconBtn")
        self.detail_close_btn.setFixedSize(28, 28)
        self.detail_close_btn.setToolTip("Скрыть детали (Esc)")
        self.detail_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detail_close_btn.clicked.connect(self._hide_detail_sheet)
        ds_top.addWidget(self.detail_title)
        ds_top.addStretch(1)
        ds_top.addWidget(self.detail_close_btn)
        ds_lay.addLayout(ds_top)

        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_scroll.viewport().setStyleSheet("background: transparent;")
        self.detail_grid_host = QWidget(objectName="detailGridHost")
        self.detail_grid = QGridLayout(self.detail_grid_host)
        self.detail_grid.setContentsMargins(0, 0, 0, 0)
        self.detail_grid.setSpacing(10)
        detail_scroll.setWidget(self.detail_grid_host)
        ds_lay.addWidget(detail_scroll, 1)

        self.detail_sheet.hide()
        pm_lay.addWidget(self.detail_sheet)
        self.view_stack.addWidget(page_matrix)

        page_marks = QWidget()
        pk_lay = QVBoxLayout(page_marks)
        pk_lay.setContentsMargins(0, 0, 0, 0)
        self.marks_list_table = QTableWidget()
        self.marks_list_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.marks_list_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.marks_list_table.setAlternatingRowColors(True)
        self.marks_list_table.setShowGrid(False)
        self.marks_list_table.setWordWrap(True)
        self.marks_list_table.verticalHeader().setVisible(False)
        pk_lay.addWidget(self.marks_list_table)
        self.view_stack.addWidget(page_marks)

        page_log = QWidget()
        pl_lay = QVBoxLayout(page_log)
        pl_lay.setContentsMargins(0, 0, 0, 0)
        pl_lay.setSpacing(10)

        chip_bar = QHBoxLayout()
        chip_bar.setSpacing(6)
        self.log_chips: dict[str, QPushButton] = {}
        for key, label in [("ALL", "Все"), *[(qk, QUARTER_SHORT[qk]) for qk in QUARTER_KEYS]]:
            btn = QPushButton(label, objectName="chipBtnActive" if key == "ALL" else "chipBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self._set_log_quarter(k))
            chip_bar.addWidget(btn)
            self.log_chips[key] = btn
        chip_bar.addStretch(1)
        pl_lay.addLayout(chip_bar)

        self.log_table = QTableWidget()
        self.log_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.log_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.log_table.setAlternatingRowColors(True)
        self.log_table.setShowGrid(False)
        self.log_table.verticalHeader().setVisible(False)
        pl_lay.addWidget(self.log_table, 1)
        self.view_stack.addWidget(page_log)

        p = THEMES[self.theme_name]
        self.verdict_page = DuolingoVerdictPage(p)
        self.view_stack.addWidget(self.verdict_page)

        self.flashlight_page = FlashlightPage(p)
        self.flashlight_page.state_changed.connect(self._on_flashlight_state_changed)
        self.view_stack.addWidget(self.flashlight_page)

        self.railway_page = RailwayPage(p)
        self.view_stack.addWidget(self.railway_page)

        c_lay.addWidget(self.view_stack, 1)
        lay.addWidget(content_wrap, 1)
        return page

    def _build_drawer_overlay(self) -> None:
        self.backdrop = AnimatedBackdropWidget(self.root)
        self.backdrop.clicked.connect(self.close_drawer)
        self.backdrop.hide()

        self.drawer = QFrame(self.root, objectName="drawerPanel")
        self.drawer.setFixedWidth(284)
        self.drawer.hide()

        outer = QVBoxLayout(self.drawer)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(10)

        d_head = QHBoxLayout()
        d_title = QLabel("e-schools.by", objectName="navTitle")
        d_close = QPushButton("✕", objectName="iconBtn")
        d_close.setFixedSize(30, 30)
        d_close.setCursor(Qt.CursorShape.PointingHandCursor)
        d_close.clicked.connect(self.close_drawer)
        d_head.addWidget(d_title)
        d_head.addStretch(1)
        d_head.addWidget(d_close)
        outer.addLayout(d_head)

        prof = QFrame(objectName="profileMini")
        pf = QVBoxLayout(prof)
        pf.setContentsMargins(12, 10, 12, 10)
        pf.setSpacing(3)
        self.drawer_name_lbl = QLabel("—")
        self.drawer_name_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.drawer_name_lbl.setWordWrap(True)
        self.drawer_sub_lbl = QLabel("", objectName="muted")
        self.drawer_sub_lbl.setStyleSheet("font-size: 11.5px;")
        self.drawer_sub_lbl.setWordWrap(True)
        self.drawer_stats_lbl = QLabel("", objectName="muted")
        self.drawer_stats_lbl.setStyleSheet("font-size: 11.5px; margin-top: 2px;")
        pf.addWidget(self.drawer_name_lbl)
        pf.addWidget(self.drawer_sub_lbl)
        pf.addWidget(self.drawer_stats_lbl)

        self.child_combo = QComboBox()
        self.child_combo.currentIndexChanged.connect(self._on_child_changed)
        self.child_combo.hide()
        pf.addWidget(self.child_combo)
        outer.addWidget(prof)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setStyleSheet("background: transparent;")
        body_host = QWidget(objectName="drawerScrollHost")
        body = QVBoxLayout(body_host)
        body.setContentsMargins(0, 4, 0, 4)
        body.setSpacing(4)

        body.addWidget(QLabel("РАЗДЕЛЫ", objectName="sectionLbl"))
        self.nav_buttons: list[QPushButton] = []
        nav_specs = [
            ("▦   Сводка по четвертям", 0),
            ("≡   Текущие оценки", 1),
            ("◷   Журнал по датам", 2),
        ]
        for text, idx in nav_specs:
            btn = QPushButton(text, objectName="menuItemActive" if idx == 0 else "menuItem")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=idx: self._select_nav(i))
            body.addWidget(btn)
            self.nav_buttons.append(btn)

        body.addSpacing(8)
        body.addWidget(QFrame(objectName="hLine"))
        body.addSpacing(6)

        body.addWidget(QLabel("ИНТЕРАКТИВ", objectName="sectionLbl"))
        extra_nav_specs = [
            ("◈   Вердикт (Duolingo)", 3),
            ("☀   Фонарик", 4),
            ("═   Железная дорога", 5),
        ]
        for text, idx in extra_nav_specs:
            btn = QPushButton(text, objectName="menuItem")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, i=idx: self._select_nav(i))
            body.addWidget(btn)
            self.nav_buttons.append(btn)

        body.addSpacing(8)
        body.addWidget(QFrame(objectName="hLine"))
        body.addSpacing(6)

        body.addWidget(QLabel("СОРТИРОВКА", objectName="sectionLbl"))
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("По алфавиту (А → Я)", "name")
        self.sort_combo.addItem("Средний балл ↓", "avg_desc")
        self.sort_combo.addItem("Средний балл ↑", "avg_asc")
        self.sort_combo.currentIndexChanged.connect(self._render_views)
        body.addWidget(self.sort_combo)

        body.addSpacing(8)
        body.addWidget(QFrame(objectName="hLine"))
        body.addSpacing(6)

        body.addWidget(QLabel("ЭКСПОРТ", objectName="sectionLbl"))
        for text, handler in [
            ("↓   Excel таблица (.xlsx)", self._export_xlsx),
            ("↓   HTML отчёт (.html)", self._export_html),
            ("↓   CSV файл (.csv)", self._export_csv),
        ]:
            eb = QPushButton(text, objectName="menuItem")
            eb.setCursor(Qt.CursorShape.PointingHandCursor)
            eb.clicked.connect(lambda _c=False, fn=handler: (self.close_drawer(), fn()))
            body.addWidget(eb)

        body.addStretch(1)
        scroll.setWidget(body_host)
        outer.addWidget(scroll, 1)

        outer.addWidget(QFrame(objectName="hLine"))

        self.drawer_flashlight_btn = QPushButton("☀   Фонарик: ВЫКЛ", objectName="menuItem")
        self.drawer_flashlight_btn.setToolTip("Включить или выключить фонарик (Ctrl+L)")
        self.drawer_flashlight_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer_flashlight_btn.clicked.connect(self._toggle_flashlight)
        outer.addWidget(self.drawer_flashlight_btn)

        self.drawer_refresh_btn = QPushButton("↻   Обновить оценки", objectName="menuItem")
        self.drawer_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer_refresh_btn.clicked.connect(lambda: (self.close_drawer(), self._on_refresh_clicked()))
        outer.addWidget(self.drawer_refresh_btn)

        self.drawer_theme_btn = QPushButton("◐   Светлая тема", objectName="menuItem")
        self.drawer_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer_theme_btn.clicked.connect(self.toggle_theme)
        outer.addWidget(self.drawer_theme_btn)

        self.drawer_logout_btn = QPushButton("↪   Сменить аккаунт", objectName="menuItem")
        self.drawer_logout_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer_logout_btn.clicked.connect(lambda: (self.close_drawer(), self._on_logout_clicked()))
        outer.addWidget(self.drawer_logout_btn)

    def resizeEvent(self, event: Any) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_drawer_geometry()

    def _sync_drawer_geometry(self) -> None:
        w, h = self.root.width(), self.root.height()
        dw = self.drawer.width()
        self.flashlight_overlay.setGeometry(0, 0, w, h)
        self.backdrop.setGeometry(0, 0, w, h)
        x = int(round(-dw * (1.0 - self._drawer_progress)))
        self.drawer.setGeometry(x, 0, dw, h)

    def _on_drawer_anim_value(self, value: Any) -> None:
        self._drawer_progress = float(value)
        self._sync_drawer_geometry()
        self.backdrop.set_progress(self._drawer_progress)
        self.burger_btn.set_progress(self._drawer_progress)

    def _on_drawer_anim_finished(self) -> None:
        if not self.drawer_open and self._drawer_progress <= 0.001:
            self.drawer.hide()
            self.backdrop.hide()

    def open_drawer(self) -> None:
        self.drawer_open = True
        self._sync_drawer_geometry()
        self.backdrop.show()
        self.backdrop.raise_()
        self.drawer.show()
        self.drawer.raise_()
        self.drawer_anim.stop()
        self.drawer_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.drawer_anim.setDuration(max(90, int(260 * (1.0 - self._drawer_progress))))
        self.drawer_anim.setStartValue(self._drawer_progress)
        self.drawer_anim.setEndValue(1.0)
        self.drawer_anim.start()

    def close_drawer(self) -> None:
        self.drawer_open = False
        if self._drawer_progress <= 0.001 and not self.drawer.isVisible():
            self.drawer.hide()
            self.backdrop.hide()
            return
        self.drawer_anim.stop()
        self.drawer_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.drawer_anim.setDuration(max(90, int(230 * self._drawer_progress)))
        self.drawer_anim.setStartValue(self._drawer_progress)
        self.drawer_anim.setEndValue(0.0)
        self.drawer_anim.start()

    def _toggle_flashlight(self) -> None:
        self.flashlight_page.toggle()

    def _on_flashlight_state_changed(
        self,
        enabled: bool,
        mode: str,
        radius: int,
        intensity: float,
        tint_hex: str,
    ) -> None:
        self._sync_drawer_geometry()
        self.flashlight_overlay.configure(
            enabled=enabled,
            mode=mode,
            radius=radius,
            intensity=intensity,
            tint_hex=tint_hex,
        )
        # Если бургер-меню открыто, держим его поверх светового слоя
        if self.backdrop.isVisible():
            self.backdrop.raise_()
        if self.drawer.isVisible():
            self.drawer.raise_()

        self.drawer_flashlight_btn.setText("☀   Фонарик: ВКЛ" if enabled else "☀   Фонарик: ВЫКЛ")
        self.drawer_flashlight_btn.setObjectName("menuToggleOn" if enabled else "menuItem")
        self.drawer_flashlight_btn.style().unpolish(self.drawer_flashlight_btn)
        self.drawer_flashlight_btn.style().polish(self.drawer_flashlight_btn)

    def toggle_drawer(self) -> None:
        if self.drawer_open:
            self.close_drawer()
        else:
            self.open_drawer()

    def _toggle_drawer_if_logged_in(self) -> None:
        if self.stack.currentIndex() == 1:
            self.toggle_drawer()

    def _on_escape(self) -> None:
        if self.drawer_open:
            self.close_drawer()
        elif self.detail_sheet.isVisible():
            self._hide_detail_sheet()

    def _select_nav(self, index: int) -> None:
        self.active_nav_index = index
        self.view_stack.setCurrentIndex(index)
        self.nav_title_lbl.setText(NAV_TITLES[index])
        self.search_input.setVisible(index in (0, 1, 2))
        for i, btn in enumerate(self.nav_buttons):
            btn.setObjectName("menuItemActive" if i == index else "menuItem")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.close_drawer()

    def _set_log_quarter(self, q_key: str) -> None:
        self.active_log_quarter = q_key
        for k, btn in self.log_chips.items():
            btn.setObjectName("chipBtnActive" if k == q_key else "chipBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._render_log_table()

    def apply_theme(self, theme_name: str) -> None:
        self.theme_name = theme_name
        p = THEMES[theme_name]
        is_dark = theme_name == "dark"
        self.setStyleSheet(_build_qss(p))
        self.backdrop.set_base_color(QColor(0, 0, 0, 175) if is_dark else QColor(9, 9, 11, 110))
        self.burger_btn.set_bar_color(p["text"])
        self.drawer_theme_btn.setText("◐   Светлая тема" if is_dark else "◐   Чёрная тема")
        self.verdict_page.set_theme(p)
        self.flashlight_page.set_theme(p)
        self.railway_page.set_theme(p, is_dark=is_dark)
        if self.report is not None:
            self._render_all()

    def toggle_theme(self) -> None:
        self.apply_theme("light" if self.theme_name == "dark" else "dark")

    def _toggle_password_visibility(self) -> None:
        if self.pass_input.echoMode() == QLineEdit.EchoMode.Password:
            self.pass_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_pass_btn.setText("Скрыть")
        else:
            self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_pass_btn.setText("Показать")

    def _refresh_saved_session_button(self) -> None:
        self.saved_session_btn.setVisible(load_tokens(get_session_path()) is not None)

    def _set_loading(self, busy: bool, message: str = "") -> None:
        for w in (
            self.login_btn,
            self.demo_btn,
            self.saved_session_btn,
            self.login_input,
            self.pass_input,
            self.role_combo,
            self.top_refresh_btn,
            self.drawer_refresh_btn,
            self.child_combo,
        ):
            w.setDisabled(busy)

        if self.stack.currentIndex() == 0:
            self.login_progress.setVisible(busy)
            self.login_status.setVisible(busy)
            if busy:
                self.login_progress.setRange(0, 0)
                self.login_status.setText(message or "Подключение…")
        else:
            self.dash_progress.setVisible(busy)
            if busy:
                self.dash_progress.setRange(0, 0)

    def _on_login_clicked(self) -> None:
        username = self.login_input.text().strip()
        password = self.pass_input.text()
        if not username or not password:
            self.login_error.setText("Введите логин и пароль.")
            self.login_error.show()
            return
        self.login_error.hide()
        self._start_worker(
            mode="login",
            username=username,
            password=password,
            role=self.role_combo.currentData(),
            save_session=self.save_session_chk.isChecked(),
        )

    def _on_saved_session_clicked(self) -> None:
        tokens = load_tokens(get_session_path())
        if not tokens:
            self._refresh_saved_session_button()
            return
        self.login_error.hide()
        self._start_worker(mode="saved", saved_tokens=tokens, save_session=True)

    def _on_refresh_clicked(self) -> None:
        if self.report and self.report.is_demo:
            self._start_worker(mode="demo")
            return
        if self.client is None:
            return
        child_id = self.child_combo.currentData() if self.child_combo.isVisible() else None
        self._start_worker(mode="refresh", existing_client=self.client, child_selector=child_id)

    def _on_child_changed(self) -> None:
        if self._suppress_child_signal or self.client is None:
            return
        child_id = self.child_combo.currentData()
        if child_id:
            self.close_drawer()
            self._start_worker(mode="refresh", existing_client=self.client, child_selector=str(child_id))

    def _on_logout_clicked(self) -> None:
        self.client = None
        self.report = None
        self.selected_subject_name = ""
        self._hide_detail_sheet()
        self.verdict_page.set_report(None)
        self.railway_page.set_report(None)
        self.pass_input.clear()
        self.login_error.hide()
        self._refresh_saved_session_button()
        self.stack.setCurrentIndex(0)
        self.login_input.setFocus()

    def _start_worker(self, **kwargs: Any) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self._set_loading(True, "Подключение…")
        self.worker = FetchWorker(**kwargs)
        self.worker.progress.connect(self._on_worker_progress)
        self.worker.finished_ok.connect(self._on_worker_success)
        self.worker.failed.connect(self._on_worker_failed)
        self.worker.start()

    def _on_worker_progress(self, done: int, total: int, message: str) -> None:
        bar = self.login_progress if self.stack.currentIndex() == 0 else self.dash_progress
        if total > 0:
            bar.setRange(0, total)
            bar.setValue(done)
        else:
            bar.setRange(0, 0)
        if self.stack.currentIndex() == 0:
            self.login_status.setText(message)

    def _on_worker_success(self, report: DiaryReport, client: ESchoolsClient | None) -> None:
        self._set_loading(False)
        self.report = report
        if client is not None:
            self.client = client
        self.pass_input.clear()
        self.selected_subject_name = ""
        self._hide_detail_sheet()
        self.stack.setCurrentIndex(1)
        self._populate_children()
        self._render_all()

    def _on_worker_failed(self, err_msg: str) -> None:
        self._set_loading(False)
        if self.stack.currentIndex() == 0:
            self.login_error.setText(err_msg)
            self.login_error.show()
        else:
            QMessageBox.warning(self, "Ошибка загрузки", err_msg)

    def _populate_children(self) -> None:
        assert self.report is not None
        self._suppress_child_signal = True
        self.child_combo.clear()
        if len(self.report.children) > 1:
            selected_idx = 0
            for i, ch in enumerate(self.report.children):
                self.child_combo.addItem(ch.full_name, ch.profile_id)
                if ch.full_name == self.report.student_name:
                    selected_idx = i
            self.child_combo.setCurrentIndex(selected_idx)
            self.child_combo.show()
        else:
            self.child_combo.hide()
        self._suppress_child_signal = False

    def _render_all(self) -> None:
        if self.report is None:
            return
        r = self.report
        p = THEMES[self.theme_name]

        short_name = " ".join(r.student_name.split()[:2]) if r.student_name else "Ученик"
        header_info = short_name + (f" · {r.class_label}" if r.class_label else "")
        if r.is_demo:
            header_info += " · ДЕМО"
        self.header_student_lbl.setText(header_info)

        avg = r.overall_current_average
        bg, fg = _tone_colors(avg, p)
        self.gpa_pill.setText(f"Ср. {avg:.2f}" if avg is not None else "—")
        self.gpa_pill.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 9px; "
            f"padding: 5px 11px; font-weight: 700; font-size: 12.5px;"
        )

        self.drawer_name_lbl.setText(r.student_name + (f" ({r.class_label})" if r.class_label else ""))
        sub_parts = [x for x in [r.school_name, r.school_year] if x]
        self.drawer_sub_lbl.setText(" · ".join(sub_parts))
        avg_str = f"{avg:.2f}" if avg is not None else "—"
        self.drawer_stats_lbl.setText(f"Ср. {avg_str}  ·  {r.total_marks_count} отм.  ·  {r.total_absent_count} н")

        self.verdict_page.set_report(r)
        self.railway_page.set_report(r)
        self._render_views()

    def _get_filtered_subjects(self) -> list[SubjectSummary]:
        if self.report is None:
            return []
        q = self.search_input.text().strip().lower()
        subs = [
            s
            for s in self.report.subjects
            if not q or q in s.name.lower() or q in s.teacher.lower()
        ]
        sort_mode = self.sort_combo.currentData()
        if sort_mode == "avg_desc":
            subs.sort(key=lambda s: (-(s.year_current_average if s.year_current_average is not None else -1.0), s.name.lower()))
        elif sort_mode == "avg_asc":
            subs.sort(key=lambda s: (s.year_current_average if s.year_current_average is not None else 99.0, s.name.lower()))
        else:
            subs.sort(key=lambda s: s.name.lower())
        return subs

    def _render_views(self) -> None:
        if self.report is None:
            return
        self.filtered_subjects = self._get_filtered_subjects()
        self._render_matrix_table()
        self._render_marks_list_table()
        self._render_log_table()

    def _make_item(
        self,
        text: str,
        *,
        align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignCenter,
        bold: bool = False,
        bg_hex: str | None = None,
        fg_hex: str | None = None,
        tooltip: str = "",
    ) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setTextAlignment(int(align | Qt.AlignmentFlag.AlignVCenter))
        if bold:
            font = QFont()
            font.setBold(True)
            item.setFont(font)
        if bg_hex:
            item.setBackground(QColor(bg_hex))
        if fg_hex:
            item.setForeground(QColor(fg_hex))
        if tooltip:
            item.setToolTip(tooltip)
        return item

    def _render_matrix_table(self) -> None:
        assert self.report is not None
        r = self.report
        p = THEMES[self.theme_name]
        extras = r.present_extra_periods
        subs = self.filtered_subjects

        headers = ["Предмет"]
        for idx, qk in enumerate(QUARTER_KEYS):
            star = " ★" if idx == r.active_quarter_index else ""
            headers.append(f"{QUARTER_SHORT[qk]}{star}")
        for ep in extras:
            headers.append(EXTRA_PERIOD_LABELS.get(ep, ep))
        headers.extend(["Ср. год", "Н"])

        tbl = self.matrix_table
        tbl.clear()
        tbl.setColumnCount(len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setRowCount(len(subs) + 1)

        for row_i, subj in enumerate(subs):
            tbl.setRowHeight(row_i, 40)
            tip = f"Учитель: {subj.teacher}\nНажмите, чтобы открыть оценки по датам" if subj.teacher else "Нажмите, чтобы открыть оценки по датам"
            tbl.setItem(row_i, 0, self._make_item(subj.name, align=Qt.AlignmentFlag.AlignLeft, bold=True, tooltip=tip))

            col = 1
            for qk in QUARTER_KEYS:
                qs = subj.quarters[qk]
                if qs.official_mark and qs.average is not None:
                    num = parse_single_numeric(qs.official_mark)
                    bg, fg = _tone_colors(num if num is not None else qs.average, p)
                    cell_txt = f"{qs.official_mark}  ({qs.average:.2f})"
                    q_tip = f"Итоговая: {qs.official_mark}\nСредний балл: {qs.average:.2f} ({qs.count} отм.)\n{qs.marks_display}"
                    tbl.setItem(row_i, col, self._make_item(cell_txt, bold=True, bg_hex=bg, fg_hex=fg, tooltip=q_tip))
                elif qs.official_mark:
                    num = parse_single_numeric(qs.official_mark)
                    bg, fg = _tone_colors(num, p)
                    tbl.setItem(row_i, col, self._make_item(qs.official_mark, bold=True, bg_hex=bg, fg_hex=fg))
                elif qs.average is not None:
                    bg, fg = _tone_colors(qs.average, p)
                    q_tip = f"Средний балл: {qs.average:.2f} ({qs.count} отм.)\n{qs.marks_display}"
                    tbl.setItem(row_i, col, self._make_item(f"{qs.average:.2f}", bold=True, bg_hex=bg, fg_hex=fg, tooltip=q_tip))
                else:
                    tbl.setItem(row_i, col, self._make_item("·", fg_hex=p["muted"]))
                col += 1

            for ep in extras:
                val = subj.extra_finals.get(ep, "")
                if val:
                    bg, fg = _tone_colors(parse_single_numeric(val), p)
                    tbl.setItem(row_i, col, self._make_item(val, bold=True, bg_hex=bg, fg_hex=fg))
                else:
                    tbl.setItem(row_i, col, self._make_item("·", fg_hex=p["muted"]))
                col += 1

            if subj.year_current_average is not None:
                bg, fg = _tone_colors(subj.year_current_average, p)
                tbl.setItem(row_i, col, self._make_item(f"{subj.year_current_average:.2f}", bold=True, bg_hex=bg, fg_hex=fg))
            else:
                tbl.setItem(row_i, col, self._make_item("·", fg_hex=p["muted"]))

            if subj.total_absent_count:
                tbl.setItem(row_i, col + 1, self._make_item(str(subj.total_absent_count), bold=True, fg_hex=p["low_fg"]))
            else:
                tbl.setItem(row_i, col + 1, self._make_item("·", fg_hex=p["muted"]))

        tot_row = len(subs)
        tbl.setRowHeight(tot_row, 40)
        tbl.setItem(tot_row, 0, self._make_item("Итого", align=Qt.AlignmentFlag.AlignLeft, bold=True, bg_hex=p["total_bg"], fg_hex=p["muted"]))
        col = 1
        for qk in QUARTER_KEYS:
            ca = r.quarter_overall_current_average(qk)
            oa = r.quarter_overall_official_average(qk)
            if oa is not None and ca is not None:
                lbl = f"{oa:.2f}  ({ca:.2f})"
            elif oa is not None:
                lbl = f"{oa:.2f}"
            elif ca is not None:
                lbl = f"{ca:.2f}"
            else:
                lbl = "·"
            tbl.setItem(tot_row, col, self._make_item(lbl, bold=True, bg_hex=p["total_bg"]))
            col += 1
        for _ in extras:
            tbl.setItem(tot_row, col, self._make_item("·", bg_hex=p["total_bg"], fg_hex=p["muted"]))
            col += 1
        oa_all = f"{r.overall_current_average:.2f}" if r.overall_current_average is not None else "·"
        tbl.setItem(tot_row, col, self._make_item(oa_all, bold=True, bg_hex=p["total_bg"]))
        tbl.setItem(tot_row, col + 1, self._make_item(str(r.total_absent_count), bold=True, bg_hex=p["total_bg"]))

        hdr = tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(headers)):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
            if tbl.columnWidth(c) < 88 and c <= 4:
                tbl.setColumnWidth(c, 108)

        if self.selected_subject_name:
            match = next((s for s in subs if s.name == self.selected_subject_name), None)
            if match:
                self._render_subject_detail(match)
            else:
                self._hide_detail_sheet()

    def _on_matrix_row_clicked(self, row: int, _col: int) -> None:
        if not (0 <= row < len(self.filtered_subjects)):
            return
        subj = self.filtered_subjects[row]
        if self.detail_sheet.isVisible() and self.selected_subject_name == subj.name:
            self._hide_detail_sheet()
            return
        self.selected_subject_name = subj.name
        self._render_subject_detail(subj)
        self.detail_sheet.show()

    def _hide_detail_sheet(self) -> None:
        self.selected_subject_name = ""
        self.detail_sheet.hide()
        self.matrix_table.clearSelection()

    def _clear_subject_detail(self, title: str) -> None:
        self.detail_title.setText(title)
        while self.detail_grid.count():
            item = self.detail_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _render_subject_detail(self, subj: SubjectSummary) -> None:
        p = THEMES[self.theme_name]
        title = subj.name + (f"  ·  {subj.teacher}" if subj.teacher else "")
        self._clear_subject_detail(title)

        for idx, qk in enumerate(QUARTER_KEYS):
            qs = subj.quarters[qk]
            box = QFrame(objectName="detailSubCard")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(11, 9, 11, 9)
            bl.setSpacing(6)

            top = QHBoxLayout()
            ql = QLabel(QUARTER_LABELS[qk])
            ql.setStyleSheet("font-weight: 700; font-size: 12px;")
            top.addWidget(ql)
            top.addStretch(1)

            right_parts: list[str] = []
            if qs.official_mark:
                right_parts.append(f"Итог <b>{html_lib.escape(qs.official_mark)}</b>")
            if qs.average is not None:
                right_parts.append(f"<b>{qs.average:.2f}</b>")
            if right_parts:
                rl = QLabel(" · ".join(right_parts), objectName="muted")
                rl.setTextFormat(Qt.TextFormat.RichText)
                rl.setStyleSheet("font-size: 12px;")
                top.addWidget(rl)
            bl.addLayout(top)

            marks_entries = [e for e in qs.entries if not e.is_absent]
            if marks_entries:
                chips: list[str] = []
                for e in marks_entries:
                    mv = (sum(e.numeric_values) / len(e.numeric_values)) if e.numeric_values else None
                    bg, fg = _tone_colors(mv, p)
                    d_short = f"{e.date_iso[8:10]}.{e.date_iso[5:7]}" if len(e.date_iso) >= 10 else e.date_iso
                    chips.append(
                        f'<span style="background:{bg}; color:{fg}; padding:2px 6px; border-radius:5px; font-weight:700;">'
                        f'{html_lib.escape(e.raw_mark)} <span style="font-weight:400; font-size:10.5px;">{html_lib.escape(d_short)}</span></span>'
                    )
                marks_lbl = QLabel(" ".join(chips))
                marks_lbl.setTextFormat(Qt.TextFormat.RichText)
                marks_lbl.setWordWrap(True)
                bl.addWidget(marks_lbl)
            else:
                bl.addWidget(QLabel("Нет оценок", objectName="muted"))

            hints: list[str] = []
            t_next = qs.tens_to_next
            if t_next:
                hints.append(f"До {t_next[0]}: ещё {t_next[1]}×10")
            if qs.absent_count:
                hints.append(f"Пропуски: {qs.absent_count}")
            if hints:
                hl = QLabel(" · ".join(hints), objectName="muted")
                hl.setStyleSheet("font-size: 11px;")
                bl.addWidget(hl)

            bl.addStretch(1)
            self.detail_grid.addWidget(box, 0, idx)
            self.detail_grid.setColumnStretch(idx, 1)

    def _render_marks_list_table(self) -> None:
        p = THEMES[self.theme_name]
        subs = self.filtered_subjects
        headers = ["Предмет", "I ч.", "II ч.", "III ч.", "IV ч.", "Ср."]
        tbl = self.marks_list_table
        tbl.clear()
        tbl.setColumnCount(len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setRowCount(len(subs))

        for row_i, subj in enumerate(subs):
            tbl.setItem(row_i, 0, self._make_item(subj.name, align=Qt.AlignmentFlag.AlignLeft, bold=True))
            for q_idx, qk in enumerate(QUARTER_KEYS, 1):
                txt = subj.quarters[qk].marks_display or "·"
                tbl.setItem(
                    row_i,
                    q_idx,
                    self._make_item(
                        txt,
                        align=Qt.AlignmentFlag.AlignLeft if txt != "·" else Qt.AlignmentFlag.AlignCenter,
                        fg_hex=p["muted"] if txt == "·" else None,
                    ),
                )
            if subj.year_current_average is not None:
                bg, fg = _tone_colors(subj.year_current_average, p)
                tbl.setItem(row_i, 5, self._make_item(f"{subj.year_current_average:.2f}", bold=True, bg_hex=bg, fg_hex=fg))
            else:
                tbl.setItem(row_i, 5, self._make_item("·", fg_hex=p["muted"]))
            tbl.setRowHeight(row_i, max(38, tbl.rowHeight(row_i)))

        hdr = tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for c in (1, 2, 3, 4):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

    def _render_log_table(self) -> None:
        if self.report is None:
            return
        p = THEMES[self.theme_name]
        q_text = self.search_input.text().strip().lower()
        q_filter = self.active_log_quarter

        entries = [
            e
            for e in reversed(self.report.all_entries)
            if (q_filter == "ALL" or e.quarter_key == q_filter)
            and (
                not q_text
                or q_text in e.subject_name.lower()
                or q_text in e.topic.lower()
                or q_text in e.comment.lower()
            )
        ]

        headers = ["Дата", "Четверть", "Предмет", "Оценка", "Тема / Комментарий"]
        tbl = self.log_table
        tbl.clear()
        tbl.setColumnCount(len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setRowCount(len(entries))

        for row_i, e in enumerate(entries):
            tbl.setRowHeight(row_i, 36)
            tbl.setItem(row_i, 0, self._make_item(e.date_iso, fg_hex=p["muted"]))
            tbl.setItem(row_i, 1, self._make_item(QUARTER_SHORT.get(e.quarter_key, "·"), fg_hex=p["muted"]))
            tbl.setItem(row_i, 2, self._make_item(e.subject_name, align=Qt.AlignmentFlag.AlignLeft, bold=True))
            if e.is_absent:
                tbl.setItem(row_i, 3, self._make_item(e.raw_mark, bold=True, bg_hex=p["abs_bg"], fg_hex=p["abs_fg"]))
            else:
                mv = (sum(e.numeric_values) / len(e.numeric_values)) if e.numeric_values else None
                bg, fg = _tone_colors(mv, p)
                tbl.setItem(row_i, 3, self._make_item(e.raw_mark, bold=True, bg_hex=bg, fg_hex=fg))
            note = " · ".join([x for x in [e.comment, e.topic] if x]) or "·"
            tbl.setItem(row_i, 4, self._make_item(note, align=Qt.AlignmentFlag.AlignLeft, fg_hex=p["muted"]))

        hdr = tbl.horizontalHeader()
        for c in (0, 1, 2, 3):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

    def _export_xlsx(self) -> None:
        if not self.report:
            return
        default_path = str(get_default_export_dir() / "grades.xlsx")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить Excel", default_path, "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        export_xlsx(self.report, Path(path))
        QMessageBox.information(self, "Сохранено", f"Excel-таблица сохранена:\n{path}")

    def _export_html(self) -> None:
        if not self.report:
            return
        default_path = str(get_default_export_dir() / "grades.html")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить HTML", default_path, "HTML (*.html)")
        if not path:
            return
        if not path.lower().endswith(".html"):
            path += ".html"
        saved = export_html(self.report, Path(path))
        reply = QMessageBox.question(
            self,
            "Сохранено",
            f"HTML-отчёт сохранён:\n{saved}\n\nОткрыть в браузере?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            webbrowser.open(saved.resolve().as_uri())

    def _export_csv(self) -> None:
        if not self.report:
            return
        default_path = str(get_default_export_dir() / "grades.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить CSV", default_path, "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        export_csv(self.report, Path(path))
        QMessageBox.information(self, "Сохранено", f"CSV-файл сохранён:\n{path}")


def launch_gui(*, start_demo: bool = False) -> int:
    """Точка входа PyQt6-приложения (Windows / macOS / Linux)."""
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    app = QApplication(sys.argv)
    app.setApplicationName("eschools-grades")
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName("eschools-grades-parser")

    icon_path = get_icon_path()
    if icon_path:
        app.setWindowIcon(QIcon(str(icon_path)))

    win = DiaryMainWindow(start_demo=start_demo)
    win.show()
    return app.exec()
