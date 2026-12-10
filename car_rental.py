# -*- coding: utf-8 -*-
"""
Практическое задание: «Прокат автомобилей» (Python + Tkinter)

Запуск:  python car_rental.py
Файлы данных (cars.csv, orders.csv) создаются автоматически рядом с программой
и загружаются при следующем запуске.

Соответствие заданиям:
  1  Главное окно, блоки LabelFrame ........ RentalApp._build_ui и _build_*_frame
  2  Данные клиента ......................... _build_client_frame
  3  Связанные Combobox (марка -> модель) ... _build_car_frame, on_brand_selected
  4  Каталог (13 авто, Treeview, скроллы) ... default_cars, _build_catalog_tab
  5  Срок аренды, try/except ................ check_period, refresh_calc
  6  Дополнительные услуги (Checkbutton) .... SERVICES, _build_calc_frame
  7  Расчёт стоимости и скидки .............. calc_cost
  8  Проверка данных (showerror) ............ submit_rental
  9  Оформление аренды ...................... submit_rental
 10  Таблица заказов ........................ _build_orders_tab
 11  Возврат автомобиля ..................... return_car
 12  Штраф за просрочку (150 % за день) ..... fine_for, return_car, warn_overdue
 13  Изменить / отменить / удалить / Toplevel edit_order, cancel_rental,
                                              delete_order, show_details
 14  Поиск и фильтры, «Показать все» ........ refresh_catalog, refresh_orders
 15  CSV, автозагрузка, try/except .......... read_csv, write_csv_atomic, save
"""

import csv
import os
import re
import shutil
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime, timedelta
from tkinter import messagebox, simpledialog, ttk

# ----------------------------------------------------------------------------
# Константы и справочники
# ----------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
CARS_FILE = os.path.join(APP_DIR, "cars.csv")
ORDERS_FILE = os.path.join(APP_DIR, "orders.csv")

DATE_FMT = "%d.%m.%Y"
CURRENCY = "тг"

CAR_FIELDS = ["brand", "model", "plate", "year", "color", "cls", "kpp", "price", "status"]
ORDER_FIELDS = [
    "id", "client", "iin", "phone", "license", "age", "experience",
    "brand", "model", "cls", "plate", "price", "start", "end", "days",
    "services", "base", "services_cost", "discount_percent", "discount",
    "fine", "total", "actual_return", "status",
]
CAR_INT_FIELDS = ("year", "price")
ORDER_INT_FIELDS = (
    "id", "age", "experience", "price", "days", "base", "services_cost",
    "discount_percent", "discount", "fine", "total",
)

CLASSES = ["Эконом", "Комфорт", "Бизнес", "Внедорожник"]
TRANSMISSIONS = ["Механика", "Автомат"]
ANY = "Любой"
ALL = "Все"

ST_FREE = "Свободен"
ST_RENTED = "Арендован"
OR_ACTIVE = "Активен"
OR_DONE = "Завершён"
OR_CANCEL = "Отменён"

# ключ: (название, цена, считается за каждые сутки?)
SERVICES = {
    "seat": ("Детское кресло", 1000, True),
    "navi": ("Навигатор", 1500, True),
    "driver": ("Дополнительный водитель", 2500, True),
    "insurance": ("Расширенная страховка", 3500, True),
    "delivery": ("Доставка автомобиля по адресу", 5000, False),
}

MIN_AGE = 21          # минимальный возраст клиента
MIN_EXPERIENCE = 2    # минимальный водительский стаж, лет
OVERDUE_RATE = 1.5    # штраф за день просрочки = 150 % суточной стоимости


# ----------------------------------------------------------------------------
# Вспомогательные функции (без интерфейса)
# ----------------------------------------------------------------------------
def money(value):
    """12500 -> '12 500 тг'."""
    return f"{int(value):,}".replace(",", " ") + f" {CURRENCY}"


def norm(text):
    """Строка без пробелов и регистра — для поиска."""
    return re.sub(r"\s+", "", str(text)).casefold()


def to_int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def parse_date(text, field="Дата"):
    """Строку ДД.ММ.ГГГГ -> date. Ошибка формата -> ValueError с понятным текстом."""
    try:
        return datetime.strptime(text.strip(), DATE_FMT).date()
    except ValueError:
        raise ValueError(
            f"{field}: введите дату в формате ДД.ММ.ГГГГ "
            f"(например, {date.today().strftime(DATE_FMT)})."
        )


def check_period(start_text, end_text, check_start_past=True):
    """Проверяет срок аренды. Возвращает (начало, возврат, число дней).

    * прошедшую дату выбрать нельзя;
    * дата возврата должна быть позже даты начала.
    """
    today = date.today()
    start = parse_date(start_text, "Дата начала")
    end = parse_date(end_text, "Дата возврата")
    if check_start_past and start < today:
        raise ValueError("Дата начала не может быть в прошлом.")
    if end < today:
        raise ValueError("Дата возврата не может быть в прошлом.")
    if end <= start:
        raise ValueError("Дата возврата должна быть позже даты начала.")
    return start, end, (end - start).days


def discount_percent(days):
    """5 % от 7 дней, 10 % от 14 дней, 15 % от 30 дней."""
    if days >= 30:
        return 15
    if days >= 14:
        return 10
    if days >= 7:
        return 5
    return 0


def calc_cost(days, price_per_day, service_keys):
    """Расчёт стоимости. Скидка считается от суммы «аренда + услуги»."""
    base = days * price_per_day
    services = 0
    for key in service_keys:
        _name, price, per_day = SERVICES[key]
        services += price * days if per_day else price
    pct = discount_percent(days)
    discount = round((base + services) * pct / 100)
    return {
        "base": base,
        "services": services,
        "pct": pct,
        "discount": discount,
        "total": base + services - discount,
    }


def fine_for(overdue_days, price_per_day):
    """Штраф: за каждый день просрочки 150 % суточной стоимости."""
    return round(overdue_days * price_per_day * OVERDUE_RATE)


def overdue_days(order, on_date=None):
    """Дней просрочки у активного заказа (0, если просрочки нет)."""
    if order["status"] != OR_ACTIVE:
        return 0
    on_date = on_date or date.today()
    try:
        end = datetime.strptime(order["end"], DATE_FMT).date()
    except ValueError:
        return 0
    return max(0, (on_date - end).days)


def default_cars():
    data = [
        ("Toyota", "Corolla", "412 KLM 02", 2021, "Серебристый", "Эконом", "Автомат", 15000),
        ("Toyota", "Camry", "777 ABC 01", 2022, "Чёрный", "Комфорт", "Автомат", 25000),
        ("Toyota", "Land Cruiser Prado", "101 PRD 01", 2022, "Белый", "Внедорожник", "Автомат", 45000),
        ("Hyundai", "Solaris", "238 SOL 02", 2020, "Белый", "Эконом", "Механика", 12000),
        ("Hyundai", "Solaris", "615 SLR 01", 2022, "Серый", "Эконом", "Автомат", 13500),
        ("Hyundai", "Elantra", "320 ELN 01", 2022, "Синий", "Комфорт", "Автомат", 20000),
        ("Kia", "Rio", "554 RIO 02", 2021, "Красный", "Эконом", "Механика", 12500),
        ("Kia", "K5", "889 KKF 01", 2023, "Серый", "Комфорт", "Автомат", 24000),
        ("Kia", "Sportage", "146 SPT 01", 2022, "Чёрный", "Внедорожник", "Автомат", 30000),
        ("Skoda", "Octavia", "273 OCT 02", 2021, "Серебристый", "Комфорт", "Механика", 18000),
        ("Mercedes-Benz", "E-Class", "999 MBE 01", 2022, "Чёрный", "Бизнес", "Автомат", 55000),
        ("BMW", "5 Series", "505 BMW 01", 2023, "Белый", "Бизнес", "Автомат", 60000),
        ("Lada", "Granta", "190 LDG 02", 2020, "Белый", "Эконом", "Механика", 8000),
    ]
    return [
        dict(zip(CAR_FIELDS, (b, m, p, y, c, cl, k, pr, ST_FREE)))
        for b, m, p, y, c, cl, k, pr in data
    ]


def car_from_row(row):
    car = {k: (row.get(k) or "").strip() for k in CAR_FIELDS}
    for k in CAR_INT_FIELDS:
        car[k] = to_int(car[k])
    if car["status"] not in (ST_FREE, ST_RENTED):
        car["status"] = ST_FREE
    return car


def order_from_row(row):
    order = {k: (row.get(k) or "").strip() for k in ORDER_FIELDS}
    for k in ORDER_INT_FIELDS:
        order[k] = to_int(order[k])
    if order["status"] not in (OR_ACTIVE, OR_DONE, OR_CANCEL):
        order["status"] = OR_ACTIVE
    return order


def make_order(order_id, person, car, start, end, service_keys):
    """Собирает запись заказа. person: dict с client, iin, phone, license, age, experience."""
    days = (end - start).days
    cost = calc_cost(days, car["price"], service_keys)
    return {
        "id": order_id,
        "client": person["client"],
        "iin": person["iin"],
        "phone": person["phone"],
        "license": person["license"],
        "age": person["age"],
        "experience": person["experience"],
        "brand": car["brand"],
        "model": car["model"],
        "cls": car["cls"],
        "plate": car["plate"],
        "price": car["price"],
        "start": start.strftime(DATE_FMT),
        "end": end.strftime(DATE_FMT),
        "days": days,
        "services": "|".join(service_keys),
        "base": cost["base"],
        "services_cost": cost["services"],
        "discount_percent": cost["pct"],
        "discount": cost["discount"],
        "fine": 0,
        "total": cost["total"],
        "actual_return": "",
        "status": OR_ACTIVE,
    }


def demo_orders(cars):
    """Два учебных заказа для первого запуска (виден статус «Арендован» и просрочка)."""
    today = date.today()
    by_key = {(c["brand"], c["model"]): c for c in cars}
    camry = by_key[("Toyota", "Camry")]
    rio = by_key[("Kia", "Rio")]
    return [
        make_order(
            1,
            {"client": "Иванов Иван Иванович", "iin": "900101300123",
             "phone": "+7 701 000 00 01", "license": "AB 123456", "age": 34, "experience": 10},
            camry, today - timedelta(days=10), today - timedelta(days=3), []),
        make_order(
            2,
            {"client": "Петрова Анна Сергеевна", "iin": "950505400456",
             "phone": "+7 702 000 00 02", "license": "CD 654321", "age": 29, "experience": 6},
            rio, today - timedelta(days=1), today + timedelta(days=4), ["seat"]),
    ]


# ----------------------------------------------------------------------------
# Работа с CSV (задание 15)
# ----------------------------------------------------------------------------
def read_csv(path, fields):
    """Читает CSV (разделитель «;», кодировка utf-8-sig). Ошибки пробрасываются наружу."""
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        header = reader.fieldnames or []
        missing = [name for name in fields if name not in header]
        if missing:
            raise ValueError("в файле нет столбцов: " + ", ".join(missing))
        return [dict(row) for row in reader]


def write_csv_atomic(path, fields, rows):
    """Безопасная запись: сначала во временный файл, затем подмена + копия .bak.

    Если запись не удалась, прежний файл остаётся нетронутым.
    """
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields, delimiter=";", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        if os.path.exists(path):
            try:
                shutil.copy2(path, path + ".bak")
            except OSError:
                pass  # резервная копия — бонус, её отсутствие не должно мешать записи
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


# ----------------------------------------------------------------------------
# Главное окно
# ----------------------------------------------------------------------------
class RentalApp(tk.Tk):
    CAT_COLS = [
        ("brand", "Марка", 115, "w"), ("model", "Модель", 140, "w"),
        ("plate", "Госномер", 100, "center"), ("year", "Год", 55, "center"),
        ("color", "Цвет", 100, "w"), ("cls", "Класс", 105, "w"),
        ("kpp", "КПП", 90, "w"), ("price", "Цена за сутки", 115, "e"),
        ("status", "Статус", 95, "center"),
    ]
    ORD_COLS = [
        ("client", "Клиент", 200, "w"), ("car", "Автомобиль", 175, "w"),
        ("plate", "Госномер", 100, "center"), ("start", "Дата начала", 100, "center"),
        ("end", "Дата возврата", 105, "center"), ("days", "Дней", 55, "center"),
        ("total", "Сумма", 115, "e"), ("status", "Статус", 95, "center"),
    ]

    # ------------------------------------------------------------------ init
    def __init__(self):
        super().__init__()
        self.title("Прокат автомобилей")
        width = min(1150, self.winfo_screenwidth() - 40)
        height = min(760, self.winfo_screenheight() - 80)
        self.geometry(f"{max(width, 850)}x{max(height, 600)}")
        self.minsize(850, 600)

        self.cars = []
        self.orders = []
        self.can_save = {"cars": True, "orders": True}
        self.load_errors = []
        self.selected_car = None
        self.no_match = False

        self._init_style()
        self._init_vars()
        self.load_data()
        self._build_ui()
        self.clear_form()
        self.refresh_all()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(400, self.startup_checks)

    def _init_style(self):
        style = ttk.Style(self)

        # обход известной ошибки Tk 8.6.9: цвет строк Treeview (tag_configure) не работал
        def fixed_map(option):
            return [e for e in style.map("Treeview", query_opt=option)
                    if e[:2] != ("!disabled", "!selected")]

        style.map("Treeview", foreground=fixed_map("foreground"),
                  background=fixed_map("background"))
        style.configure("Treeview", rowheight=24)

        base = tkfont.nametofont("TkDefaultFont")
        self.font_bold = base.copy()
        self.font_bold.configure(weight="bold")
        self.font_total = base.copy()
        self.font_total.configure(weight="bold", size=abs(int(base.cget("size"))) + 3)
        style.configure("Accent.TButton", font=self.font_bold, padding=(10, 6))

    def _init_vars(self):
        sv = tk.StringVar
        # клиент
        self.v_name, self.v_iin, self.v_phone = sv(), sv(), sv()
        self.v_license, self.v_age, self.v_exp = sv(), sv(), sv()
        # автомобиль и срок
        self.v_brand, self.v_model, self.v_cls, self.v_kpp = sv(), sv(), sv(), sv()
        self.v_start, self.v_end = sv(), sv()
        self.v_days_text, self.v_date_msg, self.v_car_text = sv(), sv(), sv()
        # услуги и расчёт
        self.service_vars = {key: tk.BooleanVar(value=False) for key in SERVICES}
        self.v_base, self.v_services = sv(value="—"), sv(value="—")
        self.v_discount_label, self.v_discount = sv(value="Скидка:"), sv(value="—")
        self.v_total = sv(value="—")
        # фильтры каталога
        self.v_c_search, self.v_c_brand = sv(), sv(value=ALL)
        self.v_c_cls, self.v_c_status = sv(value=ALL), sv(value=ALL)
        # фильтры заказов
        self.v_o_search, self.v_o_brand = sv(), sv(value=ALL)
        self.v_o_cls, self.v_o_status = sv(value=ALL), sv(value=ALL)
        self.v_status_bar = sv()

    # ------------------------------------------------------------ данные (15)
    def load_data(self):
        first_run = not os.path.exists(CARS_FILE) and not os.path.exists(ORDERS_FILE)
        orders_ok = True

        if os.path.exists(CARS_FILE):
            try:
                rows = read_csv(CARS_FILE, CAR_FIELDS)
                self.cars = [car_from_row(r) for r in rows
                             if (r.get("brand") or "").strip() and (r.get("plate") or "").strip()]
            except (OSError, ValueError, csv.Error) as err:
                self.can_save["cars"] = False
                self.load_errors.append(
                    f"Не удалось прочитать файл автомобилей:\n{CARS_FILE}\n\n{err}\n\n"
                    "Файл не будет перезаписан. Загружен стандартный каталог (только в памяти).")
        if not self.cars:
            self.cars = default_cars()

        if os.path.exists(ORDERS_FILE):
            try:
                rows = read_csv(ORDERS_FILE, ORDER_FIELDS)
                self.orders = [order_from_row(r) for r in rows
                               if (r.get("id") or "").strip() or (r.get("client") or "").strip()]
            except (OSError, ValueError, csv.Error) as err:
                orders_ok = False
                self.can_save["orders"] = False
                self.load_errors.append(
                    f"Не удалось прочитать файл заказов:\n{ORDERS_FILE}\n\n{err}\n\n"
                    "Файл не будет перезаписан, чтобы не потерять записи. "
                    "Исправьте или переименуйте файл и перезапустите программу.")
        elif first_run:
            self.orders = demo_orders(self.cars)

        # уникальные номера заказов
        seen = set()
        next_id = max([o["id"] for o in self.orders] + [0]) + 1
        for order in self.orders:
            if order["id"] <= 0 or order["id"] in seen:
                order["id"] = next_id
                next_id += 1
            seen.add(order["id"])

        # статусы автомобилей согласуем с активными заказами
        if orders_ok:
            active = {o["plate"] for o in self.orders if o["status"] == OR_ACTIVE}
            for car in self.cars:
                car["status"] = ST_RENTED if car["plate"] in active else ST_FREE

        if not os.path.exists(CARS_FILE):
            self.save("cars")
        if not os.path.exists(ORDERS_FILE):
            self.save("orders")

    def save(self, which):
        """Сохраняет 'cars' или 'orders'. True — успешно."""
        if not self.can_save[which]:
            return False
        path, fields, rows = ((CARS_FILE, CAR_FIELDS, self.cars) if which == "cars"
                              else (ORDERS_FILE, ORDER_FIELDS, self.orders))
        try:
            write_csv_atomic(path, fields, rows)
            return True
        except OSError as err:
            self.err(f"Не удалось сохранить файл:\n{path}\n\n{err}\n\n"
                     "Закройте файл в других программах (например, Excel). "
                     "Данные остались в программе и будут записаны при следующем действии.")
            return False

    def save_all(self):
        self.save("cars")
        self.save("orders")

    def on_close(self):
        self.save_all()
        self.destroy()

    def startup_checks(self):
        for text in self.load_errors:
            self.err(text)
        self.warn_overdue()

    # ------------------------------------------------------- маленькие помощники
    def err(self, text):
        messagebox.showerror("Ошибка", text, parent=self)

    def brands(self):
        return sorted({c["brand"] for c in self.cars})

    def models_for(self, brand):
        return sorted({c["model"] for c in self.cars if c["brand"] == brand})

    def car_by_plate(self, plate):
        for car in self.cars:
            if car["plate"] == plate:
                return car
        return None

    def order_by_id(self, order_id):
        for order in self.orders:
            if str(order["id"]) == str(order_id):
                return order
        return None

    def selected_order(self):
        sel = self.tree_orders.selection()
        if not sel:
            messagebox.showinfo("Заказы", "Сначала выберите заказ в таблице.", parent=self)
            return None
        return self.order_by_id(sel[0])

    # --------------------------------------------------------- интерфейс (1–3,6)
    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = ttk.Frame(self, padding=(8, 8, 8, 0))
        top.grid(row=0, column=0, sticky="ew")
        for col in range(3):
            top.columnconfigure(col, weight=1, uniform="top")
        self._build_client_frame(top).grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._build_car_frame(top).grid(row=0, column=1, sticky="nsew", padx=3)
        self._build_calc_frame(top).grid(row=0, column=2, sticky="nsew", padx=(6, 0))

        notebook = ttk.Notebook(self)
        notebook.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        self._build_catalog_tab(notebook)
        self._build_orders_tab(notebook)

        ttk.Label(self, textvariable=self.v_status_bar, relief="sunken",
                  anchor="w", padding=(8, 2)).grid(row=2, column=0, sticky="ew")

        # реакция на изменения — подключаем, когда все виджеты уже созданы
        self.v_start.trace_add("write", lambda *_: self.refresh_calc())
        self.v_end.trace_add("write", lambda *_: self.refresh_calc())
        for var in (self.v_c_search, self.v_c_brand, self.v_c_cls, self.v_c_status):
            var.trace_add("write", lambda *_: self.refresh_catalog())
        for var in (self.v_o_search, self.v_o_brand, self.v_o_cls, self.v_o_status):
            var.trace_add("write", lambda *_: self.refresh_orders())

    def _build_client_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Клиент ", padding=8)
        frame.columnconfigure(1, weight=1)

        digits12 = (self.register(lambda s: re.fullmatch(r"\d{0,12}", s, re.ASCII) is not None), "%P")
        rows = [
            ("Ф. И. О.*", self.v_name, None),
            ("ИИН (12 цифр)*", self.v_iin, digits12),
            ("Телефон*", self.v_phone, None),
            ("№ вод. удостоверения*", self.v_license, None),
        ]
        self.w = {}
        for r, (label, var, vcmd) in enumerate(rows):
            ttk.Label(frame, text=label).grid(row=r, column=0, sticky="w", pady=3)
            entry = ttk.Entry(frame, textvariable=var)
            if vcmd:
                entry.configure(validate="key", validatecommand=vcmd)
            entry.grid(row=r, column=1, sticky="ew", padx=(8, 0), pady=3)
            self.w[label] = entry
        self.w["name"], self.w["iin"] = self.w["Ф. И. О.*"], self.w["ИИН (12 цифр)*"]
        self.w["phone"], self.w["license"] = self.w["Телефон*"], self.w["№ вод. удостоверения*"]

        ttk.Label(frame, text="Возраст*").grid(row=4, column=0, sticky="w", pady=3)
        self.w["age"] = ttk.Spinbox(frame, from_=0, to=99, width=8, textvariable=self.v_age)
        self.w["age"].grid(row=4, column=1, sticky="w", padx=(8, 0), pady=3)

        ttk.Label(frame, text="Вод. стаж, лет*").grid(row=5, column=0, sticky="w", pady=3)
        self.w["exp"] = ttk.Spinbox(frame, from_=0, to=80, width=8, textvariable=self.v_exp)
        self.w["exp"].grid(row=5, column=1, sticky="w", padx=(8, 0), pady=3)

        ttk.Label(frame, text="* — обязательные поля", foreground="#6b7280").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        return frame

    def _build_car_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Автомобиль и срок аренды ", padding=8)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Марка*").grid(row=0, column=0, sticky="w", pady=3)
        self.cb_brand = ttk.Combobox(frame, textvariable=self.v_brand, state="readonly",
                                     values=self.brands())
        self.cb_brand.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.cb_brand.bind("<<ComboboxSelected>>", self.on_brand_selected)

        ttk.Label(frame, text="Модель*").grid(row=1, column=0, sticky="w", pady=3)
        self.cb_model = ttk.Combobox(frame, textvariable=self.v_model, state="readonly", values=[])
        self.cb_model.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.cb_model.bind("<<ComboboxSelected>>", self.on_car_params_changed)

        ttk.Label(frame, text="Класс").grid(row=2, column=0, sticky="w", pady=3)
        self.cb_cls = ttk.Combobox(frame, textvariable=self.v_cls, state="readonly",
                                   values=[ANY] + CLASSES)
        self.cb_cls.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.cb_cls.bind("<<ComboboxSelected>>", self.on_car_params_changed)

        ttk.Label(frame, text="Коробка передач").grid(row=3, column=0, sticky="w", pady=3)
        self.cb_kpp = ttk.Combobox(frame, textvariable=self.v_kpp, state="readonly",
                                   values=[ANY] + TRANSMISSIONS)
        self.cb_kpp.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.cb_kpp.bind("<<ComboboxSelected>>", self.on_car_params_changed)

        self.lbl_car = ttk.Label(frame, textvariable=self.v_car_text, wraplength=270,
                                 font=self.font_bold)
        self.lbl_car.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 6))

        ttk.Label(frame, text="Дата начала*").grid(row=5, column=0, sticky="w", pady=3)
        self.w["start"] = ttk.Entry(frame, textvariable=self.v_start, width=14)
        self.w["start"].grid(row=5, column=1, sticky="w", padx=(8, 0), pady=3)

        ttk.Label(frame, text="Дата возврата*").grid(row=6, column=0, sticky="w", pady=3)
        self.w["end"] = ttk.Entry(frame, textvariable=self.v_end, width=14)
        self.w["end"].grid(row=6, column=1, sticky="w", padx=(8, 0), pady=3)

        ttk.Label(frame, textvariable=self.v_days_text, font=self.font_bold).grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(frame, textvariable=self.v_date_msg, foreground="#b91c1c",
                  wraplength=270).grid(row=8, column=0, columnspan=2, sticky="w")
        return frame

    def _build_calc_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Услуги и расчёт ", padding=8)
        frame.columnconfigure(0, weight=1)

        for r, (key, (name, price, per_day)) in enumerate(SERVICES.items()):
            ttk.Checkbutton(frame, text=name, variable=self.service_vars[key],
                            command=self.refresh_calc).grid(row=r, column=0, sticky="w", pady=1)
            suffix = "/сут." if per_day else " разово"
            ttk.Label(frame, text=money(price) + suffix, foreground="#6b7280").grid(
                row=r, column=1, sticky="e", padx=(8, 0))

        ttk.Separator(frame).grid(row=5, column=0, columnspan=2, sticky="ew", pady=6)

        def line(row, label=None, label_var=None, value_var=None, font=None):
            lbl = (ttk.Label(frame, textvariable=label_var) if label_var
                   else ttk.Label(frame, text=label))
            lbl.grid(row=row, column=0, sticky="w")
            val = ttk.Label(frame, textvariable=value_var)
            if font:
                lbl.configure(font=font)
                val.configure(font=font)
            val.grid(row=row, column=1, sticky="e", padx=(8, 0))

        line(6, "Основная стоимость:", value_var=self.v_base)
        line(7, "Дополнительные услуги:", value_var=self.v_services)
        line(8, label_var=self.v_discount_label, value_var=self.v_discount)
        line(9, "Итого:", value_var=self.v_total, font=self.font_total)

        buttons = ttk.Frame(frame)
        buttons.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        buttons.columnconfigure(0, weight=1)
        ttk.Button(buttons, text="Оформить аренду", style="Accent.TButton",
                   command=self.submit_rental).grid(row=0, column=0, sticky="ew")
        ttk.Button(buttons, text="Очистить", command=self.clear_form).grid(
            row=0, column=1, padx=(6, 0))
        return frame

    # ------------------------------------------------------ каталог и заказы (4,10,14)
    def _make_tree(self, parent, columns, height=8):
        holder = ttk.Frame(parent)
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        tree = ttk.Treeview(holder, columns=[c[0] for c in columns],
                            show="headings", height=height, selectmode="browse")
        for cid, title, width, anchor in columns:
            tree.heading(cid, text=title)
            tree.column(cid, width=width, minwidth=45, anchor=anchor, stretch=True)
        vbar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        hbar = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        return holder, tree

    def _filter_bar(self, parent, search_label, v_search, v_brand, v_cls, v_status,
                    statuses, reset_cmd):
        bar = ttk.Frame(parent)
        ttk.Label(bar, text=search_label).pack(side="left")
        ttk.Entry(bar, textvariable=v_search, width=22).pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Марка:").pack(side="left")
        brand_cb = ttk.Combobox(bar, textvariable=v_brand, state="readonly", width=13,
                                values=[ALL] + self.brands())
        brand_cb.pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Класс:").pack(side="left")
        ttk.Combobox(bar, textvariable=v_cls, state="readonly", width=12,
                     values=[ALL] + CLASSES).pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Статус:").pack(side="left")
        ttk.Combobox(bar, textvariable=v_status, state="readonly", width=11,
                     values=[ALL] + statuses).pack(side="left", padx=(4, 10))
        ttk.Button(bar, text="Показать все", command=reset_cmd).pack(side="left")
        return bar

    def _build_catalog_tab(self, notebook):
        tab = ttk.Frame(notebook, padding=6)
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        notebook.add(tab, text="  Каталог автомобилей  ")

        self._filter_bar(tab, "Поиск (госномер, модель):", self.v_c_search, self.v_c_brand,
                         self.v_c_cls, self.v_c_status, [ST_FREE, ST_RENTED],
                         self.reset_catalog_filters).grid(row=0, column=0, sticky="ew")
        ttk.Label(tab, text="Выберите строку — автомобиль подставится в форму аренды.",
                  foreground="#6b7280").grid(row=1, column=0, sticky="w", pady=(4, 4))
        holder, self.tree_cars = self._make_tree(tab, self.CAT_COLS)
        holder.grid(row=2, column=0, sticky="nsew")
        self.tree_cars.tag_configure("rented", foreground="#b45309")
        self.tree_cars.bind("<<TreeviewSelect>>", self.on_catalog_select)

    def _build_orders_tab(self, notebook):
        tab = ttk.Frame(notebook, padding=6)
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        notebook.add(tab, text="  Заказы  ")

        self._filter_bar(tab, "Поиск (Ф. И. О., госномер):", self.v_o_search, self.v_o_brand,
                         self.v_o_cls, self.v_o_status, [OR_ACTIVE, OR_DONE, OR_CANCEL],
                         self.reset_order_filters).grid(row=0, column=0, sticky="ew")

        actions = ttk.Frame(tab)
        actions.grid(row=1, column=0, sticky="ew", pady=6)
        for text, cmd in (("Оформить возврат", self.return_car),
                          ("Изменить заказ", self.edit_order),
                          ("Отменить аренду", self.cancel_rental),
                          ("Удалить запись", self.delete_order),
                          ("Подробности", self.show_details)):
            ttk.Button(actions, text=text, command=cmd).pack(side="left", padx=(0, 6))
        ttk.Label(actions, text="Красным выделены просроченные аренды.",
                  foreground="#b91c1c").pack(side="left", padx=(10, 0))

        holder, self.tree_orders = self._make_tree(tab, self.ORD_COLS)
        holder.grid(row=2, column=0, sticky="nsew")
        self.tree_orders.tag_configure("overdue", background="#fde2e2", foreground="#9b1c1c")
        self.tree_orders.tag_configure("done", foreground="#4b5563")
        self.tree_orders.tag_configure("cancel", foreground="#9ca3af")
        self.tree_orders.bind("<Double-1>", lambda _e: self.show_details())

    # ------------------------------------------------------- выбор автомобиля (3)
    def on_brand_selected(self, _event=None):
        self.cb_model["values"] = self.models_for(self.v_brand.get())
        self.v_model.set("")
        self.on_car_params_changed()

    def on_car_params_changed(self, _event=None):
        self.selected_car = self.find_car()
        self.refresh_calc()

    def find_car(self):
        """Подбирает автомобиль по марке, модели, классу и КПП (свободный — в приоритете)."""
        brand, model = self.v_brand.get(), self.v_model.get()
        self.no_match = False
        if not brand or not model:
            return None
        cls, kpp = self.v_cls.get(), self.v_kpp.get()
        found = [c for c in self.cars
                 if c["brand"] == brand and c["model"] == model
                 and (cls in ("", ANY) or c["cls"] == cls)
                 and (kpp in ("", ANY) or c["kpp"] == kpp)]
        if not found:
            self.no_match = True
            return None
        free = [c for c in found if c["status"] == ST_FREE]
        return (free or found)[0]

    def on_catalog_select(self, _event=None):
        sel = self.tree_cars.selection()
        if not sel:
            return
        car = self.cars[int(sel[0][3:])]
        self.v_brand.set(car["brand"])
        self.cb_model["values"] = self.models_for(car["brand"])
        self.v_model.set(car["model"])
        self.v_cls.set(car["cls"])
        self.v_kpp.set(car["kpp"])
        self.no_match = False
        self.selected_car = car
        self.refresh_calc()

    # -------------------------------------------------------- расчёт (5, 7)
    def selected_services(self):
        return [key for key, var in self.service_vars.items() if var.get()]

    def refresh_calc(self):
        car = self.selected_car

        # информация о выбранном автомобиле
        if car:
            self.v_car_text.set(f"{car['plate']} · {money(car['price'])}/сут. · {car['status']}")
            self.lbl_car.configure(foreground="#15803d" if car["status"] == ST_FREE else "#b91c1c")
        elif self.no_match:
            self.v_car_text.set("Нет автомобилей с такими параметрами")
            self.lbl_car.configure(foreground="#b91c1c")
        else:
            self.v_car_text.set("Автомобиль не выбран")
            self.lbl_car.configure(foreground="#6b7280")

        # срок аренды
        days, message = None, ""
        start_text, end_text = self.v_start.get().strip(), self.v_end.get().strip()
        if start_text and end_text:
            try:
                _start, _end, days = check_period(start_text, end_text)
            except ValueError as err:
                message = str(err)
        self.v_days_text.set(f"Дней аренды: {days}" if days else "Дней аренды: —")
        self.v_date_msg.set(message)

        # стоимость
        if car and days:
            cost = calc_cost(days, car["price"], self.selected_services())
            self.v_base.set(money(cost["base"]))
            self.v_services.set(money(cost["services"]))
            self.v_discount_label.set(f"Скидка ({cost['pct']}%):")
            self.v_discount.set("− " + money(cost["discount"]) if cost["discount"] else money(0))
            self.v_total.set(money(cost["total"]))
        else:
            self.v_base.set("—")
            self.v_services.set("—")
            self.v_discount_label.set("Скидка:")
            self.v_discount.set("—")
            self.v_total.set("—")

    # ----------------------------------------------- проверка и оформление (8, 9)
    def submit_rental(self):
        name, iin = self.v_name.get().strip(), self.v_iin.get().strip()
        phone, lic = self.v_phone.get().strip(), self.v_license.get().strip()

        # 1. обязательные поля
        required = [
            ("Ф. И. О.", name, "name"), ("ИИН", iin, "iin"), ("Телефон", phone, "phone"),
            ("Номер водительского удостоверения", lic, "license"),
            ("Возраст", self.v_age.get().strip(), "age"),
            ("Водительский стаж", self.v_exp.get().strip(), "exp"),
            ("Дата начала", self.v_start.get().strip(), "start"),
            ("Дата возврата", self.v_end.get().strip(), "end"),
        ]
        missing = [(label, key) for label, value, key in required if not value]
        if missing:
            self.err("Заполните обязательные поля:\n• " + "\n• ".join(m[0] for m in missing))
            self.w[missing[0][1]].focus_set()
            return

        # 2. ИИН, имя, телефон
        if re.fullmatch(r"\d{12}", iin, re.ASCII) is None:
            self.err("ИИН должен содержать ровно 12 цифр.")
            self.w["iin"].focus_set()
            return
        if re.fullmatch(r"[A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі.\-'\s]+", name) is None:
            self.err("Ф. И. О. должно состоять из букв (без цифр и спецсимволов).")
            self.w["name"].focus_set()
            return
        if len(re.sub(r"\D", "", phone)) < 10:
            self.err("Номер телефона указан неверно: нужно не менее 10 цифр.")
            self.w["phone"].focus_set()
            return

        # 3. возраст и стаж
        try:
            age = int(self.v_age.get())
            experience = int(self.v_exp.get())
        except ValueError:
            self.err("Возраст и водительский стаж должны быть целыми числами.")
            self.w["age"].focus_set()
            return
        if age < MIN_AGE:
            self.err(f"Клиент должен быть не младше {MIN_AGE} года.")
            self.w["age"].focus_set()
            return
        if experience < MIN_EXPERIENCE:
            self.err(f"Водительский стаж должен быть не менее {MIN_EXPERIENCE} лет.")
            self.w["exp"].focus_set()
            return

        # 4. автомобиль
        car = self.selected_car
        if car is None:
            self.err("Выберите автомобиль: марку и модель (или строку в каталоге).")
            self.cb_brand.focus_set()
            return
        if car["status"] != ST_FREE:
            self.err(f"Автомобиль {car['brand']} {car['model']} ({car['plate']}) уже арендован.\n"
                     "Выберите свободный автомобиль.")
            return

        # 5. даты
        try:
            start, end, days = check_period(self.v_start.get(), self.v_end.get())
        except ValueError as err:
            self.err(str(err))
            self.w["start"].focus_set()
            return

        # оформление
        keys = self.selected_services()
        order_id = max([o["id"] for o in self.orders] + [0]) + 1
        person = {"client": name, "iin": iin, "phone": phone, "license": lic,
                  "age": age, "experience": experience}
        order = make_order(order_id, person, car, start, end, keys)
        self.orders.append(order)
        car["status"] = ST_RENTED
        self.save_all()
        self.refresh_all()

        messagebox.showinfo(
            "Аренда оформлена",
            f"Заказ №{order_id} оформлен.\n\n"
            f"Клиент: {name}\n"
            f"Автомобиль: {car['brand']} {car['model']} ({car['plate']})\n"
            f"Срок: {order['start']} — {order['end']} ({days} дн.)\n"
            f"Скидка: {order['discount_percent']}%\n"
            f"Итого к оплате: {money(order['total'])}",
            parent=self)
        self.clear_form()

    def clear_form(self):
        for var in (self.v_name, self.v_iin, self.v_phone, self.v_license,
                    self.v_age, self.v_exp, self.v_brand, self.v_model, self.v_end):
            var.set("")
        self.cb_model["values"] = []
        self.v_cls.set(ANY)
        self.v_kpp.set(ANY)
        self.v_start.set(date.today().strftime(DATE_FMT))
        for var in self.service_vars.values():
            var.set(False)
        self.selected_car = None
        self.no_match = False
        self.refresh_calc()

    # --------------------------------------------------- таблицы и фильтры (4, 10, 14)
    def refresh_all(self):
        self.refresh_catalog()
        self.refresh_orders()

    def refresh_catalog(self):
        tree = self.tree_cars
        tree.delete(*tree.get_children())
        query = norm(self.v_c_search.get())
        for index, car in enumerate(self.cars):
            if query and query not in norm(car["plate"]) \
                    and query not in norm(car["brand"] + car["model"]):
                continue
            if self.v_c_brand.get() not in ("", ALL) and car["brand"] != self.v_c_brand.get():
                continue
            if self.v_c_cls.get() not in ("", ALL) and car["cls"] != self.v_c_cls.get():
                continue
            if self.v_c_status.get() not in ("", ALL) and car["status"] != self.v_c_status.get():
                continue
            tree.insert("", "end", iid=f"car{index}", values=(
                car["brand"], car["model"], car["plate"], car["year"], car["color"],
                car["cls"], car["kpp"], money(car["price"]), car["status"]),
                tags=("rented",) if car["status"] == ST_RENTED else ())
        self.update_status_bar()

    def refresh_orders(self):
        tree = self.tree_orders
        tree.delete(*tree.get_children())
        query_text = self.v_o_search.get().strip()
        query_name, query_plate = query_text.casefold(), norm(query_text)
        for order in reversed(self.orders):
            if query_text and query_name not in order["client"].casefold() \
                    and query_plate not in norm(order["plate"]):
                continue
            if self.v_o_brand.get() not in ("", ALL) and order["brand"] != self.v_o_brand.get():
                continue
            if self.v_o_cls.get() not in ("", ALL) and order["cls"] != self.v_o_cls.get():
                continue
            if self.v_o_status.get() not in ("", ALL) and order["status"] != self.v_o_status.get():
                continue
            if overdue_days(order):
                tag = "overdue"
            elif order["status"] == OR_DONE:
                tag = "done"
            elif order["status"] == OR_CANCEL:
                tag = "cancel"
            else:
                tag = ""
            tree.insert("", "end", iid=str(order["id"]), values=(
                order["client"], f"{order['brand']} {order['model']}", order["plate"],
                order["start"], order["end"], order["days"], money(order["total"]),
                order["status"]), tags=(tag,) if tag else ())
        self.update_status_bar()

    def reset_catalog_filters(self):
        self.v_c_search.set("")
        self.v_c_brand.set(ALL)
        self.v_c_cls.set(ALL)
        self.v_c_status.set(ALL)

    def reset_order_filters(self):
        self.v_o_search.set("")
        self.v_o_brand.set(ALL)
        self.v_o_cls.set(ALL)
        self.v_o_status.set(ALL)

    def update_status_bar(self):
        free = sum(1 for c in self.cars if c["status"] == ST_FREE)
        active = sum(1 for o in self.orders if o["status"] == OR_ACTIVE)
        late = sum(1 for o in self.orders if overdue_days(o))
        self.v_status_bar.set(
            f"Автомобилей: {len(self.cars)} (свободно: {free})   |   "
            f"Заказов: {len(self.orders)} (активных: {active}, просрочено: {late})")

    # ------------------------------------------------------- возврат и штраф (11, 12)
    def warn_overdue(self):
        lines = []
        for order in self.orders:
            days = overdue_days(order)
            if days:
                fine = fine_for(days, order["price"])
                lines.append(f"• №{order['id']} {order['client']} — {order['brand']} "
                             f"{order['model']} ({order['plate']}): просрочка {days} дн., "
                             f"штраф на сегодня {money(fine)}")
        if lines:
            messagebox.showwarning(
                "Просрочка аренды",
                "Есть автомобили, не возвращённые в срок:\n\n" + "\n".join(lines),
                parent=self)

    def return_car(self):
        order = self.selected_order()
        if order is None:
            return
        if order["status"] == OR_DONE:
            self.err("Возврат по этому заказу уже оформлен.")
            return
        if order["status"] == OR_CANCEL:
            self.err("Аренда отменена — оформить возврат нельзя.")
            return

        start = parse_date(order["start"])
        end = parse_date(order["end"])
        while True:
            text = simpledialog.askstring(
                "Возврат автомобиля",
                f"Заказ №{order['id']}, плановый возврат: {order['end']}\n\n"
                "Дата фактического возврата (ДД.ММ.ГГГГ):",
                initialvalue=date.today().strftime(DATE_FMT), parent=self)
            if text is None:
                return
            try:
                actual = parse_date(text, "Дата возврата")
                if actual < start:
                    raise ValueError("Фактическая дата возврата не может быть раньше "
                                     "даты начала аренды.")
                break
            except ValueError as err:
                self.err(str(err))

        late = max(0, (actual - end).days)
        fine = fine_for(late, order["price"])
        order["fine"] = fine
        order["total"] = order["base"] + order["services_cost"] - order["discount"] + fine
        order["actual_return"] = actual.strftime(DATE_FMT)
        order["status"] = OR_DONE
        car = self.car_by_plate(order["plate"])
        if car:
            car["status"] = ST_FREE
        self.save_all()
        self.refresh_all()

        if late:
            messagebox.showwarning(
                "Просрочка аренды",
                f"Автомобиль возвращён с опозданием: {late} дн.\n"
                f"Штраф: {late} × 150% × {money(order['price'])} = {money(fine)}\n\n"
                f"Итоговая сумма с учётом штрафа: {money(order['total'])}",
                parent=self)
        else:
            messagebox.showinfo(
                "Возврат оформлен",
                f"Автомобиль {order['plate']} возвращён.\nИтоговая сумма: {money(order['total'])}",
                parent=self)

    # ---------------------------------------------------- управление заказами (13)
    def cancel_rental(self):
        order = self.selected_order()
        if order is None:
            return
        if order["status"] != OR_ACTIVE:
            self.err("Отменить можно только активную аренду.")
            return
        if not messagebox.askyesno(
                "Отмена аренды",
                f"Отменить аренду по заказу №{order['id']} ({order['client']})?\n"
                "Автомобиль снова станет свободным.", parent=self):
            return
        order["status"] = OR_CANCEL
        car = self.car_by_plate(order["plate"])
        if car:
            car["status"] = ST_FREE
        self.save_all()
        self.refresh_all()

    def delete_order(self):
        order = self.selected_order()
        if order is None:
            return
        extra = ("\nЗаказ активен — автомобиль будет освобождён."
                 if order["status"] == OR_ACTIVE else "")
        if not messagebox.askyesno(
                "Удаление записи",
                f"Удалить заказ №{order['id']} ({order['client']}, {order['plate']})?{extra}",
                icon="warning", parent=self):
            return
        if order["status"] == OR_ACTIVE:
            car = self.car_by_plate(order["plate"])
            if car:
                car["status"] = ST_FREE
        self.orders.remove(order)
        self.save_all()
        self.refresh_all()

    def _modal(self, title):
        win = tk.Toplevel(self)
        win.title(title)
        win.transient(self)
        win.resizable(False, False)
        win.geometry(f"+{self.winfo_rootx() + 120}+{self.winfo_rooty() + 90}")
        try:
            win.wait_visibility()
            win.grab_set()
        except tk.TclError:
            pass
        return win

    def edit_order(self):
        order = self.selected_order()
        if order is None:
            return
        if order["status"] != OR_ACTIVE:
            self.err("Изменять можно только активные заказы.")
            return

        win = self._modal(f"Изменение заказа №{order['id']}")
        body = ttk.Frame(win, padding=12)
        body.grid(row=0, column=0)

        v_name = tk.StringVar(value=order["client"])
        v_phone = tk.StringVar(value=order["phone"])
        v_lic = tk.StringVar(value=order["license"])
        v_end = tk.StringVar(value=order["end"])
        current = order["services"].split("|") if order["services"] else []
        svc = {key: tk.BooleanVar(value=key in current) for key in SERVICES}

        for r, (label, var) in enumerate((("Ф. И. О.", v_name), ("Телефон", v_phone),
                                          ("№ вод. удостоверения", v_lic))):
            ttk.Label(body, text=label).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(body, textvariable=var, width=30).grid(row=r, column=1, sticky="ew",
                                                             padx=(8, 0), pady=3)
        ttk.Label(body, text="Автомобиль").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Label(body, text=f"{order['brand']} {order['model']} ({order['plate']})").grid(
            row=3, column=1, sticky="w", padx=(8, 0))
        ttk.Label(body, text="Дата начала").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Label(body, text=order["start"]).grid(row=4, column=1, sticky="w", padx=(8, 0))
        ttk.Label(body, text="Дата возврата").grid(row=5, column=0, sticky="w", pady=3)
        ttk.Entry(body, textvariable=v_end, width=14).grid(row=5, column=1, sticky="w",
                                                           padx=(8, 0), pady=3)

        result = ttk.Label(body, font=self.font_bold, wraplength=330)

        def recalc(*_):
            try:
                _s, _e, d = check_period(order["start"], v_end.get(), check_start_past=False)
                c = calc_cost(d, order["price"], [k for k, v in svc.items() if v.get()])
                result.configure(text=f"Дней: {d}   Скидка: {c['pct']}%   "
                                      f"Итого: {money(c['total'])}", foreground="#111827")
            except ValueError as err:
                result.configure(text=str(err), foreground="#b91c1c")

        for i, (key, (name, price, per_day)) in enumerate(SERVICES.items()):
            ttk.Checkbutton(body, text=f"{name} — {money(price)}{'/сут.' if per_day else ''}",
                            variable=svc[key], command=recalc).grid(
                row=6 + i, column=0, columnspan=2, sticky="w")
        result.grid(row=11, column=0, columnspan=2, sticky="w", pady=(8, 4))
        v_end.trace_add("write", recalc)
        recalc()

        def save_changes():
            name, phone, lic = v_name.get().strip(), v_phone.get().strip(), v_lic.get().strip()
            if not name or not phone or not lic:
                messagebox.showerror("Ошибка", "Ф. И. О., телефон и номер удостоверения "
                                               "обязательны.", parent=win)
                return
            if len(re.sub(r"\D", "", phone)) < 10:
                messagebox.showerror("Ошибка", "Номер телефона указан неверно: "
                                               "нужно не менее 10 цифр.", parent=win)
                return
            try:
                _s, end, d = check_period(order["start"], v_end.get(), check_start_past=False)
            except ValueError as err:
                messagebox.showerror("Ошибка", str(err), parent=win)
                return
            keys = [k for k, v in svc.items() if v.get()]
            cost = calc_cost(d, order["price"], keys)
            order.update({
                "client": name, "phone": phone, "license": lic,
                "end": end.strftime(DATE_FMT), "days": d, "services": "|".join(keys),
                "base": cost["base"], "services_cost": cost["services"],
                "discount_percent": cost["pct"], "discount": cost["discount"],
                "total": cost["total"],
            })
            self.save_all()
            self.refresh_all()
            win.destroy()

        btns = ttk.Frame(body)
        btns.grid(row=12, column=0, columnspan=2, sticky="e", pady=(6, 0))
        ttk.Button(btns, text="Сохранить", style="Accent.TButton",
                   command=save_changes).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Отмена", command=win.destroy).pack(side="left")

    def show_details(self):
        order = self.selected_order()
        if order is None:
            return
        win = self._modal(f"Заказ №{order['id']} — подробности")
        body = ttk.Frame(win, padding=12)
        body.grid(row=0, column=0)

        names = [SERVICES[k][0] for k in order["services"].split("|") if k in SERVICES]
        late = overdue_days(order)
        rows = [
            ("Клиент", order["client"]),
            ("ИИН", order["iin"]),
            ("Телефон", order["phone"]),
            ("Водительское удостоверение", order["license"]),
            ("Возраст / стаж", f"{order['age']} лет / {order['experience']} лет"),
            ("Автомобиль", f"{order['brand']} {order['model']} ({order['cls']})"),
            ("Госномер", order["plate"]),
            ("Цена за сутки", money(order["price"])),
            ("Срок аренды", f"{order['start']} — {order['end']} ({order['days']} дн.)"),
            ("Фактический возврат", order["actual_return"] or "—"),
            ("Дополнительные услуги", ", ".join(names) if names else "нет"),
            ("Основная стоимость", money(order["base"])),
            ("Услуги", money(order["services_cost"])),
            (f"Скидка ({order['discount_percent']}%)", "− " + money(order["discount"])),
            ("Штраф за просрочку", money(order["fine"])),
            ("Итого", money(order["total"])),
            ("Статус заказа", order["status"]),
        ]
        for r, (label, value) in enumerate(rows):
            bold = label in ("Итого", "Статус заказа")
            ttk.Label(body, text=label + ":", foreground="#6b7280").grid(
                row=r, column=0, sticky="w", pady=1)
            ttk.Label(body, text=value, font=self.font_bold if bold else None).grid(
                row=r, column=1, sticky="w", padx=(12, 0), pady=1)
        row = len(rows)
        if late:
            ttk.Label(body, foreground="#b91c1c", font=self.font_bold, wraplength=380,
                      text=f"Внимание: аренда просрочена на {late} дн. Штраф на сегодня — "
                           f"{money(fine_for(late, order['price']))}.").grid(
                row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))
            row += 1
        ttk.Button(body, text="Закрыть", command=win.destroy).grid(
            row=row, column=0, columnspan=2, sticky="e", pady=(10, 0))


if __name__ == "__main__":
    RentalApp().mainloop()
