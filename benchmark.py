#!/usr/bin/env python3
"""
Сравнение производительности dataset_geo и dataset_nogeo.
Запуск из корня проекта: python3 benchmark.py
Требуются: pymysql, python-dotenv.
.env: DB_HOST, DB_USER, DB_PASSWORD, DB_PORT (необязательно).
"""
import csv
import math
import os
import statistics
import time
from pathlib import Path

import pymysql
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

HOST = os.getenv("DB_HOST")
USER = os.getenv("DB_USER")
PASSWORD = os.getenv("DB_PASSWORD")
PORT = int(os.getenv("DB_PORT", "3306"))

WARMUPS = 2
RUNS = 5
OUTPUT_DIR = BASE_DIR / "benchmark_results"


def connect(database):
    if not HOST or not USER or PASSWORD is None:
        raise RuntimeError(
            "В .env должны быть заданы DB_HOST, DB_USER и DB_PASSWORD."
        )
    return pymysql.connect(
        host=HOST, user=USER, password=PASSWORD, port=PORT,
        database=database, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True, connect_timeout=10,
    )


def fetch_one(conn, sql, args=()):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def fetch_all(conn, sql, args=()):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def detect_geo_axis(geo_conn, plain_conn):
    """Определяет, соответствуют ли ST_X/ST_Y столбцам lon/lat или lat/lon."""
    sample = fetch_one(
        plain_conn,
        "SELECT id, lat, lon FROM record "
        "WHERE lat IS NOT NULL AND lon IS NOT NULL LIMIT 1"
    )
    if not sample:
        raise RuntimeError("В dataset_nogeo нет записей с координатами.")
    point = fetch_one(
        geo_conn,
        "SELECT ST_X(geom) AS x, ST_Y(geom) AS y "
        "FROM record WHERE id=%s AND geom IS NOT NULL",
        (sample["id"],),
    )
    if not point:
        raise RuntimeError(
            "Не удалось сопоставить geom и lat/lon по одинаковому id. "
            "Проверь, что обе базы содержат одни и те же исходные ID."
        )

    x, y = float(point["x"]), float(point["y"])
    lat, lon = float(sample["lat"]), float(sample["lon"])
    direct = abs(x - lon) + abs(y - lat)
    swapped = abs(x - lat) + abs(y - lon)
    if direct <= swapped:
        print("Ось geom: X=lon, Y=lat")
        return "lon_lat"
    print("Ось geom: X=lat, Y=lon")
    return "lat_lon"


def build_box(axis, min_lat, max_lat, min_lon, max_lon):
    if axis == "lon_lat":
        x1, y1, x2, y2 = min_lon, min_lat, max_lon, max_lat
    else:
        x1, y1, x2, y2 = min_lat, min_lon, max_lat, max_lon
    return (
        f"POLYGON(({x1} {y1},{x2} {y1},{x2} {y2},"
        f"{x1} {y2},{x1} {y1}))"
    )


def build_point(axis, lat, lon):
    if axis == "lon_lat":
        return f"POINT({lon} {lat})"
    return f"POINT({lat} {lon})"


def timed_query(conn, sql, args):
    start = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute(sql, args)
        rows = cur.fetchall()
    return (time.perf_counter() - start) * 1000, rows


def normalize_rows(rows):
    """Приводит строки ответа к сравнимому виду (округляет float, сортирует)."""
    normalized = []
    for row in rows:
        item = []
        for k in sorted(row.keys()):
            val = row[k]
            if isinstance(val, float):
                val = round(val, 2)
            item.append((k, val))
        normalized.append(tuple(item))
    return sorted(normalized)


def get_explain_info(conn, sql, args):
    """Возвращает информацию об использованных индексах из EXPLAIN."""
    explain_rows = fetch_all(conn, f"EXPLAIN {sql}", args)
    parts = []
    for r in explain_rows:
        tbl = r.get("table") or "-"
        acc_type = r.get("type") or "-"
        key = r.get("key") or "NONE"
        rows_est = r.get("rows") or 0
        parts.append(f"{tbl}[type={acc_type}, key={key}, rows={rows_est}]")
    return " -> ".join(parts)


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    geo = connect("dataset_geo")
    plain = connect("dataset_nogeo")
    try:
        bounds = fetch_one(
            plain,
            "SELECT MIN(lat) AS min_lat, MAX(lat) AS max_lat, "
            "MIN(lon) AS min_lon, MAX(lon) AS max_lon "
            "FROM record WHERE lat IS NOT NULL AND lon IS NOT NULL"
        )
        if not bounds or any(bounds[k] is None for k in bounds):
            raise RuntimeError("Не удалось получить диапазон координат.")

        min_lat, max_lat = float(bounds["min_lat"]), float(bounds["max_lat"])
        min_lon, max_lon = float(bounds["min_lon"]), float(bounds["max_lon"])
        center_lat = (min_lat + max_lat) / 2
        center_lon = (min_lon + max_lon) / 2
        axis = detect_geo_axis(geo, plain)

        # Центральная область — 35% диапазона по каждой координате.
        half_lat = (max_lat - min_lat) * 0.175
        half_lon = (max_lon - min_lon) * 0.175
        box_wide = build_box(
            axis, center_lat - half_lat, center_lat + half_lat,
            center_lon - half_lon, center_lon + half_lon
        )
        box_narrow = build_box(
            axis, center_lat - half_lat / 2, center_lat + half_lat / 2,
            center_lon - half_lon / 2, center_lon + half_lon / 2
        )
        center_wkt = build_point(axis, center_lat, center_lon)

        # Параметры для поиска в радиусе 10 км (10 000 м).
        radius_m = 10000.0
        deg_lat = radius_m / 111320.0
        deg_lon = radius_m / (111320.0 * max(math.cos(math.radians(center_lat)), 0.01))
        box_radius = build_box(
            axis, center_lat - deg_lat, center_lat + deg_lat,
            center_lon - deg_lon, center_lon + deg_lon
        )

        filters = fetch_one(
            plain,
            "SELECT "
            "(SELECT type_id FROM record GROUP BY type_id "
            "ORDER BY COUNT(*) DESC LIMIT 1) AS type_id, "
            "(SELECT faction_id FROM record WHERE faction_id IS NOT NULL "
            "GROUP BY faction_id ORDER BY COUNT(*) DESC LIMIT 1) AS faction_id"
        )
        type_id = filters["type_id"]
        faction_id = filters["faction_id"]

        # Формула гаверсинуса в метрах для dataset_nogeo (совпадает с ST_Distance_Sphere).
        haversine_sql = (
            "6370986 * 2 * ASIN(SQRT("
            "POWER(SIN(RADIANS(lat - %s) / 2), 2) + "
            "COS(RADIANS(%s)) * COS(RADIANS(lat)) * "
            "POWER(SIN(RADIANS(lon - %s) / 2), 2)))"
        )

        queries = [
            ("01_bbox_count",
             "SELECT COUNT(*) AS n FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom)",
             "SELECT COUNT(*) AS n FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s",
             (box_wide,),
             (center_lat - half_lat, center_lat + half_lat,
              center_lon - half_lon, center_lon + half_lon)),

            ("02_narrow_bbox_count",
             "SELECT COUNT(*) AS n FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom)",
             "SELECT COUNT(*) AS n FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s",
             (box_narrow,),
             (center_lat - half_lat / 2, center_lat + half_lat / 2,
              center_lon - half_lon / 2, center_lon + half_lon / 2)),

            ("03_bbox_and_type",
             "SELECT COUNT(*) AS n FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom) AND type_id=%s",
             "SELECT COUNT(*) AS n FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s "
             "AND type_id=%s",
             (box_wide, type_id),
             (center_lat - half_lat, center_lat + half_lat,
              center_lon - half_lon, center_lon + half_lon, type_id)),

            ("04_bbox_and_faction",
             "SELECT COUNT(*) AS n FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom) AND faction_id=%s",
             "SELECT COUNT(*) AS n FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s "
             "AND faction_id=%s",
             (box_wide, faction_id),
             (center_lat - half_lat, center_lat + half_lat,
              center_lon - half_lon, center_lon + half_lon, faction_id)),

            ("05_bbox_select_ids",
             "SELECT id FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom)",
             "SELECT id FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s",
             (box_wide,),
             (center_lat - half_lat, center_lat + half_lat,
              center_lon - half_lon, center_lon + half_lon)),

            ("06_type_count",
             "SELECT COUNT(*) AS n FROM record WHERE type_id=%s",
             "SELECT COUNT(*) AS n FROM record WHERE type_id=%s",
             (type_id,), (type_id,)),

            ("07_category_count",
             "SELECT COUNT(*) AS n FROM record WHERE category_id=("
             "SELECT category_id FROM record WHERE category_id IS NOT NULL "
             "GROUP BY category_id ORDER BY COUNT(*) DESC LIMIT 1)",
             "SELECT COUNT(*) AS n FROM record WHERE category_id=("
             "SELECT category_id FROM record WHERE category_id IS NOT NULL "
             "GROUP BY category_id ORDER BY COUNT(*) DESC LIMIT 1)",
             (), ()),

            ("08_place_group_count",
             "SELECT p.name, COUNT(*) AS n FROM record r "
             "JOIN place p ON p.id=r.place_id GROUP BY p.id, p.name",
             "SELECT p.name, COUNT(*) AS n FROM record r "
             "JOIN place p ON p.id=r.place_id GROUP BY p.id, p.name",
             (), ()),

            ("09_ability_links_count",
             "SELECT COUNT(*) AS n FROM record_ability ra "
             "JOIN record r ON r.id=ra.record_id WHERE r.type_id=%s",
             "SELECT COUNT(*) AS n FROM record_ability ra "
             "JOIN record r ON r.id=ra.record_id WHERE r.type_id=%s",
             (type_id,), (type_id,)),

            ("10_bbox_and_type_select",
             "SELECT id, name, type_id FROM record WHERE MBRContains("
             "ST_GeomFromText(%s, 4326), geom) AND type_id=%s",
             "SELECT id, name, type_id FROM record "
             "WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s "
             "AND type_id=%s",
             (box_wide, type_id),
             (center_lat - half_lat, center_lat + half_lat,
              center_lon - half_lon, center_lon + half_lon, type_id)),

            ("11_nearest_10",
             "SELECT id FROM record WHERE geom IS NOT NULL "
             "ORDER BY ST_Distance_Sphere(geom, ST_GeomFromText(%s, 4326)), id "
             "LIMIT 10",
             f"SELECT id FROM record WHERE lat IS NOT NULL AND lon IS NOT NULL "
             f"ORDER BY {haversine_sql}, id LIMIT 10",
             (center_wkt,),
             (center_lat, center_lat, center_lon)),

            ("12_radius_10km",
             "SELECT COUNT(*) AS n FROM record "
             "WHERE MBRContains(ST_GeomFromText(%s, 4326), geom) "
             "AND ST_Distance_Sphere(geom, ST_GeomFromText(%s, 4326)) <= %s",
             f"SELECT COUNT(*) AS n FROM record "
             f"WHERE lat BETWEEN %s AND %s AND lon BETWEEN %s AND %s "
             f"AND {haversine_sql} <= %s",
             (box_radius, center_wkt, radius_m),
             (center_lat - deg_lat, center_lat + deg_lat,
              center_lon - deg_lon, center_lon + deg_lon,
              center_lat, center_lat, center_lon, radius_m)),
        ]

        print(f"Координатный диапазон: lat {min_lat:.5f}..{max_lat:.5f}; "
              f"lon {min_lon:.5f}..{max_lon:.5f}")
        print(f"Тестовая точка: lat={center_lat:.5f}, lon={center_lon:.5f}")
        print(f"Прогревов: {WARMUPS}; измерений: {RUNS}")
        print("Начинаю тестирование...\n")

        results = []
        summary_rows = []
        explain_rows = []

        for name, geo_sql, plain_sql, geo_args, plain_args in queries:
            # 4. Проверка планов выполнения (EXPLAIN) до прогрева и замеров.
            geo_plan = get_explain_info(geo, geo_sql, geo_args)
            plain_plan = get_explain_info(plain, plain_sql, plain_args)
            explain_rows.append([name, "dataset_geo", geo_plan])
            explain_rows.append([name, "dataset_nogeo", plain_plan])

            # Прогрев с чередованием порядка.
            g_rows = []
            p_rows = []
            for w in range(WARMUPS):
                if w % 2 == 0:
                    _, g_rows = timed_query(geo, geo_sql, geo_args)
                    _, p_rows = timed_query(plain, plain_sql, plain_args)
                else:
                    _, p_rows = timed_query(plain, plain_sql, plain_args)
                    _, g_rows = timed_query(geo, geo_sql, geo_args)

            # 2. Проверка совпадения результатов запросов.
            is_equal = normalize_rows(g_rows) == normalize_rows(p_rows)
            match_status = "OK" if is_equal else "MISMATCH"

            # 1. Измерения с чередованием порядка запуска баз.
            geo_times = []
            plain_times = []
            for r in range(RUNS):
                if r % 2 == 0:
                    gt, _ = timed_query(geo, geo_sql, geo_args)
                    pt, _ = timed_query(plain, plain_sql, plain_args)
                else:
                    pt, _ = timed_query(plain, plain_sql, plain_args)
                    gt, _ = timed_query(geo, geo_sql, geo_args)
                geo_times.append(gt)
                plain_times.append(pt)

            geo_avg = statistics.mean(geo_times)
            plain_avg = statistics.mean(plain_times)
            faster = "geo" if geo_avg < plain_avg else "nogeo"
            speedup = max(geo_avg, plain_avg) / max(min(geo_avg, plain_avg), 0.000001)

            print(f"{name} [{match_status}]: geo={geo_avg:.3f} ms; "
                  f"nogeo={plain_avg:.3f} ms; быстрее={faster}; разница={speedup:.2f}x")
            print(f"   EXPLAIN geo  : {geo_plan}")
            print(f"   EXPLAIN nogeo: {plain_plan}")
            if not is_equal:
                print(f"   ВНИМАНИЕ: результаты отличаются (geo={len(g_rows)} стр., nogeo={len(p_rows)} стр.)!")

            for i, value in enumerate(geo_times, 1):
                results.append([name, "dataset_geo", i, f"{value:.6f}"])
            for i, value in enumerate(plain_times, 1):
                results.append([name, "dataset_nogeo", i, f"{value:.6f}"])

            summary_rows.append([
                name, match_status, f"{geo_avg:.6f}", f"{plain_avg:.6f}",
                "dataset_geo" if geo_avg < plain_avg else "dataset_nogeo",
                f"{speedup:.3f}"
            ])

        raw_path = OUTPUT_DIR / "benchmark_raw.csv"
        with raw_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["test", "database", "run", "time_ms"])
            writer.writerows(results)

        summary_path = OUTPUT_DIR / "benchmark_summary.csv"
        with summary_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["test", "results_match", "geo_avg_ms",
                             "nogeo_avg_ms", "faster_database", "speedup"])
            writer.writerows(summary_rows)

        explain_path = OUTPUT_DIR / "benchmark_explain.csv"
        with explain_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["test", "database", "explain_plan"])
            writer.writerows(explain_rows)

        print("\nГотово.")
        print(f"Подробные измерения: {raw_path}")
        print(f"Сводная таблица: {summary_path}")
        print(f"Планы индексов (EXPLAIN): {explain_path}")
    finally:
        geo.close()
        plain.close()


if __name__ == "__main__":
    main()
