# -*- coding: utf-8 -*-
"""
Фитнес-трекер — практическое задание (Python + Tkinter).

Запуск:  python fitness_tracker.py
Данные хранятся рядом со скриптом в двух CSV-файлах:
    fitness_user.csv      — профиль пользователя и недельная цель
    fitness_workouts.csv  — история тренировок

Структура файла:
    1. Константы и проверка данных
    2. Расчёты (ИМТ, статистика, недельная цель, фильтры, сортировка)
    3. Работа с CSV-файлами
    4. Интерфейс (скруглённые карточки, поля и кнопки на Canvas)
    5. Главное приложение и окно подробной статистики
"""
from __future__ import annotations

import csv
import math
import re
import shutil
import tkinter as tk
import tkinter.font as tkfont
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence, Tuple

# ======================================================================
# 1. КОНСТАНТЫ И ПРОВЕРКА ДАННЫХ
# ======================================================================

APP_TITLE = "Фитнес-трекер"
DATE_FMT = "%d.%m.%Y"

BASE_DIR = Path(__file__).resolve().parent
USER_FILE = BASE_DIR / "fitness_user.csv"
WORKOUTS_FILE = BASE_DIR / "fitness_workouts.csv"

GOALS = ["Снижение веса", "Набор мышечной массы", "Повышение выносливости", "Поддержание формы"]
GENDERS = ["Мужской", "Женский"]
WORKOUT_TYPES = ["Бег", "Ходьба", "Плавание", "Велотренировка", "Силовая тренировка",
                 "Растяжка", "Йога", "Кардио", "Другое"]
ALL_KINDS = "Все виды"
NO_SORT = "Без сортировки"
SORT_OPTIONS = [NO_SORT, "Дата", "Продолжительность", "Расстояние", "Калории"]

# Разумные верхние границы — защита от опечаток (лишний ноль и т.п.)
MAX_AGE = 120
MAX_HEIGHT = 300
MAX_WEIGHT = 500
MAX_DURATION = 1440      # минут (сутки)
MAX_SETS = 1000
MAX_REPS = 100000
MAX_DISTANCE = 1000      # км
MAX_CALORIES = 50000
MAX_TARGET = 50          # тренировок в неделю

USER_COLUMNS = ["name", "age", "gender", "height_cm", "weight_kg", "goal", "weekly_target"]
WORKOUT_COLUMNS = ["date", "kind", "exercise", "duration_min", "sets", "reps", "distance_km", "calories"]


class ValidationError(ValueError):
    """Ошибка проверки данных. Текст можно сразу показывать пользователю."""


class StorageError(Exception):
    """Ошибка записи в файл."""


_NUM_RE = re.compile(r"^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)$")
_NAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё .'\-]*$")


def fmt_num(value: float, digits: int = 2) -> str:
    """Число для показа пользователю: без лишних нулей, с запятой."""
    text = f"{float(value):.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def fmt_csv(value: float, digits: int = 2) -> str:
    """Число для CSV: без лишних нулей, с точкой."""
    return fmt_num(value, digits).replace(",", ".")


def format_date(d: date) -> str:
    return d.strftime(DATE_FMT)


def parse_date(text: str, label: str = "Дата") -> date:
    s = (text or "").strip()
    if not s:
        raise ValidationError(f"Поле «{label}» обязательно для заполнения.")
    try:
        d = datetime.strptime(s, DATE_FMT).date()
    except ValueError:
        raise ValidationError(
            f"Поле «{label}»: неверная дата «{s}». Используйте формат ДД.ММ.ГГГГ, например 05.03.2025."
        ) from None
    if not 1900 <= d.year <= 2100:
        raise ValidationError(f"Поле «{label}»: год должен быть от 1900 до 2100.")
    return d


def parse_number(text: str, label: str, *, integer: bool = False, positive: bool = False,
                 required: bool = True, maximum: Optional[float] = None, empty=0):
    """Разбирает число из строки (допускается запятая как разделитель).

    positive=True  -> значение строго больше нуля;
    positive=False -> значение не может быть отрицательным (ноль допустим).
    required=False -> пустая строка возвращает значение empty.
    """
    raw = (text or "").strip()
    s = raw.replace(",", ".").replace(" ", "")
    if not s:
        if required:
            raise ValidationError(f"Поле «{label}» обязательно для заполнения.")
        return empty
    if not _NUM_RE.match(s):
        raise ValidationError(f"Поле «{label}»: введите число (получено «{raw}»).")
    value = float(s)
    if not math.isfinite(value):
        raise ValidationError(f"Поле «{label}»: введите число (получено «{raw}»).")
    if integer:
        if not value.is_integer():
            raise ValidationError(f"Поле «{label}»: нужно целое число.")
        value = int(value)
    if positive and value <= 0:
        raise ValidationError(f"Поле «{label}»: значение должно быть больше нуля.")
    if not positive and value < 0:
        raise ValidationError(f"Поле «{label}»: значение не может быть отрицательным.")
    if maximum is not None and value > maximum:
        raise ValidationError(f"Поле «{label}»: слишком большое значение (максимум {fmt_num(maximum)}).")
    return value


def parse_name(text: str) -> str:
    s = " ".join((text or "").split())
    if not s:
        raise ValidationError("Поле «Ф.И.О.» обязательно для заполнения.")
    if not 2 <= len(s) <= 80 or not _NAME_RE.match(s):
        raise ValidationError("Поле «Ф.И.О.»: допустимы буквы, пробелы, точка и дефис (от 2 до 80 символов).")
    return s


def parse_choice(text: str, label: str, options: Optional[Sequence[str]] = None) -> str:
    s = (text or "").strip()
    if not s:
        raise ValidationError(f"Выберите значение в поле «{label}».")
    if options is not None and s not in options:
        raise ValidationError(f"Поле «{label}»: недопустимое значение «{s}».")
    return s


def parse_exercise(text: str) -> str:
    s = " ".join((text or "").split())
    if not s:
        raise ValidationError("Поле «Упражнение» обязательно для заполнения.")
    if len(s) > 100:
        raise ValidationError("Поле «Упражнение»: не более 100 символов.")
    return s


def parse_target(text: str) -> int:
    return parse_number(text, "Тренировок в неделю", integer=True, positive=True, maximum=MAX_TARGET)


# ----------------------------------------------------------------------
# Модели
# ----------------------------------------------------------------------

@dataclass
class User:
    name: str = ""
    age: int = 0
    gender: str = ""
    height: float = 0.0      # см
    weight: float = 0.0      # кг
    goal: str = ""
    weekly_target: int = 0   # тренировок в неделю

    def has_profile(self) -> bool:
        return bool(self.name and self.age and self.gender and self.height and self.weight and self.goal)

    def bmi(self) -> Optional[float]:
        if self.height > 0 and self.weight > 0:
            return calc_bmi(self.weight, self.height)
        return None


@dataclass
class Workout:
    day: date
    kind: str
    exercise: str
    duration: int        # минут
    sets: int
    reps: int
    distance: float      # км
    calories: int

    def to_row(self) -> List[str]:
        return [format_date(self.day), self.kind, self.exercise, str(self.duration), str(self.sets),
                str(self.reps), fmt_csv(self.distance), str(self.calories)]


def validate_user(name: str, age: str, gender: str, height: str, weight: str, goal: str,
                  weekly_target: int = 0) -> User:
    """Проверка всех полей профиля (все поля обязательны)."""
    return User(
        name=parse_name(name),
        age=parse_number(age, "Возраст", integer=True, positive=True, maximum=MAX_AGE),
        gender=parse_choice(gender, "Пол", GENDERS),
        height=parse_number(height, "Рост (см)", positive=True, maximum=MAX_HEIGHT),
        weight=parse_number(weight, "Вес (кг)", positive=True, maximum=MAX_WEIGHT),
        goal=parse_choice(goal, "Цель тренировок", GOALS),
        weekly_target=weekly_target,
    )


def validate_workout(day: str, kind: str, exercise: str, duration: str, sets: str, reps: str,
                     distance: str, calories: str) -> Workout:
    """Проверка формы тренировки.

    Обязательные поля: дата, вид, упражнение, продолжительность.
    Подходы, повторения, расстояние и калории можно оставить пустыми (= 0), но не отрицательными.
    """
    return Workout(
        day=parse_date(day),
        kind=parse_choice(kind, "Вид тренировки"),
        exercise=parse_exercise(exercise),
        duration=parse_number(duration, "Продолжительность (мин)", integer=True, positive=True,
                              maximum=MAX_DURATION),
        sets=parse_number(sets, "Подходы", integer=True, required=False, maximum=MAX_SETS),
        reps=parse_number(reps, "Повторения", integer=True, required=False, maximum=MAX_REPS),
        distance=float(parse_number(distance, "Расстояние (км)", required=False, maximum=MAX_DISTANCE)),
        calories=parse_number(calories, "Калории", integer=True, required=False, maximum=MAX_CALORIES),
    )


# ======================================================================
# 2. РАСЧЁТЫ
# ======================================================================

def calc_bmi(weight_kg: float, height_cm: float) -> float:
    """ИМТ = вес / рост², рост переводится из сантиметров в метры."""
    if weight_kg <= 0 or height_cm <= 0:
        raise ValueError("Вес и рост должны быть положительными.")
    height_m = height_cm / 100.0
    return round(weight_kg / (height_m ** 2), 1)


def bmi_category(bmi: float) -> str:
    if bmi < 18.5:
        return "Недостаточная масса"
    if bmi < 25:
        return "Нормальная масса"
    if bmi < 30:
        return "Избыточная масса"
    return "Ожирение"


@dataclass
class Stats:
    count: int = 0
    total_minutes: int = 0
    avg_minutes: float = 0.0
    total_distance: float = 0.0
    total_calories: int = 0
    popular_kind: str = "—"


def compute_stats(workouts: Sequence[Workout]) -> Stats:
    if not workouts:
        return Stats()
    count = len(workouts)
    total = sum(w.duration for w in workouts)
    kinds = Counter(w.kind for w in workouts)
    popular = sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return Stats(count=count, total_minutes=total, avg_minutes=total / count,
                 total_distance=sum(w.distance for w in workouts),
                 total_calories=sum(w.calories for w in workouts), popular_kind=popular)


def breakdown_by_kind(workouts: Sequence[Workout]) -> List[Tuple[str, int, int, int]]:
    """(вид, количество, минут, калорий), сначала самые частые."""
    agg: Dict[str, List[int]] = {}
    for w in workouts:
        row = agg.setdefault(w.kind, [0, 0, 0])
        row[0] += 1
        row[1] += w.duration
        row[2] += w.calories
    return sorted(((k, v[0], v[1], v[2]) for k, v in agg.items()), key=lambda r: (-r[1], r[0]))


def fmt_minutes(total: float) -> str:
    total = int(round(total))
    hours, minutes = divmod(total, 60)
    if hours and minutes:
        return f"{hours} ч {minutes} мин"
    if hours:
        return f"{hours} ч"
    return f"{minutes} мин"


def week_bounds(today: date) -> Tuple[date, date]:
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


@dataclass
class WeekProgress:
    done: int
    target: int
    percent: float      # 0..100


def week_progress(workouts: Sequence[Workout], target: int, today: Optional[date] = None) -> WeekProgress:
    today = today or date.today()
    start, end = week_bounds(today)
    done = sum(1 for w in workouts if start <= w.day <= end)
    percent = 0.0 if target <= 0 else min(100.0, done * 100.0 / target)
    return WeekProgress(done=done, target=target, percent=percent)


@dataclass
class Filters:
    kind: str = ""
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    min_duration: Optional[float] = None
    max_duration: Optional[float] = None
    min_calories: Optional[float] = None
    max_calories: Optional[float] = None

    def is_active(self) -> bool:
        return self != Filters()


def parse_filters(kind: str, date_from: str, date_to: str, min_dur: str, max_dur: str,
                  min_cal: str, max_cal: str) -> Filters:
    kind = (kind or "").strip()
    if kind == ALL_KINDS:
        kind = ""
    flt = Filters(kind=kind)
    if (date_from or "").strip():
        flt.date_from = parse_date(date_from, "Дата с")
    if (date_to or "").strip():
        flt.date_to = parse_date(date_to, "Дата по")
    flt.min_duration = parse_number(min_dur, "Длительность от", required=False, empty=None)
    flt.max_duration = parse_number(max_dur, "Длительность до", required=False, empty=None)
    flt.min_calories = parse_number(min_cal, "Калории от", required=False, empty=None)
    flt.max_calories = parse_number(max_cal, "Калории до", required=False, empty=None)
    if flt.date_from and flt.date_to and flt.date_from > flt.date_to:
        raise ValidationError("Дата «с» не может быть позже даты «по».")
    if flt.min_duration is not None and flt.max_duration is not None and flt.min_duration > flt.max_duration:
        raise ValidationError("Длительность «от» не может быть больше длительности «до».")
    if flt.min_calories is not None and flt.max_calories is not None and flt.min_calories > flt.max_calories:
        raise ValidationError("Калории «от» не могут быть больше калорий «до».")
    return flt


def workout_matches(w: Workout, search: str = "", flt: Optional[Filters] = None) -> bool:
    needle = (search or "").strip().casefold()
    if needle and needle not in w.exercise.casefold():
        return False
    if flt is None:
        return True
    if flt.kind and w.kind.casefold() != flt.kind.casefold():
        return False
    if flt.date_from and w.day < flt.date_from:
        return False
    if flt.date_to and w.day > flt.date_to:
        return False
    if flt.min_duration is not None and w.duration < flt.min_duration:
        return False
    if flt.max_duration is not None and w.duration > flt.max_duration:
        return False
    if flt.min_calories is not None and w.calories < flt.min_calories:
        return False
    if flt.max_calories is not None and w.calories > flt.max_calories:
        return False
    return True


Item = Tuple[int, Workout]      # (индекс в общей истории, тренировка)

_SORT_KEYS: Dict[str, Callable[[Workout], object]] = {
    "Дата": lambda w: w.day,
    "Продолжительность": lambda w: w.duration,
    "Расстояние": lambda w: w.distance,
    "Калории": lambda w: w.calories,
}


def filter_items(items: Sequence[Item], search: str = "", flt: Optional[Filters] = None) -> List[Item]:
    return [it for it in items if workout_matches(it[1], search, flt)]


def sort_items(items: Sequence[Item], sort_name: str, descending: bool = False) -> List[Item]:
    """«Без сортировки» оставляет порядок добавления (направление не учитывается)."""
    key = _SORT_KEYS.get(sort_name)
    if key is None:
        return list(items)
    return sorted(items, key=lambda it: (key(it[1]), it[0]), reverse=descending)


# ======================================================================
# 3. ФАЙЛЫ CSV
# ======================================================================

def _write_csv_atomic(path: Path, header: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        tmp.replace(path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise StorageError(f"Не удалось сохранить файл «{path.name}»: {exc}") from exc


def save_user(path: Path, user: User) -> None:
    row = [user.name, str(user.age or ""), user.gender,
           fmt_csv(user.height) if user.height else "",
           fmt_csv(user.weight) if user.weight else "",
           user.goal, str(user.weekly_target or "")]
    _write_csv_atomic(Path(path), USER_COLUMNS, [row])


def save_workouts(path: Path, workouts: Sequence[Workout]) -> None:
    _write_csv_atomic(Path(path), WORKOUT_COLUMNS, [w.to_row() for w in workouts])


def _backup_corrupted(path: Path) -> bool:
    try:
        shutil.copy2(path, path.with_name(path.name + ".bak"))
        return True
    except OSError:
        return False


def _read_rows(path: Path):
    """Возвращает (заголовок, список строк-словарей). Ошибки чтения пробрасываются."""
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        rows = list(reader)
    return header, rows


def user_from_row(row: Dict[str, str]) -> User:
    """Пустые поля допустимы (профиль мог быть не заполнен), заполненные — проверяются строго."""
    def get(key: str) -> str:
        return (row.get(key) or "").strip()

    u = User()
    if get("name"):
        u.name = parse_name(get("name"))
    if get("age"):
        u.age = parse_number(get("age"), "Возраст", integer=True, positive=True, maximum=MAX_AGE)
    if get("gender"):
        u.gender = parse_choice(get("gender"), "Пол", GENDERS)
    if get("height_cm"):
        u.height = parse_number(get("height_cm"), "Рост (см)", positive=True, maximum=MAX_HEIGHT)
    if get("weight_kg"):
        u.weight = parse_number(get("weight_kg"), "Вес (кг)", positive=True, maximum=MAX_WEIGHT)
    if get("goal"):
        u.goal = parse_choice(get("goal"), "Цель тренировок", GOALS)
    if get("weekly_target"):
        u.weekly_target = parse_target(get("weekly_target"))
    return u


def load_user(path: Path) -> Tuple[User, List[str]]:
    """Возвращает (пользователь, список проблем). Нет файла — это не ошибка."""
    path = Path(path)
    if not path.exists():
        return User(), []
    try:
        header, rows = _read_rows(path)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        saved = _backup_corrupted(path)
        return User(), [f"Файл «{path.name}» повреждён и не прочитан ({exc})."
                        + (f" Копия: {path.name}.bak" if saved else "")]
    if header is None:                      # пустой файл
        return User(), []
    if not set(USER_COLUMNS).issubset(header):
        saved = _backup_corrupted(path)
        return User(), [f"Файл «{path.name}» повреждён: неверные заголовки столбцов."
                        + (f" Копия: {path.name}.bak" if saved else "")]
    if not rows:
        return User(), []
    try:
        if None in rows[0]:
            raise ValidationError("лишние значения в строке")
        return user_from_row(rows[0]), []
    except ValidationError as exc:
        saved = _backup_corrupted(path)
        return User(), [f"Файл «{path.name}»: данные пользователя повреждены ({exc})."
                        + (f" Копия: {path.name}.bak" if saved else "")]


def load_workouts(path: Path) -> Tuple[List[Workout], List[str]]:
    """Возвращает (тренировки, список проблем). Повреждённые строки пропускаются."""
    path = Path(path)
    if not path.exists():
        return [], []
    try:
        header, rows = _read_rows(path)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        saved = _backup_corrupted(path)
        return [], [f"Файл «{path.name}» повреждён и не прочитан ({exc})."
                    + (f" Копия: {path.name}.bak" if saved else "")]
    if header is None:
        return [], []
    if not set(WORKOUT_COLUMNS).issubset(header):
        saved = _backup_corrupted(path)
        return [], [f"Файл «{path.name}» повреждён: неверные заголовки столбцов."
                    + (f" Копия: {path.name}.bak" if saved else "")]
    result: List[Workout] = []
    bad: List[str] = []
    for number, row in enumerate(rows, start=2):        # строка 1 — заголовок
        try:
            if None in row:
                raise ValidationError("лишние значения в строке")
            result.append(validate_workout(
                row.get("date") or "", row.get("kind") or "", row.get("exercise") or "",
                row.get("duration_min") or "", row.get("sets") or "", row.get("reps") or "",
                row.get("distance_km") or "", row.get("calories") or ""))
        except ValidationError as exc:
            bad.append(f"строка {number}: {exc}")
    problems: List[str] = []
    if bad:
        saved = _backup_corrupted(path)
        text = f"Файл «{path.name}»: пропущено повреждённых строк — {len(bad)}."
        if saved:
            text += f" Копия исходного файла: {path.name}.bak"
        problems.append(text + "\n   " + "\n   ".join(bad[:3]) + ("\n   …" if len(bad) > 3 else ""))
    return result, problems


# ======================================================================
# 4. ИНТЕРФЕЙС: палитра, шрифты, скруглённые элементы
# ======================================================================

BG = "#F2F4F8"
CARD = "#FFFFFF"
BORDER = "#E3E7EF"
FIELD = "#F3F5F9"
TEXT = "#1C1F26"
MUTED = "#6B7280"
ACCENT = "#2F6BFF"
ACCENT_HOVER = "#1F55D6"
ACCENT_SOFT = "#E6EEFF"
DANGER = "#D92D20"
GREEN = "#1F9D55"
ORANGE = "#D97706"
DISABLED = "#C9CFDB"

FONTS: Dict[str, tkfont.Font] = {}


def init_fonts(root: tk.Misc) -> str:
    available = set(tkfont.families(root))
    family = next((f for f in ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Noto Sans",
                               "DejaVu Sans", "Arial") if f in available),
                  tkfont.nametofont("TkDefaultFont").actual("family"))
    FONTS.clear()
    FONTS.update({
        "base": tkfont.Font(root=root, family=family, size=10),
        "small": tkfont.Font(root=root, family=family, size=9),
        "bold": tkfont.Font(root=root, family=family, size=10, weight="bold"),
        "h2": tkfont.Font(root=root, family=family, size=12, weight="bold"),
        "title": tkfont.Font(root=root, family=family, size=18, weight="bold"),
        "kpi": tkfont.Font(root=root, family=family, size=15, weight="bold"),
    })
    return family


def parent_bg(widget) -> str:
    try:
        return widget.cget("bg")
    except tk.TclError:
        return BG


def make_label(parent, text: str = "", font: str = "base", fg: str = TEXT, **kw) -> tk.Label:
    return tk.Label(parent, text=text, bg=parent_bg(parent), fg=fg, font=FONTS[font], **kw)


def round_rect(cv: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw):
    """Скруглённый прямоугольник (полигон со сглаживанием)."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
           x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class Card(tk.Frame):
    """Скруглённая белая карточка. Содержимое добавляется в card.body."""

    def __init__(self, parent, radius: int = 16, pad: int = 14, fill: str = CARD, border: str = BORDER):
        outer = parent_bg(parent)
        super().__init__(parent, bg=outer)
        self._radius = radius
        self._fill = fill
        self._border = border
        self._cv = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = tk.Frame(self, bg=fill)
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)
        self._cv.bind("<Configure>", self._redraw)

    def _redraw(self, event) -> None:
        self._cv.delete("all")
        round_rect(self._cv, 1, 1, event.width - 1, event.height - 1, self._radius,
                   fill=self._fill, outline=self._border)


class Field(tk.Frame):
    """Скруглённое поле ввода (Entry) или список (Combobox, если переданы values)."""

    def __init__(self, parent, variable: tk.StringVar, values: Optional[Sequence[str]] = None,
                 width: int = 12, radius: int = 10):
        outer = parent_bg(parent)
        super().__init__(parent, bg=outer)
        self._radius = radius
        self._focused = False
        self._cv = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        if values is None:
            self.widget = tk.Entry(self, textvariable=variable, relief="flat", bd=0, bg=FIELD, fg=TEXT,
                                   insertbackground=TEXT, highlightthickness=0, font=FONTS["base"],
                                   width=width, selectbackground=ACCENT, selectforeground="#FFFFFF")
        else:
            self.widget = ttk.Combobox(self, textvariable=variable, values=list(values), state="readonly",
                                       style="Round.TCombobox", width=width, font=FONTS["base"])
        self.widget.pack(fill="x", padx=10, pady=5)
        self._cv.bind("<Configure>", self._redraw)
        self.widget.bind("<FocusIn>", lambda e: self._set_focus(True), add="+")
        self.widget.bind("<FocusOut>", lambda e: self._set_focus(False), add="+")
        self._size = (0, 0)

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._paint()

    def _redraw(self, event) -> None:
        self._size = (event.width, event.height)
        self._paint()

    def _paint(self) -> None:
        w, h = self._size
        if w <= 2 or h <= 2:
            return
        self._cv.delete("all")
        round_rect(self._cv, 1, 1, w - 1, h - 1, self._radius, fill=FIELD,
                   outline=ACCENT if self._focused else BORDER, width=2 if self._focused else 1)


class RoundButton(tk.Canvas):
    """Скруглённая кнопка. style: primary / secondary / danger."""

    STYLES = {
        "primary": ("#2F6BFF", "#1F55D6", "#FFFFFF"),
        "secondary": ("#EBEEF5", "#DFE4EF", TEXT),
        "danger": ("#FDECEA", "#FAD6D2", "#C62828"),
    }

    def __init__(self, parent, text: str, command: Callable[[], None], style: str = "primary",
                 padx: int = 18, height: int = 36, radius: int = 12, min_width: int = 0):
        self._label = text
        self._cmd = command
        self._style = style
        self._radius = radius
        self._enabled = True
        self._hover = False
        self._pressed = False
        width = max(min_width, FONTS["bold"].measure(text) + 2 * padx)
        super().__init__(parent, width=width, height=height, bg=parent_bg(parent),
                         highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self._size = (width, height)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda e: self._invoke())
        self.bind("<space>", lambda e: self._invoke())
        self._paint()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._paint()

    def set_text(self, text: str) -> None:
        self._label = text
        self._paint()

    def _on_configure(self, event) -> None:
        self._size = (event.width, event.height)
        self._paint()

    def _set_hover(self, value: bool) -> None:
        self._hover = value
        self._paint()

    def _on_press(self, _event) -> None:
        if self._enabled:
            self._pressed = True
            self._paint()

    def _on_release(self, event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._paint()
        inside = 0 <= event.x <= self._size[0] and 0 <= event.y <= self._size[1]
        if was_pressed and inside:
            self._invoke()

    def _invoke(self) -> None:
        if self._enabled:
            self._cmd()

    def _paint(self) -> None:
        w, h = self._size
        self.delete("all")
        base, hover, fg = self.STYLES[self._style]
        if not self._enabled:
            fill, fg = DISABLED, "#FFFFFF"
        elif self._pressed or self._hover:
            fill = hover
        else:
            fill = base
        round_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=fill, outline="")
        self.create_text(w / 2, h / 2, text=self._label, fill=fg, font=FONTS["bold"])


class Tile(Card):
    """Небольшая карточка-показатель: подпись, крупное значение и пояснение."""

    def __init__(self, parent, caption: str):
        super().__init__(parent, radius=14, pad=10)
        self.value = tk.StringVar(value="—")
        self.sub = tk.StringVar(value="")
        make_label(self.body, caption, "small", MUTED).pack(anchor="w")
        tk.Label(self.body, textvariable=self.value, bg=CARD, fg=TEXT, font=FONTS["kpi"],
                 anchor="w").pack(fill="x")
        self.sub_label = tk.Label(self.body, textvariable=self.sub, bg=CARD, fg=MUTED, font=FONTS["small"],
                                  anchor="w")
        self.sub_label.pack(fill="x")


# ======================================================================
# 5. ГЛАВНОЕ ПРИЛОЖЕНИЕ
# ======================================================================

class FitnessApp:
    def __init__(self, root: tk.Tk, user_path: Path = USER_FILE, workouts_path: Path = WORKOUTS_FILE):
        self.root = root
        self.user_path = Path(user_path)
        self.workouts_path = Path(workouts_path)
        self.user = User()
        self.workouts: List[Workout] = []
        self.editing_index: Optional[int] = None
        self.active_filters = Filters()
        self.sort_desc = False
        self.stats_window: Optional["StatsWindow"] = None
        self._status_job = None

        self.family = init_fonts(root)
        root.title(APP_TITLE)
        root.configure(bg=BG)
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1260, screen_w - 40), min(800, screen_h - 80)
        root.geometry(f"{max(width, 900)}x{max(height, 650)}")
        root.minsize(900, 680)
        self._setup_style()
        self._create_variables()
        self._build_ui()
        self._load_data()
        self.refresh_all()
        # поиск работает «на лету»
        self.v_search.trace_add("write", lambda *_: self._refresh_table())

    # ------------------------------------------------------------ стили ttk
    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        f = f"{{{self.family}}}"
        self.root.option_add("*TCombobox*Listbox.font", f"{f} 10")
        self.root.option_add("*TCombobox*Listbox.background", CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        style.configure("Round.TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT,
                        arrowcolor=MUTED, bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD,
                        selectbackground=FIELD, selectforeground=TEXT, padding=2, arrowsize=14)
        style.map("Round.TCombobox",
                  fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)],
                  background=[("active", FIELD), ("pressed", FIELD)],
                  bordercolor=[("focus", FIELD)], lightcolor=[("focus", FIELD)],
                  darkcolor=[("focus", FIELD)])

        style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                        rowheight=30, borderwidth=0, font=FONTS["base"])
        style.map("Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background="#EBEEF5", foreground=MUTED, relief="flat",
                        borderwidth=0, font=FONTS["bold"], padding=(8, 7))
        style.map("Treeview.Heading", background=[("active", "#DFE4EF")])

        for orient in ("Vertical", "Horizontal"):
            style.configure(f"{orient}.TScrollbar", background="#CDD3E0", troughcolor=CARD,
                            bordercolor=CARD, lightcolor="#CDD3E0", darkcolor="#CDD3E0",
                            arrowcolor=MUTED, relief="flat", arrowsize=13)
            style.map(f"{orient}.TScrollbar", background=[("active", "#B8C0D2")])

        style.configure("Fit.Horizontal.TProgressbar", troughcolor="#E6E9F0", background=ACCENT,
                        bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT, thickness=14)

    # ------------------------------------------------------------ переменные
    def _create_variables(self) -> None:
        sv = lambda value="": tk.StringVar(value=value)      # noqa: E731
        # пользователь
        self.v_name, self.v_age, self.v_gender = sv(), sv(), sv()
        self.v_height, self.v_weight, self.v_goal = sv(), sv(), sv()
        self.v_target = sv()
        # тренировка
        self.w_date = sv(format_date(date.today()))
        self.w_kind, self.w_exercise, self.w_duration = sv(), sv(), sv()
        self.w_sets, self.w_reps, self.w_distance, self.w_calories = sv(), sv(), sv(), sv()
        self.v_mode = sv("Новая тренировка")
        # поиск, фильтры, сортировка
        self.v_search = sv()
        self.f_kind = sv(ALL_KINDS)
        self.f_date_from, self.f_date_to = sv(), sv()
        self.f_min_dur, self.f_max_dur = sv(), sv()
        self.f_min_cal, self.f_max_cal = sv(), sv()
        self.v_sort = sv(NO_SORT)
        # тексты в блоках
        self.v_goal_text, self.v_week_text = sv(), sv()
        self.v_shown = sv()

    # ------------------------------------------------------------ построение
    def _build_ui(self) -> None:
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=16, pady=10)
        self._build_header(main)
        self._build_tiles(main)
        body = tk.Frame(main, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)
        self._build_profile_card(left)
        self._build_goal_card(left)
        self._build_form_card(right)
        self._build_toolbar_card(right)
        self._build_table_card(right)
        self._build_actions(right)

    def _field(self, parent, label: str, var: tk.StringVar, row: int, col: int, colspan: int = 1,
               values: Optional[Sequence[str]] = None, width: int = 12, last: bool = False) -> Field:
        box = tk.Frame(parent, bg=parent_bg(parent))
        box.grid(row=row, column=col, columnspan=colspan, sticky="ew",
                 padx=(0, 0 if last else 8), pady=(0, 6))
        make_label(box, label, "small", MUTED).pack(anchor="w", pady=(0, 3))
        field = Field(box, var, values=values, width=width)
        field.pack(fill="x")
        return field

    def _build_header(self, parent) -> None:
        header = tk.Frame(parent, bg=BG)
        header.pack(fill="x")
        make_label(header, APP_TITLE, "title").pack(side="left")
        self.status = make_label(header, "", "base", GREEN)
        self.status.pack(side="left", padx=18)
        RoundButton(header, "Подробная статистика", self._open_stats, "primary", height=38).pack(side="right")

    def _build_tiles(self, parent) -> None:
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(6, 10))
        self.tiles: Dict[str, Tile] = {}
        for i, (key, caption) in enumerate([("count", "Тренировок"), ("total", "Общее время"),
                                            ("avg", "Среднее время"), ("distance", "Дистанция"),
                                            ("calories", "Калории"), ("bmi", "ИМТ")]):
            tile = Tile(row, caption)
            tile.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            row.columnconfigure(i, weight=1, uniform="tile")
            self.tiles[key] = tile

    def _build_profile_card(self, parent) -> None:
        card = Card(parent)
        card.pack(fill="x", pady=(0, 12))
        b = card.body
        b.columnconfigure((0, 1), weight=1, uniform="u")
        make_label(b, "Пользователь", "h2").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self._field(b, "Ф.И.О.", self.v_name, 1, 0, 2, last=True, width=14)
        self._field(b, "Возраст", self.v_age, 2, 0, width=8)
        self._field(b, "Пол", self.v_gender, 2, 1, values=GENDERS, width=8, last=True)
        self._field(b, "Рост, см", self.v_height, 3, 0, width=8)
        self._field(b, "Вес, кг", self.v_weight, 3, 1, width=8, last=True)
        self._field(b, "Цель тренировок", self.v_goal, 4, 0, 2, values=GOALS, last=True)
        RoundButton(b, "Сохранить профиль", self._save_profile).grid(row=5, column=0, columnspan=2,
                                                                       sticky="ew", pady=(4, 0))

    def _build_goal_card(self, parent) -> None:
        card = Card(parent)
        card.pack(fill="x", pady=(0, 12))
        b = card.body
        make_label(b, "Недельная цель", "h2").pack(anchor="w", pady=(0, 8))
        make_label(b, "Тренировок в неделю", "small", MUTED).pack(anchor="w", pady=(0, 3))
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        field = Field(row, self.v_target, width=6)
        field.pack(side="left", fill="x", expand=True, padx=(0, 8))
        field.widget.bind("<Return>", lambda e: self._set_target())
        RoundButton(row, "Задать", self._set_target, "secondary").pack(side="left")
        self.progress = ttk.Progressbar(b, orient="horizontal", mode="determinate", maximum=100,
                                        style="Fit.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(10, 4))
        tk.Label(b, textvariable=self.v_goal_text, bg=CARD, fg=TEXT, font=FONTS["bold"],
                 anchor="w").pack(fill="x")
        tk.Label(b, textvariable=self.v_week_text, bg=CARD, fg=MUTED, font=FONTS["small"],
                 anchor="w").pack(fill="x")

    def _build_form_card(self, parent) -> None:
        card = Card(parent)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        b = card.body
        for c in range(5):
            b.columnconfigure(c, weight=1, uniform="f")
        top = tk.Frame(b, bg=CARD)
        top.grid(row=0, column=0, columnspan=5, sticky="ew", pady=(0, 8))
        make_label(top, "Тренировка", "h2").pack(side="left")
        tk.Label(top, textvariable=self.v_mode, bg=CARD, fg=ACCENT, font=FONTS["small"]).pack(side="right")
        self._field(b, "Дата (ДД.ММ.ГГГГ)", self.w_date, 1, 0, width=10)
        self._field(b, "Вид тренировки", self.w_kind, 1, 1, values=WORKOUT_TYPES, width=10)
        self._field(b, "Упражнение", self.w_exercise, 1, 2, 3, last=True, width=20)
        self._field(b, "Длительность, мин", self.w_duration, 2, 0, width=8)
        self._field(b, "Подходы", self.w_sets, 2, 1, width=8)
        self._field(b, "Повторения", self.w_reps, 2, 2, width=8)
        self._field(b, "Расстояние, км", self.w_distance, 2, 3, width=8)
        self._field(b, "Калории, ккал", self.w_calories, 2, 4, last=True, width=8)
        btns = tk.Frame(b, bg=CARD)
        btns.grid(row=3, column=0, columnspan=5, sticky="e", pady=(2, 0))
        self.btn_clear = RoundButton(btns, "Очистить форму", self._cancel_edit, "secondary")
        self.btn_clear.pack(side="left", padx=(0, 8))
        self.btn_save = RoundButton(btns, "Сохранить изменения", self._save_edit, "primary")
        self.btn_save.pack(side="left", padx=(0, 8))
        self.btn_add = RoundButton(btns, "Добавить тренировку", self._add_workout, "primary")
        self.btn_add.pack(side="left")
        self.btn_save.set_enabled(False)

    def _build_toolbar_card(self, parent) -> None:
        card = Card(parent)
        card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        b = card.body
        b.columnconfigure(0, weight=1)

        r1 = tk.Frame(b, bg=CARD)
        r1.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        r1.columnconfigure(0, weight=1)
        box = tk.Frame(r1, bg=CARD)
        box.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        make_label(box, "Поиск по названию упражнения", "small", MUTED).pack(anchor="w", pady=(0, 3))
        sbox = tk.Frame(box, bg=CARD)
        sbox.pack(fill="x")
        Field(sbox, self.v_search, width=24).pack(side="left", fill="x", expand=True, padx=(0, 8))
        RoundButton(sbox, "Сбросить", self._reset_search, "secondary").pack(side="left")
        sort_box = tk.Frame(r1, bg=CARD)
        sort_box.grid(row=0, column=1, sticky="e")
        make_label(sort_box, "Сортировка", "small", MUTED).pack(anchor="w", pady=(0, 3))
        srow = tk.Frame(sort_box, bg=CARD)
        srow.pack()
        sort_field = Field(srow, self.v_sort, values=SORT_OPTIONS, width=18)
        sort_field.pack(side="left", padx=(0, 8))
        sort_field.widget.bind("<<ComboboxSelected>>", lambda e: self._refresh_table())
        self.btn_dir = RoundButton(srow, "↑ По возрастанию", self._toggle_direction, "secondary",
                                   min_width=150)
        self.btn_dir.pack(side="left")

        r2 = tk.Frame(b, bg=CARD)
        r2.grid(row=1, column=0, sticky="ew")
        for c in range(7):
            r2.columnconfigure(c, weight=1, uniform="flt")
        kind_field = self._field(r2, "Вид", self.f_kind, 0, 0, values=[ALL_KINDS] + WORKOUT_TYPES, width=10)
        kind_field.widget.bind("<<ComboboxSelected>>", lambda e: self._apply_filters())
        self._field(r2, "Дата с", self.f_date_from, 0, 1, width=9)
        self._field(r2, "Дата по", self.f_date_to, 0, 2, width=9)
        self._field(r2, "Мин. от", self.f_min_dur, 0, 3, width=6)
        self._field(r2, "Мин. до", self.f_max_dur, 0, 4, width=6)
        self._field(r2, "Ккал от", self.f_min_cal, 0, 5, width=6)
        self._field(r2, "Ккал до", self.f_max_cal, 0, 6, width=6, last=True)

        r3 = tk.Frame(b, bg=CARD)
        r3.grid(row=2, column=0, sticky="ew")
        tk.Label(r3, textvariable=self.v_shown, bg=CARD, fg=MUTED, font=FONTS["small"]).pack(side="left")
        RoundButton(r3, "Сбросить фильтры", self._reset_filters, "secondary", height=32).pack(side="right")
        RoundButton(r3, "Применить фильтры", self._apply_filters, "primary", height=32).pack(
            side="right", padx=(0, 8))

    def _build_table_card(self, parent) -> None:
        card = Card(parent, pad=12)
        card.grid(row=2, column=0, sticky="nsew", pady=(0, 12))
        b = card.body
        b.rowconfigure(0, weight=1)
        b.columnconfigure(0, weight=1)
        columns = [("no", "№", 48, "center"), ("date", "Дата", 92, "center"), ("kind", "Вид", 135, "w"),
                   ("exercise", "Упражнение", 170, "w"), ("duration", "Продолжительность, мин", 170, "center"),
                   ("sets", "Подходы", 80, "center"), ("reps", "Повторения", 100, "center"),
                   ("distance", "Расстояние, км", 120, "center"), ("calories", "Калории", 90, "center")]
        self.tree = ttk.Treeview(b, columns=[c[0] for c in columns], show="headings", selectmode="browse", height=6)
        sortable = {"date": "Дата", "duration": "Продолжительность", "distance": "Расстояние",
                    "calories": "Калории"}
        for key, title, width, anchor in columns:
            if key in sortable:
                self.tree.heading(key, text=title, command=lambda n=sortable[key]: self._sort_by_heading(n))
            else:
                self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=width, anchor=anchor, stretch=False)
        vsb = ttk.Scrollbar(b, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(b, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<Double-1>", lambda e: self._start_edit())
        self.tree.bind("<Delete>", lambda e: self._delete_selected())

    def _build_actions(self, parent) -> None:
        row = tk.Frame(parent, bg=BG)
        row.grid(row=3, column=0, sticky="ew")
        RoundButton(row, "Изменить выбранную", self._start_edit, "secondary").pack(side="left", padx=(0, 8))
        RoundButton(row, "Удалить выбранную", self._delete_selected, "danger").pack(side="left")
        RoundButton(row, "Очистить историю", self._clear_history, "danger").pack(side="right")

    # ------------------------------------------------------------ вспомогательное
    def _set_status(self, text: str, color: str = GREEN) -> None:
        self.status.configure(text=text, fg=color)
        if self._status_job is not None:
            self.root.after_cancel(self._status_job)
        self._status_job = self.root.after(4000, lambda: self.status.configure(text=""))

    def _warn(self, message: str) -> None:
        messagebox.showwarning("Проверьте данные", message, parent=self.root)

    # ------------------------------------------------------------ профиль и цель
    def _fill_user_form(self) -> None:
        u = self.user
        self.v_name.set(u.name)
        self.v_age.set(str(u.age) if u.age else "")
        self.v_gender.set(u.gender)
        self.v_height.set(fmt_num(u.height, 1) if u.height else "")
        self.v_weight.set(fmt_num(u.weight, 1) if u.weight else "")
        self.v_goal.set(u.goal)
        self.v_target.set(str(u.weekly_target) if u.weekly_target else "")

    def _save_profile(self) -> None:
        try:
            new_user = validate_user(self.v_name.get(), self.v_age.get(), self.v_gender.get(),
                                     self.v_height.get(), self.v_weight.get(), self.v_goal.get(),
                                     self.user.weekly_target)
        except ValidationError as exc:
            self._warn(str(exc))
            return
        self.user = new_user
        saved = self._persist_user()
        self._fill_user_form()
        self.refresh_all()
        if saved:
            self._set_status("Профиль сохранён")

    def _set_target(self) -> None:
        try:
            target = parse_target(self.v_target.get())
        except ValidationError as exc:
            self._warn(str(exc))
            return
        self.user.weekly_target = target
        saved = self._persist_user()
        self.refresh_all()
        if saved:
            self._set_status("Недельная цель сохранена")

    # ------------------------------------------------------------ тренировки
    def _read_workout_form(self) -> Workout:
        return validate_workout(self.w_date.get(), self.w_kind.get(), self.w_exercise.get(),
                                self.w_duration.get(), self.w_sets.get(), self.w_reps.get(),
                                self.w_distance.get(), self.w_calories.get())

    def _reset_form_fields(self) -> None:
        self.w_date.set(format_date(date.today()))
        for var in (self.w_kind, self.w_exercise, self.w_duration, self.w_sets, self.w_reps,
                    self.w_distance, self.w_calories):
            var.set("")

    def _set_edit_mode(self, index: Optional[int]) -> None:
        self.editing_index = index
        editing = index is not None
        self.btn_add.set_enabled(not editing)
        self.btn_save.set_enabled(editing)
        self.v_mode.set(f"Редактирование записи №{index + 1}" if editing else "Новая тренировка")

    def _cancel_edit(self) -> None:
        """Кнопка «Очистить форму»: сбрасывает поля и выходит из режима редактирования."""
        self._reset_form_fields()
        self._set_edit_mode(None)

    def _add_workout(self) -> None:
        if self.editing_index is not None:
            return
        try:
            workout = self._read_workout_form()
        except ValidationError as exc:
            self._warn(str(exc))
            return
        self.workouts.append(workout)
        saved = self._persist_workouts()
        self._reset_form_fields()
        self.refresh_all()
        if saved:
            self._set_status("Тренировка добавлена")

    def _selected_index(self) -> Optional[int]:
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            index = int(selection[0])
        except ValueError:
            return None
        return index if 0 <= index < len(self.workouts) else None

    def _start_edit(self) -> None:
        index = self._selected_index()
        if index is None:
            messagebox.showinfo("Редактирование", "Сначала выберите тренировку в таблице.", parent=self.root)
            return
        w = self.workouts[index]
        self.w_date.set(format_date(w.day))
        self.w_kind.set(w.kind)
        self.w_exercise.set(w.exercise)
        self.w_duration.set(str(w.duration))
        self.w_sets.set(str(w.sets))
        self.w_reps.set(str(w.reps))
        self.w_distance.set(fmt_num(w.distance))
        self.w_calories.set(str(w.calories))
        self._set_edit_mode(index)

    def _save_edit(self) -> None:
        index = self.editing_index
        if index is None or not 0 <= index < len(self.workouts):
            return
        try:
            workout = self._read_workout_form()
        except ValidationError as exc:
            self._warn(str(exc))
            return
        self.workouts[index] = workout
        saved = self._persist_workouts()
        self._reset_form_fields()
        self._set_edit_mode(None)
        self.refresh_all()
        if saved:
            self._set_status("Изменения сохранены")

    def _delete_selected(self) -> None:
        index = self._selected_index()
        if index is None:
            messagebox.showinfo("Удаление", "Сначала выберите тренировку в таблице.", parent=self.root)
            return
        w = self.workouts[index]
        question = (f"Удалить тренировку №{index + 1}?\n\n{format_date(w.day)} — {w.kind}, {w.exercise}")
        if not messagebox.askyesno("Подтверждение удаления", question, icon="warning", default="no",
                                   parent=self.root):
            return
        del self.workouts[index]
        if self.editing_index is not None:
            if self.editing_index == index:
                self._reset_form_fields()
                self._set_edit_mode(None)
            elif self.editing_index > index:
                self._set_edit_mode(self.editing_index - 1)
        saved = self._persist_workouts()
        self.refresh_all()
        if saved:
            self._set_status("Тренировка удалена")

    def _clear_history(self) -> None:
        if not self.workouts:
            messagebox.showinfo("История", "История тренировок уже пуста.", parent=self.root)
            return
        if not messagebox.askyesno("Очистка истории",
                                   f"Удалить все тренировки ({len(self.workouts)} шт.)?\n"
                                   "Это действие нельзя отменить.",
                                   icon="warning", default="no", parent=self.root):
            return
        self.workouts.clear()
        self._reset_form_fields()
        self._set_edit_mode(None)
        saved = self._persist_workouts()
        self.refresh_all()
        if saved:
            self._set_status("История очищена")

    # ------------------------------------------------------------ поиск, фильтры, сортировка
    def _apply_filters(self) -> None:
        try:
            self.active_filters = parse_filters(self.f_kind.get(), self.f_date_from.get(),
                                                self.f_date_to.get(), self.f_min_dur.get(),
                                                self.f_max_dur.get(), self.f_min_cal.get(),
                                                self.f_max_cal.get())
        except ValidationError as exc:
            self._warn(str(exc))
            return
        self._refresh_table()

    def _reset_filters(self) -> None:
        self.f_kind.set(ALL_KINDS)
        for var in (self.f_date_from, self.f_date_to, self.f_min_dur, self.f_max_dur,
                    self.f_min_cal, self.f_max_cal):
            var.set("")
        self.active_filters = Filters()
        self._refresh_table()

    def _reset_search(self) -> None:
        self.v_search.set("")

    def _toggle_direction(self) -> None:
        self.sort_desc = not self.sort_desc
        self.btn_dir.set_text("↓ По убыванию" if self.sort_desc else "↑ По возрастанию")
        self._refresh_table()

    def _sort_by_heading(self, name: str) -> None:
        if self.v_sort.get() == name:
            self._toggle_direction()
        else:
            self.v_sort.set(name)
            self._refresh_table()

    # ------------------------------------------------------------ обновление экрана
    def _refresh_table(self) -> None:
        items = list(enumerate(self.workouts))
        items = filter_items(items, self.v_search.get(), self.active_filters)
        items = sort_items(items, self.v_sort.get(), self.sort_desc)
        self.tree.delete(*self.tree.get_children())
        for index, w in items:
            self.tree.insert("", "end", iid=str(index),
                             values=(index + 1, format_date(w.day), w.kind, w.exercise, w.duration,
                                     w.sets, w.reps, fmt_num(w.distance), w.calories))
        self.v_shown.set(f"Показано {len(items)} из {len(self.workouts)}")

    def _refresh_stats(self) -> None:
        s = compute_stats(self.workouts)
        self.tiles["count"].value.set(str(s.count))
        self.tiles["count"].sub.set("за всё время")
        self.tiles["total"].value.set(fmt_minutes(s.total_minutes))
        self.tiles["total"].sub.set(f"{s.total_minutes} мин")
        self.tiles["avg"].value.set(f"{fmt_num(s.avg_minutes, 1)} мин")
        self.tiles["avg"].sub.set("на тренировку")
        self.tiles["distance"].value.set(f"{fmt_num(s.total_distance)} км")
        self.tiles["distance"].sub.set("суммарно")
        self.tiles["calories"].value.set(str(s.total_calories))
        self.tiles["calories"].sub.set("ккал суммарно")

    def _refresh_goal(self) -> None:
        wp = week_progress(self.workouts, self.user.weekly_target)
        start, end = week_bounds(date.today())
        self.progress["value"] = wp.percent
        if wp.target <= 0:
            self.v_goal_text.set("Цель не задана")
        elif wp.done >= wp.target:
            self.v_goal_text.set(f"Цель выполнена: {wp.done} из {wp.target}")
        else:
            self.v_goal_text.set(f"{wp.done} из {wp.target} ({int(round(wp.percent))}%)")
        self.v_week_text.set(f"Текущая неделя: {start.strftime('%d.%m')} – {end.strftime('%d.%m')}")

    def _refresh_bmi(self) -> None:
        tile = self.tiles["bmi"]
        bmi = self.user.bmi()
        if bmi is None:
            tile.value.set("—")
            tile.sub.set("нужны рост и вес")
            tile.sub_label.configure(fg=MUTED)
            return
        category = bmi_category(bmi)
        tile.value.set(fmt_num(bmi, 1))
        tile.sub.set(category)
        tile.sub_label.configure(fg={"Нормальная масса": GREEN, "Ожирение": DANGER}.get(category, ORANGE))

    def refresh_all(self) -> None:
        self._refresh_table()
        self._refresh_stats()
        self._refresh_goal()
        self._refresh_bmi()
        if self.stats_window is not None:
            if self.stats_window.winfo_exists():
                self.stats_window.render()
            else:
                self.stats_window = None

    # ------------------------------------------------------------ файлы
    def _persist_user(self) -> bool:
        try:
            save_user(self.user_path, self.user)
            return True
        except StorageError as exc:
            messagebox.showerror("Ошибка сохранения", str(exc), parent=self.root)
            return False

    def _persist_workouts(self) -> bool:
        try:
            save_workouts(self.workouts_path, self.workouts)
            return True
        except StorageError as exc:
            messagebox.showerror("Ошибка сохранения", str(exc), parent=self.root)
            return False

    def _load_data(self) -> None:
        problems: List[str] = []
        try:
            self.user, p = load_user(self.user_path)
            problems += p
        except Exception as exc:                      # страховка от непредвиденных ошибок
            self.user = User()
            problems.append(f"Не удалось загрузить данные пользователя: {exc}")
        try:
            self.workouts, p = load_workouts(self.workouts_path)
            problems += p
        except Exception as exc:
            self.workouts = []
            problems.append(f"Не удалось загрузить историю тренировок: {exc}")
        self._fill_user_form()
        if problems:
            text = "\n\n".join(problems)
            self.root.after(300, lambda: messagebox.showwarning("Загрузка данных", text, parent=self.root))

    # ------------------------------------------------------------ окно статистики
    def _open_stats(self) -> None:
        if self.stats_window is not None and self.stats_window.winfo_exists():
            self.stats_window.render()
            self.stats_window.lift()
            self.stats_window.focus_set()
            return
        self.stats_window = StatsWindow(self)


class StatsWindow(tk.Toplevel):
    """Отдельное окно с подробной статистикой (Toplevel)."""

    def __init__(self, app: FitnessApp):
        super().__init__(app.root)
        self.app = app
        self.title("Подробная статистика")
        self.configure(bg=BG)
        self.geometry("600x720")
        self.minsize(520, 600)
        self.transient(app.root)
        self.holder = tk.Frame(self, bg=BG)
        self.holder.pack(fill="both", expand=True, padx=16, pady=14)
        self.render()

    @staticmethod
    def _section(parent, title: str, rows: Sequence[Tuple[str, str]]) -> None:
        card = Card(parent)
        card.pack(fill="x", pady=(0, 10))
        b = card.body
        b.columnconfigure(1, weight=1)
        make_label(b, title, "h2").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        for i, (key, value) in enumerate(rows, start=1):
            make_label(b, key, "base", MUTED).grid(row=i, column=0, sticky="w", pady=1)
            make_label(b, value, "bold").grid(row=i, column=1, sticky="e", pady=1, padx=(16, 0))

    def render(self) -> None:
        for child in self.holder.winfo_children():
            child.destroy()
        app = self.app
        u = app.user
        s = compute_stats(app.workouts)
        wp = week_progress(app.workouts, u.weekly_target)
        bmi = u.bmi()
        dash = "—"

        # кнопка закрытия упакована первой, чтобы она всегда оставалась видимой
        RoundButton(self.holder, "Закрыть", self.destroy, "secondary").pack(side="bottom", anchor="e")

        self._section(self.holder, "Пользователь", [
            ("Ф.И.О.", u.name or dash),
            ("Возраст", str(u.age) if u.age else dash),
            ("Пол", u.gender or dash),
            ("Рост", f"{fmt_num(u.height, 1)} см" if u.height else dash),
            ("Вес", f"{fmt_num(u.weight, 1)} кг" if u.weight else dash),
            ("Цель тренировок", u.goal or dash),
            ("ИМТ", fmt_num(bmi, 1) if bmi is not None else dash),
            ("Категория ИМТ", bmi_category(bmi) if bmi is not None else dash)])

        goal_text = f"{wp.done} из {wp.target} ({int(round(wp.percent))}%)" if u.weekly_target else "не задана"
        self._section(self.holder, "Тренировки", [
            ("Количество тренировок", str(s.count)),
            ("Популярный вид", s.popular_kind),
            ("Общая продолжительность", f"{fmt_minutes(s.total_minutes)} ({s.total_minutes} мин)"),
            ("Средняя продолжительность", f"{fmt_num(s.avg_minutes, 1)} мин"),
            ("Суммарное расстояние", f"{fmt_num(s.total_distance)} км"),
            ("Сожжено калорий", str(s.total_calories)),
            ("Цель на неделю", goal_text)])

        card = Card(self.holder, pad=12)
        card.pack(fill="both", expand=True, pady=(0, 10))
        b = card.body
        b.rowconfigure(1, weight=1)
        b.columnconfigure(0, weight=1)
        make_label(b, "По видам тренировок", "h2").grid(row=0, column=0, sticky="w", padx=4, pady=(0, 6))
        tree = ttk.Treeview(b, columns=("kind", "count", "minutes", "cal"), show="headings", height=4,
                            selectmode="none")
        for key, title, width, anchor in (("kind", "Вид", 170, "w"), ("count", "Раз", 60, "center"),
                                          ("minutes", "Минут", 80, "center"), ("cal", "Калории", 90, "center")):
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=width, anchor=anchor, stretch=(key == "kind"))
        for kind, count, minutes, cal in breakdown_by_kind(app.workouts):
            tree.insert("", "end", values=(kind, count, minutes, cal))
        tree.grid(row=1, column=0, sticky="nsew")


def main() -> None:
    root = tk.Tk()
    FitnessApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
