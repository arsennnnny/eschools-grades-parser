"""Кастомные виджеты в едином стиле Obsidian Minimalist: бургер-анимация, фонарик, вердикт Duolingo и железная дорога."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .models import QUARTER_KEYS, QUARTER_LABELS, QUARTER_SHORT, DiaryReport
from .verdict import VERDICT_BY_KEY, VERDICT_TIERS, GradeVerdict, classify_average, summarize_subject_verdicts


def _qcolor(hex_or_rgba: str, alpha: int | None = None) -> QColor:
    c = QColor(hex_or_rgba)
    if alpha is not None:
        c.setAlpha(max(0, min(255, alpha)))
    return c


def _tone_for_score(val: float | None, palette: dict[str, str]) -> tuple[str, str]:
    if val is None:
        return palette["surface2"], palette["muted"]
    if val >= 8.5:
        return palette["high_bg"], palette["high_fg"]
    if val >= 6.5:
        return palette["good_bg"], palette["good_fg"]
    if val >= 4.5:
        return palette["mid_bg"], palette["mid_fg"]
    return palette["low_bg"], palette["low_fg"]


# ---------------------------------------------------------------------------
# 1. Плавная кнопка бургер-меню (☰ ↔ ✕) и затемняемый фон
# ---------------------------------------------------------------------------


class AnimatedBurgerButton(QPushButton):
    """Кнопка меню с векторной морф-анимацией трёх полосок (☰) в крестик (✕)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("", parent)
        self.setObjectName("iconBtn")
        self.setFixedSize(36, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._progress: float = 0.0
        self._bar_color = QColor("#fafafa")

    def progress(self) -> float:
        return self._progress

    def set_progress(self, value: float) -> None:
        clamped = max(0.0, min(1.0, float(value)))
        if abs(clamped - self._progress) > 1e-4:
            self._progress = clamped
            self.update()

    def set_bar_color(self, color_hex: str) -> None:
        self._bar_color = QColor(color_hex)
        self.update()

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        half_w = 7.5
        gap = 4.6
        p = self._progress

        # Верхняя линия -> вращение на +45°
        pen = QPen(self._bar_color, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        painter.save()
        painter.translate(cx, cy - gap * (1.0 - p))
        painter.rotate(45.0 * p)
        painter.drawLine(QPointF(-half_w, 0.0), QPointF(half_w, 0.0))
        painter.restore()

        # Средняя линия -> плавное сужение и исчезновение
        mid_alpha = int(round(255 * max(0.0, 1.0 - p * 1.35)))
        if mid_alpha > 2:
            mid_color = QColor(self._bar_color)
            mid_color.setAlpha(mid_alpha)
            painter.setPen(QPen(mid_color, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            mw = half_w * (1.0 - 0.65 * p)
            painter.drawLine(QPointF(cx - mw, cy), QPointF(cx + mw, cy))

        # Нижняя линия -> вращение на -45°
        painter.setPen(pen)
        painter.save()
        painter.translate(cx, cy + gap * (1.0 - p))
        painter.rotate(-45.0 * p)
        painter.drawLine(QPointF(-half_w, 0.0), QPointF(half_w, 0.0))
        painter.restore()
        painter.end()


class AnimatedBackdropWidget(QWidget):
    """Затемнённый оверлей позади бургер-меню с плавным изменением прозрачности."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._progress: float = 0.0
        self._base_color = QColor(0, 0, 0, 175)

    def set_progress(self, value: float) -> None:
        clamped = max(0.0, min(1.0, float(value)))
        if abs(clamped - self._progress) > 1e-4:
            self._progress = clamped
            self.update()

    def set_base_color(self, color: QColor) -> None:
        self._base_color = QColor(color)
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        if self._progress <= 0.001:
            return
        painter = QPainter(self)
        c = QColor(self._base_color)
        c.setAlpha(int(round(self._base_color.alpha() * self._progress)))
        painter.fillRect(self.rect(), c)
        painter.end()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802
        self.clicked.emit()
        super().mousePressEvent(event)


# ---------------------------------------------------------------------------
# 2. Фонарик: глобальный луч за курсором + отдельная вкладка управления
# ---------------------------------------------------------------------------


FLASHLIGHT_TINTS: list[tuple[str, str, str]] = [
    ("white", "Белый", "primary_bg"),
    ("warm", "Тёплый", "mid_fg"),
    ("emerald", "Изумруд", "high_fg"),
    ("ice", "Лёд", "good_fg"),
]


class FlashlightOverlay(QWidget):
    """Прозрачный для кликов слой-прожектор поверх всего окна приложения."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._enabled = False
        self._mode = "beam"  # "beam" | "lamp"
        self._radius = 210
        self._intensity = 0.82
        self._tint_hex = "#fafafa"
        self._cursor = QPointF(400.0, 300.0)
        self._target = QPointF(400.0, 300.0)
        self._fade = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def configure(
        self,
        *,
        enabled: bool,
        mode: str,
        radius: int,
        intensity: float,
        tint_hex: str,
    ) -> None:
        self._enabled = enabled
        self._mode = mode
        self._radius = max(90, min(420, int(radius)))
        self._intensity = max(0.25, min(0.96, float(intensity)))
        self._tint_hex = tint_hex

        active_overlay = self._enabled and self._mode == "beam"
        if active_overlay:
            pos = self.mapFromGlobal(QCursor.pos())
            if self.rect().contains(pos):
                self._target = QPointF(pos)
                if not self.isVisible():
                    self._cursor = QPointF(pos)
            self.show()
            self.raise_()
            if not self._timer.isActive():
                self._timer.start()
        elif self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        self.update()

    def _tick(self) -> None:
        active_overlay = self._enabled and self._mode == "beam"
        target_fade = 1.0 if active_overlay else 0.0
        self._fade += (target_fade - self._fade) * 0.24

        if active_overlay:
            pos = self.mapFromGlobal(QCursor.pos())
            if self.rect().contains(pos):
                self._target = QPointF(pos)
            self._cursor = QPointF(
                self._cursor.x() + (self._target.x() - self._cursor.x()) * 0.35,
                self._cursor.y() + (self._target.y() - self._cursor.y()) * 0.35,
            )

        if not active_overlay and self._fade < 0.015:
            self._fade = 0.0
            self._timer.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        if self._fade <= 0.005:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tint = QColor(self._tint_hex)
        outer_alpha = int(round(238 * self._intensity * self._fade))
        r = float(self._radius)

        grad = QRadialGradient(self._cursor, r * 1.45)
        grad.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), int(22 * self._fade)))
        grad.setColorAt(0.45, QColor(tint.red(), tint.green(), tint.blue(), int(10 * self._fade)))
        grad.setColorAt(0.72, QColor(0, 0, 0, int(outer_alpha * 0.45)))
        grad.setColorAt(1.0, QColor(0, 0, 0, outer_alpha))

        painter.fillRect(self.rect(), grad)

        # Мягкий световой ореол по кромке луча
        ring = QColor(tint.red(), tint.green(), tint.blue(), int(18 * self._fade))
        painter.setPen(QPen(ring, 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(self._cursor, r * 0.78, r * 0.78)
        painter.end()


class FlashlightVisualWidget(QWidget):
    """Интерактивный минималистичный фонарик с плавным конусом света и пылинками."""

    clicked = pyqtSignal()

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._on = False
        self._mode = "beam"
        self._tint_hex = palette["primary_bg"]
        self._intensity = 0.82
        self._glow = 0.0
        self._phase = 0.0
        self._motes = [
            (random.uniform(0.15, 0.92), random.uniform(-0.75, 0.75), random.uniform(1.1, 2.6), random.uniform(0.5, 1.4))
            for _ in range(18)
        ]

        self.setMinimumSize(320, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._tick)

    def set_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def set_state(self, *, on: bool, mode: str, tint_hex: str, intensity: float) -> None:
        self._on = on
        self._mode = mode
        self._tint_hex = tint_hex
        self._intensity = intensity
        if self.isVisible() and not self._timer.isActive():
            self._timer.start()
        self.update()

    def showEvent(self, event: Any) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def _tick(self) -> None:
        target = 1.0 if self._on else 0.0
        self._glow += (target - self._glow) * 0.18
        self._phase += 0.04
        if not self._on and self._glow < 0.005:
            self._glow = 0.0
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 12.0, 12.0)
        painter.setClipPath(clip)

        # Фон сцены
        bg_c = QColor(p["bg"])
        painter.fillRect(rect, bg_c)

        tint = QColor(self._tint_hex)
        w, h = rect.width(), rect.height()
        cy = rect.center().y()

        # Режим "Экранный фонарь" — мягкая заливка всей панели чистым светом
        if self._mode == "lamp" and self._glow > 0.01:
            lamp_grad = QRadialGradient(rect.center(), max(w, h) * 0.72)
            core_a = int(round(235 * self._intensity * self._glow))
            edge_a = int(round(135 * self._intensity * self._glow))
            lamp_grad.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), core_a))
            lamp_grad.setColorAt(0.65, QColor(tint.red(), tint.green(), tint.blue(), edge_a))
            lamp_grad.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), int(edge_a * 0.45)))
            painter.fillRect(rect, lamp_grad)

        # Координаты корпуса фонарика (горизонтально слева -> светит вправо)
        body_x = rect.left() + max(28.0, w * 0.11)
        body_w = min(132.0, w * 0.27)
        body_h = 44.0
        head_w = 34.0
        head_h = 62.0
        lens_x = body_x + body_w + head_w

        # Конус света от линзы вправо
        if self._glow > 0.01:
            beam_len = rect.right() - lens_x + 20.0
            spread = max(72.0, h * 0.44)
            cone = QPolygonF(
                [
                    QPointF(lens_x - 2.0, cy - head_h * 0.42),
                    QPointF(lens_x + beam_len, cy - spread),
                    QPointF(lens_x + beam_len, cy + spread),
                    QPointF(lens_x - 2.0, cy + head_h * 0.42),
                ]
            )
            beam_grad = QLinearGradient(lens_x, cy, lens_x + beam_len, cy)
            a0 = int(round(175 * self._intensity * self._glow))
            a1 = int(round(65 * self._intensity * self._glow))
            beam_grad.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), a0))
            beam_grad.setColorAt(0.55, QColor(tint.red(), tint.green(), tint.blue(), a1))
            beam_grad.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(beam_grad)
            painter.drawPolygon(cone)

            # Ореол у линзы
            halo = QRadialGradient(QPointF(lens_x + 4.0, cy), 68.0)
            halo.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), int(150 * self._glow)))
            halo.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(lens_x + 4.0, cy), 68.0, 68.0)

            # Медленно дрейфующие пылинки в луче
            for mx, my_norm, rad, spd in self._motes:
                t = (mx + self._phase * 0.03 * spd) % 1.0
                px = lens_x + 18.0 + t * max(40.0, beam_len - 40.0)
                max_y = (head_h * 0.35) + t * (spread - head_h * 0.35) * 0.85
                py = cy + my_norm * max_y + math.sin(self._phase * spd + mx * 9.0) * 4.0
                mote_a = int(round(130 * self._glow * (1.0 - t * 0.8)))
                painter.setBrush(QColor(tint.red(), tint.green(), tint.blue(), mote_a))
                painter.drawEllipse(QPointF(px, py), rad, rad)

        # Корпус фонарика (Obsidian anodized look)
        body_rect = QRectF(body_x, cy - body_h / 2.0, body_w, body_h)
        body_grad = QLinearGradient(body_rect.left(), body_rect.top(), body_rect.left(), body_rect.bottom())
        body_grad.setColorAt(0.0, QColor(p["surface3"]))
        body_grad.setColorAt(0.45, QColor(p["surface2"]))
        body_grad.setColorAt(1.0, QColor(p["surface"]))
        painter.setPen(QPen(QColor(p["border_strong"]), 1.4))
        painter.setBrush(body_grad)
        painter.drawRoundedRect(body_rect, 10.0, 10.0)

        # Рельефные насечки на рукоятке
        grip_pen = QPen(QColor(p["border"]), 1.3)
        painter.setPen(grip_pen)
        for i in range(6):
            gx = body_x + 16.0 + i * 9.0
            painter.drawLine(QPointF(gx, cy - body_h * 0.28), QPointF(gx, cy + body_h * 0.28))

        # Кнопка-переключатель на корпусе
        sw_rect = QRectF(body_x + body_w - 42.0, cy - 8.5, 28.0, 17.0)
        painter.setPen(QPen(QColor(p["border_strong"]), 1.1))
        painter.setBrush(QColor(p["bg"]))
        painter.drawRoundedRect(sw_rect, 8.5, 8.5)
        knob_x = sw_rect.left() + (13.0 if self._on else 2.5)
        knob_color = tint if self._on else QColor(p["muted"])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob_color)
        painter.drawEllipse(QRectF(knob_x, sw_rect.top() + 2.5, 12.0, 12.0))

        # Голова фонарика (трапеция)
        head_poly = QPolygonF(
            [
                QPointF(body_x + body_w - 2.0, cy - body_h / 2.0),
                QPointF(lens_x, cy - head_h / 2.0),
                QPointF(lens_x, cy + head_h / 2.0),
                QPointF(body_x + body_w - 2.0, cy + body_h / 2.0),
            ]
        )
        painter.setPen(QPen(QColor(p["border_strong"]), 1.4))
        painter.setBrush(body_grad)
        painter.drawPolygon(head_poly)

        # Линза
        lens_rect = QRectF(lens_x - 3.0, cy - head_h * 0.44, 7.5, head_h * 0.88)
        lens_color = tint if self._glow > 0.05 else QColor(p["surface3"])
        painter.setPen(QPen(QColor(p["border_strong"]), 1.0))
        painter.setBrush(lens_color)
        painter.drawRoundedRect(lens_rect, 3.0, 3.0)

        # Рамка сцены
        painter.setClipping(False)
        painter.setPen(QPen(QColor(p["border"]), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 12.0, 12.0)

        # Подпись снизу слева
        hint_color = QColor(p["bg"] if (self._mode == "lamp" and self._glow > 0.5) else p["muted"])
        painter.setPen(hint_color)
        font = QFont("Inter", 9)
        painter.setFont(font)
        state_txt = "Клик по фонарику переключает свет"
        painter.drawText(rect.adjusted(14, 0, -14, -10), Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, state_txt)
        painter.end()


class FlashlightPage(QWidget):
    """Вкладка «Фонарик» в едином стиле приложения."""

    state_changed = pyqtSignal(bool, str, int, float, str)

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._on = False
        self._mode = "beam"  # "beam" | "lamp"
        self._tint_key = "white"
        self._radius = 210
        self._intensity = 0.82

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Верхняя карточка с фонариком
        hero = QFrame(objectName="detailSheet")
        h_lay = QHBoxLayout(hero)
        h_lay.setContentsMargins(16, 16, 16, 16)
        h_lay.setSpacing(18)

        self.visual = FlashlightVisualWidget(palette)
        self.visual.clicked.connect(self.toggle)
        h_lay.addWidget(self.visual, 3)

        side = QVBoxLayout()
        side.setSpacing(10)

        self.status_badge = QLabel("ВЫКЛЮЧЕН")
        self.status_badge.setFixedHeight(26)
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(self.status_badge, 0, Qt.AlignmentFlag.AlignLeft)

        title = QLabel("Карманный фонарик", objectName="h1")
        side.addWidget(title)

        desc = QLabel(
            "Подсвечивай оценки в темноте или используй экран как минималистичную лампу. "
            "Включать и выключать можно как здесь, так и прямо из бургер-меню.",
            objectName="muted",
        )
        desc.setWordWrap(True)
        side.addWidget(desc)

        side.addSpacing(4)
        self.power_btn = QPushButton("Включить фонарик", objectName="primaryBtn")
        self.power_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.power_btn.setMinimumHeight(42)
        self.power_btn.clicked.connect(self.toggle)
        side.addWidget(self.power_btn)

        side.addStretch(1)
        h_lay.addLayout(side, 2)
        lay.addWidget(hero, 3)

        # Нижняя карточка настроек
        ctrl = QFrame(objectName="detailSubCard")
        c_lay = QGridLayout(ctrl)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setHorizontalSpacing(22)
        c_lay.setVerticalSpacing(12)

        # Режим
        c_lay.addWidget(QLabel("РЕЖИМ", objectName="sectionLbl"), 0, 0)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.mode_buttons: dict[str, QPushButton] = {}
        for m_key, m_lbl in [("beam", "Луч за курсором"), ("lamp", "Экранный фонарь")]:
            b = QPushButton(m_lbl, objectName="chipBtnActive" if m_key == self._mode else "chipBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=m_key: self.set_mode(k))
            mode_row.addWidget(b)
            self.mode_buttons[m_key] = b
        mode_row.addStretch(1)
        c_lay.addLayout(mode_row, 1, 0)

        # Оттенок
        c_lay.addWidget(QLabel("ОТТЕНОК СВЕТА", objectName="sectionLbl"), 0, 1)
        tint_row = QHBoxLayout()
        tint_row.setSpacing(6)
        self.tint_buttons: dict[str, QPushButton] = {}
        for t_key, t_lbl, _p_key in FLASHLIGHT_TINTS:
            b = QPushButton(t_lbl, objectName="chipBtnActive" if t_key == self._tint_key else "chipBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=t_key: self.set_tint(k))
            tint_row.addWidget(b)
            self.tint_buttons[t_key] = b
        tint_row.addStretch(1)
        c_lay.addLayout(tint_row, 1, 1)

        # Радиус луча
        rad_head = QHBoxLayout()
        rad_head.addWidget(QLabel("РАДИУС ЛУЧА", objectName="sectionLbl"))
        rad_head.addStretch(1)
        self.rad_val_lbl = QLabel(f"{self._radius} px", objectName="muted")
        rad_head.addWidget(self.rad_val_lbl)
        c_lay.addLayout(rad_head, 2, 0)

        self.rad_slider = QSlider(Qt.Orientation.Horizontal)
        self.rad_slider.setRange(110, 340)
        self.rad_slider.setValue(self._radius)
        self.rad_slider.valueChanged.connect(self._on_radius_changed)
        c_lay.addWidget(self.rad_slider, 3, 0)

        # Интенсивность
        int_head = QHBoxLayout()
        int_head.addWidget(QLabel("ЯРКОСТЬ / КОНТРАСТ", objectName="sectionLbl"))
        int_head.addStretch(1)
        self.int_val_lbl = QLabel(f"{int(round(self._intensity * 100))}%", objectName="muted")
        int_head.addWidget(self.int_val_lbl)
        c_lay.addLayout(int_head, 2, 1)

        self.int_slider = QSlider(Qt.Orientation.Horizontal)
        self.int_slider.setRange(35, 95)
        self.int_slider.setValue(int(round(self._intensity * 100)))
        self.int_slider.valueChanged.connect(self._on_intensity_changed)
        c_lay.addWidget(self.int_slider, 3, 1)

        c_lay.setColumnStretch(0, 1)
        c_lay.setColumnStretch(1, 1)
        lay.addWidget(ctrl)

        self._refresh_ui()

    def is_on(self) -> bool:
        return self._on

    def _current_tint_hex(self) -> str:
        for t_key, _lbl, p_key in FLASHLIGHT_TINTS:
            if t_key == self._tint_key:
                return self._palette[p_key]
        return self._palette["primary_bg"]

    def set_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.visual.set_theme(palette)
        self._refresh_ui()
        self._emit_state()

    def toggle(self) -> None:
        self.set_on(not self._on)

    def set_on(self, value: bool) -> None:
        if self._on == bool(value):
            return
        self._on = bool(value)
        self._refresh_ui()
        self._emit_state()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for k, btn in self.mode_buttons.items():
            btn.setObjectName("chipBtnActive" if k == mode else "chipBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._refresh_ui()
        self._emit_state()

    def set_tint(self, tint_key: str) -> None:
        self._tint_key = tint_key
        for k, btn in self.tint_buttons.items():
            btn.setObjectName("chipBtnActive" if k == tint_key else "chipBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._refresh_ui()
        self._emit_state()

    def _on_radius_changed(self, value: int) -> None:
        self._radius = int(value)
        self.rad_val_lbl.setText(f"{self._radius} px")
        self._emit_state()

    def _on_intensity_changed(self, value: int) -> None:
        self._intensity = value / 100.0
        self.int_val_lbl.setText(f"{value}%")
        self._refresh_ui()
        self._emit_state()

    def _refresh_ui(self) -> None:
        p = self._palette
        tint_hex = self._current_tint_hex()
        self.visual.set_state(on=self._on, mode=self._mode, tint_hex=tint_hex, intensity=self._intensity)

        if self._on:
            self.status_badge.setText("ВКЛЮЧЁН")
            self.status_badge.setStyleSheet(
                f"background-color: {p['high_bg']}; color: {p['high_fg']}; "
                f"border-radius: 7px; padding: 3px 10px; font-size: 11px; font-weight: 800; letter-spacing: 0.06em;"
            )
            self.power_btn.setText("Выключить фонарик")
        else:
            self.status_badge.setText("ВЫКЛЮЧЕН")
            self.status_badge.setStyleSheet(
                f"background-color: {p['surface2']}; color: {p['muted']}; "
                f"border-radius: 7px; padding: 3px 10px; font-size: 11px; font-weight: 700; letter-spacing: 0.06em;"
            )
            self.power_btn.setText("Включить фонарик")

    def _emit_state(self) -> None:
        self.state_changed.emit(self._on, self._mode, self._radius, self._intensity, self._current_tint_hex())


# ---------------------------------------------------------------------------
# 3. Вкладка вердикта в стиле Duolingo («Ты красава» / «Нормулб» / «Иди доучивайся» / «Ты лох»)
# ---------------------------------------------------------------------------


class DuolingoOwlWidget(QWidget):
    """Анимированная минималистичная сова-маскот в стиле Obsidian + Duolingo."""

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._tier_key = "high"
        self._phase = 0.0
        self._blink = 0.0
        self.setFixedSize(196, 196)

        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)

    def set_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def set_tier(self, tier_key: str) -> None:
        self._tier_key = tier_key if tier_key in VERDICT_BY_KEY else "good"
        self.update()

    def showEvent(self, event: Any) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        self._phase += 0.08
        # Периодическое моргание
        cycle = self._phase % 9.5
        if 8.9 < cycle < 9.35:
            self._blink = math.sin(((cycle - 8.9) / 0.45) * math.pi)
        else:
            self._blink = 0.0
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        p = self._palette
        tier = VERDICT_BY_KEY.get(self._tier_key, VERDICT_TIERS[0])
        accent = QColor(p[tier.fg_key])
        accent_bg = QColor(p[tier.bg_key])

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0 + 4.0

        # Анимация настроения
        dx, dy = 0.0, 0.0
        if self._tier_key == "high":
            dy = -abs(math.sin(self._phase * 1.15)) * 7.0
        elif self._tier_key == "good":
            dy = math.sin(self._phase * 0.75) * 3.5
        elif self._tier_key == "mid":
            dx = math.sin(self._phase * 1.5) * 2.5
        else:  # low -> злое дрожание
            dx = math.sin(self._phase * 4.5) * 3.2
            dy = math.cos(self._phase * 3.8) * 1.6

        # Внешняя аура
        aura_r = 76.0 + math.sin(self._phase * 1.1) * 4.0
        aura = QRadialGradient(QPointF(cx, cy), aura_r)
        aura.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 62))
        aura.setColorAt(0.65, QColor(accent_bg.red(), accent_bg.green(), accent_bg.blue(), 75))
        aura.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(QPointF(cx, cy), aura_r, aura_r)

        # Кольцо вокруг маскота
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 90), 1.4))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), 68.0, 68.0)

        painter.save()
        painter.translate(cx + dx, cy + dy)

        # Ушки-перья совы
        ear_l = QPolygonF([QPointF(-36, -24), QPointF(-42, -52), QPointF(-16, -38)])
        ear_r = QPolygonF([QPointF(36, -24), QPointF(42, -52), QPointF(16, -38)])
        body_fill = QColor(p["surface2"])
        painter.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(body_fill)
        painter.drawPolygon(ear_l)
        painter.drawPolygon(ear_r)

        # Крылья
        wing_ang = 0.0
        if self._tier_key == "high":
            wing_ang = -18.0 - math.sin(self._phase * 2.2) * 10.0
        elif self._tier_key == "low":
            wing_ang = 12.0 + math.sin(self._phase * 4.0) * 6.0

        for side in (-1, 1):
            painter.save()
            painter.translate(side * 42.0, 6.0)
            painter.rotate(side * wing_ang)
            painter.setBrush(QColor(p["surface3"]))
            painter.setPen(QPen(accent, 1.8))
            painter.drawEllipse(QRectF(-12.0, -14.0, 24.0, 38.0))
            painter.restore()

        # Основное тело совы
        body_rect = QRectF(-44.0, -42.0, 88.0, 88.0)
        painter.setPen(QPen(accent, 2.4))
        painter.setBrush(body_fill)
        painter.drawRoundedRect(body_rect, 40.0, 38.0)

        # Животик (светлый/тонированный полуовал с шевронами)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent_bg)
        painter.drawEllipse(QRectF(-26.0, 6.0, 52.0, 34.0))

        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 130), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for fy in (16.0, 25.0):
            for fx in (-10.0, 0.0, 10.0):
                painter.drawArc(QRectF(fx - 4.5, fy - 2.5, 9.0, 6.0), 200 * 16, 140 * 16)

        # Маска вокруг глаз
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["surface"]))
        painter.drawEllipse(QPointF(-16.0, -10.0), 17.5, 17.5)
        painter.drawEllipse(QPointF(16.0, -10.0), 17.5, 17.5)

        # Глаза (белок + зрачок + моргание)
        eye_h = max(2.2, 13.5 * (1.0 - self._blink * 0.9))
        for ex in (-16.0, 16.0):
            painter.setPen(QPen(QColor(p["border_strong"]), 1.2))
            painter.setBrush(QColor(p["text"]))
            painter.drawEllipse(QPointF(ex, -10.0), 12.5, eye_h)

            if self._blink < 0.65:
                pupil_r = 6.2 if self._tier_key != "low" else 5.0
                pupil_color = accent if self._tier_key == "low" else QColor(p["bg"])
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pupil_color)
                painter.drawEllipse(QPointF(ex + (1.5 if self._tier_key == "mid" else 0.0), -10.0), pupil_r, min(pupil_r, eye_h * 0.72))

                # Блик
                painter.setBrush(QColor(p["text"]))
                painter.drawEllipse(QPointF(ex - 2.2, -12.5), 2.1, 2.1)

        # Брови / выражение лица по уровню вердикта
        brow_pen = QPen(accent, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(brow_pen)
        if self._tier_key == "high":
            # Радостные приподнятые брови + мини-корона сверху
            painter.drawArc(QRectF(-28.0, -31.0, 24.0, 12.0), 20 * 16, 140 * 16)
            painter.drawArc(QRectF(4.0, -31.0, 24.0, 12.0), 20 * 16, 140 * 16)
            crown = QPolygonF(
                [
                    QPointF(-16, -42),
                    QPointF(-19, -58),
                    QPointF(-7, -49),
                    QPointF(0, -61),
                    QPointF(7, -49),
                    QPointF(19, -58),
                    QPointF(16, -42),
                ]
            )
            painter.setBrush(accent)
            painter.setPen(QPen(QColor(p["bg"]), 1.2))
            painter.drawPolygon(crown)
        elif self._tier_key == "good":
            # Спокойные уверенные брови
            painter.drawLine(QPointF(-27.0, -25.0), QPointF(-6.0, -26.0))
            painter.drawLine(QPointF(6.0, -26.0), QPointF(27.0, -25.0))
        elif self._tier_key == "mid":
            # Нахмуренный строгий взгляд («иди доучивайся»)
            painter.drawLine(QPointF(-28.0, -24.0), QPointF(-5.0, -19.0))
            painter.drawLine(QPointF(28.0, -24.0), QPointF(5.0, -19.0))
        else:
            # Яростный взгляд Duolingo («ты лох»)
            painter.drawLine(QPointF(-29.0, -27.0), QPointF(-4.0, -15.0))
            painter.drawLine(QPointF(29.0, -27.0), QPointF(4.0, -15.0))
            # Тревожные искры сверху
            for sx, sy in ((-52, -36), (52, -36), (0, -62)):
                painter.drawLine(QPointF(sx, sy - 5), QPointF(sx, sy + 5))
                painter.drawLine(QPointF(sx - 5, sy), QPointF(sx + 5, sy))

        # Клюв
        beak = QPolygonF([QPointF(-6.5, -1.0), QPointF(6.5, -1.0), QPointF(0.0, 9.5)])
        painter.setPen(QPen(QColor(p["bg"]), 1.0))
        painter.setBrush(QColor(p["mid_fg"]))
        painter.drawPolygon(beak)

        # Лапки
        painter.setPen(QPen(QColor(p["mid_fg"]), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for lx in (-14.0, 14.0):
            painter.drawLine(QPointF(lx - 4, 46), QPointF(lx - 4, 52))
            painter.drawLine(QPointF(lx, 46), QPointF(lx, 53))
            painter.drawLine(QPointF(lx + 4, 46), QPointF(lx + 4, 52))

        painter.restore()
        painter.end()


class VerdictScaleBar(QWidget):
    """Горизонтальная шкала 0–10 с четырьмя зонами вердикта и маркером балла."""

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._score: float | None = None
        self.setFixedHeight(52)

    def set_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def set_score(self, score: float | None) -> None:
        self._score = score
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = 10.0
        bar_x = margin
        bar_w = max(80.0, self.width() - 2.0 * margin)
        bar_y = 14.0
        bar_h = 10.0

        segments = [
            (0.0, 4.5, p["low_fg"], "Ты лох"),
            (4.5, 6.5, p["mid_fg"], "Иди доучивайся"),
            (6.5, 8.5, p["good_fg"], "Нормулб"),
            (8.5, 10.0, p["high_fg"], "Ты красава"),
        ]

        # Сегменты шкалы
        for idx, (s0, s1, col_hex, lbl) in enumerate(segments):
            x0 = bar_x + (s0 / 10.0) * bar_w
            x1 = bar_x + (s1 / 10.0) * bar_w
            seg_rect = QRectF(x0 + (2.0 if idx > 0 else 0.0), bar_y, max(4.0, x1 - x0 - (2.0 if idx > 0 else 0.0)), bar_h)
            c = QColor(col_hex)
            c.setAlpha(195)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(c)
            painter.drawRoundedRect(seg_rect, 4.0, 4.0)

            painter.setPen(QColor(p["muted"]))
            painter.setFont(QFont("Inter", 8, QFont.Weight.DemiBold))
            painter.drawText(
                QRectF(x0, bar_y + bar_h + 6.0, max(10.0, x1 - x0), 18.0),
                Qt.AlignmentFlag.AlignCenter,
                lbl,
            )

        # Маркер текущего среднего балла
        if self._score is not None:
            clamped = max(0.0, min(10.0, self._score))
            mx = bar_x + (clamped / 10.0) * bar_w
            verdict = classify_average(clamped)
            marker_c = QColor(p[verdict.fg_key]) if verdict else QColor(p["text"])

            painter.setPen(QPen(QColor(p["bg"]), 2.5))
            painter.setBrush(marker_c)
            painter.drawEllipse(QPointF(mx, bar_y + bar_h / 2.0), 8.0, 8.0)

            painter.setPen(QPen(QColor(p["text"]), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(mx, bar_y + bar_h / 2.0), 10.5, 10.5)

        painter.end()


class DuolingoVerdictPage(QWidget):
    """Вкладка «Вердикт» в стиле Duolingo с оценкой реального среднего балла."""

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._report: DiaryReport | None = None
        self._selected_scope = "YEAR"  # "YEAR" | QUARTER_KEYS
        self._preview_tier_key: str | None = None
        self._suppress_subject_signal = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        # Панель выбора периода / предмета и предпросмотра 4 вердиктов
        top_controls = QHBoxLayout()
        top_controls.setSpacing(6)

        self.scope_chips: dict[str, QPushButton] = {}
        for k, lbl in [("YEAR", "Весь год"), *[(qk, QUARTER_SHORT[qk]) for qk in QUARTER_KEYS]]:
            btn = QPushButton(lbl, objectName="chipBtnActive" if k == "YEAR" else "chipBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, key=k: self._set_scope(key))
            top_controls.addWidget(btn)
            self.scope_chips[k] = btn

        self.subject_combo = QComboBox()
        self.subject_combo.setMinimumWidth(210)
        self.subject_combo.addItem("Все предметы", "__ALL__")
        self.subject_combo.currentIndexChanged.connect(self._on_subject_changed)
        top_controls.addWidget(self.subject_combo)

        top_controls.addStretch(1)

        # Кнопки быстрого предпросмотра всех 4 состояний Duolingo
        self.preview_chips: dict[str, QPushButton] = {}
        for tier in VERDICT_TIERS:
            pb = QPushButton(tier.title, objectName="chipBtn")
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.setToolTip(f"Предпросмотр реакции ({tier.range_label})")
            pb.clicked.connect(lambda _c=False, tk=tier.key: self._toggle_preview(tk))
            top_controls.addWidget(pb)
            self.preview_chips[tier.key] = pb

        outer.addLayout(top_controls)

        # Главная карточка с совой и вердиктом
        hero = QFrame(objectName="detailSheet")
        hero_v = QVBoxLayout(hero)
        hero_v.setContentsMargins(20, 18, 20, 16)
        hero_v.setSpacing(14)

        hero_top = QHBoxLayout()
        hero_top.setSpacing(22)

        self.owl = DuolingoOwlWidget(palette)
        hero_top.addWidget(self.owl, 0, Qt.AlignmentFlag.AlignVCenter)

        info = QVBoxLayout()
        info.setSpacing(8)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(8)
        self.badge_lbl = QLabel("—")
        self.badge_lbl.setFixedHeight(26)
        self.score_pill = QLabel("—")
        self.score_pill.setFixedHeight(26)
        badge_row.addWidget(self.badge_lbl)
        badge_row.addWidget(self.score_pill)
        badge_row.addStretch(1)
        info.addLayout(badge_row)

        self.verdict_title = QLabel("—")
        self.verdict_title.setStyleSheet("font-size: 30px; font-weight: 800; letter-spacing: -0.02em;")
        info.addWidget(self.verdict_title)

        self.verdict_subtitle = QLabel("", objectName="muted")
        self.verdict_subtitle.setWordWrap(True)
        self.verdict_subtitle.setStyleSheet("font-size: 13.5px;")
        info.addWidget(self.verdict_subtitle)

        self.verdict_context = QLabel("", objectName="muted")
        self.verdict_context.setWordWrap(True)
        self.verdict_context.setStyleSheet("font-size: 12px;")
        info.addWidget(self.verdict_context)
        info.addStretch(1)

        hero_top.addLayout(info, 1)
        hero_v.addLayout(hero_top)

        self.scale_bar = VerdictScaleBar(palette)
        hero_v.addWidget(self.scale_bar)
        outer.addWidget(hero)

        # Сетка 4 карточек с разбивкой предметов по категориям
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.viewport().setStyleSheet("background: transparent;")
        grid_host = QWidget(objectName="detailGridHost")
        self.buckets_grid = QGridLayout(grid_host)
        self.buckets_grid.setContentsMargins(0, 0, 0, 0)
        self.buckets_grid.setSpacing(10)

        self.bucket_cards: dict[str, tuple[QLabel, QLabel, QLabel]] = {}
        for col, tier in enumerate(VERDICT_TIERS):
            card = QFrame(objectName="detailSubCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(13, 11, 13, 11)
            cl.setSpacing(6)

            top = QHBoxLayout()
            t_lbl = QLabel(tier.title)
            t_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
            cnt_lbl = QLabel("0")
            cnt_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.addWidget(t_lbl)
            top.addStretch(1)
            top.addWidget(cnt_lbl)
            cl.addLayout(top)

            rng_lbl = QLabel(tier.range_label, objectName="muted")
            rng_lbl.setStyleSheet("font-size: 11px;")
            cl.addWidget(rng_lbl)

            list_lbl = QLabel("Нет предметов", objectName="muted")
            list_lbl.setWordWrap(True)
            list_lbl.setStyleSheet("font-size: 12px;")
            cl.addWidget(list_lbl)
            cl.addStretch(1)

            self.buckets_grid.addWidget(card, 0, col)
            self.buckets_grid.setColumnStretch(col, 1)
            self.bucket_cards[tier.key] = (t_lbl, cnt_lbl, list_lbl)

        scroll.setWidget(grid_host)
        outer.addWidget(scroll, 1)

        self._render()

    def set_theme(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.owl.set_theme(palette)
        self.scale_bar.set_theme(palette)
        self._render()

    def set_report(self, report: DiaryReport | None) -> None:
        self._report = report
        self._preview_tier_key = None
        self._suppress_subject_signal = True
        self.subject_combo.clear()
        self.subject_combo.addItem("Все предметы", "__ALL__")
        if report is not None:
            for s in report.subjects:
                self.subject_combo.addItem(s.name, s.name)
        self.subject_combo.setCurrentIndex(0)
        self._suppress_subject_signal = False
        self._sync_chip_styles()
        self._render()

    def _set_scope(self, scope: str) -> None:
        self._selected_scope = scope
        self._preview_tier_key = None
        self._sync_chip_styles()
        self._render()

    def _on_subject_changed(self) -> None:
        if self._suppress_subject_signal:
            return
        self._preview_tier_key = None
        self._sync_chip_styles()
        self._render()

    def _toggle_preview(self, tier_key: str) -> None:
        self._preview_tier_key = None if self._preview_tier_key == tier_key else tier_key
        self._sync_chip_styles()
        self._render()

    def _sync_chip_styles(self) -> None:
        for k, btn in self.scope_chips.items():
            active = (self._preview_tier_key is None) and (k == self._selected_scope)
            btn.setObjectName("chipBtnActive" if active else "chipBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        for k, btn in self.preview_chips.items():
            active = self._preview_tier_key == k
            btn.setObjectName("chipBtnActive" if active else "chipBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _compute_active_score(self) -> tuple[float | None, str]:
        if self._preview_tier_key is not None:
            sample_scores = {"high": 9.40, "good": 7.60, "mid": 5.50, "low": 3.20}
            t = VERDICT_BY_KEY[self._preview_tier_key]
            return sample_scores[t.key], f"Предпросмотр категории «{t.title}» (нажми ещё раз, чтобы вернуться к твоим оценкам)"

        if self._report is None:
            return None, "Загрузи дневник или демо-таблицу, чтобы получить вердикт."

        subj_name = self.subject_combo.currentData()
        if subj_name and subj_name != "__ALL__":
            subj = next((s for s in self._report.subjects if s.name == subj_name), None)
            if subj is None:
                return None, "Предмет не найден."
            if self._selected_scope == "YEAR":
                return subj.year_current_average, f"Предмет: {subj.name} · За весь год"
            qs = subj.quarters[self._selected_scope]
            hint = f"Предмет: {subj.name} · {QUARTER_LABELS[self._selected_scope]}"
            if qs.tens_to_next:
                hint += f" · До {qs.tens_to_next[0]} нужно ещё {qs.tens_to_next[1]}×10"
            return qs.average, hint

        if self._selected_scope == "YEAR":
            avg = self._report.overall_current_average
            graded = [s for s in self._report.subjects if s.year_current_average is not None]
            if graded:
                best = max(graded, key=lambda s: s.year_current_average or 0.0)
                worst = min(graded, key=lambda s: s.year_current_average or 10.0)
                ctx = (
                    f"Лучший предмет: {best.name} ({best.year_current_average:.2f})  ·  "
                    f"Подтянуть: {worst.name} ({worst.year_current_average:.2f})"
                )
            else:
                ctx = "Оценок пока нет."
            return avg, ctx

        avg = self._report.quarter_overall_current_average(self._selected_scope)
        return avg, f"Общий средний балл · {QUARTER_LABELS[self._selected_scope]}"

    def _render(self) -> None:
        p = self._palette
        score, context_text = self._compute_active_score()
        verdict: GradeVerdict = classify_average(score) or VERDICT_BY_KEY["good"]

        accent_fg = p[verdict.fg_key]
        accent_bg = p[verdict.bg_key]

        self.owl.set_tier(verdict.key)
        self.scale_bar.set_score(score)

        self.badge_lbl.setText(verdict.badge)
        self.badge_lbl.setStyleSheet(
            f"background-color: {accent_bg}; color: {accent_fg}; border-radius: 7px; "
            f"padding: 3px 10px; font-size: 11px; font-weight: 800; letter-spacing: 0.05em;"
        )

        score_txt = f"Средний балл: {score:.2f}" if score is not None else "Нет оценок"
        self.score_pill.setText(score_txt)
        self.score_pill.setStyleSheet(
            f"background-color: {p['surface2']}; color: {p['text']}; border: 1px solid {p['border']}; "
            f"border-radius: 7px; padding: 3px 10px; font-size: 11.5px; font-weight: 700;"
        )

        self.verdict_title.setText(f"«{verdict.title}»")
        self.verdict_title.setStyleSheet(
            f"font-size: 30px; font-weight: 800; color: {accent_fg}; letter-spacing: -0.02em;"
        )
        self.verdict_subtitle.setText(verdict.subtitle)
        self.verdict_context.setText(context_text)

        # Разбивка предметов по 4 карточкам
        buckets = (
            summarize_subject_verdicts(self._report)
            if self._report is not None
            else {t.key: [] for t in VERDICT_TIERS}
        )
        for tier in VERDICT_TIERS:
            t_lbl, cnt_lbl, list_lbl = self.bucket_cards[tier.key]
            items = buckets[tier.key]
            fg = p[tier.fg_key]
            bg = p[tier.bg_key]
            t_lbl.setStyleSheet(f"font-weight: 750; font-size: 13px; color: {fg};")
            cnt_lbl.setText(str(len(items)))
            cnt_lbl.setStyleSheet(
                f"background-color: {bg}; color: {fg}; border-radius: 7px; "
                f"padding: 2px 8px; font-size: 11.5px; font-weight: 800;"
            )
            if items:
                lines = [f"{name} — {val:.2f}" for name, val in items[:8]]
                if len(items) > 8:
                    lines.append(f"… и ещё {len(items) - 8}")
                list_lbl.setText("\n".join(lines))
                list_lbl.setStyleSheet(f"font-size: 12px; color: {p['text2']};")
            else:
                list_lbl.setText("Пусто")
                list_lbl.setStyleSheet(f"font-size: 12px; color: {p['muted']};")


# ---------------------------------------------------------------------------
# 4. Вкладка «Железная дорога» с анимированным поездом в стиле Obsidian
# ---------------------------------------------------------------------------


@dataclass
class _SmokePuff:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    alpha: float


@dataclass
class _HornWave:
    x: float
    y: float
    radius: float
    alpha: float


class RailwayCanvasWidget(QWidget):
    """Интерактивная 60 FPS железная дорога с локомотивом, вагонами-четвертями, дымом и семафором."""

    state_changed = pyqtSignal()

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._is_dark = True
        self._running = True
        self._direction = 1  # 1 -> вправо, -1 -> влево
        self._target_speed = 64.0  # км/ч
        self._speed = 64.0
        self._headlight = True
        self._wagon_count = 4

        self._world_x = 0.0
        self._wheel_angle = 0.0
        self._smoke_accum = 0.0
        self._smoke: list[_SmokePuff] = []
        self._waves: list[_HornWave] = []
        self._semaphore_rect = QRectF()

        # Информация о вагонах (привязывается к 4 четвертям отчёта)
        self._quarter_cards: list[tuple[str, float | None]] = [
            ("I ч.", None),
            ("II ч.", None),
            ("III ч.", None),
            ("IV ч.", None),
            ("Год", None),
        ]
        self._stations: list[str] = [
            "ст. I Четверть",
            "ст. II Четверть",
            "ст. III Четверть",
            "ст. IV Четверть",
            "ст. Каникулы",
        ]

        # Детерминированные звёзды / холмы
        rng = random.Random(42)
        self._stars = [(rng.random(), rng.uniform(0.06, 0.44), rng.uniform(0.9, 2.1), rng.uniform(0.0, 6.28)) for _ in range(46)]
        self._phase = 0.0

        self.setMinimumHeight(340)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_theme(self, palette: dict[str, str], *, is_dark: bool) -> None:
        self._palette = palette
        self._is_dark = is_dark
        self.update()

    def set_report(self, report: DiaryReport | None) -> None:
        if report is None:
            self._quarter_cards = [("I ч.", None), ("II ч.", None), ("III ч.", None), ("IV ч.", None), ("Год", None)]
            self._stations = ["ст. I Четверть", "ст. II Четверть", "ст. III Четверть", "ст. IV Четверть", "ст. Каникулы"]
        else:
            self._quarter_cards = [
                (QUARTER_SHORT[qk], report.quarter_overall_current_average(qk)) for qk in QUARTER_KEYS
            ]
            self._quarter_cards.append(("Год", report.overall_current_average))
            top_subjs = [f"ст. {s.name[:16]}" for s in report.subjects[:4]]
            self._stations = ["ст. I Четверть", "ст. II Четверть", "ст. III Четверть", "ст. IV Четверть", *top_subjs, "ст. Каникулы"]
        self.update()

    def set_running(self, running: bool) -> None:
        self._running = running
        self.state_changed.emit()
        self.update()

    def is_running(self) -> bool:
        return self._running

    def set_target_speed(self, kmh: float) -> None:
        self._target_speed = max(0.0, min(140.0, float(kmh)))
        self.state_changed.emit()

    def toggle_direction(self) -> None:
        self._direction = -self._direction
        self.state_changed.emit()
        self.update()

    def direction(self) -> int:
        return self._direction

    def toggle_headlight(self) -> None:
        self._headlight = not self._headlight
        self.state_changed.emit()
        self.update()

    def headlight_on(self) -> bool:
        return self._headlight

    def set_wagon_count(self, count: int) -> None:
        self._wagon_count = max(1, min(5, int(count)))
        self.state_changed.emit()
        self.update()

    def wagon_count(self) -> int:
        return self._wagon_count

    def trigger_horn(self) -> None:
        w, h = float(self.width()), float(self.height())
        rail_y = h * 0.77
        loco_x = self._loco_center_x(w)
        whistle_x = loco_x + (14.0 * self._direction)
        whistle_y = rail_y - 78.0
        for r0 in (8.0, 22.0, 36.0):
            self._waves.append(_HornWave(x=whistle_x, y=whistle_y, radius=r0, alpha=0.95))
        for _ in range(5):
            self._smoke.append(
                _SmokePuff(
                    x=loco_x + (34.0 * self._direction),
                    y=rail_y - 84.0,
                    vx=-self._direction * random.uniform(0.6, 1.9),
                    vy=-random.uniform(1.4, 2.4),
                    radius=random.uniform(5.0, 9.0),
                    alpha=0.85,
                )
            )
        self.update()

    def showEvent(self, event: Any) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._semaphore_rect.adjusted(-14, -14, 14, 14).contains(pos):
                self.set_running(not self._running)
            else:
                self.trigger_horn()
        super().mousePressEvent(event)

    def _loco_center_x(self, w: float) -> float:
        wagon_w = 104.0
        gap = 10.0
        loco_w = 128.0
        total_w = loco_w + self._wagon_count * (wagon_w + gap)
        start_x = (w - total_w) / 2.0
        if self._direction >= 0:
            return start_x + total_w - loco_w / 2.0
        return start_x + loco_w / 2.0

    def _tick(self) -> None:
        self._phase += 0.03
        desired = self._target_speed if self._running else 0.0
        self._speed += (desired - self._speed) * 0.065
        if abs(self._speed) < 0.15 and not self._running:
            self._speed = 0.0

        px_step = (self._speed / 18.0) * self._direction
        self._world_x += px_step
        self._wheel_angle += px_step * 0.085

        # Дым из трубы
        w, h = float(self.width()), float(self.height())
        rail_y = h * 0.77
        loco_x = self._loco_center_x(w)
        chimney_x = loco_x + 36.0 * self._direction
        chimney_y = rail_y - 84.0

        self._smoke_accum += 0.16 + abs(self._speed) * 0.008
        if self._smoke_accum >= 1.0:
            self._smoke_accum = 0.0
            self._smoke.append(
                _SmokePuff(
                    x=chimney_x + random.uniform(-2.0, 2.0),
                    y=chimney_y,
                    vx=-px_step * 0.55 + random.uniform(-0.35, 0.35),
                    vy=-random.uniform(0.7, 1.35),
                    radius=random.uniform(4.5, 7.5),
                    alpha=0.62 if self._speed > 2.0 else 0.38,
                )
            )

        next_smoke: list[_SmokePuff] = []
        for s in self._smoke:
            s.x += s.vx
            s.y += s.vy
            s.radius += 0.24
            s.alpha -= 0.012
            if s.alpha > 0.02:
                next_smoke.append(s)
        self._smoke = next_smoke[-48:]

        next_waves: list[_HornWave] = []
        for wv in self._waves:
            wv.radius += 2.6
            wv.alpha -= 0.03
            if wv.alpha > 0.02:
                next_waves.append(wv)
        self._waves = next_waves

        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 12.0, 12.0)
        painter.setClipPath(clip)

        w, h = rect.width(), rect.height()
        rail_y = rect.top() + h * 0.77

        # 1. Небо
        sky = QLinearGradient(0.0, rect.top(), 0.0, rail_y)
        sky.setColorAt(0.0, QColor(p["bg"]))
        sky.setColorAt(1.0, QColor(p["surface"]))
        painter.fillRect(rect, sky)

        # Звёзды и луна (в тёмной теме) или лёгкие облака (в светлой теме)
        if self._is_dark:
            for sx, sy, sr, sp in self._stars:
                twinkle = 0.45 + 0.55 * math.sin(self._phase * 1.4 + sp)
                star_x = (sx * w - self._world_x * 0.04) % w
                star_y = rect.top() + sy * h
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_qcolor(p["text"], int(155 * twinkle)))
                painter.drawEllipse(QPointF(star_x, star_y), sr, sr)

            # Полумесяц
            moon_pos = QPointF(rect.right() - 78.0, rect.top() + 56.0)
            painter.setBrush(_qcolor(p["text"], 210))
            painter.drawEllipse(moon_pos, 17.0, 17.0)
            painter.setBrush(QColor(p["bg"]))
            painter.drawEllipse(QPointF(moon_pos.x() + 6.5, moon_pos.y() - 3.5), 14.5, 14.5)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_qcolor(p["surface3"], 150))
            for i in range(4):
                cx = ((i * 290.0 - self._world_x * 0.08) % (w + 180.0)) - 90.0
                cy = rect.top() + 44.0 + (i % 2) * 26.0
                painter.drawRoundedRect(QRectF(cx, cy, 88.0, 20.0), 10.0, 10.0)
                painter.drawRoundedRect(QRectF(cx + 18.0, cy - 10.0, 48.0, 18.0), 9.0, 9.0)

        # 2. Дальние горы / холмы (параллакс)
        hill_path = QPainterPath()
        hill_path.moveTo(rect.left(), rail_y)
        step_x = 36.0
        x_cur = rect.left() - step_x
        while x_cur <= rect.right() + step_x:
            wx = x_cur + self._world_x * 0.16
            hy = rail_y - 46.0 - math.sin(wx * 0.0052) * 26.0 - math.cos(wx * 0.0115) * 14.0
            hill_path.lineTo(x_cur, hy)
            x_cur += step_x
        hill_path.lineTo(rect.right() + step_x, rail_y)
        hill_path.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["surface2"]))
        painter.drawPath(hill_path)

        # 3. Силуэты ёлок и опоры ЛЭП (средний параллакс)
        pole_spacing = 240.0
        pole_offset = -(self._world_x * 0.45) % pole_spacing
        painter.setPen(QPen(QColor(p["border"]), 1.6))
        px = rect.left() + pole_offset - pole_spacing
        prev_top: QPointF | None = None
        while px <= rect.right() + pole_spacing:
            top_y = rail_y - 98.0
            painter.drawLine(QPointF(px, rail_y), QPointF(px, top_y))
            painter.drawLine(QPointF(px - 10.0, top_y + 10.0), QPointF(px + 10.0, top_y + 10.0))
            curr_top = QPointF(px, top_y + 10.0)
            if prev_top is not None:
                wire = QPainterPath(prev_top)
                mid_x = (prev_top.x() + curr_top.x()) / 2.0
                wire.quadTo(QPointF(mid_x, top_y + 26.0), curr_top)
                painter.setPen(QPen(_qcolor(p["border"], 140), 1.0))
                painter.drawPath(wire)
                painter.setPen(QPen(QColor(p["border"]), 1.6))
            prev_top = curr_top
            px += pole_spacing

        # Табличка станции (проплывает вдоль пути)
        station_span = 520.0
        station_idx = int(math.floor(self._world_x * 0.72 / station_span)) % max(1, len(self._stations))
        st_x = rect.right() - ((self._world_x * 0.72) % station_span) + 120.0
        st_name = self._stations[station_idx]
        if rect.left() - 160.0 <= st_x <= rect.right() + 160.0:
            sign_w = max(116.0, len(st_name) * 7.6 + 22.0)
            sign_rect = QRectF(st_x - sign_w / 2.0, rail_y - 122.0, sign_w, 26.0)
            painter.setPen(QPen(QColor(p["border_strong"]), 1.3))
            painter.drawLine(QPointF(st_x, rail_y), QPointF(st_x, sign_rect.bottom()))
            painter.setBrush(QColor(p["surface"]))
            painter.drawRoundedRect(sign_rect, 6.0, 6.0)
            painter.setPen(QColor(p["text2"]))
            painter.setFont(QFont("Inter", 8, QFont.Weight.DemiBold))
            painter.drawText(sign_rect, Qt.AlignmentFlag.AlignCenter, st_name)

        # 4. Насыпь, шпалы и рельсы
        ground_rect = QRectF(rect.left(), rail_y, w, rect.bottom() - rail_y)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["surface"]))
        painter.drawRect(ground_rect)

        # Шпалы
        sleeper_step = 24.0
        s_off = -(self._world_x) % sleeper_step
        painter.setBrush(QColor(p["border_strong"]))
        sx = rect.left() + s_off - sleeper_step
        while sx <= rect.right() + sleeper_step:
            painter.drawRoundedRect(QRectF(sx, rail_y + 2.0, 10.0, 6.0), 1.5, 1.5)
            sx += sleeper_step

        # Двойной стальной рельс
        painter.setPen(QPen(QColor(p["muted"]), 2.6))
        painter.drawLine(QPointF(rect.left(), rail_y + 1.5), QPointF(rect.right(), rail_y + 1.5))
        painter.setPen(QPen(QColor(p["border"]), 1.2))
        painter.drawLine(QPointF(rect.left(), rail_y + 8.5), QPointF(rect.right(), rail_y + 8.5))

        # 5. Интерактивный семафор справа от путей
        sem_x = rect.right() - 56.0
        sem_head = QRectF(sem_x - 10.0, rail_y - 98.0, 20.0, 44.0)
        self._semaphore_rect = QRectF(sem_x - 14.0, rail_y - 104.0, 28.0, 104.0)
        painter.setPen(QPen(QColor(p["border_strong"]), 2.6))
        painter.drawLine(QPointF(sem_x, rail_y), QPointF(sem_x, sem_head.bottom()))
        painter.setPen(QPen(QColor(p["border_strong"]), 1.4))
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRoundedRect(sem_head, 7.0, 7.0)

        green_active = self._running and self._speed > 5.0
        yellow_active = (not self._running and self._speed > 2.0) or (self._running and self._target_speed <= 5.0)
        red_active = not self._running and self._speed <= 2.0

        lights = [
            (sem_head.top() + 10.0, p["low_fg"], red_active),
            (sem_head.top() + 22.0, p["mid_fg"], yellow_active),
            (sem_head.top() + 34.0, p["high_fg"], green_active),
        ]
        for ly, l_hex, is_on in lights:
            lc = QColor(l_hex) if is_on else QColor(p["surface3"])
            if is_on:
                glow = QRadialGradient(QPointF(sem_x, ly), 15.0)
                glow.setColorAt(0.0, _qcolor(l_hex, 145))
                glow.setColorAt(1.0, _qcolor(l_hex, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(sem_x, ly), 15.0, 15.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(lc)
            painter.drawEllipse(QPointF(sem_x, ly), 4.0, 4.0)

        # 6. Дым из трубы
        painter.setPen(Qt.PenStyle.NoPen)
        for puff in self._smoke:
            sc = _qcolor(p["text2"] if self._is_dark else p["muted"], int(round(170 * puff.alpha)))
            painter.setBrush(sc)
            painter.drawEllipse(QPointF(puff.x, puff.y), puff.radius, puff.radius)

        # 7. Поезд (локомотив + вагоны по четвертям)
        bounce = math.sin(self._world_x * 0.22) * (1.1 if self._speed > 1.0 else 0.0)
        wagon_w = 104.0
        wagon_h = 48.0
        loco_w = 128.0
        gap = 10.0
        total_w = loco_w + self._wagon_count * (wagon_w + gap)
        start_x = (w - total_w) / 2.0
        loco_cx = self._loco_center_x(w)

        # Конус фары локомотива (рисуем до локомотива, чтобы луч ложился естественно)
        if self._headlight:
            lamp_x = loco_cx + (loco_w / 2.0) * self._direction
            lamp_y = rail_y - 34.0 + bounce
            beam_dx = 230.0 * self._direction
            cone = QPolygonF(
                [
                    QPointF(lamp_x, lamp_y - 4.0),
                    QPointF(lamp_x + beam_dx, lamp_y - 46.0),
                    QPointF(lamp_x + beam_dx, rail_y + 10.0),
                    QPointF(lamp_x, lamp_y + 6.0),
                ]
            )
            beam_g = QLinearGradient(lamp_x, lamp_y, lamp_x + beam_dx, lamp_y)
            beam_g.setColorAt(0.0, _qcolor(p["mid_fg"], 140 if self._is_dark else 95))
            beam_g.setColorAt(0.55, _qcolor(p["mid_fg"], 42))
            beam_g.setColorAt(1.0, _qcolor(p["mid_fg"], 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(beam_g)
            painter.drawPolygon(cone)

        # Вагоны
        for i in range(self._wagon_count):
            if self._direction >= 0:
                wx = start_x + (self._wagon_count - 1 - i) * (wagon_w + gap)
            else:
                wx = start_x + loco_w + gap + i * (wagon_w + gap)
            label, avg = self._quarter_cards[i % len(self._quarter_cards)]
            self._draw_wagon(painter, wx, rail_y + bounce, wagon_w, wagon_h, label, avg)

            # Сцепка к следующему элементу
            coupler_x = (wx + wagon_w) if self._direction >= 0 else (wx - gap)
            painter.setPen(QPen(QColor(p["border_strong"]), 3.0))
            painter.drawLine(QPointF(coupler_x, rail_y - 18.0 + bounce), QPointF(coupler_x + gap, rail_y - 18.0 + bounce))

        # Локомотив
        self._draw_locomotive(painter, loco_cx, rail_y + bounce, loco_w)

        # Звуковые волны гудка
        for wv in self._waves:
            painter.setPen(QPen(_qcolor(p["good_fg"], int(220 * wv.alpha)), 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(
                QRectF(wv.x - wv.radius, wv.y - wv.radius, wv.radius * 2.0, wv.radius * 2.0),
                30 * 16,
                120 * 16,
            )

        # 8. Компактный HUD поверх сцены
        self._draw_hud(painter, rect, st_name)

        # Рамка сцены
        painter.setClipping(False)
        painter.setPen(QPen(QColor(p["border"]), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 12.0, 12.0)
        painter.end()

    def _draw_wheel(self, painter: QPainter, cx: float, cy: float, r: float) -> None:
        p = self._palette
        painter.setPen(QPen(QColor(p["border_strong"]), 2.2))
        painter.setBrush(QColor(p["bg"]))
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # Спицы
        painter.setPen(QPen(QColor(p["muted"]), 1.2))
        for k in range(4):
            a = self._wheel_angle + k * (math.pi / 4.0)
            painter.drawLine(
                QPointF(cx - math.cos(a) * (r - 2.0), cy - math.sin(a) * (r - 2.0)),
                QPointF(cx + math.cos(a) * (r - 2.0), cy + math.sin(a) * (r - 2.0)),
            )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["text2"]))
        painter.drawEllipse(QPointF(cx, cy), 2.3, 2.3)

    def _draw_wagon(
        self,
        painter: QPainter,
        x: float,
        rail_y: float,
        w: float,
        h: float,
        label: str,
        avg: float | None,
    ) -> None:
        p = self._palette
        bg_hex, fg_hex = _tone_for_score(avg, p)
        accent = QColor(fg_hex)
        body_y = rail_y - h - 14.0

        # Колёсные тележки
        for wx in (x + 22.0, x + w - 22.0):
            self._draw_wheel(painter, wx, rail_y - 9.0, 8.5)

        # Корпус вагона
        body = QRectF(x, body_y, w, h)
        painter.setPen(QPen(QColor(p["border_strong"]), 1.5))
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRoundedRect(body, 8.0, 8.0)

        # Цветная полоса четверти
        stripe = QRectF(x + 4.0, body_y + 27.0, w - 8.0, 2.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_qcolor(fg_hex, 210))
        painter.drawRoundedRect(stripe, 1.2, 1.2)

        # Светящиеся окна вагона
        win_w = 20.0
        win_h = 14.0
        for i in range(3):
            wx_i = x + 12.0 + i * 30.0
            win_rect = QRectF(wx_i, body_y + 8.0, win_w, win_h)
            painter.setPen(QPen(QColor(p["border"]), 1.0))
            painter.setBrush(_qcolor(bg_hex, 230) if self._is_dark else _qcolor(fg_hex, 55))
            painter.drawRoundedRect(win_rect, 3.5, 3.5)
            # Блик на стекле
            painter.setPen(QPen(_qcolor(fg_hex, 130), 1.0))
            painter.drawLine(QPointF(wx_i + 3.0, body_y + 11.0), QPointF(wx_i + 8.0, body_y + 11.0))

        # Подпись четверти и среднего балла на борту
        painter.setPen(accent)
        painter.setFont(QFont("Inter", 7, QFont.Weight.Bold))
        txt = f"{label} · {avg:.2f}" if avg is not None else label
        painter.drawText(QRectF(x + 4.0, body_y + 32.0, w - 8.0, 14.0), Qt.AlignmentFlag.AlignCenter, txt)

    def _draw_locomotive(self, painter: QPainter, cx: float, rail_y: float, loco_w: float) -> None:
        p = self._palette
        painter.save()
        painter.translate(cx, rail_y)
        if self._direction < 0:
            painter.scale(-1.0, 1.0)

        # Рама шасси
        painter.setPen(QPen(QColor(p["border_strong"]), 1.4))
        painter.setBrush(QColor(p["surface3"]))
        painter.drawRoundedRect(QRectF(-loco_w / 2.0, -22.0, loco_w, 9.0), 3.0, 3.0)

        # Отбойник (метельник) спереди
        catcher = QPolygonF([QPointF(loco_w / 2.0 - 4.0, -20.0), QPointF(loco_w / 2.0 + 13.0, -6.0), QPointF(loco_w / 2.0 - 4.0, -6.0)])
        painter.setBrush(QColor(p["surface2"]))
        painter.drawPolygon(catcher)

        # Котёл / носовая часть
        boiler = QRectF(-18.0, -58.0, loco_w / 2.0 + 16.0, 38.0)
        painter.setPen(QPen(QColor(p["border_strong"]), 1.6))
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRoundedRect(boiler, 9.0, 9.0)

        # Акцентная белая/светлая полоса на корпусе
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_qcolor(p["text"], 170))
        painter.drawRoundedRect(QRectF(-14.0, -34.0, loco_w / 2.0 + 8.0, 3.2), 1.5, 1.5)

        # Труба
        chimney = QPolygonF([QPointF(30.0, -58.0), QPointF(26.0, -78.0), QPointF(44.0, -78.0), QPointF(40.0, -58.0)])
        painter.setPen(QPen(QColor(p["border_strong"]), 1.4))
        painter.setBrush(QColor(p["surface3"]))
        painter.drawPolygon(chimney)

        # Свисток / купол
        painter.drawRoundedRect(QRectF(8.0, -67.0, 12.0, 10.0), 4.0, 4.0)

        # Кабина машиниста
        cab = QRectF(-loco_w / 2.0 + 2.0, -74.0, 48.0, 54.0)
        painter.setPen(QPen(QColor(p["border_strong"]), 1.6))
        painter.setBrush(QColor(p["surface2"]))
        painter.drawRoundedRect(cab, 7.0, 7.0)

        # Крыша кабины
        painter.setBrush(QColor(p["surface3"]))
        painter.drawRoundedRect(QRectF(-loco_w / 2.0 - 2.0, -78.0, 56.0, 7.0), 3.5, 3.5)

        # Окно кабины (тёплое свечение)
        cab_win = QRectF(-loco_w / 2.0 + 10.0, -64.0, 30.0, 20.0)
        painter.setPen(QPen(QColor(p["border"]), 1.0))
        painter.setBrush(_qcolor(p["mid_fg"], 195 if self._is_dark else 110))
        painter.drawRoundedRect(cab_win, 4.0, 4.0)

        # Фара спереди
        lamp_rect = QRectF(loco_w / 2.0 - 5.0, -40.0, 7.0, 12.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["mid_fg"]) if self._headlight else QColor(p["muted"]))
        painter.drawRoundedRect(lamp_rect, 3.0, 3.0)

        # Колёса локомотива (2 больших + 1 малое переднее)
        self._draw_wheel(painter, -36.0, -11.5, 11.5)
        self._draw_wheel(painter, 4.0, -11.5, 11.5)
        self._draw_wheel(painter, 42.0, -8.5, 8.5)

        # Шатун / дышло, соединяющее ведущие колёса
        rod_dx = math.cos(self._wheel_angle) * 6.0
        rod_dy = math.sin(self._wheel_angle) * 6.0
        painter.setPen(QPen(QColor(p["text2"]), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(-36.0 + rod_dx, -11.5 + rod_dy), QPointF(4.0 + rod_dx, -11.5 + rod_dy))

        painter.restore()

    def _draw_hud(self, painter: QPainter, rect: QRectF, station_name: str) -> None:
        p = self._palette
        dir_arrow = "→" if self._direction >= 0 else "←"
        status_dot = p["high_fg"] if self._running else p["low_fg"]
        pill = QRectF(rect.left() + 14.0, rect.top() + 14.0, 235.0, 30.0)
        painter.setPen(QPen(QColor(p["border"]), 1.0))
        painter.setBrush(_qcolor(p["surface"], 220))
        painter.drawRoundedRect(pill, 9.0, 9.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(status_dot))
        painter.drawEllipse(QPointF(pill.left() + 14.0, pill.center().y()), 4.0, 4.0)

        painter.setPen(QColor(p["text"]))
        painter.setFont(QFont("Inter", 9, QFont.Weight.DemiBold))
        hud_txt = f"{int(round(self._speed))} км/ч  {dir_arrow}  ·  {station_name}"
        painter.drawText(pill.adjusted(24.0, 0.0, -8.0, 0.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, hud_txt)


class RailwayPage(QWidget):
    """Вкладка «Железная дорога» в едином стиле Obsidian Minimalist."""

    def __init__(self, palette: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Сцена
        scene_frame = QFrame(objectName="detailSheet")
        sf_lay = QVBoxLayout(scene_frame)
        sf_lay.setContentsMargins(10, 10, 10, 10)
        self.canvas = RailwayCanvasWidget(palette)
        self.canvas.state_changed.connect(self._sync_buttons)
        sf_lay.addWidget(self.canvas, 1)
        lay.addWidget(scene_frame, 1)

        # Панель управления поездом
        ctrl = QFrame(objectName="detailSubCard")
        c_lay = QVBoxLayout(ctrl)
        c_lay.setContentsMargins(16, 12, 16, 12)
        c_lay.setSpacing(10)

        row1 = QHBoxLayout()
        row1.setSpacing(8)

        self.play_btn = QPushButton("⏸  Стоп", objectName="primaryBtn")
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.clicked.connect(self._toggle_play)
        row1.addWidget(self.play_btn)

        self.dir_btn = QPushButton("⇄  Вперёд →")
        self.dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dir_btn.clicked.connect(self.canvas.toggle_direction)
        row1.addWidget(self.dir_btn)

        self.lamp_btn = QPushButton("☀  Фара: ВКЛ")
        self.lamp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lamp_btn.clicked.connect(self.canvas.toggle_headlight)
        row1.addWidget(self.lamp_btn)

        self.horn_btn = QPushButton("♪  Гудок")
        self.horn_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.horn_btn.clicked.connect(self.canvas.trigger_horn)
        row1.addWidget(self.horn_btn)

        row1.addStretch(1)

        row1.addWidget(QLabel("Вагоны:", objectName="muted"))
        self.wagon_minus = QPushButton("−", objectName="iconBtn")
        self.wagon_minus.setFixedSize(30, 30)
        self.wagon_minus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wagon_minus.clicked.connect(lambda: self.canvas.set_wagon_count(self.canvas.wagon_count() - 1))
        self.wagon_lbl = QLabel("4")
        self.wagon_lbl.setFixedWidth(22)
        self.wagon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wagon_lbl.setStyleSheet("font-weight: 700;")
        self.wagon_plus = QPushButton("+", objectName="iconBtn")
        self.wagon_plus.setFixedSize(30, 30)
        self.wagon_plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wagon_plus.clicked.connect(lambda: self.canvas.set_wagon_count(self.canvas.wagon_count() + 1))
        row1.addWidget(self.wagon_minus)
        row1.addWidget(self.wagon_lbl)
        row1.addWidget(self.wagon_plus)
        c_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(12)
        row2.addWidget(QLabel("СКОРОСТЬ", objectName="sectionLbl"))
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(0, 140)
        self.speed_slider.setValue(64)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        row2.addWidget(self.speed_slider, 1)
        self.speed_lbl = QLabel("64 км/ч", objectName="muted")
        self.speed_lbl.setFixedWidth(64)
        self.speed_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row2.addWidget(self.speed_lbl)
        c_lay.addLayout(row2)

        tip = QLabel(
            "Клик по семафору останавливает или запускает поезд · Клик по небу подаёт гудок · Вагоны показывают средний балл по четвертям",
            objectName="muted",
        )
        tip.setStyleSheet("font-size: 11.5px;")
        c_lay.addWidget(tip)

        lay.addWidget(ctrl)
        self._sync_buttons()

    def set_theme(self, palette: dict[str, str], *, is_dark: bool) -> None:
        self._palette = palette
        self.canvas.set_theme(palette, is_dark=is_dark)

    def set_report(self, report: DiaryReport | None) -> None:
        self.canvas.set_report(report)

    def _toggle_play(self) -> None:
        self.canvas.set_running(not self.canvas.is_running())

    def _on_speed_changed(self, value: int) -> None:
        self.speed_lbl.setText(f"{value} км/ч")
        self.canvas.set_target_speed(float(value))

    def _sync_buttons(self) -> None:
        self.play_btn.setText("⏸  Стоп" if self.canvas.is_running() else "▶  Поехали")
        self.dir_btn.setText("⇄  Вперёд →" if self.canvas.direction() >= 0 else "⇄  ← Назад")
        self.lamp_btn.setText("☀  Фара: ВКЛ" if self.canvas.headlight_on() else "☀  Фара: ВЫКЛ")
        self.wagon_lbl.setText(str(self.canvas.wagon_count()))
