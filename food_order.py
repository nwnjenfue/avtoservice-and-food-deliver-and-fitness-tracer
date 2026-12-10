# -*- coding: utf-8 -*-
"""
Практическое задание: «Система заказа еды» (Python + Tkinter)

Запуск:  python food_order.py
Файлы menu.csv и orders.csv создаются автоматически рядом с программой и
загружаются при следующем запуске. Электронные чеки сохраняются в папку receipts/.

Соответствие заданиям:
  1  Главное окно, блоки LabelFrame ............ FoodApp._build_ui
  2  Данные клиента (Entry + Text) ............. _build_checkout_frame
  3  Меню из 21 блюда, 5 категорий .............. default_menu
  4  Treeview меню + полоса прокрутки ........... _build_menu_frame
  5  Поиск, фильтры, «Показать всё» ............. refresh_menu, reset_menu_filters
  6  Параметры позиции (кол-во, размер, пожелания) _build_menu_frame, on_menu_select
  7  Добавки (Checkbutton) ...................... ADDONS
  8  Добавить в корзину, объединение позиций .... add_to_cart
  9  Таблица корзины, изменить/удалить/очистить .. _build_cart_frame
 10  Способ получения (Radiobutton) ............. _build_checkout_frame
 11  Способ оплаты (Combobox) ................... _build_checkout_frame
 12  Расчёт стоимости ........................... calc_totals, refresh_totals
 13  Скидки и промокод STUDENT .................. calc_totals, apply_promo
 14  Проверка данных (showerror) ................ submit_order
 15  Оформление заказа, уникальный номер ........ submit_order, new_order_number
 16  Таблица заказов ............................ _build_orders_tab
 17  Статусы заказа ............................. change_status
 18  Подробности (Toplevel), изменение, отмена,
     удаление, очистка формы .................... show_receipt, edit_order, ...
 19  CSV, автозагрузка, try/except .............. read_csv, write_csv_atomic, save
"""

import csv
import json
import os
import re
import shutil
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import messagebox, simpledialog, ttk

# ----------------------------------------------------------------------------
# Константы и справочники
# ----------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
MENU_FILE = os.path.join(APP_DIR, "menu.csv")
ORDERS_FILE = os.path.join(APP_DIR, "orders.csv")
RECEIPTS_DIR = os.path.join(APP_DIR, "receipts")

CURRENCY = "тг"
MENU_FIELDS = ["name", "category", "price", "time", "available", "sizes"]
ORDER_FIELDS = [
    "number", "created", "client", "phone", "email", "address", "comment",
    "method", "payment", "promo", "items", "dishes_cost", "addons_cost",
    "delivery", "discount_percent", "discount", "total", "status",
]
ORDER_INT_FIELDS = ("dishes_cost", "addons_cost", "delivery",
                    "discount_percent", "discount", "total")

CATEGORIES = ["Горячие блюда", "Салаты", "Супы", "Напитки", "Десерты"]
NO_ADDON_CATEGORIES = ("Напитки", "Десерты")   # добавки к ним не предлагаются
ALL = "Все"

# ключ: (название, цена)
ADDONS = {
    "cheese": ("Дополнительный сыр", 500),
    "sauce": ("Соус", 300),
    "veg": ("Овощи", 400),
    "meat": ("Мясо", 900),
    "bread": ("Хлеб", 200),
}
SIZES = {"Маленькая": 0.8, "Стандартная": 1.0, "Большая": 1.3}
DEFAULT_SIZE = "Стандартная"

METHODS = ["Доставка курьером", "Самовывоз", "Заказ в заведении"]
DELIVERY = METHODS[0]
PAYMENTS = ["Наличные", "Банковская карта", "Перевод", "Оплата при получении"]
DELIVERY_FEE = 1000

ST_NEW, ST_COOKING, ST_READY = "Новый", "Готовится", "Готов"
ST_COURIER, ST_DONE, ST_CANCEL = "Передан курьеру", "Доставлен", "Отменён"
STATUSES = [ST_NEW, ST_COOKING, ST_READY, ST_COURIER, ST_DONE, ST_CANCEL]

PROMO_CODE = "STUDENT"
PROMO_PERCENT = 5
MAX_QTY = 99


# ----------------------------------------------------------------------------
# Вспомогательные функции (без интерфейса)
# ----------------------------------------------------------------------------
def money(value):
    """3200 -> '3 200 тг'."""
    return f"{int(value):,}".replace(",", " ") + f" {CURRENCY}"


def to_int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def to_number(text):
    """Число из поля фильтра; пустое или неверное значение -> None."""
    try:
        return float(str(text).strip().replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def default_menu():
    rows = [
        # название, категория, цена, минут, есть ли выбор размера
        ("Бефстроганов с картофелем", "Горячие блюда", 3200, 25, 1),
        ("Плов по-узбекски", "Горячие блюда", 2200, 20, 1),
        ("Куриная грудка гриль", "Горячие блюда", 2600, 20, 0),
        ("Лагман домашний", "Горячие блюда", 2400, 25, 1),
        ("Пицца Маргарита", "Горячие блюда", 3500, 18, 1),
        ("Цезарь с курицей", "Салаты", 2300, 10, 0),
        ("Греческий салат", "Салаты", 1900, 8, 0),
        ("Оливье", "Салаты", 1500, 8, 0),
        ("Салат Нисуаз", "Салаты", 2600, 10, 0),
        ("Борщ со сметаной", "Супы", 1600, 15, 1),
        ("Куриный бульон", "Супы", 1300, 10, 1),
        ("Грибной крем-суп", "Супы", 1800, 12, 1),
        ("Шурпа", "Супы", 2100, 20, 1),
        ("Чай чёрный", "Напитки", 600, 5, 0),
        ("Кофе американо", "Напитки", 900, 5, 1),
        ("Лимонад домашний", "Напитки", 1100, 5, 1),
        ("Морс ягодный", "Напитки", 900, 3, 0),
        ("Чизкейк", "Десерты", 1800, 5, 0),
        ("Тирамису", "Десерты", 2000, 5, 0),
        ("Медовик", "Десерты", 1500, 5, 0),
        ("Мороженое", "Десерты", 1200, 3, 0),
    ]
    unavailable = {"Салат Нисуаз", "Морс ягодный"}
    return [
        {"name": n, "category": c, "price": p, "time": t,
         "available": "Нет" if n in unavailable else "Да", "sizes": s}
        for n, c, p, t, s in rows
    ]


def menu_from_row(row):
    dish = {k: (row.get(k) or "").strip() for k in MENU_FIELDS}
    for k in ("price", "time", "sizes"):
        dish[k] = to_int(dish[k])
    dish["available"] = "Да" if dish["available"].casefold() in ("да", "yes", "1", "true") else "Нет"
    return dish


def order_from_row(row):
    order = {k: (row.get(k) or "").strip() for k in ORDER_FIELDS}
    for k in ORDER_INT_FIELDS:
        order[k] = to_int(order[k])
    try:
        items = json.loads(order["items"] or "[]")
        order["items"] = items if isinstance(items, list) else []
    except ValueError:
        order["items"] = []
    if order["status"] not in STATUSES:
        order["status"] = ST_NEW
    return order


def order_to_row(order):
    row = dict(order)
    row["items"] = json.dumps(order["items"], ensure_ascii=False)
    return row


def size_price(base_price, size):
    """Цена блюда с учётом размера (округление до 10 тг)."""
    if not size:
        return base_price
    return int(round(base_price * SIZES.get(size, 1.0) / 10.0)) * 10


def make_item(dish, qty, size, addon_keys, wishes):
    """Позиция корзины."""
    keys = sorted(addon_keys)
    return {
        "name": dish["name"],
        "category": dish["category"],
        "size": size,
        "addons": keys,
        "wishes": wishes.strip(),
        "qty": qty,
        "dish_unit": size_price(dish["price"], size),
        "addon_unit": sum(ADDONS[k][1] for k in keys),
    }


def item_unit(item):
    return item["dish_unit"] + item["addon_unit"]


def item_title(item):
    return item["name"] + (f", {item['size'].lower()}" if item["size"] else "")


def addons_text(item):
    return ", ".join(ADDONS[k][0] for k in item["addons"] if k in ADDONS) or "—"


def items_summary(items):
    return "; ".join(f"{item_title(i)} ×{i['qty']}" for i in items)


def calc_totals(items, method, promo_text):
    """Расчёт заказа.

    Скидка считается от суммы блюд и добавок (доставка в базу скидки не входит):
    от 10 000 тг — 5 %, от 20 000 тг — 10 %, промокод STUDENT — ещё +5 %.
    """
    dishes = sum(i["dish_unit"] * i["qty"] for i in items)
    addons = sum(i["addon_unit"] * i["qty"] for i in items)
    subtotal = dishes + addons
    tier = 10 if subtotal >= 20000 else 5 if subtotal >= 10000 else 0
    promo_ok = promo_text.strip().upper() == PROMO_CODE
    percent = tier + (PROMO_PERCENT if promo_ok else 0)
    discount = round(subtotal * percent / 100)
    delivery = DELIVERY_FEE if method == DELIVERY and items else 0
    return {
        "dishes": dishes, "addons": addons, "delivery": delivery,
        "percent": percent, "discount": discount, "promo_ok": promo_ok,
        "total": subtotal - discount + delivery,
    }


def new_order_number(orders, now=None):
    """Уникальный номер вида 20261202-001 (дата + порядковый номер)."""
    now = now or datetime.now()
    prefix = now.strftime("%Y%m%d")
    used = {o["number"] for o in orders}
    n = 1
    while f"{prefix}-{n:03d}" in used:
        n += 1
    return f"{prefix}-{n:03d}"


# --- проверки данных клиента (возвращают текст ошибки или None) --------------
def check_name(name):
    name = name.strip()
    if not name:
        return "Укажите Ф. И. О. клиента."
    if re.fullmatch(r"[A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі.\-'\s]{2,}", name) is None:
        return "Ф. И. О. должно состоять из букв (без цифр и спецсимволов)."
    return None


def check_phone(phone):
    phone = phone.strip()
    if not phone:
        return "Укажите номер телефона."
    digits = re.sub(r"\D", "", phone)
    if re.fullmatch(r"\+?[\d\s()\-]+", phone) is None or not 10 <= len(digits) <= 15:
        return "Номер телефона указан неверно (10–15 цифр, например +7 701 123 45 67)."
    return None


def check_email(email):
    email = email.strip()
    if email and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is None:
        return "Электронная почта указана неверно (пример: name@mail.kz)."
    return None


def build_receipt(order):
    """Текст электронного чека."""
    w = 48

    def row(left, right):
        return left.ljust(max(1, w - len(right))) + right

    lines = ["СИСТЕМА ЗАКАЗА ЕДЫ".center(w), "Электронный чек".center(w), "=" * w,
             f"Заказ №{order['number']}", f"Дата: {order['created']}",
             f"Клиент: {order['client']}", f"Телефон: {order['phone']}"]
    if order["email"]:
        lines.append(f"E-mail: {order['email']}")
    lines.append(f"Получение: {order['method']}")
    if order["method"] == DELIVERY:
        lines.append(f"Адрес: {order['address']}")
    lines.append(f"Оплата: {order['payment']}")
    if order["comment"]:
        lines.append(f"Комментарий: {order['comment']}")
    lines.append("-" * w)
    for item in order["items"]:
        lines.append(item_title(item))
        if item["addons"]:
            lines.append("   + " + addons_text(item))
        if item["wishes"]:
            lines.append(f"   Пожелания: {item['wishes']}")
        lines.append(row(f"   {money(item_unit(item))} × {item['qty']}",
                         money(item_unit(item) * item["qty"])))
    lines.append("-" * w)
    lines.append(row("Блюда:", money(order["dishes_cost"])))
    lines.append(row("Добавки:", money(order["addons_cost"])))
    lines.append(row("Доставка:", money(order["delivery"])))
    label = f"Скидка ({order['discount_percent']}%)"
    if order["promo"]:
        label += f", промокод {order['promo']}"
    lines.append(row(label + ":", "− " + money(order["discount"])))
    lines.append("=" * w)
    lines.append(row("ИТОГО:", money(order["total"])))
    lines.append("")
    lines.append(f"Статус заказа: {order['status']}")
    lines.append("Спасибо за заказ!".center(w))
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# Работа с CSV (задание 19)
# ----------------------------------------------------------------------------
def read_csv(path, fields):
    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        header = reader.fieldnames or []
        missing = [name for name in fields if name not in header]
        if missing:
            raise ValueError("в файле нет столбцов: " + ", ".join(missing))
        return [dict(row) for row in reader]


def write_csv_atomic(path, fields, rows):
    """Запись через временный файл + копия .bak: прежние данные не теряются при сбое."""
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
                pass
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
class FoodApp(tk.Tk):
    MENU_COLS = [
        ("name", "Название", 210, "w"), ("category", "Категория", 120, "w"),
        ("price", "Цена", 80, "e"), ("time", "Время приготовления", 135, "center"),
        ("available", "Наличие", 75, "center"),
    ]
    CART_COLS = [
        ("dish", "Блюдо", 200, "w"), ("qty", "Количество", 80, "center"),
        ("addons", "Добавки", 150, "w"), ("unit", "Цена за единицу", 110, "e"),
        ("sum", "Стоимость", 95, "e"),
    ]
    ORD_COLS = [
        ("number", "Номер", 105, "center"), ("client", "Клиент", 170, "w"),
        ("items", "Состав заказа", 290, "w"), ("method", "Получение", 130, "w"),
        ("payment", "Оплата", 130, "w"), ("total", "Сумма", 95, "e"),
        ("status", "Статус", 110, "center"),
    ]
    STATUS_COLORS = {
        ST_NEW: "#1d4ed8", ST_COOKING: "#b45309", ST_READY: "#15803d",
        ST_COURIER: "#7e22ce", ST_DONE: "#4b5563", ST_CANCEL: "#b91c1c",
    }

    def __init__(self):
        super().__init__()
        self.title("Система заказа еды")
        width = min(1200, self.winfo_screenwidth() - 40)
        height = min(780, self.winfo_screenheight() - 80)
        self.geometry(f"{max(width, 900)}x{max(height, 650)}")
        self.minsize(900, 650)

        self.menu, self.orders, self.cart = [], [], []
        self.can_save = {"menu": True, "orders": True}
        self.load_errors = []
        self.current_dish = None

        self._init_style()
        self._init_vars()
        self.load_data()
        self._build_ui()
        self.reset_item_panel()
        self.refresh_menu()
        self.refresh_cart()
        self.refresh_orders()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(400, self.show_load_errors)

    # ------------------------------------------------------------- подготовка
    def _init_style(self):
        style = ttk.Style(self)

        def fixed_map(option):  # обход ошибки Tk 8.6.9 с цветами строк Treeview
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
        # фильтры меню
        self.v_search, self.v_category = sv(), sv(value=ALL)
        self.v_pmin, self.v_pmax = sv(), sv()
        self.v_only_avail = tk.BooleanVar(value=False)
        # параметры позиции
        self.v_dish, self.v_qty, self.v_size, self.v_wishes = sv(), sv(value="1"), sv(), sv()
        self.addon_vars = {k: tk.BooleanVar(value=False) for k in ADDONS}
        self.v_cart_info = sv()
        # клиент и оформление
        self.v_name, self.v_phone, self.v_email, self.v_address = sv(), sv(), sv(), sv()
        self.v_method, self.v_payment, self.v_promo = sv(), sv(), sv()
        self.v_promo_msg = sv()
        # расчёт
        self.v_dishes, self.v_addons, self.v_delivery = sv(value="—"), sv(value="—"), sv(value="—")
        self.v_discount_label, self.v_discount = sv(value="Скидка:"), sv(value="—")
        self.v_total = sv(value="—")
        # заказы
        self.v_new_status = sv()
        self.v_status_bar = sv()

    # ------------------------------------------------------------ данные (19)
    def load_data(self):
        if os.path.exists(MENU_FILE):
            try:
                rows = read_csv(MENU_FILE, MENU_FIELDS)
                self.menu = [menu_from_row(r) for r in rows if (r.get("name") or "").strip()]
            except (OSError, ValueError, csv.Error) as err:
                self.can_save["menu"] = False
                self.load_errors.append(
                    f"Не удалось прочитать файл меню:\n{MENU_FILE}\n\n{err}\n\n"
                    "Файл не будет перезаписан. Загружено стандартное меню (только в памяти).")
        if not self.menu:
            self.menu = default_menu()

        if os.path.exists(ORDERS_FILE):
            try:
                rows = read_csv(ORDERS_FILE, ORDER_FIELDS)
                self.orders = [order_from_row(r) for r in rows if (r.get("number") or "").strip()]
            except (OSError, ValueError, csv.Error) as err:
                self.can_save["orders"] = False
                self.load_errors.append(
                    f"Не удалось прочитать файл заказов:\n{ORDERS_FILE}\n\n{err}\n\n"
                    "Файл не будет перезаписан, чтобы не потерять записи. "
                    "Исправьте или переименуйте файл и перезапустите программу.")

        if not os.path.exists(MENU_FILE):
            self.save("menu")
        if not os.path.exists(ORDERS_FILE):
            self.save("orders")

    def save(self, which):
        if not self.can_save[which]:
            return False
        path, fields, rows = ((MENU_FILE, MENU_FIELDS, self.menu) if which == "menu"
                              else (ORDERS_FILE, ORDER_FIELDS,
                                    [order_to_row(o) for o in self.orders]))
        try:
            write_csv_atomic(path, fields, rows)
            return True
        except OSError as err:
            self.err(f"Не удалось сохранить файл:\n{path}\n\n{err}\n\n"
                     "Закройте файл в других программах (например, Excel). "
                     "Данные остались в программе.")
            return False

    def save_all(self):
        self.save("menu")
        self.save("orders")

    def on_close(self):
        self.save_all()
        self.destroy()

    def show_load_errors(self):
        for text in self.load_errors:
            self.err(text)

    def err(self, text):
        messagebox.showerror("Ошибка", text, parent=self)

    # --------------------------------------------------------- интерфейс (1, 2)
    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        notebook = ttk.Notebook(self)
        notebook.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 0))
        self.notebook = notebook

        tab_order = ttk.Frame(notebook, padding=6)
        tab_order.columnconfigure(0, weight=3)
        tab_order.columnconfigure(1, weight=2)
        tab_order.rowconfigure(0, weight=3)
        tab_order.rowconfigure(1, weight=2)
        notebook.add(tab_order, text="  Новый заказ  ")
        self._build_menu_frame(tab_order).grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._build_cart_frame(tab_order).grid(row=1, column=0, sticky="nsew",
                                               padx=(0, 6), pady=(6, 0))
        self._build_checkout_frame(tab_order).grid(row=0, column=1, rowspan=2, sticky="nsew")

        tab_orders = ttk.Frame(notebook, padding=6)
        tab_orders.columnconfigure(0, weight=1)
        tab_orders.rowconfigure(1, weight=1)
        notebook.add(tab_orders, text="  Заказы  ")
        self._build_orders_tab(tab_orders)

        ttk.Label(self, textvariable=self.v_status_bar, relief="sunken", anchor="w",
                  padding=(8, 2)).grid(row=1, column=0, sticky="ew", pady=(8, 0))

        # реакция на изменения подключаем, когда все виджеты уже созданы
        for var in (self.v_search, self.v_category, self.v_pmin, self.v_pmax, self.v_only_avail):
            var.trace_add("write", lambda *_: self.refresh_menu())
        for var in (self.v_method, self.v_promo):
            var.trace_add("write", lambda *_: self.refresh_totals())
        self.v_method.trace_add("write", lambda *_: self.update_address_state())

    def _make_tree(self, parent, columns, height, horizontal):
        holder = ttk.Frame(parent)
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        tree = ttk.Treeview(holder, columns=[c[0] for c in columns], show="headings",
                            height=height, selectmode="browse")
        for cid, title, width, anchor in columns:
            tree.heading(cid, text=title)
            tree.column(cid, width=width, minwidth=45, anchor=anchor, stretch=True)
        vbar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vbar.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        if horizontal:
            hbar = ttk.Scrollbar(holder, orient="horizontal", command=tree.xview)
            tree.configure(xscrollcommand=hbar.set)
            hbar.grid(row=1, column=0, sticky="ew")
        return holder, tree

    def _build_menu_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Меню ", padding=6)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        filters = ttk.Frame(frame)
        filters.grid(row=0, column=0, sticky="ew")
        ttk.Label(filters, text="Поиск:").grid(row=0, column=0, sticky="w")
        ttk.Entry(filters, textvariable=self.v_search, width=20).grid(row=0, column=1, padx=(4, 10))
        ttk.Label(filters, text="Категория:").grid(row=0, column=2, sticky="w")
        ttk.Combobox(filters, textvariable=self.v_category, state="readonly", width=14,
                     values=[ALL] + CATEGORIES).grid(row=0, column=3, padx=(4, 10))
        ttk.Checkbutton(filters, text="Только доступные",
                        variable=self.v_only_avail).grid(row=0, column=4, sticky="w")
        ttk.Label(filters, text="Цена от:").grid(row=1, column=0, sticky="w", pady=(4, 0))
        price_box = ttk.Frame(filters)
        price_box.grid(row=1, column=1, sticky="w", pady=(4, 0), padx=(4, 10))
        ttk.Entry(price_box, textvariable=self.v_pmin, width=7).pack(side="left")
        ttk.Label(price_box, text="  до ").pack(side="left")
        ttk.Entry(price_box, textvariable=self.v_pmax, width=7).pack(side="left")
        ttk.Button(filters, text="Показать всё", command=self.reset_menu_filters).grid(
            row=1, column=3, sticky="w", pady=(4, 0), padx=(4, 0))

        holder, self.tree_menu = self._make_tree(frame, self.MENU_COLS, 6, horizontal=False)
        holder.grid(row=1, column=0, sticky="nsew", pady=6)
        self.tree_menu.tag_configure("unavailable", foreground="#9ca3af")
        self.tree_menu.bind("<<TreeviewSelect>>", self.on_menu_select)

        # параметры позиции (задания 6 и 7)
        box = ttk.LabelFrame(frame, text=" Параметры позиции ", padding=6)
        box.grid(row=2, column=0, sticky="ew")
        box.columnconfigure(5, weight=1)
        ttk.Label(box, textvariable=self.v_dish, font=self.font_bold).grid(
            row=0, column=0, columnspan=6, sticky="w")
        ttk.Label(box, text="Порций:").grid(row=1, column=0, sticky="w", pady=3)
        self.sp_qty = ttk.Spinbox(box, from_=1, to=MAX_QTY, width=5, textvariable=self.v_qty)
        self.sp_qty.grid(row=1, column=1, sticky="w", padx=(4, 12))
        ttk.Label(box, text="Размер:").grid(row=1, column=2, sticky="w")
        self.cb_size = ttk.Combobox(box, textvariable=self.v_size, state="disabled", width=13,
                                    values=list(SIZES))
        self.cb_size.grid(row=1, column=3, sticky="w", padx=(4, 12))
        ttk.Label(box, text="Пожелания:").grid(row=1, column=4, sticky="w")
        ttk.Entry(box, textvariable=self.v_wishes).grid(row=1, column=5, sticky="ew", padx=(4, 0))

        addons = ttk.Frame(box)
        addons.grid(row=2, column=0, columnspan=6, sticky="w")
        self.addon_checks = {}
        for i, (key, (name, price)) in enumerate(ADDONS.items()):
            cb = ttk.Checkbutton(addons, text=f"{name} (+{price})", variable=self.addon_vars[key])
            cb.grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 14))
            self.addon_checks[key] = cb
        ttk.Button(box, text="Добавить в корзину", style="Accent.TButton",
                   command=self.add_to_cart).grid(row=3, column=0, columnspan=6,
                                                  sticky="e", pady=(6, 0))
        return frame

    def _build_cart_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Корзина ", padding=6)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        holder, self.tree_cart = self._make_tree(frame, self.CART_COLS, 4, horizontal=False)
        holder.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Frame(frame)
        bar.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        for text, cmd in (("Изменить количество", self.change_qty),
                          ("Удалить позицию", self.remove_item),
                          ("Очистить корзину", self.clear_cart)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))
        ttk.Label(bar, textvariable=self.v_cart_info, foreground="#6b7280").pack(side="right")
        return frame

    def _build_checkout_frame(self, parent):
        frame = ttk.LabelFrame(parent, text=" Оформление заказа ", padding=8)
        frame.columnconfigure(1, weight=1)
        self.w = {}

        def entry_row(row, label, var, key):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=2)
            e = ttk.Entry(frame, textvariable=var)
            e.grid(row=row, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=2)
            self.w[key] = e

        entry_row(0, "Ф. И. О.*", self.v_name, "name")
        entry_row(1, "Телефон*", self.v_phone, "phone")
        entry_row(2, "E-mail", self.v_email, "email")
        entry_row(3, "Адрес доставки", self.v_address, "address")

        ttk.Label(frame, text="Комментарий").grid(row=4, column=0, sticky="nw", pady=2)
        self.txt_comment = tk.Text(frame, height=3, width=28, wrap="word")
        self.txt_comment.grid(row=4, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=2)

        ttk.Label(frame, text="Получение*").grid(row=5, column=0, sticky="nw", pady=(6, 2))
        radios = ttk.Frame(frame)
        radios.grid(row=5, column=1, columnspan=2, sticky="w", padx=(8, 0), pady=(6, 2))
        self.w["method"] = radios
        for text in METHODS:
            ttk.Radiobutton(radios, text=text, value=text, variable=self.v_method).pack(anchor="w")

        ttk.Label(frame, text="Оплата*").grid(row=6, column=0, sticky="w", pady=2)
        self.cb_payment = ttk.Combobox(frame, textvariable=self.v_payment, state="readonly",
                                       values=PAYMENTS)
        self.cb_payment.grid(row=6, column=1, columnspan=2, sticky="ew", padx=(8, 0), pady=2)
        self.w["payment"] = self.cb_payment

        ttk.Label(frame, text="Промокод").grid(row=7, column=0, sticky="w", pady=2)
        self.w["promo"] = ttk.Entry(frame, textvariable=self.v_promo, width=14)
        self.w["promo"].grid(row=7, column=1, sticky="w", padx=(8, 0), pady=2)
        ttk.Button(frame, text="Применить", command=self.apply_promo).grid(row=7, column=2,
                                                                            padx=(6, 0))
        self.lbl_promo = ttk.Label(frame, textvariable=self.v_promo_msg)
        self.lbl_promo.grid(row=8, column=0, columnspan=3, sticky="w")

        ttk.Separator(frame).grid(row=9, column=0, columnspan=3, sticky="ew", pady=6)

        def total_row(row, label=None, label_var=None, value_var=None, font=None):
            lbl = (ttk.Label(frame, textvariable=label_var) if label_var
                   else ttk.Label(frame, text=label))
            val = ttk.Label(frame, textvariable=value_var)
            if font:
                lbl.configure(font=font)
                val.configure(font=font)
            lbl.grid(row=row, column=0, columnspan=2, sticky="w")
            val.grid(row=row, column=2, sticky="e")

        total_row(10, "Стоимость блюд:", value_var=self.v_dishes)
        total_row(11, "Добавки:", value_var=self.v_addons)
        total_row(12, "Доставка:", value_var=self.v_delivery)
        total_row(13, label_var=self.v_discount_label, value_var=self.v_discount)
        total_row(14, "Итого:", value_var=self.v_total, font=self.font_total)

        btns = ttk.Frame(frame)
        btns.grid(row=15, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        btns.columnconfigure(0, weight=1)
        ttk.Button(btns, text="Оформить заказ", style="Accent.TButton",
                   command=self.submit_order).grid(row=0, column=0, sticky="ew")
        ttk.Button(btns, text="Очистить форму", command=self.clear_form).grid(
            row=0, column=1, padx=(6, 0))
        return frame

    def _build_orders_tab(self, tab):
        bar = ttk.Frame(tab)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(bar, text="Статус:").pack(side="left")
        ttk.Combobox(bar, textvariable=self.v_new_status, state="readonly", width=16,
                     values=STATUSES).pack(side="left", padx=(4, 4))
        ttk.Button(bar, text="Изменить статус", command=self.change_status).pack(
            side="left", padx=(0, 14))
        for text, cmd in (("Подробности / чек", self.show_receipt),
                          ("Изменить заказ", self.edit_order),
                          ("Отменить заказ", self.cancel_order),
                          ("Удалить запись", self.delete_order)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 6))

        holder, self.tree_orders = self._make_tree(tab, self.ORD_COLS, 12, horizontal=True)
        holder.grid(row=1, column=0, sticky="nsew")
        for status, color in self.STATUS_COLORS.items():
            self.tree_orders.tag_configure(status, foreground=color)
        self.tree_orders.bind("<<TreeviewSelect>>", self.on_order_select)
        self.tree_orders.bind("<Double-1>", lambda _e: self.show_receipt())

    # ---------------------------------------------------- меню и фильтры (4, 5)
    def refresh_menu(self):
        tree = self.tree_menu
        tree.delete(*tree.get_children())
        query = self.v_search.get().strip().casefold()
        pmin, pmax = to_number(self.v_pmin.get()), to_number(self.v_pmax.get())
        category = self.v_category.get()
        for index, dish in enumerate(self.menu):
            if query and query not in dish["name"].casefold():
                continue
            if category not in ("", ALL) and dish["category"] != category:
                continue
            if pmin is not None and dish["price"] < pmin:
                continue
            if pmax is not None and dish["price"] > pmax:
                continue
            if self.v_only_avail.get() and dish["available"] != "Да":
                continue
            tree.insert("", "end", iid=f"m{index}", values=(
                dish["name"], dish["category"], money(dish["price"]),
                f"{dish['time']} мин", dish["available"]),
                tags=("unavailable",) if dish["available"] != "Да" else ())
        self.update_status_bar()

    def reset_menu_filters(self):
        self.v_search.set("")
        self.v_category.set(ALL)
        self.v_pmin.set("")
        self.v_pmax.set("")
        self.v_only_avail.set(False)

    # ------------------------------------------------ параметры позиции (6, 7)
    def on_menu_select(self, _event=None):
        sel = self.tree_menu.selection()
        if not sel:
            return
        dish = self.menu[int(sel[0][1:])]
        self.current_dish = dish
        self.v_dish.set(dish["name"] + ("" if dish["available"] == "Да" else " — нет в наличии"))
        self.v_qty.set("1")
        self.v_wishes.set("")
        if dish["sizes"]:
            self.cb_size.configure(state="readonly")
            self.v_size.set(DEFAULT_SIZE)
        else:
            self.cb_size.configure(state="disabled")
            self.v_size.set("")
        allowed = dish["category"] not in NO_ADDON_CATEGORIES
        for key, cb in self.addon_checks.items():
            cb.configure(state="normal" if allowed else "disabled")
            self.addon_vars[key].set(False)

    def reset_item_panel(self):
        self.current_dish = None
        self.v_dish.set("Выберите блюдо в таблице меню")
        self.v_qty.set("1")
        self.v_size.set("")
        self.v_wishes.set("")
        self.cb_size.configure(state="disabled")
        for key, cb in self.addon_checks.items():
            cb.configure(state="normal")
            self.addon_vars[key].set(False)

    # --------------------------------------------------- корзина (8, 9)
    def add_to_cart(self):
        dish = self.current_dish
        if dish is None:
            self.err("Сначала выберите блюдо в меню.")
            return
        if dish["available"] != "Да":
            self.err(f"Блюдо «{dish['name']}» сейчас недоступно.")
            return
        try:
            qty = int(self.v_qty.get())
            if qty <= 0:
                raise ValueError
        except ValueError:
            self.err("Количество порций должно быть целым положительным числом.")
            self.sp_qty.focus_set()
            return
        if qty > MAX_QTY:
            self.err(f"Количество порций не может быть больше {MAX_QTY}.")
            self.sp_qty.focus_set()
            return

        size = self.v_size.get() if dish["sizes"] else ""
        keys = [k for k, v in self.addon_vars.items() if v.get()]
        item = make_item(dish, qty, size, keys, self.v_wishes.get())

        for existing in self.cart:  # одинаковые позиции объединяем
            if (existing["name"], existing["size"], existing["addons"],
                    existing["wishes"].casefold()) == (
                    item["name"], item["size"], item["addons"], item["wishes"].casefold()):
                if existing["qty"] + qty > MAX_QTY:
                    self.err(f"Количество порций одной позиции не может быть больше {MAX_QTY}.")
                    return
                existing["qty"] += qty
                break
        else:
            self.cart.append(item)
        self.refresh_cart()
        self.v_qty.set("1")

    def refresh_cart(self):
        tree = self.tree_cart
        tree.delete(*tree.get_children())
        for index, item in enumerate(self.cart):
            title = item_title(item) + (f" — {item['wishes']}" if item["wishes"] else "")
            tree.insert("", "end", iid=f"c{index}", values=(
                title, item["qty"], addons_text(item), money(item_unit(item)),
                money(item_unit(item) * item["qty"])))
        count = sum(i["qty"] for i in self.cart)
        self.v_cart_info.set(f"Позиций: {len(self.cart)}, порций: {count}")
        self.refresh_totals()

    def selected_cart_item(self):
        sel = self.tree_cart.selection()
        if not sel:
            messagebox.showinfo("Корзина", "Сначала выберите позицию в корзине.", parent=self)
            return None
        return self.cart[int(sel[0][1:])]

    def change_qty(self):
        item = self.selected_cart_item()
        if item is None:
            return
        qty = simpledialog.askinteger(
            "Количество", f"Новое количество порций для «{item_title(item)}»:",
            initialvalue=item["qty"], minvalue=1, maxvalue=MAX_QTY, parent=self)
        if qty is None:
            return
        item["qty"] = qty
        self.refresh_cart()

    def remove_item(self):
        item = self.selected_cart_item()
        if item is None:
            return
        self.cart.remove(item)
        self.refresh_cart()

    def clear_cart(self):
        if not self.cart:
            messagebox.showinfo("Корзина", "Корзина уже пуста.", parent=self)
            return
        if messagebox.askyesno("Очистка корзины", "Удалить все позиции из корзины?", parent=self):
            self.cart.clear()
            self.refresh_cart()

    # --------------------------------------------- расчёт и промокод (12, 13)
    def refresh_totals(self):
        totals = calc_totals(self.cart, self.v_method.get(), self.v_promo.get())
        promo = self.v_promo.get().strip()
        if not promo:
            self.v_promo_msg.set("")
        elif totals["promo_ok"]:
            self.v_promo_msg.set(f"Промокод принят: +{PROMO_PERCENT}% к скидке")
            self.lbl_promo.configure(foreground="#15803d")
        else:
            self.v_promo_msg.set("Неверный промокод")
            self.lbl_promo.configure(foreground="#b91c1c")

        if not self.cart:
            for var in (self.v_dishes, self.v_addons, self.v_delivery, self.v_discount,
                        self.v_total):
                var.set("—")
            self.v_discount_label.set("Скидка:")
            return
        self.v_dishes.set(money(totals["dishes"]))
        self.v_addons.set(money(totals["addons"]))
        self.v_delivery.set(money(totals["delivery"]))
        self.v_discount_label.set(f"Скидка ({totals['percent']}%):")
        self.v_discount.set("− " + money(totals["discount"]) if totals["discount"] else money(0))
        self.v_total.set(money(totals["total"]))

    def apply_promo(self):
        code = self.v_promo.get().strip()
        if not code:
            self.err("Введите промокод.")
            return
        if code.upper() != PROMO_CODE:
            self.err(f"Промокод «{code}» недействителен.")
            self.w["promo"].focus_set()
            return
        messagebox.showinfo("Промокод", f"Промокод принят: дополнительная скидка {PROMO_PERCENT}%.",
                            parent=self)

    def update_address_state(self):
        state = "normal" if self.v_method.get() == DELIVERY else "disabled"
        self.w["address"].configure(state=state)

    # ----------------------------------------------- проверка и оформление (14, 15)
    def submit_order(self):
        name, phone = self.v_name.get().strip(), self.v_phone.get().strip()
        email, address = self.v_email.get().strip(), self.v_address.get().strip()
        method, payment = self.v_method.get(), self.v_payment.get()
        promo = self.v_promo.get().strip()

        for message, key in ((check_name(name), "name"), (check_phone(phone), "phone"),
                             (check_email(email), "email")):
            if message:
                self.err(message)
                self.w[key].focus_set()
                return
        if not self.cart:
            self.err("Корзина пуста. Добавьте хотя бы одно блюдо.")
            return
        if not method:
            self.err("Выберите способ получения заказа.")
            return
        if method == DELIVERY and len(address) < 5:
            self.err("При доставке необходимо указать адрес (улица, дом, квартира).")
            self.w["address"].focus_set()
            return
        if not payment:
            self.err("Выберите способ оплаты.")
            self.cb_payment.focus_set()
            return
        if promo and promo.upper() != PROMO_CODE:
            self.err(f"Промокод «{promo}» недействителен. Исправьте или очистите поле.")
            self.w["promo"].focus_set()
            return

        totals = calc_totals(self.cart, method, promo)
        now = datetime.now()
        order = {
            "number": new_order_number(self.orders, now),
            "created": now.strftime("%d.%m.%Y %H:%M"),
            "client": name, "phone": phone, "email": email,
            "address": address if method == DELIVERY else "",
            "comment": self.txt_comment.get("1.0", "end-1c").strip(),
            "method": method, "payment": payment,
            "promo": PROMO_CODE if totals["promo_ok"] else "",
            "items": [dict(i) for i in self.cart],
            "dishes_cost": totals["dishes"], "addons_cost": totals["addons"],
            "delivery": totals["delivery"], "discount_percent": totals["percent"],
            "discount": totals["discount"], "total": totals["total"], "status": ST_NEW,
        }
        self.orders.append(order)
        self.save("orders")
        self.refresh_orders()
        path = self.save_receipt(order, silent=True)

        messagebox.showinfo(
            "Заказ оформлен",
            f"Заказ №{order['number']} успешно оформлен!\n\n"
            f"Сумма к оплате: {money(order['total'])}\n"
            + (f"Чек сохранён: {path}" if path else "Чек можно сохранить из окна чека."),
            parent=self)
        self.clear_form()
        self.cart.clear()
        self.refresh_cart()
        self.reset_item_panel()
        self.show_receipt(order)

    def clear_form(self):
        for var in (self.v_name, self.v_phone, self.v_email, self.v_address,
                    self.v_method, self.v_payment, self.v_promo):
            var.set("")
        self.txt_comment.delete("1.0", "end")
        self.refresh_totals()

    # ----------------------------------------------------- заказы (16–18)
    def refresh_orders(self):
        tree = self.tree_orders
        tree.delete(*tree.get_children())
        for order in reversed(self.orders):
            tree.insert("", "end", iid=order["number"], values=(
                order["number"], order["client"], items_summary(order["items"]),
                order["method"], order["payment"], money(order["total"]), order["status"]),
                tags=(order["status"],))
        self.update_status_bar()

    def update_status_bar(self):
        active = sum(1 for o in self.orders if o["status"] not in (ST_DONE, ST_CANCEL))
        free = sum(1 for d in self.menu if d["available"] == "Да")
        self.v_status_bar.set(
            f"Блюд в меню: {len(self.menu)} (доступно: {free})   |   "
            f"Заказов: {len(self.orders)} (в работе: {active})")

    def order_by_number(self, number):
        for order in self.orders:
            if order["number"] == number:
                return order
        return None

    def selected_order(self):
        sel = self.tree_orders.selection()
        if not sel:
            messagebox.showinfo("Заказы", "Сначала выберите заказ в таблице.", parent=self)
            return None
        return self.order_by_number(sel[0])

    def on_order_select(self, _event=None):
        sel = self.tree_orders.selection()
        if sel:
            order = self.order_by_number(sel[0])
            if order:
                self.v_new_status.set(order["status"])

    def _apply_status(self, order, new_status):
        if order["status"] in (ST_DONE, ST_CANCEL):
            self.err(f"Заказ №{order['number']} уже «{order['status']}» — статус менять нельзя.")
            return False
        if new_status == order["status"]:
            return False
        if new_status == ST_COURIER and order["method"] != DELIVERY:
            self.err("Статус «Передан курьеру» возможен только для заказов с доставкой.")
            return False
        order["status"] = new_status
        self.save("orders")
        self.refresh_orders()
        return True

    def change_status(self):
        order = self.selected_order()
        if order is None:
            return
        new_status = self.v_new_status.get()
        if not new_status:
            self.err("Выберите новый статус в списке.")
            return
        if new_status == ST_CANCEL:
            self.cancel_order()
            return
        self._apply_status(order, new_status)

    def cancel_order(self):
        order = self.selected_order()
        if order is None:
            return
        if order["status"] in (ST_DONE, ST_CANCEL):
            self.err(f"Заказ №{order['number']} уже «{order['status']}» — отменить нельзя.")
            return
        if messagebox.askyesno("Отмена заказа", f"Отменить заказ №{order['number']}?",
                               parent=self):
            self._apply_status(order, ST_CANCEL)
            self.v_new_status.set(ST_CANCEL)

    def delete_order(self):
        order = self.selected_order()
        if order is None:
            return
        if not messagebox.askyesno(
                "Удаление записи",
                f"Удалить заказ №{order['number']} ({order['client']}) без возможности "
                "восстановления?", icon="warning", parent=self):
            return
        self.orders.remove(order)
        self.save("orders")
        self.refresh_orders()

    def _modal(self, title):
        win = tk.Toplevel(self)
        win.title(title)
        win.transient(self)
        win.resizable(False, False)
        win.geometry(f"+{self.winfo_rootx() + 120}+{self.winfo_rooty() + 60}")
        try:
            win.wait_visibility()
            win.grab_set()
        except tk.TclError:
            pass
        return win

    def save_receipt(self, order, silent=False):
        """Сохраняет чек в receipts/. Возвращает путь или None."""
        path = os.path.join(RECEIPTS_DIR, f"check_{order['number']}.txt")
        try:
            os.makedirs(RECEIPTS_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(build_receipt(order))
            return path
        except OSError as err:
            if not silent:
                self.err(f"Не удалось сохранить чек:\n{err}")
            return None

    def show_receipt(self, order=None):
        """Окно с подробностями заказа и электронным чеком."""
        if not isinstance(order, dict):
            order = self.selected_order()
        if order is None:
            return
        win = self._modal(f"Заказ №{order['number']} — подробности и чек")
        body = ttk.Frame(win, padding=10)
        body.grid(row=0, column=0)
        text = tk.Text(body, width=52, height=30, font="TkFixedFont", wrap="none")
        text.grid(row=0, column=0)
        text.insert("1.0", build_receipt(order))
        text.configure(state="disabled")

        def save_clicked():
            path = self.save_receipt(order)
            if path:
                messagebox.showinfo("Чек сохранён", path, parent=win)

        btns = ttk.Frame(body)
        btns.grid(row=1, column=0, sticky="e", pady=(8, 0))
        ttk.Button(btns, text="Сохранить чек", command=save_clicked).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Закрыть", command=win.destroy).pack(side="left")

    def edit_order(self):
        order = self.selected_order()
        if order is None:
            return
        if order["status"] not in (ST_NEW, ST_COOKING):
            self.err("Изменять можно только заказы со статусом «Новый» или «Готовится».")
            return
        win = self._modal(f"Изменение заказа №{order['number']}")
        body = ttk.Frame(win, padding=12)
        body.grid(row=0, column=0)
        body.columnconfigure(1, weight=1)

        v = {k: tk.StringVar(value=order[k]) for k in
             ("client", "phone", "email", "address", "method", "payment")}
        fields = (("Ф. И. О.", "client"), ("Телефон", "phone"), ("E-mail", "email"),
                  ("Адрес доставки", "address"))
        for r, (label, key) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(body, textvariable=v[key], width=34).grid(row=r, column=1, sticky="ew",
                                                                padx=(8, 0), pady=3)
        ttk.Label(body, text="Получение").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Combobox(body, textvariable=v["method"], state="readonly", values=METHODS).grid(
            row=4, column=1, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(body, text="Оплата").grid(row=5, column=0, sticky="w", pady=3)
        ttk.Combobox(body, textvariable=v["payment"], state="readonly", values=PAYMENTS).grid(
            row=5, column=1, sticky="ew", padx=(8, 0), pady=3)
        ttk.Label(body, text="Комментарий").grid(row=6, column=0, sticky="nw", pady=3)
        txt = tk.Text(body, width=34, height=3, wrap="word")
        txt.grid(row=6, column=1, sticky="ew", padx=(8, 0), pady=3)
        txt.insert("1.0", order["comment"])

        def save_changes():
            name, phone = v["client"].get().strip(), v["phone"].get().strip()
            email, address = v["email"].get().strip(), v["address"].get().strip()
            method = v["method"].get()
            for message in (check_name(name), check_phone(phone), check_email(email)):
                if message:
                    messagebox.showerror("Ошибка", message, parent=win)
                    return
            if not method or not v["payment"].get():
                messagebox.showerror("Ошибка", "Выберите способ получения и оплаты.", parent=win)
                return
            if method == DELIVERY and len(address) < 5:
                messagebox.showerror("Ошибка", "При доставке необходимо указать адрес.",
                                     parent=win)
                return
            order.update({
                "client": name, "phone": phone, "email": email,
                "address": address if method == DELIVERY else "",
                "method": method, "payment": v["payment"].get(),
                "comment": txt.get("1.0", "end-1c").strip(),
                "delivery": DELIVERY_FEE if method == DELIVERY else 0,
            })
            order["total"] = (order["dishes_cost"] + order["addons_cost"]
                              - order["discount"] + order["delivery"])
            self.save("orders")
            self.refresh_orders()
            win.destroy()

        btns = ttk.Frame(body)
        btns.grid(row=7, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(btns, text="Сохранить", style="Accent.TButton",
                   command=save_changes).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Отмена", command=win.destroy).pack(side="left")


if __name__ == "__main__":
    FoodApp().mainloop()
