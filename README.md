<div align="center">
  <img src="assets/icon.svg" width="84" height="84" alt="e-schools.by Grades Parser icon"/>
  <h1>e-schools Grades Parser</h1>
  <p><strong>Минималистичный кроссплатформенный парсер и таблица оценок для <a href="https://diary.e-schools.by/#/diary">diary.e-schools.by</a>.</strong></p>

  <p>
    <a href="https://github.com/arsennnnny/eschools-grades-parser/releases/latest"><img src="https://img.shields.io/github/v/release/arsennnnny/eschools-grades-parser?style=flat-square&color=4ade80&labelColor=0a0a0c&label=Release" alt="Latest Release"/></a>
    <img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-0a0a0c?style=flat-square&logoColor=fafafa" alt="Windows | macOS | Linux"/>
    <img src="https://img.shields.io/badge/Python-3.10%2B-0a0a0c?style=flat-square&logo=python&logoColor=7dd3fc" alt="Python 3.10+"/>
    <img src="https://img.shields.io/badge/UI-PyQt6%20Obsidian-0a0a0c?style=flat-square&logo=qt&logoColor=4ade80" alt="PyQt6"/>
    <img src="https://img.shields.io/badge/License-MIT-0a0a0c?style=flat-square&color=fbbf24" alt="MIT License"/>
  </p>
</div>

<br/>

<p align="center">
  <img src="assets/preview.svg" alt="Сводная таблица оценок и карточка предмета" width="96%"/>
</p>

<details>
<summary><strong>Показать выдвижное бургер-меню</strong></summary>
<br/>
<p align="center">
  <img src="assets/preview-menu.svg" alt="Выдвижное бургер-меню" width="96%"/>
</p>
</details>

---

## Скачать — установка в 1 клик

> Скачай один скрипт под свою ОС — он **сам** загрузит готовую сборку (Python не нужен), создаст ярлык **«Дневник Оценки»** на рабочем столе и откроет приложение. Для редких архитектур автоматически развернёт `.venv` из исходников.

| ОС | Скачать автоустановщик | Как запустить |
| :--- | :--- | :--- |
| **Windows 10 / 11** | [**`install-windows.bat`**](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/install-windows.bat) | Дважды кликни по файлу *(если SmartScreen спросит — «Подробнее» → «Выполнить в любом случае»)* |
| **macOS (M1–M4 / Intel)** | [**`install-macos.command`**](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/install-macos.command) | Правой кнопкой → **Открыть** *(или `chmod +x install-macos.command && ./install-macos.command`)* |
| **Linux** | [**`install-linux.sh`**](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/install-linux.sh) | `chmod +x install-linux.sh && ./install-linux.sh` |

<details>
<summary><strong>Готовые автономные архивы (без установщика и без Python) — все релизы</strong></summary>
<br/>

| Платформа | Архив | Что внутри |
| :--- | :--- | :--- |
| **Windows (x64)** | [`eschools-grades-windows-x64.zip`](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-windows-x64.zip) | Готовый `eschools-grades.exe` + `create-desktop-shortcut.bat` |
| **macOS (Apple Silicon M1–M4)** | [`eschools-grades-macos-arm64.zip`](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-macos-arm64.zip) | Готовое приложение `eschools-grades.app` |
| **macOS (Intel x64)** | [`eschools-grades-macos-x64.zip`](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-macos-x64.zip) | Готовое приложение `eschools-grades.app` |
| **Linux (x86_64)** | [`eschools-grades-linux-x86_64.tar.gz`](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-linux-x86_64.tar.gz) | Бинарник `eschools-grades` + `icon.svg` + `install-desktop.sh` |
| **Любая ОС / ARM / BSD** | [`eschools-grades-portable-all-os.zip`](https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-portable-all-os.zip) | Переносимая версия на Python 3.10+ |

Страница релизов: **[GitHub Releases →](https://github.com/arsennnnny/eschools-grades-parser/releases/latest)**
</details>

---

## Что умеет

- **Obsidian Minimalist UI** — строгая чёрная тема (`#000000` / `#0a0a0c`, также доступна светлая) без визуального мусора: на экране только таблица оценок и компактная шапка. Все разделы, сортировка, экспорт, переключение детей, фонарик и тема спрятаны в выдвижном **бургер-меню (`☰` / `Ctrl+M`)** с плавной анимацией выезда, затемнения и морфингом иконки `☰ ↔ ✕`.
- **Интерактивные вкладки в бургер-меню (в едином Obsidian-стиле)**:
  - **Вердикт (Duolingo-стиль)** — анимированная сова-маскот, шкала успеваемости и 4 уровня реакции по среднему баллу: *«Ты красава»*, *«Нормулб»*, *«Иди доучивайся»*, *«Ты лох»* (по всему году, четвертям, отдельным предметам + предпросмотр всех реакций).
  - **Фонарик (`Ctrl+L`)** — быстрый тумблер прямо в бургер-меню и отдельная вкладка управления: режим луча за курсором поверх всего окна и режим экранного фонаря с настройкой радиуса, яркости и оттенка.
  - **Железная дорога** — анимированная 60 FPS сцена с локомотивом, дымом, гудком, интерактивным семафором, фарой, регулировкой скорости/реверса и вагонами, окрашенными по среднему баллу четвертей.
- **Работает на любой ОС** — Windows 10/11, macOS и Linux (Wayland / X11). В комплекте лаунчеры (`launch.bat`, `launch.command`, `launch.sh`) и универсальный установщик ярлыка на рабочий стол (`install_shortcut.py`).
- **Вход ученика и родителя** — чистая HTTP-авторизация без тяжёлого браузера:
  - ученик через OAuth `oauth.rios.unibel.by`;
  - родитель через `/api/v1/auth/login/parent` с переключением между детьми прямо в меню;
  - автоопределение типа аккаунта и автообновление токена при `401`.
- **Удобная таблица Предмет × Четверти (I–IV + Год)**:
  - выставленные четвертные/полугодовые/годовые оценки и точный средний балл;
  - корректный разбор 10-балльной шкалы РБ: двойные отметки (`8/9`, `9/10`), `0`, нечисловые (`зачёт`), отдельный подсчёт пропусков (`н`);
  - клик по любому предмету открывает карточку со всеми оценками по датам и расчётом **«сколько десяток нужно до следующего балла»**.
- **Экспорт в один клик**:
  - **Excel (`.xlsx`)** — 3 оформленных листа с цветовой подсветкой и живыми формулами `AVERAGE` / `SUM` (*Сводка по четвертям*, *Текущие оценки*, *Журнал по датам*);
  - **HTML (`.html`)** — автономный интерактивный отчёт в чёрной теме (работает офлайн);
  - **CSV (`.csv`)** (UTF-8 BOM для Excel) и **JSON (`.json`)**.
- **3 режима работы** — нативное окно PyQt6 (`--gui`), терминал с цветной таблицей (`--cli`) и локальный веб-интерфейс (`--web`).
- **Безопасность** — логин и пароль отправляются напрямую на официальный сервер `diary.e-schools.by` и **никогда не сохраняются на диск** (при включённой опции «Запомнить сессию» локально сохраняется только обновляемый API-токен).

---

## Быстрый старт (из исходников)

### 1. Клонировать и установить зависимости

```bash
git clone https://github.com/arsennnnny/eschools-grades-parser.git
cd eschools-grades-parser
pip install -r requirements.txt
```

### 2. Запустить приложение

<details open>
<summary><strong>Windows</strong></summary>

```powershell
# Запуск графического интерфейса
python run.py
# или двойным кликом по launch.bat

# Создать ярлык «Дневник Оценки» на рабочем столе
python install_shortcut.py
```
</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
# Запуск графического интерфейса
python3 run.py
# или двойным кликом по launch.command

# Создать ярлык на рабочем столе
python3 install_shortcut.py
```
</details>

<details>
<summary><strong>Linux (KDE / GNOME / Hyprland / XFCE)</strong></summary>

```bash
# Запуск графического интерфейса
python3 run.py
# или ./launch.sh

# Создать ярлык на рабочем столе и в меню приложений
python3 install_shortcut.py
```
</details>

Также можно установить как пакет командой `pip install .` и запускать из любого места:
```bash
eschools-grades
```

---

## Режимы запуска и полезные флаги

| Команда | Что делает |
| :--- | :--- |
| `python run.py` | Открывает нативный графический интерфейс (PyQt6) |
| `python run.py --gui --demo` | Открывает интерфейс с демо-данными (без входа на сайт) |
| `python run.py --cli` | Терминальный режим: спрашивает логин/пароль, печатает таблицу и сохраняет `.xlsx`, `.html`, `.csv` |
| `python run.py --cli --open` | То же + сразу открывает HTML-таблицу в браузере |
| `python run.py --web` | Запускает локальный веб-интерфейс на `http://127.0.0.1:8765` |
| `python run.py --cli --role student` | Принудительно выбрать роль (`student` / `parent` / `auto`) |
| `python run.py --cli --save-session` | Сохранить токен сессии (далее запускать с `--use-session`) |
| `python run.py --cli --formats xlsx,html,csv,json` | Выбрать нужные форматы экспорта (или `none`) |
| `python run.py --cli --debug` | Подробный лог этапов HTTP (пароли и токены скрыты) |

---

## Важно про VPN

Серверы `diary.e-schools.by` и `oauth.rios.unibel.by` доступны только с IP-адресов Беларуси/СНГ и сбрасывают соединения через зарубежный VPN.

Чтобы не выключать VPN каждый раз, добавьте в исключения (split-tunneling / Direct) два домена:
- `diary.e-schools.by`
- `oauth.rios.unibel.by`

---

## Структура проекта и тесты

```text
eschools-grades-parser/
├── eschools_parser/
│   ├── auth.py        # Авторизация (ученик RIOS OAuth + родитель + refresh)
│   ├── client.py      # API-клиент diary.e-schools.by с многопоточной загрузкой недель
│   ├── models.py      # Агрегация по предметам и четвертям, разбор 8/9 и пропусков
│   ├── exporters.py   # Экспорт в Excel (.xlsx), HTML, CSV, JSON и Rich-терминал
│   ├── gui.py         # Минималистичный PyQt6-интерфейс в чёрных тонах с бургер-меню
│   ├── web.py         # Локальный веб-интерфейс (stdlib http.server)
│   ├── cli.py         # CLI и выбор режима запуска
│   └── paths.py       # Кроссплатформенные пути (Windows / macOS / Linux)
├── assets/               # Иконка (SVG) и превью интерфейса
├── installers/           # Автоустановщики в 1 клик (Windows .bat / macOS .command / Linux .sh)
├── scripts/              # Сборка кроссплатформенных релизных пакетов (PyInstaller + Portable)
├── .github/workflows/    # Автосборка и публикация GitHub Releases для всех ОС
├── tests/                # Unit- и интеграционные тесты
├── install_shortcut.py   # Универсальный установщик ярлыка на рабочий стол
├── launch.bat / .sh / .command
└── pyproject.toml
```

Запуск тестов:
```bash
python -m unittest discover -s tests -v
```

## Лицензия

[MIT](LICENSE)
