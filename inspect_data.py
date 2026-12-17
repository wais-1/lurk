import pymysql

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "123",
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor
}

connection = pymysql.connect(**DB_CONFIG)

try:
    with connection.cursor() as cursor:
        for database in ("dataset_geo", "dataset_nogeo"):
            print(f"\n========== {database} ==========")
            cursor.execute(f"USE `{database}`")

            for table in ("record_type", "category", "faction"):
                cursor.execute(f"SELECT * FROM `{table}` ORDER BY id")
                print(f"\n{table}:")
                for row in cursor.fetchall():
                    print(row)

            cursor.execute("SELECT id, name FROM place ORDER BY id")
            print("\nНаселённые пункты:")
            for row in cursor.fetchall():
                print(row)

            if database == "dataset_geo":
                cursor.execute("""
                    SELECT
                        MIN(ST_X(geom)) AS min_lon,
                        MAX(ST_X(geom)) AS max_lon,
                        MIN(ST_Y(geom)) AS min_lat,
                        MAX(ST_Y(geom)) AS max_lat
                    FROM record
                """)
            else:
                cursor.execute("""
                    SELECT
                        MIN(lon) AS min_lon,
                        MAX(lon) AS max_lon,
                        MIN(lat) AS min_lat,
                        MAX(lat) AS max_lat
                    FROM record
                """)

            print("\nДиапазон координат:")
            print(cursor.fetchone())

            cursor.execute("""
                SELECT id, name, name_orig, danger_level,
                       first_appearance, place_id
                FROM record
                ORDER BY id
                LIMIT 5
            """)
            print("\nПримеры исходных записей:")
            for row in cursor.fetchall():
                print(row)

finally:
    connection.close()