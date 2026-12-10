#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Практическое задание «Система управления автосервисом» (Python + Tkinter).

Запуск приложения:      python autoservice.py
Самопроверка (без окна): python autoservice.py --test

Данные хранятся в папке autoservice_data рядом с программой, в отдельных
CSV-файлах: clients, cars, orders, services, parts, history.
"""
import csv
import os
import re
import shutil
import sys
import tempfile
from datetime import date, datetime, time, timedelta

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError:  # позволяет запускать --test даже без Tkinter
    tk = messagebox = ttk = None

# ============================================================ НАСТРОЙКИ
APP_TITLE = "Автосервис — система управления"
CURRENCY = "₸"  # символ валюты, при необходимости замените
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "autoservice_data")

BRANDS = ["Audi", "BMW", "Chery", "Chevrolet", "Daewoo", "Ford", "Geely", "Haval",
          "Honda", "Hyundai", "Kia", "Lada (ВАЗ)", "Land Rover", "Lexus", "Mazda",
          "Mercedes-Benz", "Mitsubishi", "Nissan", "Opel", "Peugeot", "Renault",
          "Skoda", "Subaru", "Suzuki", "Toyota", "Volkswagen", "Volvo"]
COLORS = ["Белый", "Чёрный", "Серебристый", "Серый", "Синий", "Красный", "Зелёный",
          "Бежевый", "Коричневый", "Жёлтый", "Оранжевый"]
MASTERS = ["Иванов А.П.", "Петров С.В.", "Ким Д.Н.", "Сериков Е.Б.", "Омаров Т.К."]

# Услуги и базовые цены (цену можно изменить при добавлении в заказ)
PRICE_LIST = {
    "Диагностика": 5000,
    "Замена масла": 8000,
    "Ремонт двигателя": 150000,
    "Ремонт подвески": 35000,
    "Ремонт тормозов": 20000,
    "Шиномонтаж": 12000,
    "Кузовные работы": 60000,
    "Электрические работы": 18000,
}

STATUSES = ["Принят", "Диагностика", "Выполняется", "Ожидает запчасти",
            "Готов", "Выдан клиенту", "Отменён"]
DONE, CANCELLED = "Выдан клиенту", "Отменён"
FINAL = (DONE, CANCELLED)                 # после этих статусов заказ менять нельзя
NEW_STATUSES = [s for s in STATUSES if s not in FINAL]
STATUS_COLORS = {"Принят": "#6B7280", "Диагностика": "#7C3AED", "Выполняется": "#2563EB",
                 "Ожидает запчасти": "#D97706", "Готов": "#059669",
                 "Выдан клиенту": "#047857", "Отменён": "#DC2626"}

SORT_NAMES = ["Номер", "Дата", "Срок", "Стоимость", "Статус", "Клиент", "Автомобиль", "Мастер"]
COLUMN_SORT = {"number": "Номер", "date": "Дата", "client": "Клиент", "car": "Автомобиль",
               "master": "Мастер", "total": "Стоимость", "deadline": "Срок", "status": "Статус"}

FILES = {
    "clients": ("clients.csv", ["id", "fio", "phone", "email", "address", "note"]),
    "cars": ("cars.csv", ["plate", "brand", "model", "year", "color", "vin", "mileage", "owner_id"]),
    "orders": ("orders.csv", ["number", "date", "client_id", "plate", "reason", "master", "deadline",
                              "status", "discount", "total", "client_fio", "client_phone",
                              "brand", "car_title", "vin"]),
    "services": ("services.csv", ["order", "service", "qty", "price", "cost"]),
    "parts": ("parts.csv", ["order", "name", "article", "qty", "price", "cost"]),
    "history": ("history.csv", ["order", "datetime", "old_status", "new_status"]),
}

FONT = "Segoe UI"   # заменяется на подходящий шрифт системы при запуске окна

C_BG, C_CARD, C_LINE = "#F3F5F9", "#FFFFFF", "#D9DEE7"
C_ACCENT, C_ACCENT_D = "#2563EB", "#1D4ED8"
C_DANGER, C_TEXT, C_MUTED = "#DC2626", "#111827", "#6B7280"
C_OVER_BG, C_OVER_FG, C_OK = "#FDE2E2", "#B91C1C", "#047857"


# ============================================================ ПРОВЕРКА ДАННЫХ
class ValidationError(ValueError):
    """Ошибка ввода: текст сообщения показывается пользователю."""


def collect(errors, func, *args):
    try:
        return func(*args)
    except ValidationError as exc:
        errors.append(str(exc))
        return None


def raise_errors(errors):
    if len(errors) == 1:
        raise ValidationError(errors[0])
    if errors:
        raise ValidationError("Исправьте ошибки:\n" + "\n".join("• " + e for e in errors))


def digits(text):
    return re.sub(r"\D", "", text or "")


_LOOKALIKE = str.maketrans("АВЕКМНОРСТУХ", "ABEKMHOPCTYX")


def plate_key(text):
    """Ключ для сравнения госномеров (кириллица и латиница считаются одинаковыми)."""
    return re.sub(r"[\s\-]", "", text or "").upper().translate(_LOOKALIKE)


_WORD = re.compile(r"^[^\W\d_]{2,}(?:[-'’][^\W\d_]+)*$")


def clean_fio(raw):
    words = (raw or "").split()
    if not words:
        raise ValidationError("Ф.И.О. не заполнено.")
    if not 2 <= len(words) <= 4 or not all(_WORD.match(w) for w in words) or len(" ".join(words)) > 80:
        raise ValidationError("Ф.И.О.: 2–4 слова только из букв, например «Иванов Иван Петрович».")
    return " ".join(w[0].upper() + w[1:] for w in words)


def clean_phone(raw):
    s = (raw or "").strip()
    if not s:
        raise ValidationError("Телефон не заполнен.")
    bad = ValidationError("Телефон: 10–15 цифр, например +7 (701) 555-12-34.")
    if not re.fullmatch(r"\+?[\d\s()\-]+", s):
        raise bad
    d = digits(s)
    if len(d) == 11 and d[0] in "78":
        d = "7" + d[1:]
    elif len(d) == 10 and not s.startswith("+"):
        d = "7" + d
    elif not 11 <= len(d) <= 15:
        raise bad
    if len(d) == 11 and d[0] == "7":
        return f"+7 ({d[1:4]}) {d[4:7]}-{d[7:9]}-{d[9:11]}"
    return "+" + d


_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")


def clean_email(raw):
    s = (raw or "").strip()
    if not s:
        raise ValidationError("Электронная почта не заполнена.")
    if not _EMAIL.match(s) or len(s) > 80:
        raise ValidationError("Электронная почта указана неверно (пример: name@mail.com).")
    return s.lower()


def clean_plate(raw):
    s = re.sub(r"[\s\-]", "", raw or "").upper()
    if not s:
        raise ValidationError("Госномер не заполнен.")
    if (not re.fullmatch(r"[A-ZА-ЯЁ0-9]{5,10}", s) or not re.search(r"\d", s)
            or not re.search(r"[A-ZА-ЯЁ]", s)):
        raise ValidationError("Госномер: 5–10 символов, буквы и цифры (например, 123ABC01 или А123ВС77).")
    return s


def clean_vin(raw):
    s = re.sub(r"\s", "", raw or "").upper()
    if not s:
        raise ValidationError("VIN-код не заполнен.")
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", s):
        raise ValidationError("VIN-код: ровно 17 символов, латинские буквы (кроме I, O, Q) и цифры.")
    return s


def parse_int(raw, name, lo=None, hi=None):
    s = str(raw or "").strip().replace(" ", "").replace("\u00a0", "")
    if not s:
        raise ValidationError(f"Поле «{name}» не заполнено.")
    if not re.fullmatch(r"\d+", s):
        raise ValidationError(f"Поле «{name}» должно быть целым неотрицательным числом.")
    v = int(s)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValidationError(f"Поле «{name}»: допустимо от {lo} до {hi}.")
    return v


def parse_money(raw, name, allow_zero=False, required=True):
    s = str(raw or "").strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    if not s:
        if required:
            raise ValidationError(f"Поле «{name}» не заполнено.")
        return None
    if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", s):
        raise ValidationError(f"Поле «{name}» должно быть положительным числом (например, 1500 или 1500,50).")
    v = float(s)
    if v == 0 and not allow_zero:
        raise ValidationError(f"Поле «{name}» должно быть больше нуля.")
    return v


def parse_discount(raw):
    s = str(raw or "").strip().replace(",", ".")
    if not re.fullmatch(r"\d{1,3}(\.\d{1,2})?", s) or float(s) > 100:
        raise ValidationError("Скидка должна быть числом от 0 до 100 процентов.")
    return float(s)


def parse_date(raw, name, required=True):
    s = (raw or "").strip()
    if not s:
        if required:
            raise ValidationError(f"Поле «{name}» не заполнено.")
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s, fmt).date()
        except ValueError:
            continue
        if not 2000 <= d.year <= 2100:
            break
        return d
    raise ValidationError(f"Поле «{name}»: неверная дата, используйте формат ДД.ММ.ГГГГ.")


def make_service(name, qty, price):
    name = (name or "").strip()
    if name not in PRICE_LIST:
        raise ValidationError("Выберите услугу из списка.")
    errors = []
    q = collect(errors, parse_int, qty, "Количество", 1, 999)
    p = collect(errors, parse_money, price, "Цена")
    raise_errors(errors)
    return {"service": name, "qty": q, "price": p}


def make_part(name, article, qty, price):
    errors = []
    name = " ".join((name or "").split())
    article = (article or "").strip()
    if not 2 <= len(name) <= 60:
        errors.append("Название запчасти: от 2 до 60 символов.")
    if not re.fullmatch(r"[A-Za-zА-Яа-я0-9][A-Za-zА-Яа-я0-9\-_./ ]{1,29}", article):
        errors.append("Артикул: 2–30 символов (буквы, цифры, - _ . /).")
    q = collect(errors, parse_int, qty, "Количество", 1, 999)
    p = collect(errors, parse_money, price, "Цена")
    raise_errors(errors)
    return {"name": name, "article": article, "qty": q, "price": p}


# ============================================================ РАСЧЁТЫ
def calc_totals(services, parts, discount):
    """Возвращает (услуги, запчасти, сумма скидки, итого): услуги + запчасти − скидка."""
    s = round(sum(x["qty"] * x["price"] for x in services), 2)
    p = round(sum(x["qty"] * x["price"] for x in parts), 2)
    disc = round((s + p) * discount / 100, 2)
    return s, p, disc, round(s + p - disc, 2)


def order_total(o):
    return calc_totals(o["services"], o["parts"], o["discount"])[3]


def is_active(o):
    return o["status"] not in FINAL


def is_overdue(o, today=None):
    return is_active(o) and o["deadline"] < (today or date.today())


def lock_message(o):
    if o["status"] == DONE:
        return f"Заказ {o['number']} выдан клиенту — изменять его запрещено."
    return f"Заказ {o['number']} отменён — изменять его нельзя."


def fmt_date(d):
    return d.strftime("%d.%m.%Y") if d else ""


def fmt_dt(dt):
    return dt.strftime("%d.%m.%Y %H:%M:%S")


def money(v):
    return f"{v:,.2f}".replace(",", "\u00a0").replace(".", ",") + f"\u00a0{CURRENCY}"


# ============================================================ ДАННЫЕ И ПРАВИЛА
class Store:
    def __init__(self, directory):
        self.dir = directory
        self.clients, self.cars, self.orders = [], [], []

    # ---- поиск записей
    def get_client(self, cid):
        return next((c for c in self.clients if c["id"] == cid), None)

    def get_car(self, plate):
        key = plate_key(plate)
        return next((c for c in self.cars if plate_key(c["plate"]) == key), None)

    def get_order(self, number):
        return next((o for o in self.orders if o["number"] == number), None)

    def cars_of(self, cid):
        return [c for c in self.cars if c["owner"] == cid]

    def next_client_id(self):
        ids = [c["id"] for c in self.clients] + [o["client_id"] for o in self.orders]
        return max(ids, default=0) + 1

    def new_number(self):
        nums = [int(m.group(1)) for o in self.orders if (m := re.fullmatch(r"ORD-(\d+)", o["number"]))]
        return f"ORD-{max(nums, default=0) + 1:04d}"

    def all_masters(self):
        return sorted(set(MASTERS) | {o["master"] for o in self.orders})

    def order_brands(self):
        return sorted({self.order_info(o)["brand"] for o in self.orders} - {""})

    def order_info(self, o):
        """Данные клиента и авто заказа: живые, а если удалены — из копии в заказе."""
        c, car, snap = self.get_client(o["client_id"]), self.get_car(o["plate"]), o["snap"]
        return {
            "fio": c["fio"] if c else snap["fio"],
            "phone": c["phone"] if c else snap["phone"],
            "email": c["email"] if c else "",
            "address": c["address"] if c else "",
            "brand": car["brand"] if car else snap["brand"],
            "car": f"{car['brand']} {car['model']} ({car['plate']})" if car else snap["car"],
            "vin": car["vin"] if car else snap["vin"],
        }

    @staticmethod
    def _snapshot(client, car):
        return {"fio": client["fio"], "phone": client["phone"], "brand": car["brand"],
                "car": f"{car['brand']} {car['model']} ({car['plate']})", "vin": car["vin"]}

    # ---- клиенты
    def _clean_client(self, fio, phone, email, address, note, exclude_id=None):
        errors = []
        fio = collect(errors, clean_fio, fio)
        phone = collect(errors, clean_phone, phone)
        email = collect(errors, clean_email, email)
        address, note = " ".join((address or "").split()), " ".join((note or "").split())
        if len(address) > 120:
            errors.append("Адрес: не более 120 символов.")
        if len(note) > 200:
            errors.append("Примечание: не более 200 символов.")
        if phone and any(c["id"] != exclude_id and digits(c["phone"]) == digits(phone) for c in self.clients):
            errors.append("Клиент с таким номером телефона уже зарегистрирован.")
        raise_errors(errors)
        return {"fio": fio, "phone": phone, "email": email, "address": address, "note": note}

    def add_client(self, fio, phone, email, address="", note=""):
        data = self._clean_client(fio, phone, email, address, note)
        client = {"id": self.next_client_id(), **data}
        self.clients.append(client)
        return client

    def update_client(self, cid, fio, phone, email, address="", note=""):
        client = self.get_client(cid)
        if client is None:
            raise ValidationError("Клиент не найден.")
        client.update(self._clean_client(fio, phone, email, address, note, exclude_id=cid))
        return client

    def check_client_deletable(self, cid):
        active = [o["number"] for o in self.orders if o["client_id"] == cid and is_active(o)]
        if active:
            raise ValidationError("Нельзя удалить клиента с активными заказами:\n" + ", ".join(active))

    def delete_client(self, cid):
        client = self.get_client(cid)
        if client is None:
            raise ValidationError("Клиент не найден.")
        self.check_client_deletable(cid)
        removed = len(self.cars_of(cid))
        self.cars = [c for c in self.cars if c["owner"] != cid]
        self.clients.remove(client)
        return removed

    # ---- автомобили
    def _clean_car(self, plate, brand, model, year, color, vin, mileage, owner_id, exclude_key=None):
        errors = []
        plate = collect(errors, clean_plate, plate)
        brand, model = " ".join((brand or "").split()), " ".join((model or "").split())
        color = " ".join((color or "").split())
        if not brand:
            errors.append("Выберите или введите марку автомобиля.")
        elif len(brand) > 30:
            errors.append("Марка: не более 30 символов.")
        if not model:
            errors.append("Модель не заполнена.")
        elif len(model) > 40:
            errors.append("Модель: не более 40 символов.")
        if not color:
            errors.append("Цвет не заполнен.")
        year = collect(errors, parse_int, year, "Год выпуска", 1950, date.today().year + 1)
        vin = collect(errors, clean_vin, vin)
        mileage = collect(errors, parse_int, mileage, "Пробег", 0, 2_000_000)
        if owner_id is None or self.get_client(owner_id) is None:
            errors.append("Выберите владельца автомобиля.")
        for c in self.cars:
            if exclude_key and plate_key(c["plate"]) == exclude_key:
                continue
            if plate and plate_key(c["plate"]) == plate_key(plate):
                errors.append("Автомобиль с таким госномером уже зарегистрирован.")
            if vin and c["vin"] == vin:
                errors.append("Автомобиль с таким VIN-кодом уже зарегистрирован.")
        raise_errors(list(dict.fromkeys(errors)))
        return {"plate": plate, "brand": brand, "model": model, "year": year, "color": color,
                "vin": vin, "mileage": mileage, "owner": owner_id}

    def add_car(self, plate, brand, model, year, color, vin, mileage, owner_id):
        car = self._clean_car(plate, brand, model, year, color, vin, mileage, owner_id)
        self.cars.append(car)
        return car

    def update_car(self, old_plate, plate, brand, model, year, color, vin, mileage, owner_id):
        car = self.get_car(old_plate)
        if car is None:
            raise ValidationError("Автомобиль не найден.")
        old_key = plate_key(old_plate)
        new = self._clean_car(plate, brand, model, year, color, vin, mileage, owner_id, exclude_key=old_key)
        if new["owner"] != car["owner"]:
            busy = [o["number"] for o in self.orders if plate_key(o["plate"]) == old_key and is_active(o)]
            if busy:
                raise ValidationError("Нельзя сменить владельца: у автомобиля есть активные заказы\n" + ", ".join(busy))
        car.update(new)
        for o in self.orders:
            if plate_key(o["plate"]) == old_key:
                o["plate"] = car["plate"]
        return car

    def delete_car(self, plate):
        car = self.get_car(plate)
        if car is None:
            raise ValidationError("Автомобиль не найден.")
        busy = [o["number"] for o in self.orders if plate_key(o["plate"]) == plate_key(plate) and is_active(o)]
        if busy:
            raise ValidationError("Нельзя удалить автомобиль с активными заказами:\n" + ", ".join(busy))
        self.cars.remove(car)

    # ---- заказы
    def _validate_order(self, client_id, plate, reason, master, date_s, deadline_s, discount_s, services, parts):
        errors = []
        client = self.get_client(client_id) if client_id is not None else None
        car = self.get_car(plate) if plate else None
        if client is None:
            errors.append("Выберите клиента.")
        if car is None:
            errors.append("Выберите автомобиль клиента.")
        elif client is not None and car["owner"] != client["id"]:
            errors.append("Выбранный автомобиль принадлежит другому клиенту.")
        reason = " ".join((reason or "").split())
        if not 3 <= len(reason) <= 200:
            errors.append("Причина обращения: от 3 до 200 символов.")
        master = " ".join((master or "").split())
        if not 2 <= len(master) <= 40:
            errors.append("Укажите мастера (от 2 до 40 символов).")
        d = collect(errors, parse_date, date_s, "Дата заказа")
        if d and d > date.today():
            errors.append("Дата заказа не может быть в будущем.")
        dl = collect(errors, parse_date, deadline_s, "Срок выполнения")
        if d and dl and dl < d:
            errors.append("Срок выполнения не может быть раньше даты заказа.")
        disc = collect(errors, parse_discount, discount_s)
        if not services:
            errors.append("Добавьте в заказ хотя бы одну услугу.")
        for s in services:
            if s["qty"] < 1 or s["price"] <= 0:
                errors.append(f"Услуга «{s['service']}»: количество и цена должны быть положительными.")
        for p in parts:
            if p["qty"] < 1 or p["price"] <= 0:
                errors.append(f"Запчасть «{p['name']}»: количество и цена должны быть положительными.")
        raise_errors(errors)
        return client, car, {"date": d, "deadline": dl, "discount": disc, "reason": reason,
                             "master": master, "client_id": client["id"], "plate": car["plate"],
                             "services": [dict(s) for s in services], "parts": [dict(p) for p in parts]}

    def create_order(self, client_id, plate, reason, master, date_s, deadline_s, discount_s,
                     services, parts, status="Принят"):
        if status not in STATUSES:
            raise ValidationError("Выберите статус заказа.")
        if status in FINAL:
            raise ValidationError(f"Новый заказ нельзя создать со статусом «{status}».")
        client, car, data = self._validate_order(client_id, plate, reason, master, date_s,
                                                 deadline_s, discount_s, services, parts)
        order = {"number": self.new_number(), "status": status, **data,
                 "snap": self._snapshot(client, car),
                 "history": [{"dt": datetime.now().replace(microsecond=0), "old": "", "new": status}]}
        self.orders.append(order)
        return order

    def update_order(self, number, client_id, plate, reason, master, date_s, deadline_s,
                     discount_s, services, parts):
        order = self.get_order(number)
        if order is None:
            raise ValidationError("Заказ не найден.")
        if not is_active(order):
            raise ValidationError(lock_message(order))
        client, car, data = self._validate_order(client_id, plate, reason, master, date_s,
                                                 deadline_s, discount_s, services, parts)
        order.update(data)
        order["snap"] = self._snapshot(client, car)
        return order

    def change_status(self, number, new_status):
        order = self.get_order(number)
        if order is None:
            raise ValidationError("Заказ не найден.")
        if not is_active(order):
            raise ValidationError(lock_message(order))
        if new_status not in STATUSES:
            raise ValidationError("Выберите новый статус заказа.")
        if new_status == order["status"]:
            raise ValidationError(f"Заказ уже имеет статус «{new_status}».")
        order["history"].append({"dt": datetime.now().replace(microsecond=0),
                                 "old": order["status"], "new": new_status})
        order["status"] = new_status
        return order

    def overdue_orders(self, today=None):
        return [o for o in self.orders if is_overdue(o, today)]

    # ---- поиск, фильтры, сортировка
    def _sort_key(self, o, name):
        if name == "Дата":
            return (o["date"], o["number"])
        if name == "Срок":
            return (o["deadline"], o["number"])
        if name == "Стоимость":
            return (order_total(o), o["number"])
        if name == "Статус":
            return (STATUSES.index(o["status"]), o["number"])
        info = self.order_info(o)
        if name == "Клиент":
            return (info["fio"].lower(), o["number"])
        if name == "Автомобиль":
            return (info["car"].lower(), o["number"])
        if name == "Мастер":
            return (o["master"].lower(), o["number"])
        return (int(o["number"].split("-")[-1]) if o["number"].split("-")[-1].isdigit() else 0, o["number"])

    def sort_orders(self, orders, name="Номер", desc=False):
        return sorted(orders, key=lambda o: self._sort_key(o, name), reverse=desc)

    def search_orders(self, query="", status="Все", master="Все", brand="Все", date_from="",
                      date_to="", cost_from="", cost_to="", sort="Номер", desc=False):
        d1 = parse_date(date_from, "Дата с", required=False)
        d2 = parse_date(date_to, "Дата по", required=False)
        if d1 and d2 and d1 > d2:
            raise ValidationError("Дата «с» не может быть позже даты «по».")
        c1 = parse_money(cost_from, "Стоимость от", allow_zero=True, required=False)
        c2 = parse_money(cost_to, "Стоимость до", allow_zero=True, required=False)
        if c1 is not None and c2 is not None and c1 > c2:
            raise ValidationError("Стоимость «от» не может быть больше стоимости «до».")
        q = (query or "").strip().lower()
        qc, qd = plate_key(q).lower(), digits(q)
        result = []
        for o in self.orders:
            info = self.order_info(o)
            if q:
                hit = (q in o["number"].lower() or q in info["fio"].lower()
                       or q in info["phone"].lower() or (len(qd) >= 3 and qd in digits(info["phone"]))
                       or qc in plate_key(o["plate"]).lower() or q.replace(" ", "") in info["vin"].lower())
                if not hit:
                    continue
            if status != "Все" and o["status"] != status:
                continue
            if master != "Все" and o["master"].lower() != master.lower():
                continue
            if brand != "Все" and info["brand"] != brand:
                continue
            if d1 and o["date"] < d1:
                continue
            if d2 and o["date"] > d2:
                continue
            total = order_total(o)
            if (c1 is not None and total < c1) or (c2 is not None and total > c2):
                continue
            result.append(o)
        return self.sort_orders(result, sort, desc)

    # ---- статистика
    def stats(self):
        paid = [o for o in self.orders if o["status"] != CANCELLED]
        total = round(sum(order_total(o) for o in paid), 2)
        return {"all": len(self.orders),
                "active": sum(1 for o in self.orders if is_active(o)),
                "done": sum(1 for o in self.orders if o["status"] == DONE),
                "cancelled": sum(1 for o in self.orders if o["status"] == CANCELLED),
                "overdue": len(self.overdue_orders()),
                "total": total, "avg": round(total / len(paid), 2) if paid else 0.0}

    def master_report(self):
        data = {}
        for o in self.orders:
            if o["status"] == CANCELLED:
                continue
            r = data.setdefault(o["master"], {"orders": 0, "done": 0, "work": 0.0, "days": []})
            r["orders"] += 1
            r["work"] += calc_totals(o["services"], [], 0)[0]
            if o["status"] == DONE:
                r["done"] += 1
                issued = [h["dt"].date() for h in o["history"] if h["new"] == DONE]
                if issued:
                    r["days"].append((issued[-1] - o["date"]).days)
        rows = []
        for name in sorted(data):
            r = data[name]
            avg = sum(r["days"]) / len(r["days"]) if r["days"] else None
            rows.append((name, r["orders"], r["done"], round(r["work"], 2), avg))
        return rows

    # ---- CSV: сохранение / загрузка / резервная копия
    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        t = {k: [] for k in FILES}
        for c in self.clients:
            t["clients"].append([c["id"], c["fio"], c["phone"], c["email"], c["address"], c["note"]])
        for c in self.cars:
            t["cars"].append([c["plate"], c["brand"], c["model"], c["year"], c["color"], c["vin"],
                              c["mileage"], c["owner"]])
        for o in self.orders:
            sn = o["snap"]
            t["orders"].append([o["number"], fmt_date(o["date"]), o["client_id"], o["plate"], o["reason"],
                                o["master"], fmt_date(o["deadline"]), o["status"], f"{o['discount']:g}",
                                f"{order_total(o):.2f}", sn["fio"], sn["phone"], sn["brand"], sn["car"], sn["vin"]])
            for s in o["services"]:
                t["services"].append([o["number"], s["service"], s["qty"], f"{s['price']:.2f}",
                                      f"{s['qty'] * s['price']:.2f}"])
            for p in o["parts"]:
                t["parts"].append([o["number"], p["name"], p["article"], p["qty"], f"{p['price']:.2f}",
                                   f"{p['qty'] * p['price']:.2f}"])
            for h in o["history"]:
                t["history"].append([o["number"], fmt_dt(h["dt"]), h["old"], h["new"]])
        for key, rows in t.items():
            name, fields = FILES[key]
            path = os.path.join(self.dir, name)
            tmp = path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f, delimiter=";")
                    w.writerow(fields)
                    w.writerows(rows)
                os.replace(tmp, path)
            except OSError:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                raise

    @staticmethod
    def _read(path, fields):
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=";")
            if reader.fieldnames is None or set(fields) - set(reader.fieldnames):
                raise ValueError("не хватает столбцов")
            return list(reader)

    def _quarantine(self, path):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        new = f"{path}.broken_{stamp}"
        try:
            os.replace(path, new)
            return os.path.basename(new)
        except OSError:
            return ""

    def load(self):
        """Читает CSV-файлы. Возвращает список предупреждений (пустой — всё в порядке)."""
        self.clients, self.cars, self.orders = [], [], []
        warnings, raw, missing = [], {}, []
        for key, (name, fields) in FILES.items():
            path = os.path.join(self.dir, name)
            try:
                rows = self._read(path, fields)
            except (csv.Error, UnicodeDecodeError, ValueError) as exc:
                moved = self._quarantine(path)
                warnings.append(f"Файл «{name}» повреждён ({exc}); его данные не загружены."
                                + (f" Копия сохранена как «{moved}»." if moved else ""))
                rows = []
            except OSError as exc:
                warnings.append(f"Не удалось прочитать файл «{name}»: {exc}")
                rows = []
            else:
                if rows is None:
                    missing.append(name)
                    rows = []
            raw[key] = rows
        if missing and len(missing) < len(FILES):
            warnings.append("Отсутствуют файлы: " + ", ".join(missing) + ". Соответствующие данные пусты.")

        skipped = 0
        for r in raw["clients"]:
            try:
                c = {"id": int(r["id"]), "fio": r["fio"].strip(), "phone": r["phone"].strip(),
                     "email": r["email"].strip(), "address": r["address"].strip(), "note": r["note"].strip()}
                if not c["fio"]:
                    raise ValueError
                self.clients.append(c)
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        for r in raw["cars"]:
            try:
                c = {"plate": r["plate"].strip(), "brand": r["brand"].strip(), "model": r["model"].strip(),
                     "year": int(r["year"]), "color": r["color"].strip(), "vin": r["vin"].strip(),
                     "mileage": int(r["mileage"]), "owner": int(r["owner_id"])}
                if not c["plate"]:
                    raise ValueError
                self.cars.append(c)
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        for r in raw["orders"]:
            try:
                status = r["status"].strip()
                if status not in STATUSES:
                    raise ValueError
                disc = float(r["discount"])
                if not 0 <= disc <= 100:
                    raise ValueError
                self.orders.append({
                    "number": r["number"].strip(), "date": parse_date(r["date"], "date"),
                    "client_id": int(r["client_id"]), "plate": r["plate"].strip(),
                    "reason": r["reason"].strip(), "master": r["master"].strip(),
                    "deadline": parse_date(r["deadline"], "deadline"), "status": status,
                    "discount": disc, "services": [], "parts": [], "history": [],
                    "snap": {"fio": r["client_fio"].strip(), "phone": r["client_phone"].strip(),
                             "brand": r["brand"].strip(), "car": r["car_title"].strip(), "vin": r["vin"].strip()}})
                if not self.orders[-1]["number"]:
                    self.orders.pop()
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        by_num = {o["number"]: o for o in self.orders}
        for r in raw["services"]:
            try:
                by_num[r["order"]]["services"].append(
                    {"service": r["service"].strip(), "qty": int(r["qty"]), "price": float(r["price"])})
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        for r in raw["parts"]:
            try:
                by_num[r["order"]]["parts"].append(
                    {"name": r["name"].strip(), "article": r["article"].strip(),
                     "qty": int(r["qty"]), "price": float(r["price"])})
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        for r in raw["history"]:
            try:
                by_num[r["order"]]["history"].append(
                    {"dt": datetime.strptime(r["datetime"].strip(), "%d.%m.%Y %H:%M:%S"),
                     "old": r["old_status"].strip(), "new": r["new_status"].strip()})
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped += 1
        for o in self.orders:
            o["history"].sort(key=lambda h: h["dt"])
            if not o["history"]:
                o["history"].append({"dt": datetime.combine(o["date"], time(9, 0)), "old": "", "new": o["status"]})
        if skipped:
            warnings.append(f"Пропущено повреждённых строк в файлах: {skipped}.")
        return warnings

    def backup(self):
        self.save()
        dest = os.path.join(self.dir, "backups", "backup_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        os.makedirs(dest, exist_ok=True)
        for name, _ in FILES.values():
            shutil.copy2(os.path.join(self.dir, name), os.path.join(dest, name))
        return dest

    # ---- демонстрационные данные
    def load_demo(self):
        today = date.today()
        ds = lambda n: fmt_date(today - timedelta(days=n))
        c1 = self.add_client("Иванов Иван Петрович", "+7 (900) 111-22-33", "ivanov@mail.com", "ул. Центральная, 15", "Постоянный клиент")
        c2 = self.add_client("Смирнова Анна Сергеевна", "+7 (900) 222-33-44", "smirnova@mail.com", "пр. Мира, 7", "")
        c3 = self.add_client("Козлов Дмитрий Андреевич", "+7 (900) 333-44-55", "kozlov@mail.com", "", "Предпочитает звонки")
        k1 = self.add_car("123ABC01", "Toyota", "Camry", "2018", "Белый", "JTDKB20U793012345", "85000", c1["id"])
        k2 = self.add_car("777KZA02", "Hyundai", "Elantra", "2020", "Серый", "KMHDH41EX8U123456", "42000", c2["id"])
        k3 = self.add_car("B456CD99", "Volkswagen", "Polo", "2015", "Синий", "WVWZZZ1KZBW123456", "131000", c3["id"])
        k4 = self.add_car("H321OP55", "Lada (ВАЗ)", "Vesta", "2019", "Чёрный", "XTA210930Y2765432", "67000", c1["id"])
        sv = lambda n, q=1, p=None: make_service(n, str(q), str(p if p is not None else PRICE_LIST[n]))

        def make(client, car, reason, master, age, term, disc, services, parts, status):
            o = self.create_order(client["id"], car["plate"], reason, master, ds(age),
                                  fmt_date(today - timedelta(days=age) + timedelta(days=term)),
                                  str(disc), services, parts)
            o["history"][0]["dt"] = datetime.combine(today - timedelta(days=age), time(10, 0))
            path = {"Принят": [], "Диагностика": ["Диагностика"], "Выполняется": ["Диагностика", "Выполняется"],
                    "Ожидает запчасти": ["Диагностика", "Ожидает запчасти"],
                    "Выдан клиенту": ["Диагностика", "Выполняется", "Готов", DONE]}[status]
            for i, st in enumerate(path):
                self.change_status(o["number"], st)
                o["history"][-1]["dt"] = datetime.combine(today - timedelta(days=age) + timedelta(days=i + 1), time(12, 0))
            return o

        make(c1, k1, "Замена масла, шум в подвеске", "Иванов А.П.", 12, 3, 0,
             [sv("Замена масла"), sv("Ремонт подвески")], [make_part("Масло 5W-30", "OIL-5W30", "4", "3500")], "Выполняется")
        make(c2, k2, "Check Engine, плавают обороты", "Ким Д.Н.", 5, 7, 5,
             [sv("Диагностика"), sv("Электрические работы")], [], "Диагностика")
        make(c3, k3, "Стук в тормозах", "Петров С.В.", 20, 5, 10,
             [sv("Ремонт тормозов", 2, 20000)], [make_part("Колодки передние", "BP-2210", "1", "14000")], "Выдан клиенту")
        make(c1, k4, "Ремонт после парковки", "Сериков Е.Б.", 3, 10, 0,
             [sv("Кузовные работы")], [make_part("Бампер передний", "BMP-VST-01", "1", "45000")], "Ожидает запчасти")
        make(c2, k2, "Сезонная смена резины", "Омаров Т.К.", 1, 1, 0, [sv("Шиномонтаж")], [], "Принят")


# ============================================================ САМОПРОВЕРКА
def run_self_tests():
    """Проверки к заданию 47. Работают во временной папке и не трогают реальные данные."""
    res = []

    def check(name, ok):
        res.append((name, bool(ok)))

    def fails(fn, *a, **k):
        try:
            fn(*a, **k)
        except ValidationError:
            return True
        return False

    tmp = tempfile.mkdtemp(prefix="autoservice_test_")
    try:
        st = Store(tmp)
        check("Первый запуск без файлов данных проходит без ошибок", st.load() == [])
        check("Клиент: пустые поля не принимаются", fails(st.add_client, "", "", "", "", ""))
        check("Клиент: Ф.И.О. с цифрами или из одного слова отклоняется",
              fails(st.add_client, "Иван1 Петров", "+7 701 555 12 34", "a@b.kz") and
              fails(st.add_client, "Иванов", "+7 701 555 12 34", "a@b.kz"))
        check("Клиент: неверный телефон отклоняется", fails(st.add_client, "Иванов Иван", "12-34", "a@b.kz"))
        check("Клиент: неверная почта отклоняется", fails(st.add_client, "Иванов Иван", "+7 701 555 12 34", "ivan@"))
        c1 = st.add_client("иванов иван петрович", "8 (701) 555-12-34", "Ivan@Mail.com", "ул. Мира, 1", "")
        check("Клиент: корректные данные принимаются, телефон приводится к +7 (…)",
              c1["phone"] == "+7 (701) 555-12-34" and c1["fio"] == "Иванов Иван Петрович")
        check("Клиент: повторный номер телефона отклоняется",
              fails(st.add_client, "Петров Пётр", "+7 701 555 12 34", "p@mail.com"))
        c2 = st.add_client("Смирнова Анна", "+7 (702) 111-22-33", "anna@mail.com")

        good = dict(plate="123ABC01", brand="Toyota", model="Camry", year="2018", color="Белый",
                    vin="JTDKB20U793012345", mileage="85000", owner_id=c1["id"])
        check("Авто: пустые поля не принимаются", fails(st.add_car, "", "", "", "", "", "", "", None))
        check("Авто: неверный госномер отклоняется", fails(st.add_car, **dict(good, plate="!!")))
        check("Авто: неверный год (1900, 2999, текст, пусто) отклоняется",
              all(fails(st.add_car, **dict(good, year=y)) for y in ("1900", "2999", "abc", "")))
        check("Авто: неверный пробег (-5, текст) отклоняется",
              all(fails(st.add_car, **dict(good, mileage=m)) for m in ("-5", "abc")))
        check("Авто: VIN неверной длины или с запрещёнными буквами отклоняется",
              fails(st.add_car, **dict(good, vin="ABC123")) and fails(st.add_car, **dict(good, vin="JTDKB20U79301234O")))
        car = st.add_car(**good)
        car2 = st.add_car(**dict(good, plate="777KZA02", vin="KMHDH41EX8U123456", owner_id=c2["id"]))
        check("Авто: корректные данные принимаются", car["plate"] == "123ABC01")
        check("Авто: дубликат госномера (в т.ч. кириллицей) отклоняется",
              fails(st.add_car, **dict(good, plate="123АВС01", vin="WVWZZZ1KZBW123456")))
        check("Авто: дубликат VIN-кода отклоняется", fails(st.add_car, **dict(good, plate="999XYZ77")))

        check("Услуга: цена 0, отрицательная или текстом отклоняется",
              all(fails(make_service, "Замена масла", "1", p) for p in ("0", "-5", "abc", "")))
        check("Услуга: количество 0 или дробное отклоняется",
              all(fails(make_service, "Замена масла", q, "1500") for q in ("0", "1.5", "")))
        check("Запчасть: цена 0 / количество 0 / пустой артикул отклоняется",
              fails(make_part, "Фильтр", "OF-1", "1", "0") and fails(make_part, "Фильтр", "OF-1", "0", "100")
              and fails(make_part, "Фильтр", "", "1", "100"))

        svc = [make_service("Замена масла", "2", "1500")]
        prt = [make_part("Фильтр масляный", "OF-1234", "3", "200")]
        today = date.today()
        base = dict(client_id=c1["id"], plate=car["plate"], reason="Замена масла", master="Иванов А.П.",
                    date_s=fmt_date(today), deadline_s=fmt_date(today + timedelta(days=3)),
                    discount_s="10", services=svc, parts=prt)
        check("Заказ без услуг отклоняется", fails(st.create_order, **dict(base, services=[])))
        check("Скидка -1, 101, текст и пустая отклоняются",
              all(fails(st.create_order, **dict(base, discount_s=d)) for d in ("-1", "101", "abc", "")))
        check("Скидка 0 и 100 допустимы", parse_discount("0") == 0 and parse_discount("100") == 100)
        check("Срок раньше даты заказа отклоняется",
              fails(st.create_order, **dict(base, deadline_s=fmt_date(today - timedelta(days=1)))))
        check("Дата заказа в будущем отклоняется",
              fails(st.create_order, **dict(base, date_s=fmt_date(today + timedelta(days=2)),
                                            deadline_s=fmt_date(today + timedelta(days=5)))))
        check("Автомобиль другого клиента отклоняется", fails(st.create_order, **dict(base, client_id=c2["id"])))
        o1 = st.create_order(**base)
        o2 = st.create_order(**dict(base, discount_s="0"))
        check("Номера заказов формируются автоматически: ORD-0001, ORD-0002",
              (o1["number"], o2["number"]) == ("ORD-0001", "ORD-0002"))
        check("Расчёт: 2×1500 + 3×200 − 10% = 3240", order_total(o1) == 3240.0)
        check("Расчёт без скидки: 3600", order_total(o2) == 3600.0)

        st.change_status("ORD-0001", "Диагностика")
        check("Смена статуса записывает историю с датой и временем",
              len(o1["history"]) == 2 and o1["history"][-1]["new"] == "Диагностика")
        check("Тот же статус повторно установить нельзя", fails(st.change_status, "ORD-0001", "Диагностика"))
        o3 = st.create_order(**dict(base, date_s=fmt_date(today - timedelta(days=10)),
                                    deadline_s=fmt_date(today - timedelta(days=3))))
        check("Просроченный заказ определяется", [o["number"] for o in st.overdue_orders()] == ["ORD-0003"])

        check("Поиск по телефону", {o["number"] for o in st.search_orders(query="701 555")} == {"ORD-0001", "ORD-0002", "ORD-0003"})
        check("Поиск по госномеру и VIN-коду",
              len(st.search_orders(query="123abc01")) == 3 and len(st.search_orders(query="jtdkb20u793012345")) == 3)
        check("Поиск по номеру заказа", [o["number"] for o in st.search_orders(query="ORD-0002")] == ["ORD-0002"])
        check("Фильтр по статусу", [o["number"] for o in st.search_orders(status="Диагностика")] == ["ORD-0001"])
        check("Фильтр по стоимости", [o["number"] for o in st.search_orders(cost_from="3500")] == ["ORD-0002"])
        check("Сортировка по стоимости по убыванию", st.search_orders(sort="Стоимость", desc=True)[0]["number"] == "ORD-0002")
        check("Неверная дата в фильтре отклоняется", fails(st.search_orders, date_from="31.31.2026"))

        check("Удаление клиента с активными заказами запрещено", fails(st.delete_client, c1["id"]))
        check("Удаление автомобиля с активными заказами запрещено", fails(st.delete_car, car["plate"]))

        st.save()
        st2 = Store(tmp)
        warns = st2.load()
        check("CSV: сохранение и загрузка без потерь",
              not warns and len(st2.clients) == 2 and len(st2.cars) == 2 and len(st2.orders) == 3
              and order_total(st2.get_order("ORD-0001")) == 3240.0
              and len(st2.get_order("ORD-0001")["history"]) == 2)
        backup = st2.backup()
        check("Резервная копия создаёт все 6 файлов", len(os.listdir(backup)) == 6)

        for num in ("ORD-0001", "ORD-0002", "ORD-0003"):
            st.change_status(num, "Готов")
            st.change_status(num, DONE)
        check("Заказ «Выдан клиенту» нельзя изменить (статус и содержимое)",
              fails(st.change_status, "ORD-0001", "Выполняется") and fails(st.update_order, "ORD-0001", **{k: v for k, v in base.items()}))
        report = st.master_report()
        check("Отчёт по мастерам: 3 заказа, 3 завершено, ср. длительность 0 дн.",
              report and report[0][1] == 3 and report[0][2] == 3)
        check("Клиент без активных заказов удаляется вместе с автомобилями",
              st.delete_client(c1["id"]) == 1 and st.get_client(c1["id"]) is None and st.get_car("123ABC01") is None)
        check("Заказы удалённого клиента остаются читаемыми", st.order_info(st.get_order("ORD-0001"))["fio"] == "Иванов Иван Петрович")

        bad_dir = os.path.join(tmp, "bad")
        os.makedirs(bad_dir)
        with open(os.path.join(bad_dir, "clients.csv"), "wb") as f:
            f.write(b"\xff\xfe\x00\x80;;garbage")
        st3 = Store(bad_dir)
        check("Повреждённый CSV не роняет программу, выдаётся предупреждение",
              any("повреждён" in w for w in st3.load()) and st3.clients == [])
    except Exception as exc:  # непредвиденная ошибка самого теста
        res.append((f"Непредвиденная ошибка: {exc!r}", False))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


# ============================================================ ОФОРМЛЕНИЕ
def pick_font(root):
    """Segoe UI есть только в Windows; на macOS и Linux берём доступный шрифт без подмены символов."""
    global FONT
    from tkinter import font as tkfont
    have = set(tkfont.families(root))
    FONT = next((f for f in (FONT, "Helvetica Neue", "Arial", "DejaVu Sans") if f in have), "TkDefaultFont")


def setup_style(root):
    pick_font(root)
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=C_BG)
    base, bold = (FONT, 10), (FONT, 10, "bold")
    s.configure(".", font=base, background=C_BG, foreground=C_TEXT)
    s.configure("TFrame", background=C_BG)
    s.configure("TLabel", background=C_BG, foreground=C_TEXT)
    s.configure("Muted.TLabel", foreground=C_MUTED)
    s.configure("Title.TLabel", font=(FONT, 16, "bold"))
    s.configure("Total.TLabel", font=(FONT, 14, "bold"), foreground=C_ACCENT)
    s.configure("Bold.TLabel", font=bold)
    s.configure("Danger.TLabel", foreground=C_DANGER, font=bold)
    s.configure("TLabelframe", background=C_BG, bordercolor=C_LINE, relief="solid")
    s.configure("TLabelframe.Label", background=C_BG, foreground=C_TEXT, font=bold)
    s.configure("TButton", padding=(12, 6), background="#E5E9F0", borderwidth=0, focusthickness=0)
    s.map("TButton", background=[("active", "#D5DBE6"), ("disabled", "#EEF0F4")],
          foreground=[("disabled", "#9CA3AF")])
    s.configure("Accent.TButton", background=C_ACCENT, foreground="white")
    s.map("Accent.TButton", background=[("active", C_ACCENT_D), ("disabled", "#93C5FD")],
          foreground=[("disabled", "white")])
    s.configure("Danger.TButton", background=C_DANGER, foreground="white")
    s.map("Danger.TButton", background=[("active", "#B91C1C"), ("disabled", "#FCA5A5")],
          foreground=[("disabled", "white")])
    s.configure("TEntry", padding=5, fieldbackground="white")
    s.map("TEntry", fieldbackground=[("readonly", "#EEF1F6")])
    s.configure("TCombobox", padding=5, fieldbackground="white", arrowsize=14)
    s.map("TCombobox", fieldbackground=[("readonly", "white"), ("disabled", "#EEF1F6")])
    s.configure("TSpinbox", padding=4, fieldbackground="white")
    s.configure("TNotebook", background=C_BG, borderwidth=0)
    s.configure("TNotebook.Tab", padding=(16, 8), font=bold, background="#E5E9F0")
    s.map("TNotebook.Tab", background=[("selected", C_CARD)], foreground=[("selected", C_ACCENT)])
    s.configure("Treeview", rowheight=26, background="white", fieldbackground="white", bordercolor=C_LINE)
    s.configure("Treeview.Heading", font=bold, background="#E9EDF4", padding=6)
    s.map("Treeview", background=[("selected", C_ACCENT)], foreground=[("selected", "white")])
    # обход ошибки Tk 8.6.9: теги Treeview не окрашивались
    for opt in ("foreground", "background"):
        fixed = [e for e in s.map("Treeview", query_opt=opt) if e[:2] != ("!disabled", "!selected")]
        s.map("Treeview", **{opt: fixed})
    root.option_add("*TCombobox*Listbox.font", base)


def make_tree(parent, cols, height=8):
    """cols: [(id, заголовок, ширина, выравнивание)] → (рамка, Treeview) с двумя полосами прокрутки."""
    box = ttk.Frame(parent)
    tree = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", height=height, selectmode="browse")
    for cid, head, width, anchor in cols:
        tree.heading(cid, text=head)
        tree.column(cid, width=width, minwidth=min(width, 50), anchor=anchor, stretch=True)
    vsb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    tree.tag_configure("overdue", foreground=C_OVER_FG, background=C_OVER_BG)
    return box, tree


def label_id(label):
    m = re.match(r"^(\d+) —", label or "")
    return int(m.group(1)) if m else None


def kv_rows(parent, rows, wrap=210):
    for i, (k, v) in enumerate(rows):
        ttk.Label(parent, text=k + ":", style="Muted.TLabel").grid(row=i, column=0, sticky="nw", padx=(0, 8), pady=2)
        ttk.Label(parent, text=v or "—", wraplength=wrap, justify="left").grid(row=i, column=1, sticky="nw", pady=2)


# ============================================================ ПРИЛОЖЕНИЕ
class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = max(1000, min(1180, sw - 40)), max(700, min(800, sh - 80))
        root.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 2 - 20, 0)}")
        root.minsize(1000, 700)
        setup_style(root)

        self.store = Store(DATA_DIR)
        self.sel_client = None        # id редактируемого клиента
        self.sel_car = None           # госномер редактируемого автомобиля
        self.editing_order = None     # номер редактируемого заказа
        self.draft_services, self.draft_parts = [], []
        self.car_map = {}
        self.list_sort = ["Номер", False]
        self.status = tk.StringVar(value="Готово к работе")

        self.build_header()
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(4, 0))
        tabs = {}
        for key, title in (("clients", "Клиенты"), ("cars", "Автомобили"), ("order", "Заказ"),
                           ("list", "Список заказов"), ("search", "Поиск"), ("stats", "Статистика")):
            tabs[key] = ttk.Frame(self.nb, padding=12)
            self.nb.add(tabs[key], text=title)
        self.tab_order = tabs["order"]
        self.nb.bind("<<NotebookTabChanged>>", self.on_tab_changed)
        self.build_clients_tab(tabs["clients"])
        self.build_cars_tab(tabs["cars"])
        self.build_order_tab(tabs["order"])
        self.build_list_tab(tabs["list"])
        self.build_search_tab(tabs["search"])
        self.build_stats_tab(tabs["stats"])
        tk.Label(root, textvariable=self.status, anchor="w", bg=C_BG, fg=C_MUTED, padx=16, pady=6).pack(fill="x")

        warnings = self.store.load()
        self.order_clear()
        self.refresh_all()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        if warnings:
            messagebox.showwarning("Загрузка данных", "\n\n".join(warnings), parent=root)
        self.warn_overdue()
        root.after(3600 * 1000, self.tick)

    # ---------- общие помощники
    def on_tab_changed(self, _event=None):
        """На macOS Tk иногда не дорисовывает элементы только что открытой вкладки: перерисовываем их."""
        def redraw():
            try:
                tab = self.nb.nametowidget(self.nb.select())
            except tk.TclError:
                return
            tab.update_idletasks()
            for child in tab.winfo_children():
                child.lift()
        for delay in (50, 400):          # после того как вкладка уже показана и разложена
            self.root.after(delay, redraw)

    def note(self, msg):
        self.status.set(f"{datetime.now():%H:%M:%S}   {msg}")

    def warn(self, msg, title="Проверьте данные"):
        messagebox.showwarning(title, msg, parent=self.root)

    def info(self, msg, title="Информация"):
        messagebox.showinfo(title, msg, parent=self.root)

    def persist(self):
        try:
            self.store.save()
            return True
        except OSError as exc:
            messagebox.showerror("Ошибка записи", f"Не удалось сохранить данные в папку\n{self.store.dir}\n\n{exc}\n\n"
                                 "Данные сохранены только в памяти программы.", parent=self.root)
            return False

    def on_close(self):
        if not self.persist() and not messagebox.askyesno("Выход", "Данные не сохранены. Всё равно выйти?", parent=self.root):
            return
        self.root.destroy()

    def tick(self):
        self.refresh_all()
        self.root.after(3600 * 1000, self.tick)

    @staticmethod
    def client_label(c):
        return f"{c['id']} — {c['fio']} ({c['phone']})"

    def refresh_all(self):
        self.refresh_clients()
        self.refresh_cars()
        self.refresh_owner_values()
        self.refresh_filter_values()
        self.refresh_list()
        self.apply_search()
        self.refresh_stats()
        self.update_banner()

    # ---------- шапка и панель просроченных заказов
    def build_header(self):
        head = ttk.Frame(self.root, padding=(16, 12, 16, 4))
        head.pack(fill="x")
        ttk.Label(head, text="Система управления автосервисом", style="Title.TLabel").pack(side="left")
        bar = ttk.Frame(head)
        bar.pack(side="right")
        for text, cmd in (("Сохранить", self.on_save), ("Резервная копия", self.on_backup),
                          ("Демо-данные", self.on_demo), ("Проверка (тесты)", self.on_tests)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(6, 0))
        self.banner = tk.Label(self.root, text="", anchor="w", bg=C_BG, fg=C_OK, padx=18, pady=4,
                               font=(FONT, 10, "bold"))
        self.banner.pack(fill="x")

    def update_banner(self):
        late = self.store.overdue_orders()
        if late:
            today = date.today()
            parts = [f"{o['number']} (на {(today - o['deadline']).days} дн.)" for o in late[:5]]
            more = f" и ещё {len(late) - 5}" if len(late) > 5 else ""
            self.banner.config(text=f"Внимание! Нарушен срок выполнения: {len(late)} — " + ", ".join(parts) + more,
                               bg=C_OVER_BG, fg=C_OVER_FG)
        else:
            self.banner.config(text="Просроченных заказов нет", bg=C_BG, fg=C_OK)

    def warn_overdue(self):
        late = self.store.overdue_orders()
        if late:
            today = date.today()
            lines = [f"{o['number']} — срок {fmt_date(o['deadline'])}, просрочка {(today - o['deadline']).days} дн."
                     for o in late[:10]]
            self.warn("Нарушены сроки выполнения заказов:\n\n" + "\n".join(lines)
                      + ("\n…" if len(late) > 10 else ""), "Просроченные заказы")

    def on_save(self):
        if self.persist():
            self.note("Данные сохранены в CSV-файлы")
            self.info(f"Данные сохранены в папку:\n{self.store.dir}")

    def on_backup(self):
        try:
            path = self.store.backup()
        except OSError as exc:
            messagebox.showerror("Ошибка резервного копирования", str(exc), parent=self.root)
            return
        self.note("Резервная копия создана")
        self.info(f"Резервная копия создана:\n{path}")

    def on_demo(self):
        if not messagebox.askyesno("Демо-данные", "Добавить демонстрационные данные к существующим?", parent=self.root):
            return
        try:
            self.store.load_demo()
        except ValidationError as exc:
            self.warn("Демо-данные добавить не удалось (возможно, они уже добавлены):\n" + str(exc))
            self.refresh_all()
            return
        self.persist()
        self.refresh_all()
        self.warn_overdue()
        self.note("Демо-данные добавлены")

    def on_tests(self):
        results = run_self_tests()
        win = tk.Toplevel(self.root)
        win.title("Проверка работы программы")
        win.geometry("820x560")
        win.transient(self.root)
        win.configure(bg=C_BG)
        ok = sum(1 for _, r in results if r)
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        body.rowconfigure(1, weight=1)
        body.columnconfigure(0, weight=1)
        ttk.Label(body, text=f"Пройдено проверок: {ok} из {len(results)}",
                  style="Title.TLabel" if ok == len(results) else "Danger.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        box, tree = make_tree(body, [("name", "Проверка", 640, "w"), ("res", "Результат", 100, "center")], height=18)
        box.grid(row=1, column=0, sticky="nsew")
        tree.tag_configure("bad", foreground=C_OVER_FG, background=C_OVER_BG)
        for name, r in results:
            tree.insert("", "end", values=(name, "Пройдена" if r else "ОШИБКА"), tags=() if r else ("bad",))
        ttk.Button(body, text="Закрыть", command=win.destroy).grid(row=2, column=0, sticky="e", pady=(8, 0))

    # ---------- вкладка «Клиенты»
    def build_clients_tab(self, tab):
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(0, weight=1)
        form = ttk.LabelFrame(tab, text="Данные клиента", padding=12)
        form.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        self.cl_title = ttk.Label(form, text="Новый клиент", style="Muted.TLabel")
        self.cl_title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.cl = {k: tk.StringVar() for k in ("fio", "phone", "email", "address", "note")}
        for i, (text, key) in enumerate((("Ф.И.О. *", "fio"), ("Телефон *", "phone"), ("Эл. почта *", "email"),
                                         ("Адрес", "address"), ("Примечание", "note")), start=1):
            ttk.Label(form, text=text).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 8))
            ttk.Entry(form, textvariable=self.cl[key], width=30).grid(row=i, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="* обязательные поля\nТелефон: +7 (701) 555-12-34", style="Muted.TLabel",
                  justify="left").grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        btns = ttk.Frame(form)
        btns.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        btns.columnconfigure((0, 1), weight=1)
        ttk.Button(btns, text="Создать клиента", style="Accent.TButton", command=self.client_create).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Button(btns, text="Сохранить изменения", command=self.client_update).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Button(btns, text="Удалить", style="Danger.TButton", command=self.client_delete).grid(
            row=2, column=0, sticky="ew", padx=(0, 3), pady=3)
        ttk.Button(btns, text="Очистить форму", command=self.client_clear).grid(
            row=2, column=1, sticky="ew", padx=(3, 0), pady=3)
        right = ttk.Frame(tab)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        ttk.Label(right, text="Список клиентов (выберите строку для редактирования)", style="Bold.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 6))
        box, self.cl_tree = make_tree(right, [("id", "№", 50, "center"), ("fio", "Ф.И.О.", 220, "w"),
                                              ("phone", "Телефон", 150, "w"), ("email", "Эл. почта", 210, "w"),
                                              ("cars", "Авто", 60, "center")])
        box.grid(row=1, column=0, sticky="nsew")
        self.cl_tree.bind("<<TreeviewSelect>>", self.client_selected)

    def refresh_clients(self):
        self.cl_tree.delete(*self.cl_tree.get_children())
        for c in self.store.clients:
            self.cl_tree.insert("", "end", iid=str(c["id"]),
                                values=(c["id"], c["fio"], c["phone"], c["email"], len(self.store.cars_of(c["id"]))))

    def client_selected(self, _event=None):
        sel = self.cl_tree.selection()
        c = self.store.get_client(int(sel[0])) if sel else None
        if not c:
            return
        self.sel_client = c["id"]
        for k, var in self.cl.items():
            var.set(c[k])
        self.cl_title.config(text=f"Редактирование клиента № {c['id']}")

    def client_clear(self):
        self.sel_client = None
        for var in self.cl.values():
            var.set("")
        self.cl_tree.selection_remove(self.cl_tree.selection())
        self.cl_title.config(text="Новый клиент")

    def client_create(self):
        try:
            c = self.store.add_client(**{k: v.get() for k, v in self.cl.items()})
        except ValidationError as exc:
            return self.warn(str(exc))
        self.persist()
        self.client_clear()
        self.refresh_all()
        self.note(f"Клиент «{c['fio']}» добавлен (№ {c['id']})")

    def client_update(self):
        if self.sel_client is None:
            return self.info("Сначала выберите клиента в таблице.")
        try:
            c = self.store.update_client(self.sel_client, **{k: v.get() for k, v in self.cl.items()})
        except ValidationError as exc:
            return self.warn(str(exc))
        self.persist()
        self.client_clear()
        self.refresh_all()
        self.note(f"Данные клиента «{c['fio']}» обновлены")

    def client_delete(self):
        if self.sel_client is None:
            return self.info("Сначала выберите клиента в таблице.")
        c = self.store.get_client(self.sel_client)
        try:
            self.store.check_client_deletable(c["id"])
        except ValidationError as exc:
            return self.warn(str(exc), "Удаление невозможно")
        n = len(self.store.cars_of(c["id"]))
        text = f"Удалить клиента «{c['fio']}»?" + (f"\nБудут удалены и его автомобили: {n}." if n else "")
        if not messagebox.askyesno("Подтверждение удаления", text, icon="warning", parent=self.root):
            return
        self.store.delete_client(c["id"])
        self.persist()
        self.client_clear()
        self.refresh_all()
        self.note(f"Клиент «{c['fio']}» удалён")

    # ---------- вкладка «Автомобили»
    def build_cars_tab(self, tab):
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(0, weight=1)
        form = ttk.LabelFrame(tab, text="Данные автомобиля", padding=12)
        form.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        self.ca_title = ttk.Label(form, text="Новый автомобиль", style="Muted.TLabel")
        self.ca_title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.ca = {k: tk.StringVar() for k in ("plate", "brand", "model", "year", "color", "vin", "mileage", "owner")}
        rows = (("Госномер *", "plate", None), ("Марка *", "brand", BRANDS), ("Модель *", "model", None),
                ("Год выпуска *", "year", None), ("Цвет *", "color", COLORS), ("VIN-код *", "vin", None),
                ("Пробег, км *", "mileage", None), ("Владелец *", "owner", "owners"))
        for i, (text, key, values) in enumerate(rows, start=1):
            ttk.Label(form, text=text).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 8))
            if values is None:
                w = ttk.Entry(form, textvariable=self.ca[key], width=30)
            elif values == "owners":
                w = self.ca_owner_cb = ttk.Combobox(form, textvariable=self.ca[key], state="readonly", width=28)
            else:
                w = ttk.Combobox(form, textvariable=self.ca[key], values=values, width=28)
            w.grid(row=i, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="Госномер: 123ABC01\nVIN: 17 знаков, без букв I, O, Q", style="Muted.TLabel",
                  justify="left").grid(row=9, column=0, columnspan=2, sticky="w", pady=(4, 0))
        btns = ttk.Frame(form)
        btns.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        btns.columnconfigure((0, 1), weight=1)
        ttk.Button(btns, text="Создать автомобиль", style="Accent.TButton", command=self.car_create).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Button(btns, text="Сохранить изменения", command=self.car_update).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Button(btns, text="Удалить", style="Danger.TButton", command=self.car_delete).grid(
            row=2, column=0, sticky="ew", padx=(0, 3), pady=3)
        ttk.Button(btns, text="Очистить форму", command=self.car_clear).grid(
            row=2, column=1, sticky="ew", padx=(3, 0), pady=3)
        right = ttk.Frame(tab)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        ttk.Label(right, text="Список автомобилей (выберите строку для редактирования)", style="Bold.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 6))
        box, self.ca_tree = make_tree(right, [("plate", "Госномер", 100, "w"), ("brand", "Марка", 110, "w"),
                                              ("model", "Модель", 110, "w"), ("year", "Год", 60, "center"),
                                              ("mileage", "Пробег", 100, "e"), ("owner", "Владелец", 220, "w")])
        box.grid(row=1, column=0, sticky="nsew")
        self.ca_tree.bind("<<TreeviewSelect>>", self.car_selected)

    def refresh_owner_values(self):
        labels = [self.client_label(c) for c in self.store.clients]
        self.ca_owner_cb["values"] = labels
        self.o_client_cb["values"] = labels

    def refresh_cars(self):
        self.ca_tree.delete(*self.ca_tree.get_children())
        for c in self.store.cars:
            owner = self.store.get_client(c["owner"])
            self.ca_tree.insert("", "end", iid=c["plate"], values=(
                c["plate"], c["brand"], c["model"], c["year"],
                f"{c['mileage']:,}".replace(",", "\u00a0") + " км", owner["fio"] if owner else "—"))

    def car_selected(self, _event=None):
        sel = self.ca_tree.selection()
        c = self.store.get_car(sel[0]) if sel else None
        if not c:
            return
        self.sel_car = c["plate"]
        for k in ("plate", "brand", "model", "year", "color", "vin", "mileage"):
            self.ca[k].set(c[k])
        owner = self.store.get_client(c["owner"])
        self.ca["owner"].set(self.client_label(owner) if owner else "")
        self.ca_title.config(text=f"Редактирование автомобиля {c['plate']}")

    def car_clear(self):
        self.sel_car = None
        for var in self.ca.values():
            var.set("")
        self.ca_tree.selection_remove(self.ca_tree.selection())
        self.ca_title.config(text="Новый автомобиль")

    def car_values(self):
        v = {k: var.get() for k, var in self.ca.items()}
        v["owner_id"] = label_id(v.pop("owner"))
        return v

    def car_create(self):
        try:
            c = self.store.add_car(**self.car_values())
        except ValidationError as exc:
            return self.warn(str(exc))
        self.persist()
        self.car_clear()
        self.refresh_all()
        self.note(f"Автомобиль {c['plate']} добавлен")

    def car_update(self):
        if self.sel_car is None:
            return self.info("Сначала выберите автомобиль в таблице.")
        try:
            c = self.store.update_car(self.sel_car, **self.car_values())
        except ValidationError as exc:
            return self.warn(str(exc))
        self.persist()
        self.car_clear()
        self.refresh_all()
        self.note(f"Данные автомобиля {c['plate']} обновлены")

    def car_delete(self):
        if self.sel_car is None:
            return self.info("Сначала выберите автомобиль в таблице.")
        plate = self.sel_car
        busy = [o["number"] for o in self.store.orders
                if plate_key(o["plate"]) == plate_key(plate) and is_active(o)]
        if busy:
            return self.warn("Нельзя удалить автомобиль с активными заказами:\n" + ", ".join(busy), "Удаление невозможно")
        if not messagebox.askyesno("Подтверждение удаления", f"Удалить автомобиль {plate}?", icon="warning", parent=self.root):
            return
        self.store.delete_car(plate)
        self.persist()
        self.car_clear()
        self.refresh_all()
        self.note(f"Автомобиль {plate} удалён")

    # ---------- вкладка «Заказ»
    def build_order_tab(self, tab):
        tab.columnconfigure((0, 1), weight=1)
        tab.rowconfigure(1, weight=1)
        self.o_box = top = ttk.LabelFrame(tab, text="Новый заказ", padding=10)
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        for i in (1, 3, 5, 7):
            top.columnconfigure(i, weight=1)
        self.o_number, self.o_date, self.o_deadline = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.o_status, self.o_client, self.o_car = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.o_master, self.o_reason, self.o_discount = tk.StringVar(), tk.StringVar(), tk.StringVar(value="0")

        def lab(text, r, c):
            ttk.Label(top, text=text).grid(row=r, column=c, sticky="w", padx=(0, 6), pady=4)

        lab("Номер", 0, 0)
        ttk.Entry(top, textvariable=self.o_number, state="readonly", width=12).grid(row=0, column=1, sticky="ew", padx=(0, 10))
        lab("Дата", 0, 2)
        ttk.Entry(top, textvariable=self.o_date, width=12).grid(row=0, column=3, sticky="ew", padx=(0, 10))
        lab("Срок", 0, 4)
        ttk.Entry(top, textvariable=self.o_deadline, width=12).grid(row=0, column=5, sticky="ew", padx=(0, 10))
        lab("Статус", 0, 6)
        self.o_status_cb = ttk.Combobox(top, textvariable=self.o_status, values=NEW_STATUSES, state="readonly", width=16)
        self.o_status_cb.grid(row=0, column=7, sticky="ew")
        lab("Клиент", 1, 0)
        self.o_client_cb = ttk.Combobox(top, textvariable=self.o_client, state="readonly")
        self.o_client_cb.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(0, 10))
        self.o_client_cb.bind("<<ComboboxSelected>>", self.order_client_changed)
        lab("Автомобиль", 1, 4)
        self.o_car_cb = ttk.Combobox(top, textvariable=self.o_car, state="readonly")
        self.o_car_cb.grid(row=1, column=5, columnspan=3, sticky="ew")
        lab("Мастер", 2, 0)
        ttk.Combobox(top, textvariable=self.o_master, values=MASTERS).grid(row=2, column=1, sticky="ew", padx=(0, 10))
        lab("Скидка, %", 2, 2)
        ttk.Entry(top, textvariable=self.o_discount, width=8).grid(row=2, column=3, sticky="ew", padx=(0, 10))
        lab("Причина", 2, 4)
        ttk.Entry(top, textvariable=self.o_reason).grid(row=2, column=5, columnspan=3, sticky="ew")
        self.o_discount.trace_add("write", lambda *_: self.refresh_totals())

        # услуги
        sv = ttk.LabelFrame(tab, text="Услуги", padding=10)
        sv.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=8)
        sv.columnconfigure(0, weight=1)
        sv.rowconfigure(2, weight=1)
        self.sv_name, self.sv_qty, self.sv_price = tk.StringVar(), tk.StringVar(value="1"), tk.StringVar()
        cb = ttk.Combobox(sv, textvariable=self.sv_name, values=list(PRICE_LIST), state="readonly")
        cb.grid(row=0, column=0, sticky="ew")
        cb.bind("<<ComboboxSelected>>", self.service_picked)
        r1 = ttk.Frame(sv)
        r1.grid(row=1, column=0, sticky="ew", pady=6)
        ttk.Label(r1, text="Кол-во").pack(side="left")
        ttk.Spinbox(r1, from_=1, to=999, width=5, textvariable=self.sv_qty).pack(side="left", padx=(4, 10))
        ttk.Label(r1, text="Цена").pack(side="left")
        ttk.Entry(r1, width=10, textvariable=self.sv_price).pack(side="left", padx=(4, 10))
        ttk.Button(r1, text="Добавить", style="Accent.TButton", command=self.service_add).pack(side="left")
        ttk.Button(r1, text="Удалить", command=self.service_remove).pack(side="left", padx=(6, 0))
        box, self.sv_tree = make_tree(sv, [("name", "Услуга", 150, "w"), ("qty", "Кол-во", 60, "center"),
                                           ("price", "Цена", 90, "e"), ("cost", "Стоимость", 100, "e")], height=5)
        box.grid(row=2, column=0, sticky="nsew")

        # запчасти
        pt = ttk.LabelFrame(tab, text="Запчасти", padding=10)
        pt.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=8)
        pt.columnconfigure(0, weight=1)
        pt.rowconfigure(2, weight=1)
        self.pt_name, self.pt_article = tk.StringVar(), tk.StringVar()
        self.pt_qty, self.pt_price = tk.StringVar(value="1"), tk.StringVar()
        r0 = ttk.Frame(pt)
        r0.grid(row=0, column=0, sticky="ew")
        r0.columnconfigure((1, 3), weight=1)
        ttk.Label(r0, text="Название").grid(row=0, column=0, padx=(0, 4))
        ttk.Entry(r0, textvariable=self.pt_name).grid(row=0, column=1, sticky="ew", padx=(0, 8))
        ttk.Label(r0, text="Артикул").grid(row=0, column=2, padx=(0, 4))
        ttk.Entry(r0, textvariable=self.pt_article, width=14).grid(row=0, column=3, sticky="ew")
        r1 = ttk.Frame(pt)
        r1.grid(row=1, column=0, sticky="ew", pady=6)
        ttk.Label(r1, text="Кол-во").pack(side="left")
        ttk.Spinbox(r1, from_=1, to=999, width=5, textvariable=self.pt_qty).pack(side="left", padx=(4, 10))
        ttk.Label(r1, text="Цена").pack(side="left")
        ttk.Entry(r1, width=10, textvariable=self.pt_price).pack(side="left", padx=(4, 10))
        ttk.Button(r1, text="Добавить", style="Accent.TButton", command=self.part_add).pack(side="left")
        ttk.Button(r1, text="Удалить", command=self.part_remove).pack(side="left", padx=(6, 0))
        box, self.pt_tree = make_tree(pt, [("name", "Название", 130, "w"), ("article", "Артикул", 90, "w"),
                                           ("qty", "Кол-во", 55, "center"), ("price", "Цена", 80, "e"),
                                           ("cost", "Стоимость", 90, "e")], height=5)
        box.grid(row=2, column=0, sticky="nsew")

        # итоги и кнопки
        bot = ttk.Frame(tab)
        bot.grid(row=2, column=0, columnspan=2, sticky="ew")
        bot.columnconfigure(4, weight=1)
        self.tot = {k: tk.StringVar() for k in ("services", "parts", "discount", "total")}
        for i, (text, key, style) in enumerate((("Услуги:", "services", "TLabel"), ("Запчасти:", "parts", "TLabel"),
                                                ("Скидка:", "discount", "TLabel"), ("Итого:", "total", "Total.TLabel"))):
            f = ttk.Frame(bot)
            f.grid(row=0, column=i, padx=(0, 18))
            ttk.Label(f, text=text, style="Muted.TLabel").pack(side="left", padx=(0, 4))
            ttk.Label(f, textvariable=self.tot[key], style=style).pack(side="left")
        ttk.Button(bot, text="Очистить заказ", command=self.order_clear).grid(row=0, column=5, padx=6)
        self.o_submit = ttk.Button(bot, text="Оформить заказ", style="Accent.TButton", command=self.order_submit)
        self.o_submit.grid(row=0, column=6)

    def order_client_changed(self, _event=None):
        cid = label_id(self.o_client.get())
        self.car_map = {f"{c['plate']} — {c['brand']} {c['model']}": c["plate"] for c in self.store.cars_of(cid)} if cid else {}
        self.o_car_cb["values"] = list(self.car_map)
        self.o_car.set(next(iter(self.car_map)) if len(self.car_map) == 1 else "")

    def service_picked(self, _event=None):
        self.sv_price.set(str(PRICE_LIST.get(self.sv_name.get(), "")))

    def service_add(self):
        try:
            s = make_service(self.sv_name.get(), self.sv_qty.get(), self.sv_price.get())
        except ValidationError as exc:
            return self.warn(str(exc))
        for x in self.draft_services:
            if x["service"] == s["service"] and x["price"] == s["price"]:
                x["qty"] += s["qty"]
                break
        else:
            self.draft_services.append(s)
        self.sv_qty.set("1")
        self.refresh_draft()

    def service_remove(self):
        sel = self.sv_tree.selection()
        if not sel:
            return self.info("Выберите услугу в таблице.")
        del self.draft_services[int(sel[0])]
        self.refresh_draft()

    def part_add(self):
        try:
            p = make_part(self.pt_name.get(), self.pt_article.get(), self.pt_qty.get(), self.pt_price.get())
        except ValidationError as exc:
            return self.warn(str(exc))
        for x in self.draft_parts:
            if x["article"].lower() == p["article"].lower() and x["price"] == p["price"]:
                x["qty"] += p["qty"]
                break
        else:
            self.draft_parts.append(p)
        self.pt_name.set("")
        self.pt_article.set("")
        self.pt_qty.set("1")
        self.pt_price.set("")
        self.refresh_draft()

    def part_remove(self):
        sel = self.pt_tree.selection()
        if not sel:
            return self.info("Выберите запчасть в таблице.")
        del self.draft_parts[int(sel[0])]
        self.refresh_draft()

    def refresh_draft(self):
        self.sv_tree.delete(*self.sv_tree.get_children())
        for i, s in enumerate(self.draft_services):
            self.sv_tree.insert("", "end", iid=str(i), values=(s["service"], s["qty"], money(s["price"]),
                                                               money(s["qty"] * s["price"])))
        self.pt_tree.delete(*self.pt_tree.get_children())
        for i, p in enumerate(self.draft_parts):
            self.pt_tree.insert("", "end", iid=str(i), values=(p["name"], p["article"], p["qty"], money(p["price"]),
                                                               money(p["qty"] * p["price"])))
        self.refresh_totals()

    def refresh_totals(self):
        try:
            disc = parse_discount(self.o_discount.get())
        except ValidationError:
            disc = None
        s, p, d, total = calc_totals(self.draft_services, self.draft_parts, disc or 0)
        self.tot["services"].set(money(s))
        self.tot["parts"].set(money(p))
        self.tot["discount"].set("неверное значение" if disc is None else f"−{money(d)} ({disc:g}%)")
        self.tot["total"].set(money(total))

    def order_clear(self):
        self.editing_order = None
        today = date.today()
        self.o_box.config(text="Новый заказ")
        self.o_number.set(self.store.new_number())
        self.o_date.set(fmt_date(today))
        self.o_deadline.set(fmt_date(today + timedelta(days=3)))
        self.o_status_cb.config(state="readonly")
        self.o_status.set(NEW_STATUSES[0])
        self.o_client.set("")
        self.o_car.set("")
        self.o_car_cb["values"] = []
        self.car_map = {}
        self.o_master.set("")
        self.o_reason.set("")
        self.o_discount.set("0")
        self.sv_name.set("")
        self.sv_qty.set("1")
        self.sv_price.set("")
        self.draft_services, self.draft_parts = [], []
        self.o_submit.config(text="Оформить заказ")
        self.refresh_draft()

    def order_submit(self):
        data = dict(client_id=label_id(self.o_client.get()), plate=self.car_map.get(self.o_car.get()),
                    reason=self.o_reason.get(), master=self.o_master.get(), date_s=self.o_date.get(),
                    deadline_s=self.o_deadline.get(), discount_s=self.o_discount.get(),
                    services=self.draft_services, parts=self.draft_parts)
        try:
            if self.editing_order:
                o = self.store.update_order(self.editing_order, **data)
                done = "изменён"
            else:
                o = self.store.create_order(status=self.o_status.get(), **data)
                done = "оформлен"
        except ValidationError as exc:
            return self.warn(str(exc), "Заказ не оформлен")
        self.persist()
        self.order_clear()
        self.refresh_all()
        self.note(f"Заказ {o['number']} {done}")
        self.info(f"Заказ {o['number']} {done}.\nИтого к оплате: {money(order_total(o))}", "Готово")
        if is_overdue(o):
            self.warn(f"Срок выполнения заказа {o['number']} уже нарушен ({fmt_date(o['deadline'])}).", "Просрочка")

    def order_edit(self):
        o = self.selected_order(self.ol_tree)
        if not o:
            return
        if not is_active(o):
            return self.warn(lock_message(o), "Изменение запрещено")
        c = self.store.get_client(o["client_id"])
        if not c:
            return self.warn("Клиент заказа не найден.")
        self.order_clear()
        self.editing_order = o["number"]
        self.o_box.config(text=f"Редактирование заказа {o['number']}")
        self.o_number.set(o["number"])
        self.o_date.set(fmt_date(o["date"]))
        self.o_deadline.set(fmt_date(o["deadline"]))
        self.o_status.set(o["status"])
        self.o_status_cb.config(state="disabled")
        self.o_client.set(self.client_label(c))
        self.order_client_changed()
        for label, plate in self.car_map.items():
            if plate_key(plate) == plate_key(o["plate"]):
                self.o_car.set(label)
        self.o_master.set(o["master"])
        self.o_reason.set(o["reason"])
        self.o_discount.set(f"{o['discount']:g}")
        self.draft_services = [dict(s) for s in o["services"]]
        self.draft_parts = [dict(p) for p in o["parts"]]
        self.o_submit.config(text="Сохранить изменения заказа")
        self.refresh_draft()
        self.nb.select(self.tab_order)

    # ---------- вкладка «Список заказов»
    ORDER_COLS = [("number", "Номер", 90, "w"), ("date", "Дата", 90, "center"), ("client", "Клиент", 170, "w"),
                  ("car", "Автомобиль", 210, "w"), ("master", "Мастер", 120, "w"), ("total", "Стоимость", 110, "e"),
                  ("deadline", "Срок", 90, "center"), ("status", "Статус", 130, "w")]

    def build_list_tab(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        bar = ttk.Frame(tab)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(bar, text="Просмотреть заказ", command=lambda: self.open_selected(self.ol_tree)).pack(side="left")
        ttk.Button(bar, text="Изменить заказ", command=self.order_edit).pack(side="left", padx=6)
        ttk.Label(bar, text="Новый статус:").pack(side="left", padx=(16, 4))
        self.ol_status = ttk.Combobox(bar, values=STATUSES, state="readonly", width=20)
        self.ol_status.pack(side="left")
        ttk.Button(bar, text="Применить статус", style="Accent.TButton", command=self.order_status_apply).pack(side="left", padx=6)
        ttk.Label(bar, text="Красным выделены просроченные заказы", style="Danger.TLabel").pack(side="right")
        box, self.ol_tree = make_tree(tab, self.ORDER_COLS, height=14)
        box.grid(row=1, column=0, sticky="nsew")
        for cid, *_ in self.ORDER_COLS:
            self.ol_tree.heading(cid, command=lambda c=cid: self.list_heading(c))
        self.ol_tree.bind("<<TreeviewSelect>>", self.list_selected)
        self.ol_tree.bind("<Double-1>", lambda e: self.open_selected(self.ol_tree))

    def mark_sort(self, tree, name, desc):
        for cid, head, *_ in self.ORDER_COLS:
            arrow = (" ▼" if desc else " ▲") if COLUMN_SORT[cid] == name else ""
            tree.heading(cid, text=head + arrow)

    def fill_orders(self, tree, orders):
        tree.delete(*tree.get_children())
        today = date.today()
        for o in orders:
            info = self.store.order_info(o)
            tree.insert("", "end", iid=o["number"], tags=("overdue",) if is_overdue(o, today) else (), values=(
                o["number"], fmt_date(o["date"]), info["fio"], info["car"], o["master"],
                money(order_total(o)), fmt_date(o["deadline"]), o["status"]))

    def refresh_list(self):
        name, desc = self.list_sort
        self.fill_orders(self.ol_tree, self.store.sort_orders(self.store.orders, name, desc))
        self.mark_sort(self.ol_tree, name, desc)

    def list_heading(self, col):
        name = COLUMN_SORT[col]
        self.list_sort = [name, not self.list_sort[1]] if self.list_sort[0] == name else [name, False]
        self.refresh_list()

    def selected_order(self, tree):
        sel = tree.selection()
        if not sel:
            self.info("Сначала выберите заказ в таблице.")
            return None
        return self.store.get_order(sel[0])

    def list_selected(self, _event=None):
        sel = self.ol_tree.selection()
        o = self.store.get_order(sel[0]) if sel else None
        if o:
            self.ol_status.set(o["status"])

    def open_selected(self, tree):
        o = self.selected_order(tree)
        if o:
            self.open_order(o["number"])

    def order_status_apply(self):
        o = self.selected_order(self.ol_tree)
        if not o:
            return
        new = self.ol_status.get()
        if not is_active(o):
            return self.warn(lock_message(o), "Изменение запрещено")
        if not new:
            return self.info("Выберите новый статус.")
        if new == o["status"]:
            return self.info(f"Заказ уже имеет статус «{new}».")
        if new in FINAL and not messagebox.askyesno(
                "Подтверждение", f"Установить статус «{new}»?\nПосле этого заказ нельзя будет изменить.",
                icon="warning", parent=self.root):
            return
        try:
            self.store.change_status(o["number"], new)
        except ValidationError as exc:
            return self.warn(str(exc), "Статус не изменён")
        self.persist()
        self.refresh_all()
        if self.ol_tree.exists(o["number"]):
            self.ol_tree.selection_set(o["number"])
        self.note(f"Заказ {o['number']}: статус «{new}»")

    # ---------- вкладка «Поиск»
    def build_search_tab(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        self.sr_q, self.sr_status = tk.StringVar(), tk.StringVar(value="Все")
        self.sr_master, self.sr_brand = tk.StringVar(value="Все"), tk.StringVar(value="Все")
        self.sr_d1, self.sr_d2, self.sr_c1, self.sr_c2 = (tk.StringVar() for _ in range(4))
        self.sr_sort, self.sr_desc = tk.StringVar(value="Номер"), tk.BooleanVar(value=False)

        f1 = ttk.LabelFrame(tab, text="Поиск", padding=10)
        f1.grid(row=0, column=0, sticky="ew")
        f1.columnconfigure(0, weight=1)
        e = ttk.Entry(f1, textvariable=self.sr_q)
        e.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        e.bind("<KeyRelease>", lambda _e: self.apply_search())
        ttk.Button(f1, text="Найти", style="Accent.TButton", command=self.apply_search).grid(row=0, column=1)
        ttk.Button(f1, text="Сбросить всё", command=self.search_reset).grid(row=0, column=2, padx=(6, 0))
        ttk.Label(f1, text="Номер заказа, Ф.И.О. клиента, телефон, госномер или VIN-код", style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(4, 0))

        f2 = ttk.LabelFrame(tab, text="Фильтры и сортировка", padding=10)
        f2.grid(row=1, column=0, sticky="ew", pady=8)
        for i in (1, 3, 5, 7):
            f2.columnconfigure(i, weight=1)

        def lab(text, r, c):
            ttk.Label(f2, text=text).grid(row=r, column=c, sticky="w", padx=(0, 6), pady=3)

        def combo(var, r, c, values=()):
            cb = ttk.Combobox(f2, textvariable=var, values=values, state="readonly", width=16)
            cb.grid(row=r, column=c, sticky="ew", padx=(0, 12))
            cb.bind("<<ComboboxSelected>>", lambda _e: self.apply_search())
            return cb

        def entry(var, r, c):
            en = ttk.Entry(f2, textvariable=var, width=14)
            en.grid(row=r, column=c, sticky="ew", padx=(0, 12))
            en.bind("<Return>", lambda _e: self.apply_search())
            en.bind("<FocusOut>", lambda _e: self.apply_search())

        lab("Статус", 0, 0)
        combo(self.sr_status, 0, 1, ["Все"] + STATUSES)
        lab("Мастер", 0, 2)
        self.sr_master_cb = combo(self.sr_master, 0, 3)
        lab("Марка", 0, 4)
        self.sr_brand_cb = combo(self.sr_brand, 0, 5)
        lab("Сортировка", 0, 6)
        combo(self.sr_sort, 0, 7, SORT_NAMES)
        lab("Дата с", 1, 0)
        entry(self.sr_d1, 1, 1)
        lab("Дата по", 1, 2)
        entry(self.sr_d2, 1, 3)
        lab("Стоимость от", 1, 4)
        entry(self.sr_c1, 1, 5)
        lab("Стоимость до", 1, 6)
        entry(self.sr_c2, 1, 7)
        ttk.Checkbutton(f2, text="По убыванию", variable=self.sr_desc, command=self.apply_search).grid(
            row=2, column=7, sticky="w", pady=(4, 0))
        ttk.Button(f2, text="Применить", command=self.apply_search).grid(row=2, column=5, sticky="e", pady=(4, 0))
        self.sr_msg = ttk.Label(f2, text="Даты: ДД.ММ.ГГГГ", style="Muted.TLabel")
        self.sr_msg.grid(row=2, column=0, columnspan=5, sticky="w", pady=(4, 0))

        box, self.sr_tree = make_tree(tab, self.ORDER_COLS, height=10)
        box.grid(row=2, column=0, sticky="nsew")
        for cid, *_ in self.ORDER_COLS:
            self.sr_tree.heading(cid, command=lambda c=cid: self.search_heading(c))
        self.sr_tree.bind("<Double-1>", lambda e: self.open_selected(self.sr_tree))
        foot = ttk.Frame(tab)
        foot.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.sr_count = ttk.Label(foot, text="", style="Bold.TLabel")
        self.sr_count.pack(side="left")
        ttk.Button(foot, text="Открыть заказ", command=lambda: self.open_selected(self.sr_tree)).pack(side="right")

    def refresh_filter_values(self):
        for var, cb, vals in ((self.sr_master, self.sr_master_cb, ["Все"] + self.store.all_masters()),
                              (self.sr_brand, self.sr_brand_cb, ["Все"] + self.store.order_brands())):
            cb["values"] = vals
            if var.get() not in vals:
                var.set("Все")

    def apply_search(self):
        try:
            res = self.store.search_orders(
                self.sr_q.get(), self.sr_status.get(), self.sr_master.get(), self.sr_brand.get(),
                self.sr_d1.get(), self.sr_d2.get(), self.sr_c1.get(), self.sr_c2.get(),
                self.sr_sort.get(), self.sr_desc.get())
        except ValidationError as exc:
            self.sr_msg.config(text=str(exc), style="Danger.TLabel")
            return
        self.sr_msg.config(text="Даты: ДД.ММ.ГГГГ", style="Muted.TLabel")
        self.fill_orders(self.sr_tree, res)
        self.mark_sort(self.sr_tree, self.sr_sort.get(), self.sr_desc.get())
        self.sr_count.config(text=f"Найдено заказов: {len(res)} из {len(self.store.orders)}")

    def search_heading(self, col):
        name = COLUMN_SORT[col]
        if self.sr_sort.get() == name:
            self.sr_desc.set(not self.sr_desc.get())
        else:
            self.sr_sort.set(name)
            self.sr_desc.set(False)
        self.apply_search()

    def search_reset(self):
        for var in (self.sr_q, self.sr_d1, self.sr_d2, self.sr_c1, self.sr_c2):
            var.set("")
        for var in (self.sr_status, self.sr_master, self.sr_brand):
            var.set("Все")
        self.sr_sort.set("Номер")
        self.sr_desc.set(False)
        self.apply_search()

    # ---------- вкладка «Статистика»
    def build_stats_tab(self, tab):
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        cards = ttk.LabelFrame(tab, text="Общая статистика", padding=12)
        cards.grid(row=0, column=0, sticky="ew")
        self.stat = {}
        items = (("all", "Все заказы"), ("active", "Активные"), ("done", "Завершённые (выданы)"),
                 ("cancelled", "Отменённые"), ("overdue", "Просроченные"),
                 ("total", "Общая стоимость (без отменённых)"), ("avg", "Средняя стоимость заказа"))
        for i in range(4):
            cards.columnconfigure(i, weight=1, uniform="stat")
        for i, (key, caption) in enumerate(items):
            card = tk.Frame(cards, bg=C_CARD, highlightbackground=C_LINE, highlightthickness=1, padx=14, pady=10)
            card.grid(row=i // 4, column=i % 4, sticky="nsew", padx=4, pady=4)
            self.stat[key] = tk.StringVar(value="0")
            tk.Label(card, textvariable=self.stat[key], bg=C_CARD, fg=C_OVER_FG if key == "overdue" else C_ACCENT,
                     font=(FONT, 15, "bold")).pack(anchor="w")
            tk.Label(card, text=caption, bg=C_CARD, fg=C_MUTED).pack(anchor="w")
        rep = ttk.LabelFrame(tab, text="Отчёт по мастерам", padding=10)
        rep.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        rep.columnconfigure(0, weight=1)
        rep.rowconfigure(0, weight=1)
        box, self.rep_tree = make_tree(rep, [("master", "Мастер", 200, "w"), ("orders", "Заказов", 90, "center"),
                                             ("done", "Завершено", 100, "center"), ("work", "Стоимость работ", 160, "e"),
                                             ("days", "Ср. длительность ремонта", 190, "center")], height=8)
        box.grid(row=0, column=0, sticky="nsew")
        ttk.Label(rep, text="Стоимость работ — сумма услуг без запчастей. Длительность — от даты заказа до выдачи клиенту. "
                  "Отменённые заказы в отчёт не входят.", style="Muted.TLabel", wraplength=900).grid(
            row=1, column=0, sticky="w", pady=(6, 0))

    def refresh_stats(self):
        s = self.store.stats()
        for key in ("all", "active", "done", "cancelled", "overdue"):
            self.stat[key].set(str(s[key]))
        self.stat["total"].set(money(s["total"]))
        self.stat["avg"].set(money(s["avg"]))
        self.rep_tree.delete(*self.rep_tree.get_children())
        for name, n, done, work, avg in self.store.master_report():
            days = "—" if avg is None else f"{avg:.1f}".replace(".", ",") + " дн."
            self.rep_tree.insert("", "end", values=(name, n, done, money(work), days))

    # ---------- окно просмотра заказа (Toplevel)
    def open_order(self, number):
        o = self.store.get_order(number)
        if not o:
            return
        info = self.store.order_info(o)
        car = self.store.get_car(o["plate"])
        win = tk.Toplevel(self.root)
        win.title(f"Заказ {number}")
        win.configure(bg=C_BG)
        win.transient(self.root)
        win.geometry("940x700")
        win.minsize(820, 620)
        win.bind("<Escape>", lambda _e: win.destroy())
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure((0, 1, 2), weight=1, uniform="c")
        body.rowconfigure((2, 3), weight=1)

        head = ttk.Frame(body)
        head.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Label(head, text=f"Заказ {number}", style="Title.TLabel").pack(side="left")
        tk.Label(head, text=o["status"], bg=STATUS_COLORS.get(o["status"], C_MUTED), fg="white",
                 font=(FONT, 10, "bold"), padx=10, pady=3).pack(side="left", padx=12)
        if is_overdue(o):
            ttk.Label(head, text=f"Срок нарушен: просрочка {(date.today() - o['deadline']).days} дн.",
                      style="Danger.TLabel").pack(side="left")

        for col, (title, rows) in enumerate((
                ("Заказ", [("Дата", fmt_date(o["date"])), ("Срок", fmt_date(o["deadline"])),
                           ("Мастер", o["master"]), ("Статус", o["status"])]),
                ("Клиент", [("Ф.И.О.", info["fio"]), ("Телефон", info["phone"]), ("Почта", info["email"]),
                            ("Адрес", info["address"])]),
                ("Автомобиль", [("Госномер", o["plate"]), ("Марка, модель", f"{car['brand']} {car['model']}" if car else info["car"]),
                                ("Год", str(car["year"]) if car else ""), ("Цвет", car["color"] if car else ""),
                                ("VIN", info["vin"]), ("Пробег", f"{car['mileage']:,} км".replace(",", "\u00a0") if car else "")]))):
            lf = ttk.LabelFrame(body, text=title, padding=8)
            lf.grid(row=1, column=col, sticky="nsew", padx=3, pady=3)
            kv_rows(lf, rows, wrap=170)
        reason = ttk.LabelFrame(body, text="Причина обращения", padding=8)
        reason.grid(row=2, column=0, columnspan=3, sticky="ew", padx=3, pady=3)
        ttk.Label(reason, text=o["reason"], wraplength=860, justify="left").pack(anchor="w")

        def section(parent, row, col, title, cols, rows, height=4):
            lf = ttk.LabelFrame(parent, text=title, padding=8)
            lf.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
            lf.columnconfigure(0, weight=1)
            lf.rowconfigure(0, weight=1)
            box, tree = make_tree(lf, cols, height=height)
            box.grid(row=0, column=0, sticky="nsew")
            for r in rows:
                tree.insert("", "end", values=r)

        mid = ttk.Frame(body)
        mid.grid(row=3, column=0, columnspan=3, sticky="nsew")
        mid.columnconfigure((0, 1), weight=1, uniform="m")
        mid.rowconfigure((0, 1), weight=1)
        section(mid, 0, 0, "Услуги", [("n", "Услуга", 140, "w"), ("q", "Кол-во", 55, "center"),
                                      ("p", "Цена", 85, "e"), ("c", "Стоимость", 95, "e")],
                [(s["service"], s["qty"], money(s["price"]), money(s["qty"] * s["price"])) for s in o["services"]])
        section(mid, 0, 1, "Запчасти", [("n", "Название", 120, "w"), ("a", "Артикул", 85, "w"), ("q", "Кол-во", 55, "center"),
                                        ("p", "Цена", 80, "e"), ("c", "Стоимость", 90, "e")],
                [(p["name"], p["article"], p["qty"], money(p["price"]), money(p["qty"] * p["price"])) for p in o["parts"]])
        s, p, d, total = calc_totals(o["services"], o["parts"], o["discount"])
        cost = ttk.LabelFrame(mid, text="Стоимость", padding=8)
        cost.grid(row=1, column=0, sticky="nsew", padx=3, pady=3)
        kv_rows(cost, [("Услуги", money(s)), ("Запчасти", money(p)), (f"Скидка {o['discount']:g}%", "−" + money(d))], wrap=250)
        ttk.Label(cost, text="Итого:", style="Muted.TLabel").grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Label(cost, text=money(total), style="Total.TLabel").grid(row=3, column=1, sticky="w", pady=(6, 0))
        section(mid, 1, 1, "История статусов", [("d", "Дата и время", 150, "w"), ("o", "Было", 120, "w"), ("n", "Стало", 120, "w")],
                [(fmt_dt(h["dt"]), h["old"] or "—", h["new"]) for h in o["history"]])
        ttk.Button(body, text="Закрыть", command=win.destroy).grid(row=4, column=2, sticky="e", pady=(8, 0))
        win.focus_set()


# ============================================================ ЗАПУСК
def main():
    if "--test" in sys.argv:
        results = run_self_tests()
        for name, ok in results:
            print(("[ OK ] " if ok else "[FAIL] ") + name)
        passed = sum(1 for _, ok in results if ok)
        print(f"\nПройдено: {passed} из {len(results)}")
        sys.exit(0 if passed == len(results) else 1)
    if tk is None:
        print("Не найден модуль tkinter. Установите Python с поддержкой Tk.")
        sys.exit(1)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
