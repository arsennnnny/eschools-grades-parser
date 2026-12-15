"""Экспорт отчёта об оценках в терминал (Rich), Excel (.xlsx), HTML, CSV и JSON."""

from __future__ import annotations

import csv
import html as html_lib
import json
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import (
    EXTRA_PERIOD_LABELS,
    QUARTER_KEYS,
    QUARTER_LABELS,
    QUARTER_SHORT,
    DiaryReport,
    parse_single_numeric,
)


def _grade_palette(val: float | None) -> tuple[str, str]:
    """Возвращает (bg_hex, fg_hex) без '#' для 10-балльной шкалы РБ."""
    if val is None:
        return "F8FAFC", "64748B"
    if val >= 8.5:
        return "DCFCE7", "166534"  # 9–10
    if val >= 6.5:
        return "DBEAFE", "1E40AF"  # 7–8
    if val >= 4.5:
        return "FEF3C7", "92400E"  # 5–6
    return "FEE2E2", "991B1B"  # 0–4


def _rich_grade_style(val: float | None) -> str:
    if val is None:
        return "dim"
    if val >= 8.5:
        return "bold bright_green"
    if val >= 6.5:
        return "bold cyan"
    if val >= 4.5:
        return "bold yellow"
    return "bold red"


def print_terminal_report(report: DiaryReport, console: Console | None = None) -> None:
    """Печатает наглядную цветную таблицу оценок по предметам и четвертям в терминал."""
    con = console or Console()

    header_parts = [f"[bold]{report.student_name}[/bold]"]
    if report.class_label:
        header_parts.append(f"Класс: [cyan]{report.class_label}[/cyan]")
    if report.school_name:
        header_parts.append(report.school_name)
    header_parts.append(f"Учебный год: {report.school_year}")
    if report.is_demo:
        header_parts.append("[bold magenta]ДЕМО-РЕЖИМ[/bold magenta]")

    stats_parts = []
    if report.overall_current_average is not None:
        st = _rich_grade_style(report.overall_current_average)
        stats_parts.append(f"Общий ср. балл: [{st}]{report.overall_current_average:.2f}[/{st}]")
    stats_parts.append(f"Всего оценок: [bold]{report.total_marks_count}[/bold]")
    stats_parts.append(f"Пропусков (н): [bold]{report.total_absent_count}[/bold]")
    stats_parts.append(f"Обновлено: {report.generated_at}")

    con.print(
        Panel(
            "  •  ".join(header_parts) + "\n" + "  •  ".join(stats_parts),
            title="[bold]Электронный дневник (diary.e-schools.by)[/bold]",
            border_style="blue",
            expand=False,
        )
    )

    extra_periods = report.present_extra_periods
    table = Table(
        box=box.ROUNDED,
        show_footer=True,
        header_style="bold white on dark_blue",
        footer_style="bold",
        row_styles=["", "on grey7"],
        padding=(0, 1),
    )
    table.add_column("Предмет", style="bold", footer="Итого", min_width=16, no_wrap=False)

    for idx, qk in enumerate(QUARTER_KEYS):
        q_avg = report.quarter_overall_current_average(qk)
        q_off = report.quarter_overall_official_average(qk)
        footer_txt = "—"
        if q_off is not None and q_avg is not None:
            footer_txt = f"{q_off:.2f} ({q_avg:.2f})"
        elif q_off is not None:
            footer_txt = f"{q_off:.2f}"
        elif q_avg is not None:
            footer_txt = f"{q_avg:.2f}"
        title = QUARTER_SHORT[qk] + (" ★" if idx == report.active_quarter_index else "")
        table.add_column(title, justify="center", footer=footer_txt, min_width=7)

    for ep in extra_periods:
        table.add_column(EXTRA_PERIOD_LABELS.get(ep, ep), justify="center", footer="—", min_width=6)

    overall_footer = f"{report.overall_current_average:.2f}" if report.overall_current_average is not None else "—"
    table.add_column("Ср.", justify="center", footer=overall_footer, min_width=5)
    table.add_column("Отм", justify="right", footer=str(report.total_marks_count), min_width=3)
    table.add_column("Н", justify="right", footer=str(report.total_absent_count), min_width=2)

    for subj in report.subjects:
        row_cells: list[Any] = [subj.name]
        for qk in QUARTER_KEYS:
            qs = subj.quarters[qk]
            cell = Text()
            if qs.official_mark:
                om_num = parse_single_numeric(qs.official_mark)
                cell.append(qs.official_mark, style=_rich_grade_style(om_num))
                if qs.average is not None:
                    cell.append(f" ({qs.average:.2f})", style="dim")
            elif qs.average is not None:
                cell.append(f"{qs.average:.2f}", style=_rich_grade_style(qs.average))
                cell.append(f" [{qs.count}]", style="dim")
            else:
                cell.append("—", style="dim")
            row_cells.append(cell)

        for ep in extra_periods:
            val = subj.extra_finals.get(ep, "")
            if val:
                num = parse_single_numeric(val)
                row_cells.append(Text(val, style=_rich_grade_style(num)))
            else:
                row_cells.append(Text("—", style="dim"))

        y_avg = subj.year_current_average
        row_cells.append(
            Text(f"{y_avg:.2f}", style=_rich_grade_style(y_avg)) if y_avg is not None else Text("—", style="dim")
        )
        row_cells.append(str(subj.total_marks_count) if subj.total_marks_count else "—")
        row_cells.append(
            Text(str(subj.total_absent_count), style="red") if subj.total_absent_count else Text("—", style="dim")
        )
        table.add_row(*row_cells)

    con.print(table)
    con.print("[dim]Формат ячеек четвертей: Итоговая (Ср. балл) либо Ср. балл [кол-во оценок]. ★ — текущая четверть.[/dim]")
    if report.failed_weeks_count:
        con.print(
            f"[yellow]Внимание: не удалось загрузить {report.failed_weeks_count} нед. "
            "(возможна временная ошибка сервера).[/yellow]"
        )


def build_xlsx_bytes(report: DiaryReport) -> bytes:
    """Создаёт стилизованную книгу Excel (.xlsx) с 3 листами и возвращает байты."""
    wb = Workbook()

    thin_side = Side(style="thin", color="CBD5E1")
    med_navy = Side(style="medium", color="1E3A8A")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_total = Border(left=thin_side, right=thin_side, top=med_navy, bottom=med_navy)

    fill_title = PatternFill("solid", fgColor="0F172A")
    fill_header = PatternFill("solid", fgColor="1E3A8A")
    fill_subheader = PatternFill("solid", fgColor="334155")
    fill_zebra = PatternFill("solid", fgColor="F8FAFC")
    fill_total = PatternFill("solid", fgColor="E2E8F0")

    font_title = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="475569")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_subject = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_regular = Font(name="Calibri", size=10, color="1E293B")
    font_total = Font(name="Calibri", size=10, bold=True, color="0F172A")

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    # =========================================================================
    # Лист 1: Сводка по четвертям
    # =========================================================================
    ws1 = wb.active
    ws1.title = "Сводка по четвертям"
    ws1.views.sheetView[0].showGridLines = True

    extra_periods = report.present_extra_periods
    has_year_col = "YEAR" in extra_periods
    display_extras = list(extra_periods)
    if not has_year_col:
        display_extras.append("YEAR")

    total_cols = 1 + 8 + len(display_extras) + 3

    ws1.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    title_cell = ws1.cell(1, 1, f"Табель успеваемости — {report.student_name}" + (f" ({report.class_label})" if report.class_label else ""))
    title_cell.font = font_title
    title_cell.fill = fill_title
    title_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[1].height = 28

    ws1.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    sub_parts = [p for p in [report.school_name, f"Учебный год: {report.school_year}", f"Сформировано: {report.generated_at}"] if p]
    if report.is_demo:
        sub_parts.append("ДЕМО-ДАННЫЕ")
    sub_cell = ws1.cell(2, 1, "  |  ".join(sub_parts))
    sub_cell.font = font_subtitle
    sub_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[2].height = 20

    ws1.merge_cells("A3:A4")
    c_subj = ws1.cell(3, 1, "Предмет")
    c_subj.font = font_header
    c_subj.fill = fill_header
    c_subj.alignment = align_center

    col = 2
    quarter_cols: dict[str, tuple[int, int]] = {}
    for qk in QUARTER_KEYS:
        ws1.merge_cells(start_row=3, start_column=col, end_row=3, end_column=col + 1)
        qh = ws1.cell(3, col, QUARTER_LABELS[qk])
        qh.font = font_header
        qh.fill = fill_header
        qh.alignment = align_center

        sub_avg = ws1.cell(4, col, "Ср. балл")
        sub_fin = ws1.cell(4, col + 1, "Итог")
        for sc in (sub_avg, sub_fin):
            sc.font = font_header
            sc.fill = fill_subheader
            sc.alignment = align_center
        quarter_cols[qk] = (col, col + 1)
        col += 2

    extra_cols: dict[str, int] = {}
    for ep in display_extras:
        ws1.merge_cells(start_row=3, start_column=col, end_row=4, end_column=col)
        eh = ws1.cell(3, col, EXTRA_PERIOD_LABELS.get(ep, ep))
        eh.font = font_header
        eh.fill = fill_header
        eh.alignment = align_center
        extra_cols[ep] = col
        col += 1

    col_year_avg = col
    col_cnt = col + 1
    col_abs = col + 2
    for c_idx, label in [(col_year_avg, "Ср. за год"), (col_cnt, "Оценок"), (col_abs, "Проп. (н)")]:
        ws1.merge_cells(start_row=3, start_column=c_idx, end_row=4, end_column=c_idx)
        h = ws1.cell(3, c_idx, label)
        h.font = font_header
        h.fill = fill_header
        h.alignment = align_center

    for r in (3, 4):
        ws1.row_dimensions[r].height = 22
        for c_idx in range(1, total_cols + 1):
            ws1.cell(r, c_idx).border = border_cell

    start_data_row = 5
    for idx, subj in enumerate(report.subjects):
        r = start_data_row + idx
        ws1.row_dimensions[r].height = 21
        is_alt = idx % 2 == 1

        c_name = ws1.cell(r, 1, subj.name)
        c_name.font = font_subject
        c_name.alignment = align_left
        c_name.border = border_cell
        if is_alt:
            c_name.fill = fill_zebra

        for qk in QUARTER_KEYS:
            c_avg_i, c_fin_i = quarter_cols[qk]
            qs = subj.quarters[qk]

            cell_avg = ws1.cell(r, c_avg_i)
            cell_avg.alignment = align_center
            cell_avg.border = border_cell
            if qs.average is not None:
                cell_avg.value = round(qs.average, 2)
                cell_avg.number_format = "0.00"
                bg, fg = _grade_palette(qs.average)
                cell_avg.fill = PatternFill("solid", fgColor=bg)
                cell_avg.font = Font(name="Calibri", size=10, color=fg)
            else:
                cell_avg.value = "—"
                cell_avg.font = Font(name="Calibri", size=10, color="94A3B8")
                if is_alt:
                    cell_avg.fill = fill_zebra

            cell_fin = ws1.cell(r, c_fin_i)
            cell_fin.alignment = align_center
            cell_fin.border = border_cell
            if qs.official_mark:
                num = parse_single_numeric(qs.official_mark)
                cell_fin.value = int(num) if (num is not None and num.is_integer()) else (num if num is not None else qs.official_mark)
                bg, fg = _grade_palette(num)
                cell_fin.fill = PatternFill("solid", fgColor=bg)
                cell_fin.font = Font(name="Calibri", size=10, bold=True, color=fg)
            else:
                cell_fin.value = "—"
                cell_fin.font = Font(name="Calibri", size=10, color="94A3B8")
                if is_alt:
                    cell_fin.fill = fill_zebra

        for ep, c_ep in extra_cols.items():
            cell_ep = ws1.cell(r, c_ep)
            cell_ep.alignment = align_center
            cell_ep.border = border_cell
            raw_ep = subj.extra_finals.get(ep, "")
            if raw_ep:
                num = parse_single_numeric(raw_ep)
                cell_ep.value = int(num) if (num is not None and num.is_integer()) else (num if num is not None else raw_ep)
                bg, fg = _grade_palette(num)
                cell_ep.fill = PatternFill("solid", fgColor=bg)
                cell_ep.font = Font(name="Calibri", size=10, bold=True, color=fg)
            else:
                cell_ep.value = "—"
                cell_ep.font = Font(name="Calibri", size=10, color="94A3B8")
                if is_alt:
                    cell_ep.fill = fill_zebra

        c_ya = ws1.cell(r, col_year_avg)
        c_ya.alignment = align_center
        c_ya.border = border_cell
        if subj.year_current_average is not None:
            c_ya.value = round(subj.year_current_average, 2)
            c_ya.number_format = "0.00"
            bg, fg = _grade_palette(subj.year_current_average)
            c_ya.fill = PatternFill("solid", fgColor=bg)
            c_ya.font = Font(name="Calibri", size=10, bold=True, color=fg)
        else:
            c_ya.value = "—"
            c_ya.font = Font(name="Calibri", size=10, color="94A3B8")

        c_cnt = ws1.cell(r, col_cnt, subj.total_marks_count)
        c_cnt.alignment = align_center
        c_cnt.border = border_cell
        c_cnt.font = font_regular
        if is_alt:
            c_cnt.fill = fill_zebra

        c_abs = ws1.cell(r, col_abs, subj.total_absent_count)
        c_abs.alignment = align_center
        c_abs.border = border_cell
        c_abs.font = Font(name="Calibri", size=10, bold=subj.total_absent_count > 0, color="DC2626" if subj.total_absent_count > 0 else "64748B")
        if is_alt:
            c_abs.fill = fill_zebra

    end_data_row = start_data_row + max(len(report.subjects) - 1, 0)
    total_row = start_data_row + len(report.subjects)
    ws1.row_dimensions[total_row].height = 24
    c_tot_lbl = ws1.cell(total_row, 1, "Средний балл / Всего")
    c_tot_lbl.font = font_total
    c_tot_lbl.fill = fill_total
    c_tot_lbl.alignment = align_left
    c_tot_lbl.border = border_total

    for c_idx in range(2, total_cols + 1):
        cell = ws1.cell(total_row, c_idx)
        cell.font = font_total
        cell.fill = fill_total
        cell.alignment = align_center
        cell.border = border_total
        col_let = get_column_letter(c_idx)
        if report.subjects:
            if c_idx in (col_cnt, col_abs):
                cell.value = f"=SUM({col_let}{start_data_row}:{col_let}{end_data_row})"
                cell.number_format = "0"
            else:
                cell.value = f'=IFERROR(AVERAGE({col_let}{start_data_row}:{col_let}{end_data_row}), "—")'
                cell.number_format = "0.00"
        else:
            cell.value = "—"

    ws1.freeze_panes = "B5"
    ws1.auto_filter.ref = f"A4:{get_column_letter(total_cols)}{end_data_row}"
    ws1.column_dimensions["A"].width = max(28, min(42, max((len(s.name) for s in report.subjects), default=24) + 4))
    for c_idx in range(2, total_cols + 1):
        ws1.column_dimensions[get_column_letter(c_idx)].width = 11

    # =========================================================================
    # Лист 2: Текущие оценки по четвертям
    # =========================================================================
    ws2 = wb.create_sheet("Текущие оценки")
    ws2_headers = [
        "Предмет",
        "I четверть (все оценки)",
        "II четверть (все оценки)",
        "III четверть (все оценки)",
        "IV четверть (все оценки)",
        "Ср. за год",
        "Оценок",
        "Пропуски (н)",
    ]
    ws2.row_dimensions[1].height = 24
    for c_idx, title in enumerate(ws2_headers, 1):
        hc = ws2.cell(1, c_idx, title)
        hc.font = font_header
        hc.fill = fill_header
        hc.alignment = align_center
        hc.border = border_cell

    for idx, subj in enumerate(report.subjects):
        r = idx + 2
        is_alt = idx % 2 == 1
        ws2.row_dimensions[r].height = 24
        row_vals = [
            subj.name,
            subj.quarters["FIRST_QUARTER"].marks_display or "—",
            subj.quarters["SECOND_QUARTER"].marks_display or "—",
            subj.quarters["THIRD_QUARTER"].marks_display or "—",
            subj.quarters["FOURTH_QUARTER"].marks_display or "—",
            round(subj.year_current_average, 2) if subj.year_current_average is not None else "—",
            subj.total_marks_count,
            subj.total_absent_count,
        ]
        for c_idx, val in enumerate(row_vals, 1):
            c = ws2.cell(r, c_idx, val)
            c.border = border_cell
            c.font = font_subject if c_idx == 1 else font_regular
            c.alignment = align_left if c_idx <= 5 else align_center
            if c_idx == 6 and isinstance(val, float):
                c.number_format = "0.00"
                bg, fg = _grade_palette(val)
                c.fill = PatternFill("solid", fgColor=bg)
                c.font = Font(name="Calibri", size=10, bold=True, color=fg)
            elif is_alt:
                c.fill = fill_zebra

    ws2.freeze_panes = "B2"
    ws2.auto_filter.ref = f"A1:H{max(len(report.subjects) + 1, 2)}"
    ws2.column_dimensions["A"].width = 30
    for col_let in ("B", "C", "D", "E"):
        ws2.column_dimensions[col_let].width = 28
    ws2.column_dimensions["F"].width = 12
    ws2.column_dimensions["G"].width = 10
    ws2.column_dimensions["H"].width = 13

    # =========================================================================
    # Лист 3: Журнал по датам
    # =========================================================================
    ws3 = wb.create_sheet("Журнал по датам")
    ws3_headers = ["Дата", "Четверть", "Предмет", "Оценка", "Баллы", "Комментарий", "Тема урока"]
    ws3.row_dimensions[1].height = 24
    for c_idx, title in enumerate(ws3_headers, 1):
        hc = ws3.cell(1, c_idx, title)
        hc.font = font_header
        hc.fill = fill_header
        hc.alignment = align_center
        hc.border = border_cell

    for idx, entry in enumerate(report.all_entries):
        r = idx + 2
        is_alt = idx % 2 == 1
        q_lbl = QUARTER_LABELS.get(entry.quarter_key, "—")
        nums_str = ", ".join(str(int(v)) if v.is_integer() else str(v) for v in entry.numeric_values)
        vals = [
            entry.date_iso,
            q_lbl,
            entry.subject_name,
            entry.raw_mark,
            "пропуск" if entry.is_absent else nums_str,
            entry.comment,
            entry.topic,
        ]
        for c_idx, val in enumerate(vals, 1):
            c = ws3.cell(r, c_idx, val)
            c.border = border_cell
            c.font = font_regular
            c.alignment = align_center if c_idx in (1, 2, 4, 5) else align_left
            if c_idx == 4:
                if entry.is_absent:
                    c.fill = PatternFill("solid", fgColor="F1F5F9")
                    c.font = Font(name="Calibri", size=10, bold=True, color="64748B")
                elif entry.numeric_values:
                    avg_v = sum(entry.numeric_values) / len(entry.numeric_values)
                    bg, fg = _grade_palette(avg_v)
                    c.fill = PatternFill("solid", fgColor=bg)
                    c.font = Font(name="Calibri", size=10, bold=True, color=fg)
            elif is_alt:
                c.fill = fill_zebra

    ws3.freeze_panes = "A2"
    ws3.auto_filter.ref = f"A1:G{max(len(report.all_entries) + 1, 2)}"
    ws3.column_dimensions["A"].width = 13
    ws3.column_dimensions["B"].width = 14
    ws3.column_dimensions["C"].width = 28
    ws3.column_dimensions["D"].width = 11
    ws3.column_dimensions["E"].width = 12
    ws3.column_dimensions["F"].width = 26
    ws3.column_dimensions["G"].width = 40

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_xlsx(report: DiaryReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_xlsx_bytes(report))
    return path


def build_csv_text(report: DiaryReport) -> str:
    """Строит CSV-таблицу (UTF-8) с предметами и четвертями."""
    from io import StringIO

    buf = StringIO()
    writer = csv.writer(buf)
    extra_periods = report.present_extra_periods
    headers = ["Предмет"]
    for qk in QUARTER_KEYS:
        q = QUARTER_SHORT[qk]
        headers.extend([f"{q} оценки", f"{q} ср.", f"{q} итог"])
    for ep in extra_periods:
        headers.append(EXTRA_PERIOD_LABELS.get(ep, ep))
    headers.extend(["Ср. за год", "Всего оценок", "Пропуски (н)"])
    writer.writerow(headers)

    for s in report.subjects:
        row: list[Any] = [s.name]
        for qk in QUARTER_KEYS:
            qs = s.quarters[qk]
            row.append(qs.marks_display)
            row.append(f"{qs.average:.2f}" if qs.average is not None else "")
            row.append(qs.official_mark)
        for ep in extra_periods:
            row.append(s.extra_finals.get(ep, ""))
        row.append(f"{s.year_current_average:.2f}" if s.year_current_average is not None else "")
        row.append(s.total_marks_count)
        row.append(s.total_absent_count)
        writer.writerow(row)
    return buf.getvalue()


def export_csv(report: DiaryReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_csv_text(report), encoding="utf-8-sig", newline="")
    return path


def export_json(report: DiaryReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def build_html_report(report: DiaryReport) -> str:
    """Генерирует автономный интерактивный HTML-отчёт с таблицей предметов и четвертей."""
    safe_json = json.dumps(report.to_dict(), ensure_ascii=False).replace("</", "<\\/")
    page_title = html_lib.escape(f"Оценки — {report.student_name} ({report.school_year})")

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{page_title}</title>
<style>
  :root {{
    --bg: #f4f6fb;
    --surface: #ffffff;
    --surface-2: #f8fafc;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --accent: #2563eb;
    --accent-soft: #dbeafe;
    --g-high-bg: #dcfce7; --g-high-fg: #166534;
    --g-good-bg: #dbeafe; --g-good-fg: #1e40af;
    --g-mid-bg:  #fef3c7; --g-mid-fg:  #92400e;
    --g-low-bg:  #fee2e2; --g-low-fg:  #991b1b;
    --g-abs-bg:  #f1f5f9; --g-abs-fg:  #475569;
    --shadow: 0 1px 3px rgba(15,23,42,.06), 0 8px 24px rgba(15,23,42,.04);
  }}
  [data-theme="dark"] {{
    --bg: #000000;
    --surface: #0a0a0c;
    --surface-2: #121215;
    --border: #202026;
    --text: #fafafa;
    --muted: #71717a;
    --accent: #fafafa;
    --accent-soft: #18181b;
    --g-high-bg: #072614; --g-high-fg: #4ade80;
    --g-good-bg: #0b1c36; --g-good-fg: #7dd3fc;
    --g-mid-bg:  #291a06; --g-mid-fg:  #fbbf24;
    --g-low-bg:  #2b0c0c; --g-low-fg:  #f87171;
    --g-abs-bg:  #151519; --g-abs-fg:  #71717a;
    --shadow: 0 1px 3px rgba(0,0,0,.6), 0 8px 24px rgba(0,0,0,.45);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }}
  .wrap {{ max-width: 1280px; margin: 0 auto; padding: 24px 18px 56px; }}
  .topbar {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 16px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    padding: 20px 24px; box-shadow: var(--shadow); margin-bottom: 18px;
  }}
  .title-block h1 {{ margin: 0 0 6px; font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }}
  .meta-line {{ color: var(--muted); font-size: 13.5px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
  .demo-pill {{ background: #9333ea; color: #fff; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }}
  .actions {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .btn {{
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    padding: 8px 13px; border-radius: 10px; font-size: 13px; font-weight: 600; cursor: pointer;
    transition: background .15s, border-color .15s;
  }}
  .btn:hover {{ border-color: var(--accent); }}
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px;
    margin-bottom: 18px;
  }}
  .kpi {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    padding: 15px 18px; box-shadow: var(--shadow);
  }}
  .kpi .lbl {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600; }}
  .kpi .val {{ font-size: 26px; font-weight: 800; margin-top: 4px; letter-spacing: -0.02em; }}
  .kpi .sub {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}

  .toolbar {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
    margin-bottom: 14px;
  }}
  .tabs {{ display: flex; gap: 6px; background: var(--surface); padding: 5px; border-radius: 12px; border: 1px solid var(--border); }}
  .tab {{
    border: 0; background: transparent; color: var(--muted); padding: 8px 14px; border-radius: 8px;
    font-size: 13.5px; font-weight: 600; cursor: pointer;
  }}
  .tab.active {{ background: var(--accent); color: var(--bg); }}
  .controls {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  input[type="search"], select {{
    background: var(--surface); color: var(--text); border: 1px solid var(--border);
    border-radius: 10px; padding: 8px 12px; font-size: 13.5px; outline: none;
  }}
  input[type="search"]:focus, select:focus {{ border-color: var(--accent); }}

  .card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
    box-shadow: var(--shadow); overflow: hidden;
  }}
  .table-scroll {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th, td {{ padding: 11px 12px; border-bottom: 1px solid var(--border); text-align: center; vertical-align: middle; }}
  th {{
    background: var(--surface-2); font-size: 12px; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.04em; color: var(--muted); position: sticky; top: 0; z-index: 2;
  }}
  th:first-child, td:first-child {{ text-align: left; position: sticky; left: 0; background: var(--surface); z-index: 1; }}
  th:first-child {{ background: var(--surface-2); z-index: 3; }}
  tbody tr.subj-row {{ cursor: pointer; transition: background .12s; }}
  tbody tr.subj-row:hover td {{ background: var(--surface-2); }}
  .subj-name {{ font-weight: 650; color: var(--text); }}
  .subj-teacher {{ font-size: 11.5px; color: var(--muted); margin-top: 2px; }}
  .q-cell {{ min-width: 112px; }}
  .q-main {{ display: flex; align-items: center; justify-content: center; gap: 6px; }}
  .badge {{
    display: inline-flex; align-items: center; justify-content: center; min-width: 28px; height: 26px;
    padding: 0 7px; border-radius: 8px; font-weight: 750; font-size: 13.5px;
  }}
  .avg-tag {{ font-size: 12.5px; font-weight: 650; padding: 2px 7px; border-radius: 6px; }}
  .t-high {{ background: var(--g-high-bg); color: var(--g-high-fg); }}
  .t-good {{ background: var(--g-good-bg); color: var(--g-good-fg); }}
  .t-mid  {{ background: var(--g-mid-bg);  color: var(--g-mid-fg); }}
  .t-low  {{ background: var(--g-low-bg);  color: var(--g-low-fg); }}
  .t-abs  {{ background: var(--g-abs-bg);  color: var(--g-abs-fg); }}
  .t-none {{ color: var(--muted); }}
  .mini-marks {{ margin-top: 4px; font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 145px; margin-left: auto; margin-right: auto; }}
  tfoot td {{ background: var(--surface-2) !important; font-weight: 750; border-top: 2px solid var(--border); }}

  .detail-row td {{ background: var(--surface-2) !important; text-align: left; padding: 14px 18px; }}
  .detail-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }}
  .detail-q {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }}
  .detail-q h4 {{ margin: 0 0 8px; font-size: 13px; display: flex; justify-content: space-between; align-items: center; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 7px;
    font-size: 12.5px; font-weight: 700;
  }}
  .pill small {{ font-weight: 500; opacity: .78; font-size: 11px; }}
  .hint {{ margin-top: 8px; font-size: 12px; color: var(--muted); }}

  .q-filter-bar {{ display: flex; gap: 6px; flex-wrap: wrap; padding: 14px 16px; border-bottom: 1px solid var(--border); background: var(--surface-2); }}
  .q-chip {{
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 6px 12px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer;
  }}
  .q-chip.active {{ background: var(--accent); color: var(--bg); border-color: var(--accent); }}
  .q-cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; padding: 16px; }}
  .scard {{ border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; background: var(--surface); }}
  .scard-top {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px; }}
  .scard-title {{ font-weight: 700; font-size: 15px; }}
  .scard-meta {{ display: flex; flex-wrap: wrap; gap: 10px; font-size: 12px; color: var(--muted); margin-bottom: 10px; }}
  .hidden {{ display: none !important; }}
  @media print {{
    .actions, .toolbar, .q-filter-bar {{ display: none !important; }}
    body {{ background: #fff; color: #000; }}
    .card, .topbar, .kpi {{ box-shadow: none; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div class="title-block">
      <h1 id="studentTitle"></h1>
      <div class="meta-line" id="metaLine"></div>
    </div>
    <div class="actions">
      <button class="btn" id="themeToggle" type="button">Тема</button>
      <button class="btn" onclick="window.print()" type="button">Печать / PDF</button>
    </div>
  </header>

  <section class="kpi-grid" id="kpiGrid"></section>

  <div class="toolbar">
    <div class="tabs" role="tablist">
      <button class="tab active" data-tab="matrix" type="button">Сводка по четвертям</button>
      <button class="tab" data-tab="quarter" type="button">Подробно по четверти</button>
      <button class="tab" data-tab="log" type="button">Журнал по датам</button>
    </div>
    <div class="controls">
      <input type="search" id="searchInput" placeholder="Поиск предмета…" />
      <select id="sortSelect">
        <option value="name">Сортировка: А → Я</option>
        <option value="avg_desc">Сортировка: ср. балл ↓</option>
        <option value="avg_asc">Сортировка: ср. балл ↑</option>
      </select>
    </div>
  </div>

  <main class="card">
    <section id="viewMatrix" class="table-scroll"></section>
    <section id="viewQuarter" class="hidden"></section>
    <section id="viewLog" class="hidden table-scroll"></section>
  </main>
</div>

<script>
const REPORT = {safe_json};
const Q_KEYS = ["FIRST_QUARTER", "SECOND_QUARTER", "THIRD_QUARTER", "FOURTH_QUARTER"];
const Q_SHORT = {{ FIRST_QUARTER: "I ч.", SECOND_QUARTER: "II ч.", THIRD_QUARTER: "III ч.", FOURTH_QUARTER: "IV ч." }};
const Q_FULL  = {{ FIRST_QUARTER: "I четверть", SECOND_QUARTER: "II четверть", THIRD_QUARTER: "III четверть", FOURTH_QUARTER: "IV четверть" }};
const EXTRA_LABELS = {{ FIRST_HALF: "I полуг.", SECOND_HALF: "II полуг.", YEAR: "Год", EXAM: "Экзамен", FINAL: "Итог" }};

const state = {{
  tab: "matrix",
  query: "",
  sort: "name",
  expanded: new Set(),
  selectedQ: Q_KEYS[REPORT.meta.active_quarter_index] || "FIRST_QUARTER",
}};

function esc(s) {{
  return String(s ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}})[c]);
}}
function parseNum(v) {{
  if (v === null || v === undefined || v === "") return null;
  const n = Number(String(v).replace(",", "."));
  return Number.isFinite(n) && n >= 0 && n <= 10 ? n : null;
}}
function toneClass(v) {{
  if (v === null || v === undefined || Number.isNaN(v)) return "t-none";
  if (v >= 8.5) return "t-high";
  if (v >= 6.5) return "t-good";
  if (v >= 4.5) return "t-mid";
  return "t-low";
}}
function fmtAvg(v) {{ return v === null || v === undefined ? "—" : Number(v).toFixed(2); }}
function fmtDateShort(iso) {{
  if (!iso || iso.length < 10) return iso || "";
  return iso.slice(8, 10) + "." + iso.slice(5, 7);
}}

function applyTheme(t) {{
  document.documentElement.setAttribute("data-theme", t);
  try {{ localStorage.setItem("eschools-report-theme", t); }} catch (e) {{}}
}}
(function initTheme() {{
  let saved = "";
  try {{ saved = localStorage.getItem("eschools-report-theme") || ""; }} catch (e) {{}}
  applyTheme(saved || "dark");
}})();
document.getElementById("themeToggle").addEventListener("click", () => {{
  const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  applyTheme(cur);
}});

function filteredSubjects() {{
  const q = state.query.trim().toLowerCase();
  let list = REPORT.subjects.filter(s => !q || s.subject.toLowerCase().includes(q) || (s.teacher || "").toLowerCase().includes(q));
  if (state.sort === "avg_desc") {{
    list.sort((a, b) => (b.year_current_average ?? -1) - (a.year_current_average ?? -1) || a.subject.localeCompare(b.subject, "ru"));
  }} else if (state.sort === "avg_asc") {{
    list.sort((a, b) => (a.year_current_average ?? 99) - (b.year_current_average ?? 99) || a.subject.localeCompare(b.subject, "ru"));
  }} else {{
    list.sort((a, b) => a.subject.localeCompare(b.subject, "ru"));
  }}
  return list;
}}

function renderHeaderAndKpi() {{
  const m = REPORT.meta;
  document.getElementById("studentTitle").textContent = m.student_name + (m.class_label ? " · " + m.class_label : "");
  const parts = [];
  if (m.school_name) parts.push(`<span>${{esc(m.school_name)}}</span>`);
  parts.push(`<span>Учебный год: <b>${{esc(m.school_year)}}</b></span>`);
  parts.push(`<span>Обновлено: ${{esc(m.generated_at)}}</span>`);
  if (m.is_demo) parts.push(`<span class="demo-pill">ДЕМО</span>`);
  document.getElementById("metaLine").innerHTML = parts.join(" · ");

  const activeKey = Q_KEYS[m.active_quarter_index] || "FIRST_QUARTER";
  const activeAvg = REPORT.summary.quarter_current_averages[activeKey];
  const graded = REPORT.subjects.filter(s => s.year_current_average !== null);
  const best = graded.length ? graded.reduce((a, b) => b.year_current_average > a.year_current_average ? b : a) : null;

  const kpis = [
    {{ lbl: "Общий ср. балл", val: fmtAvg(REPORT.summary.overall_current_average), sub: `по ${{REPORT.summary.total_marks_count}} оценкам`, cls: toneClass(REPORT.summary.overall_current_average) }},
    {{ lbl: Q_FULL[activeKey] + " (ср.)", val: fmtAvg(activeAvg), sub: "текущая четверть", cls: toneClass(activeAvg) }},
    {{ lbl: "Предметов", val: String(REPORT.subjects.length), sub: `пропусков (н): ${{REPORT.summary.total_absent_count}}`, cls: "" }},
    {{ lbl: "Лучший предмет", val: best ? fmtAvg(best.year_current_average) : "—", sub: best ? best.subject : "нет данных", cls: best ? toneClass(best.year_current_average) : "" }},
  ];
  document.getElementById("kpiGrid").innerHTML = kpis.map(k => `
    <div class="kpi">
      <div class="lbl">${{esc(k.lbl)}}</div>
      <div class="val"><span class="${{k.cls ? "avg-tag " + k.cls : ""}}">${{esc(k.val)}}</span></div>
      <div class="sub">${{esc(k.sub)}}</div>
    </div>`).join("");
}}

function renderMatrix() {{
  const extras = REPORT.summary.present_extra_periods || [];
  const subs = filteredSubjects();
  const activeIdx = REPORT.meta.active_quarter_index;
  const totalCols = 1 + 4 + extras.length + 3;

  let head = `<tr><th>Предмет</th>`;
  Q_KEYS.forEach((qk, idx) => {{
    head += `<th>${{esc(Q_SHORT[qk])}}${{idx === activeIdx ? " ★" : ""}}</th>`;
  }});
  extras.forEach(ep => {{ head += `<th>${{esc(EXTRA_LABELS[ep] || ep)}}</th>`; }});
  head += `<th>Ср. год</th><th>Отм.</th><th>Н</th></tr>`;

  let body = "";
  for (const s of subs) {{
    const isExp = state.expanded.has(s.subject);
    body += `<tr class="subj-row" data-subject="${{esc(s.subject)}}">`;
    body += `<td><div class="subj-name">${{isExp ? "▾ " : "▸ "}}${{esc(s.subject)}}</div>${{s.teacher ? `<div class="subj-teacher">${{esc(s.teacher)}}</div>` : ""}}</td>`;

    for (const qk of Q_KEYS) {{
      const q = s.quarters[qk];
      const omNum = parseNum(q.official_mark);
      let cellHtml = `<span class="t-none">—</span>`;
      if (q.official_mark || q.average !== null) {{
        const parts = [];
        if (q.official_mark) {{
          parts.push(`<span class="badge ${{toneClass(omNum)}}" title="Официальная четвертная">${{esc(q.official_mark)}}</span>`);
        }}
        if (q.average !== null) {{
          parts.push(`<span class="avg-tag ${{toneClass(q.average)}}" title="Средний балл за четверть (${{q.count}} отм.)">${{fmtAvg(q.average)}}</span>`);
        }}
        const mini = q.marks_text ? `<div class="mini-marks" title="${{esc(q.marks_text)}}">${{esc(q.marks_text)}}</div>` : "";
        cellHtml = `<div class="q-main">${{parts.join("")}}</div>${{mini}}`;
      }}
      body += `<td class="q-cell">${{cellHtml}}</td>`;
    }}

    for (const ep of extras) {{
      const v = (s.extra_finals || {{}})[ep] || "";
      body += v ? `<td><span class="badge ${{toneClass(parseNum(v))}}">${{esc(v)}}</span></td>` : `<td><span class="t-none">—</span></td>`;
    }}

    body += `<td>${{s.year_current_average !== null ? `<span class="avg-tag ${{toneClass(s.year_current_average)}}">${{fmtAvg(s.year_current_average)}}</span>` : '<span class="t-none">—</span>'}}</td>`;
    body += `<td>${{s.total_marks_count || "—"}}</td>`;
    body += `<td>${{s.total_absent_count ? `<span class="avg-tag t-low">${{s.total_absent_count}}</span>` : "—"}}</td>`;
    body += `</tr>`;

    if (isExp) {{
      const qBlocks = Q_KEYS.map(qk => {{
        const q = s.quarters[qk];
        const pills = q.marks.length
          ? q.marks.map(m => {{
              const avgM = m.numeric_values.length ? m.numeric_values.reduce((a, b) => a + b, 0) / m.numeric_values.length : null;
              const tip = [m.date, m.comment, m.topic].filter(Boolean).join(" · ");
              return `<span class="pill ${{toneClass(avgM)}}" title="${{esc(tip)}}">${{esc(m.mark)}}<small>${{esc(fmtDateShort(m.date))}}</small></span>`;
            }}).join("")
          : `<span class="t-none">Оценок нет</span>`;
        const hint = q.next_target && q.tens_needed
          ? `<div class="hint">До <b>${{q.next_target}}</b> нужно ещё <b>${{q.tens_needed}}×10</b></div>`
          : (q.absent_count ? `<div class="hint">Пропусков: ${{q.absent_count}}</div>` : "");
        return `<div class="detail-q">
          <h4><span>${{esc(Q_FULL[qk])}}</span><span>${{q.official_mark ? `Итог: <b>${{esc(q.official_mark)}}</b>` : (q.average !== null ? `Ср.: <b>${{fmtAvg(q.average)}}</b>` : "")}}</span></h4>
          <div class="pills">${{pills}}</div>
          ${{hint}}
        </div>`;
      }}).join("");
      body += `<tr class="detail-row"><td colspan="${{totalCols}}"><div class="detail-grid">${{qBlocks}}</div></td></tr>`;
    }}
  }}

  let foot = `<tr><td>Средний / Итого</td>`;
  for (const qk of Q_KEYS) {{
    const ca = REPORT.summary.quarter_current_averages[qk];
    const oa = REPORT.summary.quarter_official_averages[qk];
    const lbl = oa !== null && ca !== null ? `${{fmtAvg(oa)}} (${{fmtAvg(ca)}})` : (oa !== null ? fmtAvg(oa) : fmtAvg(ca));
    foot += `<td>${{esc(lbl)}}</td>`;
  }}
  extras.forEach(() => {{ foot += `<td>—</td>`; }});
  foot += `<td>${{fmtAvg(REPORT.summary.overall_current_average)}}</td><td>${{REPORT.summary.total_marks_count}}</td><td>${{REPORT.summary.total_absent_count}}</td></tr>`;

  const el = document.getElementById("viewMatrix");
  el.innerHTML = `<table><thead>${{head}}</thead><tbody>${{body}}</tbody><tfoot>${{foot}}</tfoot></table>`;
  el.querySelectorAll("tr.subj-row").forEach(tr => {{
    tr.addEventListener("click", () => {{
      const name = tr.getAttribute("data-subject");
      if (state.expanded.has(name)) state.expanded.delete(name); else state.expanded.add(name);
      renderMatrix();
    }});
  }});
}}

function renderQuarterView() {{
  const el = document.getElementById("viewQuarter");
  const chips = [...Q_KEYS.map(qk => [qk, Q_FULL[qk]]), ["ALL", "Весь год"]].map(([k, lbl]) =>
    `<button class="q-chip ${{state.selectedQ === k ? "active" : ""}}" data-q="${{k}}" type="button">${{esc(lbl)}}</button>`
  ).join("");

  const subs = filteredSubjects();
  const cards = subs.map(s => {{
    let marks = [], avg = null, off = null, absent = 0, nextTarget = null, tensNeeded = null;
    if (state.selectedQ === "ALL") {{
      Q_KEYS.forEach(qk => {{
        marks.push(...s.quarters[qk].marks);
        absent += s.quarters[qk].absent_count;
      }});
      avg = s.year_current_average;
      off = (s.extra_finals || {{}}).YEAR || null;
    }} else {{
      const q = s.quarters[state.selectedQ];
      marks = q.marks; avg = q.average; off = q.official_mark; absent = q.absent_count;
      nextTarget = q.next_target; tensNeeded = q.tens_needed;
    }}
    const pills = marks.length
      ? marks.map(m => {{
          const mv = m.numeric_values.length ? m.numeric_values.reduce((a, b) => a + b, 0) / m.numeric_values.length : null;
          const tip = [m.date, m.comment, m.topic].filter(Boolean).join(" · ");
          return `<span class="pill ${{toneClass(mv)}}" title="${{esc(tip)}}">${{esc(m.mark)}}<small>${{esc(fmtDateShort(m.date))}}</small></span>`;
        }}).join("")
      : `<span class="t-none">Нет оценок за период</span>`;

    const meta = [`<span>Оценок: <b>${{marks.length}}</b></span>`];
    if (off) meta.push(`<span>Итог: <b>${{esc(off)}}</b></span>`);
    if (absent) meta.push(`<span>Пропусков: <b>${{absent}}</b></span>`);
    if (nextTarget && tensNeeded) meta.push(`<span>До ${{nextTarget}}: <b>${{tensNeeded}}×10</b></span>`);

    return `<div class="scard">
      <div class="scard-top">
        <div class="scard-title">${{esc(s.subject)}}</div>
        <span class="badge ${{toneClass(avg)}}">${{fmtAvg(avg)}}</span>
      </div>
      <div class="scard-meta">${{meta.join("")}}</div>
      <div class="pills">${{pills}}</div>
    </div>`;
  }}).join("");

  el.innerHTML = `<div class="q-filter-bar">${{chips}}</div><div class="q-cards">${{cards}}</div>`;
  el.querySelectorAll(".q-chip").forEach(btn => {{
    btn.addEventListener("click", () => {{
      state.selectedQ = btn.getAttribute("data-q");
      renderQuarterView();
    }});
  }});
}}

function renderLog() {{
  const q = state.query.trim().toLowerCase();
  const rows = [...REPORT.entries].reverse().filter(e =>
    !q || e.subject.toLowerCase().includes(q) || (e.topic || "").toLowerCase().includes(q) || (e.comment || "").toLowerCase().includes(q)
  );
  const trs = rows.map(e => {{
    const mv = e.numeric_values.length ? e.numeric_values.reduce((a, b) => a + b, 0) / e.numeric_values.length : null;
    const cls = e.is_absent ? "t-abs" : toneClass(mv);
    return `<tr>
      <td style="text-align:left;white-space:nowrap">${{esc(e.date)}}</td>
      <td>${{esc(e.quarter)}}</td>
      <td style="text-align:left;font-weight:600">${{esc(e.subject)}}</td>
      <td><span class="badge ${{cls}}">${{esc(e.mark)}}</span></td>
      <td style="text-align:left;color:var(--muted)">${{esc(e.comment || e.topic || "—")}}</td>
    </tr>`;
  }}).join("");
  document.getElementById("viewLog").innerHTML = `<table>
    <thead><tr><th>Дата</th><th>Четверть</th><th>Предмет</th><th>Оценка</th><th>Комментарий / Тема</th></tr></thead>
    <tbody>${{trs || '<tr><td colspan="5" style="padding:24px;color:var(--muted)">Записей не найдено</td></tr>'}}</tbody>
  </table>`;
}}

function renderAll() {{
  document.getElementById("viewMatrix").classList.toggle("hidden", state.tab !== "matrix");
  document.getElementById("viewQuarter").classList.toggle("hidden", state.tab !== "quarter");
  document.getElementById("viewLog").classList.toggle("hidden", state.tab !== "log");
  if (state.tab === "matrix") renderMatrix();
  if (state.tab === "quarter") renderQuarterView();
  if (state.tab === "log") renderLog();
}}

document.querySelectorAll(".tab").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.tab = btn.getAttribute("data-tab");
    renderAll();
  }});
}});
document.getElementById("searchInput").addEventListener("input", e => {{
  state.query = e.target.value;
  renderAll();
}});
document.getElementById("sortSelect").addEventListener("change", e => {{
  state.sort = e.target.value;
  renderAll();
}});

renderHeaderAndKpi();
renderAll();
</script>
</body>
</html>
"""


def export_html(report: DiaryReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_html_report(report), encoding="utf-8")
    return path
