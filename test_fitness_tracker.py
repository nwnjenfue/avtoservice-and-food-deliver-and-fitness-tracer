# -*- coding: utf-8 -*-
"""Автотесты логики «Фитнес-трекера» (задание 26). Запуск: python -m unittest -v test_fitness_tracker"""
import tempfile
import unittest
from datetime import date
from pathlib import Path

import fitness_tracker as ft


def wk(day="05.03.2025", kind="Бег", ex="Утренняя пробежка", dur="30", sets="", reps="", dist="5", cal="300"):
    return ft.validate_workout(day, kind, ex, dur, sets, reps, dist, cal)


class TestValidation(unittest.TestCase):
    def test_valid_workout(self):
        w = wk()
        self.assertEqual((w.day, w.kind, w.duration, w.sets, w.reps, w.distance, w.calories),
                         (date(2025, 3, 5), "Бег", 30, 0, 0, 5.0, 300))

    def test_empty_required_fields(self):
        for kwargs in ({"day": ""}, {"kind": ""}, {"ex": ""}, {"ex": "   "}, {"dur": ""}):
            with self.assertRaises(ft.ValidationError, msg=str(kwargs)):
                wk(**kwargs)

    def test_bad_dates(self):
        for bad in ("2025-03-05", "31.02.2025", "32.01.2025", "abc", "5/3/2025", "05.13.2025", "05.03.25"):
            with self.assertRaises(ft.ValidationError, msg=bad):
                wk(day=bad)

    def test_duration_must_be_positive(self):
        for bad in ("0", "-5", "abc", "2.5", "1e3", "99999"):
            with self.assertRaises(ft.ValidationError, msg=bad):
                wk(dur=bad)

    def test_non_negative_fields(self):
        for field in ("sets", "reps", "dist", "cal"):
            with self.assertRaises(ft.ValidationError, msg=field):
                wk(**{field: "-1"})
        self.assertEqual(wk(sets="0", reps="0", dist="0", cal="0").calories, 0)

    def test_comma_decimal_and_optional_empty(self):
        w = wk(dist="5,25", sets="", reps="", cal="")
        self.assertEqual((w.distance, w.sets, w.reps, w.calories), (5.25, 0, 0, 0))

    def test_garbage_numbers(self):
        for bad in ("nan", "inf", "1_000", "--5", "5 5x", "٣"):
            with self.assertRaises(ft.ValidationError, msg=bad):
                wk(cal=bad)

    def test_extreme_values(self):
        for bad in ("9" * 400, "1" + "0" * 30):
            with self.assertRaises(ft.ValidationError, msg=bad[:10]):
                wk(cal=bad)
        with self.assertRaises(ft.ValidationError):
            wk(day="01.01.1899")
        with self.assertRaises(ft.ValidationError):
            wk(ex="x" * 101)
        self.assertEqual(wk(ex="  много   пробелов ").exercise, "много пробелов")

    def test_user_validation(self):
        u = ft.validate_user("Иванов Иван", "25", "Мужской", "180", "75,5", "Снижение веса")
        self.assertEqual((u.age, u.height, u.weight), (25, 180.0, 75.5))
        bad_cases = [("", "25", "Мужской", "180", "75", "Снижение веса"),
                     ("Иванов", "0", "Мужской", "180", "75", "Снижение веса"),
                     ("Иванов", "-3", "Мужской", "180", "75", "Снижение веса"),
                     ("Иванов", "25", "", "180", "75", "Снижение веса"),
                     ("Иванов", "25", "Мужской", "0", "75", "Снижение веса"),
                     ("Иванов", "25", "Мужской", "180", "-75", "Снижение веса"),
                     ("Иванов", "25", "Мужской", "180", "75", ""),
                     ("Иванов", "25", "Мужской", "180", "75", "Неизвестная цель"),
                     ("12345", "25", "Мужской", "180", "75", "Снижение веса"),
                     ("Иванов", "abc", "Мужской", "180", "75", "Снижение веса")]
        for args in bad_cases:
            with self.assertRaises(ft.ValidationError, msg=str(args)):
                ft.validate_user(*args)

    def test_weekly_target(self):
        self.assertEqual(ft.parse_target("4"), 4)
        for bad in ("", "0", "-1", "2.5", "x", "1000"):
            with self.assertRaises(ft.ValidationError, msg=bad):
                ft.parse_target(bad)


class TestCalculations(unittest.TestCase):
    def test_bmi(self):
        self.assertEqual(ft.calc_bmi(75, 180), 23.1)
        self.assertEqual(ft.calc_bmi(70, 175), 22.9)
        with self.assertRaises(ValueError):
            ft.calc_bmi(0, 180)
        with self.assertRaises(ValueError):
            ft.calc_bmi(70, 0)

    def test_bmi_categories(self):
        cases = {17.0: "Недостаточная масса", 18.4: "Недостаточная масса", 18.5: "Нормальная масса",
                 24.9: "Нормальная масса", 25.0: "Избыточная масса", 29.9: "Избыточная масса",
                 30.0: "Ожирение", 41.2: "Ожирение"}
        for bmi, cat in cases.items():
            self.assertEqual(ft.bmi_category(bmi), cat, bmi)

    def test_stats_empty_and_filled(self):
        s = ft.compute_stats([])
        self.assertEqual((s.count, s.total_minutes, s.avg_minutes, s.popular_kind), (0, 0, 0.0, "—"))
        ws = [wk(dur="30", dist="5", cal="300"), wk(kind="Ходьба", dur="45", dist="3,5", cal="150"),
              wk(dur="15", dist="2", cal="100")]
        s = ft.compute_stats(ws)
        self.assertEqual((s.count, s.total_minutes, s.total_calories, s.popular_kind), (3, 90, 550, "Бег"))
        self.assertEqual(s.avg_minutes, 30.0)
        self.assertAlmostEqual(s.total_distance, 10.5)

    def test_popular_tie_is_deterministic(self):
        s = ft.compute_stats([wk(kind="Ходьба"), wk(kind="Бег")])
        self.assertEqual(s.popular_kind, "Бег")

    def test_week_progress(self):
        today = date(2026, 12, 9)   # среда, неделя 07.12–13.12
        ws = [wk(day="07.12.2026"), wk(day="13.12.2026"), wk(day="06.12.2026"), wk(day="14.12.2026")]
        p = ft.week_progress(ws, 4, today)
        self.assertEqual((p.done, p.target, p.percent), (2, 4, 50.0))
        self.assertEqual(ft.week_progress(ws, 1, today).percent, 100.0)      # не больше 100
        self.assertEqual(ft.week_progress(ws, 0, today).percent, 0.0)

    def test_fmt_minutes(self):
        self.assertEqual([ft.fmt_minutes(x) for x in (0, 45, 60, 135)], ["0 мин", "45 мин", "1 ч", "2 ч 15 мин"])


class TestFiltersAndSorting(unittest.TestCase):
    def setUp(self):
        self.items = list(enumerate([
            wk("01.03.2025", "Бег", "Интервалы", "40", dist="8", cal="500"),
            wk("03.03.2025", "Плавание", "Кроль", "60", dist="2", cal="450"),
            wk("02.03.2025", "Бег", "Лёгкий бег", "20", dist="3", cal="200"),
            wk("05.03.2025", "Йога", "Утренняя ЙОГА", "30", dist="0", cal="120")]))

    def ids(self, items):
        return [i for i, _ in items]

    def test_search_is_case_insensitive(self):
        self.assertEqual(self.ids(ft.filter_items(self.items, "йога")), [3])
        self.assertEqual(self.ids(ft.filter_items(self.items, "БЕГ")), [2])
        self.assertEqual(self.ids(ft.filter_items(self.items, "")), [0, 1, 2, 3])
        self.assertEqual(ft.filter_items(self.items, "нет такого"), [])

    def test_filters(self):
        f = ft.parse_filters("Бег", "", "", "", "", "", "")
        self.assertEqual(self.ids(ft.filter_items(self.items, "", f)), [0, 2])
        f = ft.parse_filters("Все виды", "02.03.2025", "03.03.2025", "", "", "", "")
        self.assertEqual(self.ids(ft.filter_items(self.items, "", f)), [1, 2])
        f = ft.parse_filters("", "", "", "30", "50", "", "")
        self.assertEqual(self.ids(ft.filter_items(self.items, "", f)), [0, 3])
        f = ft.parse_filters("", "", "", "", "", "400", "")
        self.assertEqual(self.ids(ft.filter_items(self.items, "", f)), [0, 1])
        f = ft.parse_filters("Бег", "", "", "30", "", "", "")
        self.assertEqual(self.ids(ft.filter_items(self.items, "", f)), [0])
        self.assertTrue(f.is_active())
        self.assertFalse(ft.parse_filters("", "", "", "", "", "", "").is_active())

    def test_bad_filters(self):
        for args in (("", "xx", "", "", "", "", ""), ("", "05.03.2025", "01.03.2025", "", "", "", ""),
                     ("", "", "", "-5", "", "", ""), ("", "", "", "50", "10", "", ""),
                     ("", "", "", "", "", "300", "100"), ("", "", "", "abc", "", "", "")):
            with self.assertRaises(ft.ValidationError, msg=str(args)):
                ft.parse_filters(*args)

    def test_sorting(self):
        self.assertEqual(self.ids(ft.sort_items(self.items, "Дата")), [0, 2, 1, 3])
        self.assertEqual(self.ids(ft.sort_items(self.items, "Дата", True)), [3, 1, 2, 0])
        self.assertEqual(self.ids(ft.sort_items(self.items, "Продолжительность")), [2, 3, 0, 1])
        self.assertEqual(self.ids(ft.sort_items(self.items, "Расстояние", True)), [0, 2, 1, 3])
        self.assertEqual(self.ids(ft.sort_items(self.items, "Калории")), [3, 2, 1, 0])
        self.assertEqual(self.ids(ft.sort_items(self.items, ft.NO_SORT, True)), [0, 1, 2, 3])


class TestFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.upath = self.dir / "user.csv"
        self.wpath = self.dir / "workouts.csv"

    def tearDown(self):
        self._tmp.cleanup()

    def test_roundtrip(self):
        u = ft.validate_user("Иванов Иван Иванович", "30", "Мужской", "178,5", "80", "Набор мышечной массы", 4)
        ft.save_user(self.upath, u)
        ws = [wk(ex='Жим "лёжа", 3 серии', sets="3", reps="10", dist="0", cal="250"), wk(dist="5,5")]
        ft.save_workouts(self.wpath, ws)
        u2, p1 = ft.load_user(self.upath)
        ws2, p2 = ft.load_workouts(self.wpath)
        self.assertEqual((p1, p2), ([], []))
        self.assertEqual(u2, u)
        self.assertEqual(ws2, ws)

    def test_missing_files_are_not_an_error(self):
        self.assertEqual(ft.load_user(self.upath), (ft.User(), []))
        self.assertEqual(ft.load_workouts(self.wpath), ([], []))

    def test_empty_files(self):
        self.upath.write_text("", encoding="utf-8")
        self.wpath.write_text("", encoding="utf-8")
        self.assertEqual(ft.load_user(self.upath), (ft.User(), []))
        self.assertEqual(ft.load_workouts(self.wpath), ([], []))

    def test_binary_garbage(self):
        self.wpath.write_bytes(b"\xff\xfe\x00\x01\x80\x81garbage\xff")
        ws, problems = ft.load_workouts(self.wpath)
        self.assertEqual(ws, [])
        self.assertEqual(len(problems), 1)
        self.assertTrue((self.dir / "workouts.csv.bak").exists())

    def test_wrong_header(self):
        self.wpath.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
        ws, problems = ft.load_workouts(self.wpath)
        self.assertEqual((ws, len(problems)), ([], 1))
        self.upath.write_text("x,y\n1,2\n", encoding="utf-8")
        u, problems = ft.load_user(self.upath)
        self.assertEqual((u, len(problems)), (ft.User(), 1))

    def test_bad_rows_are_skipped_and_backed_up(self):
        text = ("date,kind,exercise,duration_min,sets,reps,distance_km,calories\n"
                "05.03.2025,Бег,Ок,30,0,0,5,300\n"
                "32.13.2025,Бег,Плохая дата,30,0,0,5,300\n"
                "05.03.2025,Бег,Отрицательные,30,0,0,-5,300\n"
                "05.03.2025,Бег,Нет длительности,,0,0,5,300\n"
                "05.03.2025,Бег\n"
                "05.03.2025,Ходьба,Тоже ок,40,0,0,3,150\n"
                "05.03.2025,Бег,Лишнее,30,0,0,5,300,999\n")
        self.wpath.write_text(text, encoding="utf-8")
        ws, problems = ft.load_workouts(self.wpath)
        self.assertEqual([w.exercise for w in ws], ["Ок", "Тоже ок"])
        self.assertEqual(len(problems), 1)
        self.assertIn("5", problems[0])
        self.assertEqual((self.dir / "workouts.csv.bak").read_text(encoding="utf-8"), text)

    def test_corrupted_user(self):
        self.upath.write_text("name,age,gender,height_cm,weight_kg,goal,weekly_target\n"
                              "Иванов,-5,Мужской,180,75,Снижение веса,3\n", encoding="utf-8")
        u, problems = ft.load_user(self.upath)
        self.assertEqual((u, len(problems)), (ft.User(), 1))

    def test_partial_user_is_allowed(self):
        u = ft.User(weekly_target=3)
        ft.save_user(self.upath, u)
        u2, problems = ft.load_user(self.upath)
        self.assertEqual((u2, problems), (u, []))

    def test_excel_style_bom_file(self):
        self.wpath.write_text("date,kind,exercise,duration_min,sets,reps,distance_km,calories\n"
                              "05.03.2025,Бег,Ок,30,0,0,5,300\n", encoding="utf-8-sig")
        ws, problems = ft.load_workouts(self.wpath)
        self.assertEqual((len(ws), problems), (1, []))

    def test_save_error_is_reported(self):
        with self.assertRaises(ft.StorageError):
            ft.save_workouts(self.dir / "no_such_dir" / "x.csv", [])
        self.assertEqual(list(self.dir.glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
