#!/usr/bin/env python3
"""Generate synthetic records for the 'Battle for Lukomorye' dataset.

Reads source records from lurk.csv, obtains reference IDs and place coordinates
from dataset_nogeo, asks GigaChat for text fields, and writes new records to JSONL.
The script does NOT modify either database.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pymysql
from dotenv import load_dotenv
from gigachat import GigaChat

SEED_DEFAULT = 20261214
TOTAL_DEFAULT = 50_000
SOURCE_CSV_DEFAULT = Path("lurk.csv")
OUTPUT_DEFAULT = Path("data/generated_records.jsonl")
DB_NAME = "dataset_nogeo"  # Reference data are identical in both variants.


def parse_source_csv(path: Path) -> list[dict[str, Any]]:
    """Parse CSV, repairing the two known unquoted commas in BZL-170/BZL-250."""
    import csv

    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file)
        header = next(rows, None)
        if not header:
            raise ValueError("CSV is empty")

        for line_no, row in enumerate(rows, start=2):
            if not row:
                continue

            # These two rows contain an unquoted comma in the Russian name.
            if row[0] in {"BZL-170", "BZL-250"}:
                if len(row) != 16:
                    raise ValueError(
                        f"Unexpected structure for {row[0]} at CSV line {line_no}: {len(row)} columns"
                    )
                row = [
                    row[0], row[1] + "," + row[2], row[3], row[4], row[5],
                    row[6], row[7], row[8], row[9], row[10],
                    " ".join(part.strip() for part in row[11:13] if part.strip()),
                    row[13], row[14], row[15],
                ]

            if len(row) < 14:
                raise ValueError(
                    f"CSV line {line_no}: expected at least 14 columns, got {len(row)}"
                )

            # Some ability lists are split into several CSV columns because
            # commas inside the source field were not quoted. The last three
            # fields are consistently image_url, danger_level, first_appearance.
            abilities = " ".join(x.strip() for x in row[10:-3] if x.strip())
            records.append({
                "id": row[0].strip(),
                "name": row[1].strip(),
                "name_orig": row[2].strip(),
                "type": row[3].strip(),
                "category": row[4].strip(),
                "faction": row[5].strip(),
                "lat": float(row[6]),
                "lon": float(row[7]),
                "place": row[8].strip(),
                "description": row[9].strip(),
                "abilities": abilities,
                "image_url": row[-3].strip(),
                "danger_level": row[-2].strip(),
                "first_appearance": row[-1].strip(),
            })

    ids = [r["id"] for r in records]
    if len(records) != 260:
        raise ValueError(f"Expected 260 source records, found {len(records)}")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate IDs found in source CSV")
    return records


DB_CONFIG = {
    "host": "pma.tikhomirova.net",
    "user": "root",
    "password": "123",
    "port": 3306,
    "database": DB_NAME,
    "charset": "utf8mb4",
    "autocommit": False,
    "cursorclass": pymysql.cursors.DictCursor,
}


def connect_db():
    """Connect to the reference database using the supplied settings."""
    try:
        return pymysql.connect(**DB_CONFIG)
    except pymysql.MySQLError as exc:
        raise RuntimeError(f"MySQL connection failed: {exc}") from exc


def load_reference_data():
    connection = connect_db()
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT id, name FROM record_type")
            types = {row["name"]: int(row["id"]) for row in cur.fetchall()}

            cur.execute("SELECT id, name FROM category")
            categories = {row["name"]: int(row["id"]) for row in cur.fetchall()}

            cur.execute("SELECT id, name FROM faction")
            factions = cur.fetchall()

            cur.execute("SELECT id, name, lat, lon FROM place ORDER BY id")
            places = cur.fetchall()

        if len(types) != 6:
            raise RuntimeError(f"Expected 6 record types, found {len(types)}")
        if len(places) < 1:
            raise RuntimeError("No places found in dataset_nogeo.place")
        return types, categories, factions, places
    finally:
        connection.rollback()
        connection.close()


def build_distribution(source: list[dict[str, Any]], types, categories):
    """Build weighted type/category choices from the corrected original CSV."""
    counts: dict[str, Counter] = defaultdict(Counter)
    type_counts = Counter()
    for row in source:
        type_name = row["type"]
        category_name = row["category"]
        if type_name not in types:
            raise ValueError(f"Unknown type in CSV: {type_name!r}")
        if category_name not in categories:
            raise ValueError(f"Category missing in DB: {category_name!r}")
        type_counts[type_name] += 1
        counts[type_name][category_name] += 1

    return type_counts, counts


def make_metadata(record_number: int, seed: int, source: list[dict[str, Any]],
                  type_counts, category_counts, types, categories, factions, places,
                  bounds):
    """Deterministic metadata for an ID; independent of resume position."""
    rng = random.Random(seed + record_number * 7919)
    type_names = list(type_counts)
    type_name = rng.choices(
        type_names, weights=[type_counts[t] for t in type_names], k=1
    )[0]
    cat_names = list(category_counts[type_name])
    category_name = rng.choices(
        cat_names, weights=[category_counts[type_name][c] for c in cat_names], k=1
    )[0]

    faction = rng.choice(factions)
    # Round-robin place assignment guarantees a balanced distribution and
    # at least 100 records per place for a 50,000-row dataset.
    place = places[(record_number - 261) % len(places)]

    sigma = 0.05
    lat = rng.gauss(float(place["lat"]), sigma)
    lon = rng.gauss(float(place["lon"]), sigma)
    min_lat, max_lat, min_lon, max_lon = bounds
    lat = min(max(lat, min_lat), max_lat)
    lon = min(max(lon, min_lon), max_lon)

    return {
        "id": f"BZL-{record_number:03d}",
        "type_id": types[type_name],
        "type_name": type_name,
        "category_id": categories[category_name],
        "category_name": category_name,
        "faction_id": int(faction["id"]),
        "faction_name": faction["name"],
        "place_id": int(place["id"]),
        "place_name": place["name"],
        "lat": round(lat, 6),
        "lon": round(lon, 6),
    }


def extract_json_array(text: str):
    # Extract the first complete JSON array, ignoring trailing text.
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    if start < 0:
        raise ValueError("GigaChat response does not contain a JSON array")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array")
    return data


def _valid_text_record(item: Any) -> tuple[bool, str]:
    required = ("name", "name_orig", "description", "danger_level", "first_appearance", "abilities")
    if not isinstance(item, dict):
        return False, "result is not an object"
    missing = [key for key in required if key not in item]
    if missing:
        return False, f"missing fields: {', '.join(missing)}"
    for key in required[:-1]:
        if not str(item.get(key, "")).strip():
            return False, f"empty field: {key}"
    if not isinstance(item["abilities"], list) or not item["abilities"]:
        return False, "abilities must be a non-empty array"
    item["abilities"] = [str(x).strip() for x in item["abilities"] if str(x).strip()][:3]
    if not item["abilities"]:
        return False, "abilities contains no usable values"
    danger = str(item["danger_level"]).strip()
    if danger not in {"1", "2", "3", "4", "5"}:
        item["danger_level"] = "3"
    else:
        item["danger_level"] = danger
    return True, ""


def call_gigachat(client: GigaChat, batch: list[dict[str, Any]], retries: int = 3, forbidden_names=None):
    # Split malformed batches and retry only invalid individual rows.
    used_names = {str(x).strip().casefold() for x in (forbidden_names or set())}

    def make_prompt(items, correction=""):
        compact = [{
            "n": i,
            "type": row["type_name"],
            "category": row["category_name"],
            "faction": row["faction_name"],
            "place": row["place_name"],
        } for i, row in enumerate(items, 1)]
        return f'''Создай {len(items)} оригинальных сущностей славянского фэнтези для учебного датасета.
Для каждой входной строки создай ровно один объект, сохрани порядок. Верни только JSON-массив без Markdown.
У каждого объекта строго эти поля:
"name" (уникальное русское название), "name_orig" (английское название),
"description" (1 короткое предложение по-русски), "danger_level" (строка "1"–"5"),
"first_appearance" (вымышленная летопись и год), "abilities" (массив из 1–3 коротких строк).
Не добавляй других полей. Не используй реальные имена персонажей.
Вход: {json.dumps(compact, ensure_ascii=False, separators=(',', ':'))}
{correction}
'''

    def request_group(items, correction=""):
        prompt = make_prompt(items, correction)
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                response = client.chat(prompt)
                content = response.choices[0].message.content or ""
                parsed = extract_json_array(content)
                if len(parsed) != len(items):
                    raise ValueError(f"expected {len(items)} objects, received {len(parsed)}")
                return parsed
            except Exception as exc:
                last_error = exc
                # Bad JSON is usually caused by output truncation. Split the
                # batch instead of paying for five full retries of all rows.
                if len(items) > 1 and (isinstance(exc, ValueError)):
                    middle = len(items) // 2
                    print(f"Batch of {len(items)} split into {middle}+{len(items)-middle}: {exc}", file=sys.stderr)
                    return request_group(items[:middle]) + request_group(items[middle:])
                if attempt < retries:
                    wait = min(attempt, 3)  # 1s, 2s; no long exponential delays
                    print(f"GigaChat retry {attempt}/{retries}: {exc}; wait {wait}s", file=sys.stderr)
                    time.sleep(wait)
        raise RuntimeError(f"GigaChat failed for {len(items)} record(s): {last_error}")

    def generate(items):
        raw = request_group(items)
        accepted = []

        for meta, obj in zip(items, raw):
            ok, reason = _valid_text_record(obj)
            name = str(obj.get("name", "")).strip() if isinstance(obj, dict) else ""

            if ok and name.casefold() not in used_names:
                used_names.add(name.casefold())
                accepted.append(obj)
                continue

            rejected_names = []
            if name:
                rejected_names.append(name)

            if not ok:
                print(
                    f"Invalid object ({reason}); regenerating one row",
                    file=sys.stderr
                )
            else:
                print(
                    f"Duplicate name {name!r}; regenerating one row",
                    file=sys.stderr
                )

            replacement = None

            # Даём модели больше попыток придумать уникальное название.
            for fix_attempt in range(1, 11):
                correction = (
                    "Предыдущий объект не прошёл проверку. "
                    "Создай совершенно новое название, не повторяй "
                    "ни одно из перечисленных: "
                    f"{json.dumps(rejected_names, ensure_ascii=False)}. "
                    "Верни один полностью корректный JSON-объект."
                )

                candidate = request_group(
                    [meta],
                    correction=correction
                )[0]

                candidate_ok, candidate_reason = _valid_text_record(candidate)
                candidate_name = (
                    str(candidate.get("name", "")).strip()
                    if isinstance(candidate, dict) else ""
                )

                if candidate_ok and candidate_name.casefold() not in used_names:
                    used_names.add(candidate_name.casefold())
                    replacement = candidate
                    break

                if candidate_name:
                    rejected_names.append(candidate_name)

                reason = candidate_reason or "duplicate name"

                print(
                    f"Replacement attempt {fix_attempt}/10 failed: {reason}",
                    file=sys.stderr
                )

            # Если модель всё равно повторяет название,
            # сохраняем корректный объект с уникальным названием.
            if replacement is None and ok:
                replacement = obj.copy()
                base_name = name or "Новая сущность"
                unique_name = f"{base_name} ({meta['id']})"

                while unique_name.casefold() in used_names:
                    unique_name += "_"

                replacement["name"] = unique_name
                print(
                    f"Using unique fallback name: {unique_name}",
                    file=sys.stderr
                )

            if replacement is None:
                raise RuntimeError(
                    f"Could not generate valid row {meta['id']}: {reason}"
                )

            used_names.add(replacement["name"].strip().casefold())
            accepted.append(replacement)

        return accepted
    result = generate(batch)

    if not isinstance(result, list):
        raise RuntimeError("call_gigachat: generate() не вернула список")

    if len(result) != len(batch):
        raise RuntimeError(
            f"call_gigachat: ожидалось {len(batch)} записей, получено {len(result)}"
        )

    return result

def read_existing(path: Path):
    existing = {}
    if not path.exists():
        return existing
    with path.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                existing[item["id"]] = item
            except Exception as exc:
                raise ValueError(f"Invalid JSONL at line {line_no}: {exc}")
    return existing


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Generate additional Lukomorye records")
    parser.add_argument("--csv", type=Path, default=SOURCE_CSV_DEFAULT)
    parser.add_argument("--output", type=Path, default=OUTPUT_DEFAULT)
    parser.add_argument("--total", type=int, default=TOTAL_DEFAULT,
                        help="Final total including the original 260 records")
    parser.add_argument("--seed", type=int, default=SEED_DEFAULT)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--limit", type=int, default=0,
                        help="Generate at most this many new records (test run)")
    args = parser.parse_args()

    if args.total < 260:
        raise ValueError("--total cannot be less than the 260 original records")
    if not 1 <= args.batch_size <= 30:
        raise ValueError("--batch-size must be between 1 and 30")

    source = parse_source_csv(args.csv)
    types, categories, factions, places = load_reference_data()
    type_counts, category_counts = build_distribution(source, types, categories)
    bounds = (
        min(r["lat"] for r in source), max(r["lat"] for r in source),
        min(r["lon"] for r in source), max(r["lon"] for r in source),
    )

    start_id, end_id = 261, args.total
    if args.limit:
        end_id = min(end_id, start_id + args.limit - 1)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    existing = read_existing(args.output)
    existing_names = {str(item.get("name", "")).casefold() for item in existing.values()}
    existing_names.update(str(row["name"]).casefold() for row in source)

    ca_bundle = os.getenv("GIGACHAT_CA_BUNDLE", "certs/gigachat_ca_bundle.crt")
    credentials = os.getenv("GIGACHAT_CREDENTIALS")
    if not credentials:
        raise RuntimeError("GIGACHAT_CREDENTIALS is not set in .env")
    if not Path(ca_bundle).is_file():
        raise RuntimeError(
            f"CA bundle not found: {ca_bundle}. Set GIGACHAT_CA_BUNDLE in .env to the actual bundle path."
        )

    print("Source records:", len(source))
    print("Type distribution:", dict(type_counts))
    print("Places:", len(places))
    print("Bounds:", bounds)
    print("Existing generated records:", len(existing))
    print(f"Generating IDs BZL-{start_id}..BZL-{end_id}; seed={args.seed}")

    client = GigaChat(
        credentials=credentials,
        base_url="https://api.giga.chat/v1",
        model=os.getenv("GIGACHAT_MODEL", "GigaChat-2"),
        ca_bundle_file=ca_bundle,
        verify_ssl_certs=True,
    )

    pending: list[dict[str, Any]] = []
    for number in range(start_id, end_id + 1):
        record_id = f"BZL-{number:03d}"
        if record_id in existing:
            continue
        meta = make_metadata(number, args.seed, source, type_counts,
                             category_counts, types, categories, factions, places, bounds)
        pending.append(meta)

    completed = 0
    with args.output.open("a", encoding="utf-8") as output:
        for offset in range(0, len(pending), args.batch_size):
            batch = pending[offset:offset + args.batch_size]
            generated = call_gigachat(client, batch, forbidden_names=existing_names)
            prepared = []
            for meta, text_data in zip(batch, generated):
                name = str(text_data["name"]).strip()
                if not name or name.casefold() in existing_names:
                    raise ValueError(f"Empty or duplicate generated name: {name!r}")
                danger = str(text_data["danger_level"]).strip()
                if danger not in {"1", "2", "3", "4", "5"}:
                    danger = "3"
                abilities = [str(x).strip() for x in text_data["abilities"] if str(x).strip()]
                item = {
                    **meta,
                    "name": name,
                    "name_orig": str(text_data["name_orig"]).strip(),
                    "description": str(text_data["description"]).strip(),
                    "danger_level": danger,
                    "first_appearance": str(text_data["first_appearance"]).strip(),
                    "abilities": abilities[:3],
                    "image_id": None,
                }
                prepared.append(item)
                existing_names.add(name.casefold())

            for item in prepared:
                output.write(json.dumps(item, ensure_ascii=False) + "\n")
            output.flush()
            completed += len(prepared)
            print(f"Saved {completed}/{len(pending)} this run; total in file: {len(existing) + completed}")

    print("Generation finished.")
    print("JSONL:", args.output)
    print("Generated this run:", completed)
    print("To resume after interruption, run the same command again.")


if __name__ == "__main__":
    main()
