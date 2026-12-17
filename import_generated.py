#!/usr/bin/env python3
"""Импорт сгенерированных JSONL-записей в dataset_geo или dataset_nogeo.

Исходные 260 записей уже должны находиться в БД.
Скрипт добавляет BZL-261... из data/records_generated.jsonl.
Повторный запуск безопасен: существующие ID пропускаются.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Iterator

import pymysql
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT = BASE_DIR / "data" / "records_generated.jsonl"


def get_connection(database: str):
    load_dotenv(BASE_DIR / ".env")

    required = ("DB_HOST", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            "В .env не заданы параметры БД: " + ", ".join(missing)
        )

    return pymysql.connect(
        host=os.environ["DB_HOST"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=database,
        charset="utf8mb4",
        autocommit=False,
    )


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL, строка {line_no}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"JSONL, строка {line_no}: ожидался объект")
            yield item


def validate_jsonl(path: Path) -> int:
    required = (
        "id", "type_name", "category_name", "faction_name", "place_name",
        "lat", "lon", "name", "name_orig", "description",
        "danger_level", "first_appearance", "abilities",
    )
    ids: set[str] = set()
    names: set[str] = set()
    count = 0

    for count, item in enumerate(iter_jsonl(path), start=1):
        missing = [key for key in required if key not in item]
        if missing:
            raise ValueError(
                f"Запись {item.get('id', count)}: отсутствуют поля {missing}"
            )

        record_id = str(item["id"]).strip()
        name = str(item["name"]).strip()

        if not record_id or not name:
            raise ValueError(f"Пустой ID или name в записи №{count}")
        if record_id in ids:
            raise ValueError(f"Повторяющийся ID: {record_id}")
        if name.casefold() in names:
            raise ValueError(f"Повторяющееся название: {name}")

        ids.add(record_id)
        names.add(name.casefold())

        if not isinstance(item["abilities"], list):
            raise ValueError(f"{record_id}: abilities должен быть JSON-массивом")
        if not item["abilities"]:
            raise ValueError(f"{record_id}: список abilities пуст")

        danger = str(item["danger_level"]).strip()
        if danger not in {"1", "2", "3", "4", "5"}:
            raise ValueError(f"{record_id}: неверный danger_level={danger!r}")

        lat = float(item["lat"])
        lon = float(item["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"{record_id}: координаты вне допустимого диапазона")

        # Проверяем ограничения длины столбцов справочников и record.
        limits = {
            "name": 255,
            "name_orig": 255,
            "type_name": 100,
            "category_name": 150,
            "faction_name": 150,
            "place_name": 150,
            "first_appearance": 255,
        }
        for field, limit in limits.items():
            if len(str(item[field])) > limit:
                raise ValueError(
                    f"{record_id}: поле {field} длиннее {limit} символов"
                )

    if count == 0:
        raise ValueError(f"Файл пуст: {path}")

    return count


def load_references(cursor):
    result = {}
    for table, field in (
        ("record_type", "type_name"),
        ("category", "category_name"),
        ("faction", "faction_name"),
        ("place", "place_name"),
    ):
        cursor.execute(f"SELECT id, name FROM {table}")
        result[field] = {name: row_id for row_id, name in cursor.fetchall()}
    return result


def resolve_reference(references, field: str, value: str, record_id: str) -> int:
    try:
        return references[field][value]
    except KeyError as exc:
        raise ValueError(
            f"{record_id}: значение {value!r} отсутствует в справочнике {field}"
        ) from exc


def get_or_create_ability(cursor, name: str) -> int:
    name = str(name).strip()
    if not name:
        raise ValueError("Обнаружена пустая способность")

    cursor.execute(
        "INSERT IGNORE INTO ability (name) VALUES (%s)",
        (name,),
    )
    cursor.execute("SELECT id FROM ability WHERE name = %s", (name,))
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"Не удалось получить ID способности {name!r}")
    return row[0]


def insert_record(cursor, item, references, geo: bool) -> bool:
    record_id = str(item["id"]).strip()

    type_id = resolve_reference(
        references, "type_name", item["type_name"], record_id
    )
    category_id = resolve_reference(
        references, "category_name", item["category_name"], record_id
    )
    faction_id = resolve_reference(
        references, "faction_name", item["faction_name"], record_id
    )
    place_id = resolve_reference(
        references, "place_name", item["place_name"], record_id
    )

    common_values = (
        record_id,
        type_id,
        category_id,
        faction_id,
        place_id,
        None,  # Для сгенерированных записей изображения пока нет.
        str(item["name"]).strip(),
        str(item["name_orig"]).strip(),
        str(item["description"]).strip(),
        str(item["danger_level"]).strip(),
        str(item["first_appearance"]).strip(),
    )

    if geo:
        sql = """
            INSERT IGNORE INTO record (
                id, type_id, category_id, faction_id, place_id, image_id,
                name, name_orig, description, danger_level, first_appearance,
                geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                ST_GeomFromText(%s, 4326)
            )
        """
        values = common_values + (
            f"POINT({float(item['lon'])} {float(item['lat'])})",
        )
    else:
        sql = """
            INSERT IGNORE INTO record (
                id, type_id, category_id, faction_id, place_id, image_id,
                name, name_orig, description, danger_level, first_appearance,
                lat, lon
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        values = common_values + (float(item["lat"]), float(item["lon"]))

    cursor.execute(sql, values)
    inserted = cursor.rowcount == 1

    # INSERT IGNORE позволяет безопасно продолжить импорт после прерывания.
    # Связи способностей также создаются повторно без дубликатов.
    for ability_name in item["abilities"]:
        ability_id = get_or_create_ability(cursor, ability_name)
        cursor.execute(
            """
            INSERT IGNORE INTO record_ability (record_id, ability_id)
            VALUES (%s, %s)
            """,
            (record_id, ability_id),
        )

    return inserted


def main():
    parser = argparse.ArgumentParser(
        description="Импорт сгенерированных JSONL-записей в MySQL/MariaDB"
    )
    parser.add_argument("--db", choices=("geo", "nogeo"), required=True)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument(
        "--limit", type=int, default=0,
        help="Импортировать только первые N записей (для теста)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Только проверить JSONL, не подключаясь к БД"
    )
    args = parser.parse_args()

    if args.batch_size < 1:
        parser.error("--batch-size должен быть больше нуля")
    if args.limit < 0:
        parser.error("--limit не может быть отрицательным")
    if not args.input.is_absolute():
        args.input = BASE_DIR / args.input

    if not args.input.is_file():
        raise FileNotFoundError(f"Не найден JSONL: {args.input}")

    print(f"Проверка файла: {args.input}")
    total = validate_jsonl(args.input)
    print(f"Проверка пройдена. Записей в файле: {total}")

    if args.dry_run:
        print("DRY RUN: база данных не изменялась.")
        return

    database = "dataset_geo" if args.db == "geo" else "dataset_nogeo"
    geo = args.db == "geo"
    connection = get_connection(database)

    processed = 0
    inserted = 0
    skipped = 0
    batch_count = 0

    try:
        with connection.cursor() as cursor:
            references = load_references(cursor)

            # Справочники должны уже содержать все значения из JSONL.
            for field in ("type_name", "category_name", "faction_name", "place_name"):
                if not references[field]:
                    raise RuntimeError(f"Справочник {field} пуст в {database}")

            for item in iter_jsonl(args.input):
                if args.limit and processed >= args.limit:
                    break

                was_inserted = insert_record(cursor, item, references, geo)
                processed += 1
                if was_inserted:
                    inserted += 1
                else:
                    skipped += 1
                batch_count += 1

                if batch_count >= args.batch_size:
                    connection.commit()
                    print(
                        f"Обработано {processed}; добавлено {inserted}; "
                        f"уже существовало {skipped}"
                    )
                    batch_count = 0

            connection.commit()

        print("\nИмпорт завершён.")
        print(f"База: {database}")
        print(f"Обработано: {processed}")
        print(f"Добавлено новых записей: {inserted}")
        print(f"Пропущено существующих ID: {skipped}")

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        sys.exit(1)
