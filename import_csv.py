import csv
import argparse
import re
import pymysql

from pathlib import Path



BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "data" / "lurk.csv"

DB_CONFIG = {
    'host': 'pma.tikhomirova.net',
    'user': 'root',
    'password': '123',
    "charset": "utf8mb4",
    "autocommit": False
}


def parse_float(value):
    try:
        return float(value.strip())
    except (ValueError, AttributeError):
        return None

def read_csv(path):
    records = []

    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)

        headers = next(reader)

        expected = [
            "id", "name", "name_orig", "type",
            "category", "faction", "lat", "lon",
            "place", "description", "abilities",
            "image_url", "danger_level", "first_appearance"
        ]

        if headers != expected:
            raise ValueError(
                f"Неожиданные заголовки CSV: {headers}"
            )

        for line_number, row in enumerate(reader, start=2):

            if not row:
                continue

            # Находим столбец с URL изображения.
            image_index = next(
                (
                    i for i, value in enumerate(row)
                    if value.strip().startswith(
                        ("http://", "https://")
                    )
                ),
                None
            )

            if image_index is None:
                raise ValueError(
                    f"Строка {line_number}: не найден image_url"
                )

            # Последние три поля:
            # image_url, danger_level, first_appearance
            if len(row) - image_index != 3:
                raise ValueError(
                    f"Строка {line_number}: "
                    "неверное количество полей после image_url"
                )

            # Ищем пару координат.
            lat_index = None

            for i in range(6, min(image_index - 2, 10)):
                lat = parse_float(row[i])
                lon = parse_float(row[i + 1])

                if (
                    lat is not None
                    and lon is not None
                    and -90 <= lat <= 90
                    and -180 <= lon <= 180
                ):
                    lat_index = i
                    break

            if lat_index is None:
                raise ValueError(
                    f"Строка {line_number}: "
                    "не удалось определить координаты"
                )

            # Исправляем смещение, если запятая
            # внутри названия разделила его на части.
            extra = lat_index - 6

            if extra > 0:
                name = ",".join(row[1:2 + extra]).strip()
                fixed = [row[0], name] + row[2 + extra:]
            else:
                fixed = row[:]

            if len(fixed) < 14:
                raise ValueError(
                    f"Строка {line_number}: "
                    "недостаточно полей после исправления"
                )

            # Объединяем все части abilities.
            # Запятые в abilities являются разделителями
            # отдельных способностей.
            abilities = fixed[10:image_index - extra]

            # После исправления названия индексы сдвигаются.
            url_index = image_index - extra

            record = {
                "id": fixed[0].strip(),
                "name": fixed[1].strip(),
                "name_orig": fixed[2].strip(),
                "type": fixed[3].strip(),
                "category": fixed[4].strip(),
                "faction": fixed[5].strip(),
                "lat": float(fixed[6]),
                "lon": float(fixed[7]),
                "place": fixed[8].strip(),
                "description": fixed[9].strip(),
                "abilities": [


item.strip()
                    for item in fixed[10:url_index]
                    if item.strip()
                ],
                "image_url": fixed[url_index].strip(),
                "danger_level": fixed[url_index + 1].strip(),
                "first_appearance": fixed[url_index + 2].strip()
            }

            records.append(record)

    return records



def get_or_create(cursor, table, name):

    cursor.execute(
        f"SELECT id FROM {table} WHERE name = %s",
        (name,)
    )

    result = cursor.fetchone()

    if result:
        return result[0]

    cursor.execute(
        f"INSERT INTO {table} (name) VALUES (%s)",
        (name,)
    )

    return cursor.lastrowid



def get_or_create_place(cursor, record, geo):

    name = record["place"]

    cursor.execute(
        "SELECT id FROM place WHERE name = %s",
        (name,)
    )

    result = cursor.fetchone()

    if result:
        place_id = result[0]

        # В geo обновляем координаты только при
        # отсутствии существующей записи.
        return place_id

    if geo:
        cursor.execute(
            """
            INSERT INTO place (name, geom)
            VALUES (
                %s,
                ST_GeomFromText(%s, 4326)
            )
            """,
            (
                name,
                f"POINT({record['lon']} {record['lat']})"
            )
        )
    else:
        cursor.execute(
            """
            INSERT INTO place (name, lat, lon)
            VALUES (%s, %s, %s)
            """,
            (
                name,
                record["lat"],
                record["lon"]
            )
        )

    return cursor.lastrowid



def get_or_create_image(cursor, url):

    if not url:
        return None

    cursor.execute(
        "SELECT id FROM image WHERE source_url = %s",
        (url,)
    )

    result = cursor.fetchone()

    if result:
        return result[0]

    filename = url.rsplit("/", 1)[-1]

    cursor.execute(
        """
        INSERT INTO image (filename, source_url)
        VALUES (%s, %s)
        """,
        (filename, url)
    )

    return cursor.lastrowid



def add_abilities(cursor, record_id, abilities):

    for ability_name in abilities:

        ability_id = get_or_create(
            cursor,
            "ability",
            ability_name
        )

        cursor.execute(
            """
            INSERT IGNORE INTO record_ability
                (record_id, ability_id)
            VALUES (%s, %s)
            """,
            (record_id, ability_id)
        )



def import_records(records, database, geo):

    connection = pymysql.connect(
        **DB_CONFIG,
        database=database
    )

    try:
        with connection.cursor() as cursor:

            for index, record in enumerate(records, start=1):

                type_id = get_or_create(
                    cursor,
                    "record_type",
                    record["type"]
                )

                category_id = get_or_create(
                    cursor,
                    "category",
                    record["category"]
                )

                faction_id = get_or_create(
                    cursor,
                    "faction",
                    record["faction"]
                )

                place_id = get_or_create_place(
                    cursor,
                    record,
                    geo
                )

                image_id = get_or_create_image(
                    cursor,


record["image_url"]
                )

                if geo:
                    cursor.execute(
                        """
                        INSERT INTO record (
                            id, type_id, category_id,
                            faction_id, place_id, image_id,
                            name, name_orig, description,
                            danger_level, first_appearance, geom
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            ST_GeomFromText(%s, 4326)
                        )
                        """,
                        (
                            record["id"],
                            type_id,
                            category_id,
                            faction_id,
                            place_id,
                            image_id,
                            record["name"],
                            record["name_orig"],
                            record["description"],
                            record["danger_level"],
                            record["first_appearance"],
                            f"POINT({record['lon']} {record['lat']})"
                        )
                    )

                else:
                    cursor.execute(
                        """
                        INSERT INTO record (
                            id, type_id, category_id,
                            faction_id, place_id, image_id,
                            name, name_orig, description,
                            danger_level, first_appearance,
                            lat, lon
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s, %s
                        )
                        """,
                        (
                            record["id"],
                            type_id,
                            category_id,
                            faction_id,
                            place_id,
                            image_id,
                            record["name"],
                            record["name_orig"],
                            record["description"],
                            record["danger_level"],
                            record["first_appearance"],
                            record["lat"],
                            record["lon"]
                        )
                    )

                add_abilities(
                    cursor,
                    record["id"],
                    record["abilities"]
                )

                if index % 50 == 0:
                    connection.commit()
                    print(
                        f"Обработано {index}/{len(records)} записей"
                    )

        connection.commit()

        print(f"\nИмпорт завершён: {len(records)} записей")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def main():

    parser = argparse.ArgumentParser(
        description="Импорт CSV в MariaDB"
    )

    parser.add_argument(
        "--db",
        choices=["geo", "nogeo"],
        required=True,
        help="Вариант базы данных"
    )

    args = parser.parse_args()

    geo = args.db == "geo"

    database = (
        "dataset_geo" if geo
        else "dataset_nogeo"
    )

    print("Чтение CSV...")

    records = read_csv(CSV_PATH)

    print(f"Найдено записей: {len(records)}")
    print(f"Целевая база: {database}")

    import_records(
        records,
        database,
        geo
    )

if __name__ == "__main__":
    main()