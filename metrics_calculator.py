"""
FaceHarmony — Калькулятор метрик (42 параметра)

Все метрики рассчитываются из 468 ориентиров MediaPipe Face Mesh.
Каждая метрика возвращает raw_value (измерение) и score (0–10, выше = лучше).
"""
import math
import numpy as np
from typing import Dict, Tuple, Optional


# ─── Ключевые индексы MediaPipe Face Mesh 468-point ──────────────────────────
LM = {
    # Контур лица
    "chin":           152,
    "left_jaw":       234,
    "right_jaw":      454,
    "left_temple":    127,
    "right_temple":   356,
    "mid_forehead":   10,

    # Скулы
    "left_cheek":     205,
    "right_cheek":    425,
    "left_zygo":      123,
    "right_zygo":     352,

    # Левый глаз
    "l_eye_inner":    133,
    "l_eye_outer":    33,
    "l_eye_top":      159,
    "l_eye_bot":      145,

    # Правый глаз
    "r_eye_inner":    362,
    "r_eye_outer":    263,
    "r_eye_top":      386,
    "r_eye_bot":      374,

    # Левая бровь
    "l_brow_inner":   55,
    "l_brow_outer":   46,
    "l_brow_peak":    52,
    "l_brow_low":     53,

    # Правая бровь
    "r_brow_inner":   285,
    "r_brow_outer":   276,
    "r_brow_peak":    282,
    "r_brow_low":     283,

    # Нос
    "nose_tip":       4,
    "nose_bridge":    168,
    "nose_top":       6,
    "l_alar":         49,
    "r_alar":         279,
    "l_nostril":      129,
    "r_nostril":      358,
    "columella":      2,
    "subnasale":      1,

    # Рот
    "mouth_left":     61,
    "mouth_right":    291,
    "upper_lip":      0,
    "lower_lip":      17,
    "lip_mid_top":    13,
    "lip_mid_bot":    14,

    # Подбородок / специальные
    "menton":         152,
    "philtrum":       164,
}


class MetricsCalculator:
    """Рассчитывает все метрики гармонии лица из массива ориентиров."""

    def __init__(self, landmarks: np.ndarray, image_shape: tuple):
        """
        landmarks : np.ndarray shape [N, 3] — пиксельные координаты (x, y, z)
        image_shape: (height, width)
        """
        self.lm   = landmarks
        self.h, self.w = image_shape[:2]
        self._fw  = self._d("left_jaw",  "right_jaw")      # ширина лица
        self._fh  = self._d("mid_forehead", "chin")        # высота лица

    # ─── Внутренние утилиты ───────────────────────────────────────────────────

    def _p(self, name: str) -> np.ndarray:
        """Точка по имени → [x, y]."""
        idx = LM.get(name, 0)
        return self.lm[min(idx, len(self.lm) - 1)][:2]

    def _d(self, a: str, b: str) -> float:
        """Расстояние между двумя именованными точками (пикселей)."""
        return float(np.linalg.norm(self._p(a) - self._p(b))) + 1e-9

    def _dp(self, a: np.ndarray, b: np.ndarray) -> float:
        return float(np.linalg.norm(a - b)) + 1e-9

    def _mid(self, a: str, b: str) -> np.ndarray:
        return (self._p(a) + self._p(b)) / 2.0

    def _angle_deg(self, p1: np.ndarray, p2: np.ndarray) -> float:
        """Угол линии p1→p2 относительно горизонтали (градусы)."""
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        return math.degrees(math.atan2(dy, dx))

    def _asym_pct(self, left: float, right: float) -> float:
        """Асимметрия в процентах: |L-R| / среднее * 100."""
        avg = (left + right) / 2
        return abs(left - right) / avg * 100 if avg > 0 else 0.0

    def _score_asym(self, pct: float, sensitivity: float = 1.0) -> float:
        """
        Асимметрия → оценка 0–10.
        Экспоненциальное затухание: 0% → 10.0,  ~20% → ~6.0  (при sens=1)
        """
        s = 10.0 * math.exp(-0.022 * sensitivity * pct)
        return round(max(0.0, min(10.0, s)), 2)

    def _score_prop(self, value: float, ideal: float, sigma: float) -> float:
        """
        Пропорция → оценка по гауссовой кривой.
        ideal = идеальное значение, sigma = «ширина» допуска.
        """
        s = 10.0 * math.exp(-0.5 * ((value - ideal) / sigma) ** 2)
        return round(max(0.0, min(10.0, s)), 2)

    def _metric(self, raw, unit, score, desc) -> dict:
        return {"raw_value": raw, "unit": unit, "score": score, "description": desc}

    # ─── Публичный метод ──────────────────────────────────────────────────────

    def calculate_all(self) -> dict:
        """Возвращает полный словарь со всеми категориями и общим баллом."""
        cats = {
            "symmetry":       self._symmetry(),
            "proportions":    self._proportions(),
            "dimorphism":     self._dimorphism(),
            "angularity":     self._angularity(),
            "dynamics":       self._dynamics_placeholder(),
        }
        scores = [c["score"] for c in cats.values()]
        overall = round(sum(scores) / len(scores), 2) if scores else 0.0
        return {"overall_score": overall, "categories": cats}

    # ─── Симметрия (8 метрик) ─────────────────────────────────────────────────

    def _symmetry(self) -> dict:
        m = {}

        # 1. Крылья носа
        nt = self._p("nose_tip")
        la = self._dp(nt, self._p("l_alar"))
        ra = self._dp(nt, self._p("r_alar"))
        pct = self._asym_pct(la, ra)
        m["Асимметрия крыльев носа"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 1.4),
            "Разница расстояний от кончика носа до крыльев")

        # 2. Глаза (площадь глазной щели)
        lew = self._d("l_eye_inner", "l_eye_outer")
        rew = self._d("r_eye_inner", "r_eye_outer")
        leh = self._d("l_eye_top", "l_eye_bot")
        reh = self._d("r_eye_top", "r_eye_bot")
        pct = self._asym_pct(lew * leh, rew * reh)
        m["Асимметрия глаз"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 1.3),
            "Разница площади глазных щелей")

        # 3. Рот
        col = self._p("columella")
        lmd = self._dp(col, self._p("mouth_left"))
        rmd = self._dp(col, self._p("mouth_right"))
        pct = self._asym_pct(lmd, rmd)
        m["Асимметрия рта"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 1.3),
            "Симметрия уголков рта")

        # 4. Челюсть
        ch = self._p("chin")
        lj = self._dp(ch, self._p("left_jaw"))
        rj = self._dp(ch, self._p("right_jaw"))
        pct = self._asym_pct(lj, rj)
        m["Асимметрия челюсти"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 0.9),
            "Симметрия углов нижней челюсти")

        # 5. Скулы
        cx = (self._p("nose_bridge")[0])
        lzx = abs(self._p("left_zygo")[0] - cx)
        rzx = abs(self._p("right_zygo")[0] - cx)
        pct = self._asym_pct(lzx, rzx)
        m["Асимметрия скул"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 1.0),
            "Проекция скуловых дуг")

        # 6. Вертикальная асимметрия (мм, приближение)
        ly = self._p("l_eye_inner")[1]
        ry = self._p("r_eye_inner")[1]
        diff_px = abs(ly - ry)
        diff_mm = round(diff_px * 0.13, 1)          # ~0.13 мм/пиксель
        pct_rel = diff_px / (self._fh + 1e-9) * 100
        m["Вертикальная асимметрия"] = self._metric(
            diff_mm, "мм", self._score_asym(pct_rel * 3, 1.5),
            "Вертикальный сдвиг центров глаз")

        # 7. Виски
        fh = self._p("mid_forehead")
        ltd = self._dp(fh, self._p("left_temple"))
        rtd = self._dp(fh, self._p("right_temple"))
        pct = self._asym_pct(ltd, rtd)
        m["Асимметрия висков"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 0.8),
            "Симметрия височных областей")

        # 8. Спинка носа (отклонение от оси)
        eye_mid_x = (self._p("l_eye_inner")[0] + self._p("r_eye_inner")[0]) / 2
        nose_dev  = abs(self._p("nose_bridge")[0] - eye_mid_x)
        pct       = nose_dev / (self._fw / 2 + 1e-9) * 100
        m["Асимметрия спинки носа"] = self._metric(
            round(pct, 1), "%", self._score_asym(pct, 1.6),
            "Отклонение спинки носа от срединной оси")

        scores = [v["score"] for v in m.values()]
        return {"name": "Симметрия", "score": round(np.mean(scores), 2), "metrics": m}

    # ─── Пропорции анфас (14 метрик) ──────────────────────────────────────────

    def _proportions(self) -> dict:
        m = {}

        # fWHR
        bizygo = self._d("left_cheek", "right_cheek")
        brow2mouth = (self._d("l_brow_peak", "lower_lip") +
                      self._d("r_brow_peak", "lower_lip")) / 2
        fwhr = bizygo / brow2mouth
        m["fWHR (ширина/высота)"] = self._metric(
            round(fwhr, 2), "", self._score_prop(fwhr, 1.95, 0.22),
            "Ширина скул / высота брови–рот (идеал ≈ 1.9–2.0)")

        # Правило третей
        upper_h = self._d("mid_forehead", "l_brow_peak")
        mid_h   = self._d("l_brow_peak",  "subnasale")
        low_h   = self._d("subnasale",    "menton")
        total_h = upper_h + mid_h + low_h
        thirds_ideal = total_h / 3
        thirds_dev = (abs(upper_h - thirds_ideal) +
                      abs(mid_h   - thirds_ideal) +
                      abs(low_h   - thirds_ideal)) / thirds_ideal * 100 / 3
        m["Правило третей"] = self._metric(
            round(thirds_dev, 1), "% откл.",
            self._score_asym(thirds_dev, 0.9),
            "Деление лица на равные трети (лоб / средняя / нижняя)")

        # Межзрачковое расстояние / скулы
        ipd = self._d("l_eye_inner", "r_eye_inner")
        ipd_ratio = ipd / bizygo
        m["МЗР / ширина скул"] = self._metric(
            round(ipd_ratio, 2), "", self._score_prop(ipd_ratio, 0.46, 0.05),
            "Расстояние между глазами / ширина скул (идеал ≈ 0.44–0.48)")

        # Рот / нос (золотое сечение)
        mouth_w = self._d("mouth_left", "mouth_right")
        nose_w  = self._d("l_alar", "r_alar")
        mn_ratio = mouth_w / nose_w
        m["Ширина рта / носа"] = self._metric(
            round(mn_ratio, 2), "", self._score_prop(mn_ratio, 1.618, 0.18),
            "Ширина рта / нос — золотое сечение φ≈1.618")

        # Соотношение средней и нижней трети
        mid_to_low = mid_h / low_h if low_h > 0 else 1.0
        m["Средняя / нижняя треть"] = self._metric(
            round(mid_to_low, 2), "", self._score_prop(mid_to_low, 1.0, 0.15),
            "Высота средней трети / нижней трети (идеал ≈ 1.0)")

        # Кантальный наклон
        lt = self._angle_deg(self._p("l_eye_inner"), self._p("l_eye_outer"))
        rt = self._angle_deg(self._p("r_eye_inner"), self._p("r_eye_outer"))
        canthal = (lt + rt) / 2
        # Положительный (вверх) = более привлекателен
        c_score = 10.0 * math.exp(-0.5 * ((canthal - (-2.0)) / 5.0) ** 2)
        m["Кантальный наклон"] = self._metric(
            round(canthal, 1), "°", round(max(0, min(10, c_score)), 2),
            "Наклон глазной щели (отриц.=вниз/«охотник», полож.=вверх)")

        # Межкантальный индекс
        inner_d = self._d("l_eye_inner", "r_eye_inner")
        l_eye_w = self._d("l_eye_inner", "l_eye_outer")
        ici = inner_d / l_eye_w if l_eye_w > 0 else 1.0
        m["Межкантальный индекс"] = self._metric(
            round(ici, 2), "", self._score_prop(ici, 1.0, 0.12),
            "Расстояние между глазами / ширина глаза (идеал ≈ 1.0)")

        # Индекс глазной щели (высота/ширина)
        leh = self._d("l_eye_top", "l_eye_bot")
        pfi = leh / l_eye_w if l_eye_w > 0 else 0.3
        m["Индекс глазной щели"] = self._metric(
            round(pfi, 2), "", self._score_prop(pfi, 0.32, 0.06),
            "Высота / ширина глазной щели (идеал ≈ 0.28–0.36)")

        # Наклон бровей
        l_ang = abs(self._angle_deg(self._p("l_brow_inner"), self._p("l_brow_outer")))
        r_ang = abs(self._angle_deg(self._p("r_brow_inner"), self._p("r_brow_outer")))
        brow_ang = (l_ang + r_ang) / 2
        m["Наклон бровей"] = self._metric(
            round(brow_ang, 1), "°", self._score_prop(brow_ang, 5.0, 3.5),
            "Угол наклона бровей (идеал ≈ 3°–8°)")

        # Расстояние бровь–глаз
        lb_eye = abs(self._p("l_brow_low")[1] - self._p("l_eye_top")[1])
        rb_eye = abs(self._p("r_brow_low")[1] - self._p("r_eye_top")[1])
        brow_set_pct = ((lb_eye + rb_eye) / 2) / (self._fh + 1e-9) * 100
        m["Расстояние бровь–глаз"] = self._metric(
            round(brow_set_pct, 1), "% лица",
            self._score_prop(brow_set_pct, 3.5, 1.2),
            "Расстояние от брови до верхнего века (% высоты лица)")

        # Фронто-зигоматический индекс
        bigonial = self._d("left_jaw", "right_jaw")
        fz = bizygo / bigonial
        m["Фронто-зигоматический индекс"] = self._metric(
            round(fz, 2), "", self._score_prop(fz, 1.30, 0.12),
            "Ширина скул / ширина нижней челюсти (идеал ≈ 1.2–1.4)")

        # Индекс положения скул
        cheek_y = (self._p("left_cheek")[1] + self._p("right_cheek")[1]) / 2
        eye_y   = (self._p("l_eye_bot")[1]  + self._p("r_eye_bot")[1])  / 2
        skul_pos = (cheek_y - eye_y) / (self._fh + 1e-9)
        m["Индекс положения скул"] = self._metric(
            round(skul_pos, 2), "", self._score_prop(skul_pos, 0.14, 0.05),
            "Вертикальное положение скул ниже глаз (идеал ≈ 0.10–0.18)")

        # Симметрия бровей
        lby = self._p("l_brow_peak")[1]
        rby = self._p("r_brow_peak")[1]
        bsym_pct = abs(lby - rby) / (self._fh + 1e-9) * 100
        m["Симметрия бровей"] = self._metric(
            round(bsym_pct, 1), "%", self._score_asym(bsym_pct * 3, 1.5),
            "Разница высоты пиков бровей")

        # Симметрия глаз (в категории пропорций)
        leA = self._d("l_eye_inner","l_eye_outer") * self._d("l_eye_top","l_eye_bot")
        reA = self._d("r_eye_inner","r_eye_outer") * self._d("r_eye_top","r_eye_bot")
        eyesym_pct = self._asym_pct(leA, reA)
        m["Симметрия глаз"] = self._metric(
            round(eyesym_pct, 1), "%", self._score_asym(eyesym_pct, 1.3),
            "Разница площади глазных щелей")

        scores = [v["score"] for v in m.values()]
        return {"name": "Пропорции (анфас)", "score": round(np.mean(scores), 2), "metrics": m}

    # ─── Половой диморфизм (4 метрики) ────────────────────────────────────────

    def _dimorphism(self) -> dict:
        m = {}

        bizygo  = self._d("left_cheek", "right_cheek")
        b2mouth = (self._d("l_brow_peak","lower_lip") + self._d("r_brow_peak","lower_lip")) / 2
        fwhr = bizygo / b2mouth
        # >1.9 — маскулинный, <1.7 — феминный
        fw_score = self._score_prop(fwhr, 2.0, 0.25)
        m["fWHR-порог (маскулинность)"] = self._metric(
            round(fwhr, 2), "", fw_score,
            "fWHR >1.9 считается признаком маскулинности")

        # Толщина бровей (приближение через высоту региона)
        lb = self._d("l_brow_peak", "l_brow_low")
        rb = self._d("r_brow_peak", "r_brow_low")
        bthick_pct = (lb + rb) / 2 / (self._fh + 1e-9) * 100
        bt_score = self._score_prop(bthick_pct, 3.0, 1.2)
        m["Толщина бровей"] = self._metric(
            round(bthick_pct, 1), "% лица", bt_score,
            "Относительная высота бровей (% высоты лица)")

        # Высота нижней трети
        low_h  = self._d("subnasale", "menton")
        low_rt = low_h / (self._fh + 1e-9)
        m["Высота нижней трети"] = self._metric(
            round(low_rt * 100, 1), "% лица",
            self._score_prop(low_rt, 0.34, 0.05),
            "Нижняя треть лица (нос–подбородок) / высота лица")

        # Кантальный наклон — тип
        lt = self._angle_deg(self._p("l_eye_inner"), self._p("l_eye_outer"))
        rt = self._angle_deg(self._p("r_eye_inner"), self._p("r_eye_outer"))
        avg = (lt + rt) / 2
        if avg < -5:   ttype, ts = "Охотничьи (↘)",   9.5
        elif avg < -2: ttype, ts = "Нейтральный (→)",  8.0
        elif avg < 3:  ttype, ts = "Лёгкий подъём (↗)", 7.5
        else:          ttype, ts = "Выраженный подъём", 6.5
        m["Кантальный наклон (тип)"] = self._metric(
            round(avg, 1), "°", ts,
            f"Тип: {ttype} — влияет на восприятие взгляда")

        scores = [v["score"] for v in m.values()]
        return {"name": "Половой диморфизм", "score": round(np.mean(scores), 2), "metrics": m}

    # ─── Угловатость (3 метрики) ───────────────────────────────────────────────

    def _angularity(self) -> dict:
        m = {}

        bigonial = self._d("left_jaw", "right_jaw")
        bg_pct   = bigonial / (self.w + 1e-9) * 100
        m["Бигониальная ширина"] = self._metric(
            round(bigonial, 0), "px", self._score_prop(bg_pct, 62, 10),
            "Расстояние между углами нижней челюсти")

        bizygo = self._d("left_cheek", "right_cheek")
        zj_idx = bizygo / (bigonial + 1e-9)
        m["Скулы / челюсть (индекс)"] = self._metric(
            round(zj_idx, 2), "", self._score_prop(zj_idx, 1.3, 0.12),
            "Ширина скул / ширина челюсти (идеал ≈ 1.2–1.4)")

        # Угол нижней челюсти (через точки)
        ch = self._p("chin")
        lj = self._p("left_jaw")
        rj = self._p("right_jaw")
        v1 = ch - lj
        v2 = rj - ch
        cos_a = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9)
        jaw_angle = math.degrees(math.acos(max(-1.0, min(1.0, float(cos_a)))))
        m["Угол нижней челюсти"] = self._metric(
            round(jaw_angle, 1), "°", self._score_prop(jaw_angle, 138, 20),
            "Угол при вершине нижней челюсти (идеал ≈ 120°–155°)")

        scores = [v["score"] for v in m.values()]
        return {"name": "Угловатость", "score": round(np.mean(scores), 2), "metrics": m}

    # ─── Динамика кожи (6 метрик, заглушка) ──────────────────────────────────

    def _dynamics_placeholder(self) -> dict:
        """
        Эти метрики требуют анализа текстуры кожи (отдельный CNN-модуль).
        Пока возвращаем нейтральные значения с пометкой.
        """
        m = {
            "Акне":                {"raw_value": 0, "unit": "балл", "score": 8.5,
                                    "description": "Требует анализа текстуры кожи"},
            "Постакне":            {"raw_value": 0, "unit": "балл", "score": 8.0,
                                    "description": "Следы постакне (пигментация)"},
            "Покраснение склер":   {"raw_value": 0, "unit": "балл", "score": 9.0,
                                    "description": "Цветовой анализ белков глаз"},
            "Опущение век (птоз)": {"raw_value": 0, "unit": "балл", "score": 8.5,
                                    "description": "Высота открытия глаза"},
            "Носогубные складки":  {"raw_value": 0, "unit": "балл", "score": 8.0,
                                    "description": "Выраженность складок"},
            "Мешки под глазами":   {"raw_value": 0, "unit": "балл", "score": 8.5,
                                    "description": "Периорбитальный отёк"},
        }
        scores = [v["score"] for v in m.values()]
        return {
            "name":  "Динамика кожи",
            "score": round(np.mean(scores), 2),
            "metrics": m,
            "note":  "⚠️ Модуль в разработке — значения предварительные"
        }
