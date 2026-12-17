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
            print(f"\n{'=' * 60}")
            print(f"БАЗА: {database}")
            print("=" * 60)

            cursor.execute(f"USE `{database}`")
            cursor.execute("SHOW TABLES")

            tables = [
                list(row.values())[0]
                for row in cursor.fetchall()
            ]

            for table in tables:
                print(f"\n--- {table} ---")

                cursor.execute(f"SHOW CREATE TABLE `{table}`")
                print(cursor.fetchone()["Create Table"])

                cursor.execute(f"SELECT COUNT(*) AS total FROM `{table}`")
                print("Количество записей:", cursor.fetchone()["total"])

finally:
    connection.close()