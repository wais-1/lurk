#!/usr/bin/env python3
"""Быстрая генерация: GigaChat создаёт словарь (один раз, кешируется),
записи собираются из него локально с фиксированным seed."""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from generate_data import (SEED_DEFAULT, build_distribution, load_reference_data,
                           make_metadata, parse_source_csv)
from gigaChat_client import ask_lines, create_client

LEXICON = Path("data/lexicon.json")
OUTPUT = Path("data/records_generated.jsonl")
INTRO = "Мир славянского фэнтези. Без реальных людей и известных персонажей. "


def save(lex):
    LEXICON.parent.mkdir(parents=True, exist_ok=True)
    LEXICON.write_text(json.dumps(lex, ensure_ascii=False, indent=1), encoding="utf-8")


def collect(client, lex, key, prompt, need, pairs=False):
    """Добирает список lex[key] до need уникальных строк и сразу сохраняет."""
    items = lex.get(key, [])
    seen = {json.dumps(x, ensure_ascii=False).casefold() for x in items}
    for _ in range(6):
        if len(items) >= need:
            break
        for line in ask_lines(client, INTRO + prompt):
            if pairs:
                parts = [p.strip(" .") for p in line.split("|")]
                if len(parts) != 2 or not all(parts):
                    continue
                value = parts
            else:
                if len(line) < 5 or len(line) > 200 or line.endswith(":"):
                    continue
                value = line
            mark = json.dumps(value, ensure_ascii=False).casefold()
            if mark not in seen:
                seen.add(mark)
                items.append(value)
        lex[key] = items
        save(lex)
        print(f"{key}: {len(items)}/{need}")
    if len(items) < need // 2:
        raise RuntimeError(f"Слишком мало вариантов для {key!r}: {len(items)}. Запустите ещё раз.")


SAFE_HINTS = {
    "Ведьма": "лесная чародейка и знахарка из славянских сказок",
    "Колдун": "древний чародей и волхв из славянских сказок",
    "Оборотень": "лесной перевёртыш и зверь-оборотень из славянских сказок",
    "Охотник на ведьм": "следопыт и страж порядка из славянских сказок",
}

def collect_nouns(client, lex, group):
    """Названия по одной категории за запрос с обходом цензуры и сбоев формата."""
    for t, c in group:
        items = lex.setdefault(f"noun:{c}", [])
        for attempt in range(4):
            if len(items) >= 15:
                break
            topic = SAFE_HINTS[c] if (attempt >= 1 and c in SAFE_HINTS) else f"{c} (тип: {t})"
            prompt = (
                f"Придумай 18 разных названий или имён для персонажа/существа категории «{topic}» "
                f"из одного-двух слов в именительном падеже. Каждое с новой строки строго "
                f"в формате: по-русски|по-английски. Без нумерации и заголовков."
            )
            raw = ask_lines(client, INTRO + prompt)
            added = 0
            for line in raw:
                parts = [p.strip(" .") for p in line.split("|") if p.strip(" .")]
                if len(parts) >= 2:
                    pair = [parts[-2], parts[-1]]
                    if pair not in items:
                        items.append(pair)
                        added += 1
            if added == 0:
                print(f"[{c}] пустой разбор (попытка {attempt + 1}), ответ модели: {raw[:2]}")
            save(lex)
        print(f"{c}: {len(items)}")

    empty = [c for _, c in group if len(lex.get(f"noun:{c}", [])) < 5]
    if empty:
        raise RuntimeError(f"Нет названий для {empty}. Запустите ещё раз.")


def build_lexicon(type_counts, category_counts):
    lex = json.loads(LEXICON.read_text(encoding="utf-8")) if LEXICON.exists() else {}
    client = create_client()

    collect(client, lex, "epithets",
            "Напиши 60 разных эпитетов в родительном падеже или с предлогом, которые "
            "ставятся после названия (примеры: туманных болот; из Чёрного омута; "
            "семи ветров). Каждый с новой строки в формате: по-русски|по-английски "
            "(английский начинается с of или from). Без нумерации.", 300, pairs=True)

    collect(client, lex, "chronicles",
            "Придумай 40 названий летописей и книг сказаний. Только названия, "
            "каждое с новой строки, без годов и нумерации.", 30)

    for type_name in type_counts:
        collect(client, lex, f"desc_a:{type_name}",
                f"Напиши 30 разных предложений о происхождении объекта типа «{type_name}». "
                "Не называй объект и не используй слова он, она, оно, этот: начинай с "
                "«По преданиям», «Старики говорят» и т.п. Каждое с новой строки.", 30)
        collect(client, lex, f"desc_b:{type_name}",
                f"Напиши 30 разных предложений о том, чем опасен или полезен объект типа «{type_name}» "
                "для местных жителей. Не называй объект и не используй слова он, она, оно. "
                "Каждое с новой строки.", 30)
        collect(client, lex, f"abil:{type_name}",
                f"Напиши 40 коротких (2–4 слова) способностей или свойств для типа «{type_name}». "
                "Каждое с новой строки.", 30)

    pairs_list = [(t, c) for t in type_counts for c in category_counts[t]]
    for start in range(0, len(pairs_list), 5):
        collect_nouns(client, lex, pairs_list[start:start + 5])
    return lex


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=Path("lurk.csv"))
    parser.add_argument("--total", type=int, default=50_000)
    parser.add_argument("--seed", type=int, default=SEED_DEFAULT)
    args = parser.parse_args()
    started = time.time()

    source = parse_source_csv(args.csv)
    types, categories, factions, places = load_reference_data()
    type_counts, category_counts = build_distribution(source, types, categories)
    if len(places) != 26:
        print(f"ВНИМАНИЕ: по заданию нужно 26 НП, в таблице place их {len(places)}")
    bounds = (min(r["lat"] for r in source), max(r["lat"] for r in source),
              min(r["lon"] for r in source), max(r["lon"] for r in source))

    lex = build_lexicon(type_counts, category_counts)
    print(f"Словарь готов за {time.time() - started:.0f} с, собираю записи")

    used = {r["name"].casefold() for r in source}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as out:
        for number in range(len(source) + 1, args.total + 1):
            meta = make_metadata(number, args.seed, source, type_counts, category_counts,
                                 types, categories, factions, places, bounds)
            rng = random.Random(f"{args.seed}:{number}")
            t, c = meta["type_name"], meta["category_name"]

            for attempt in range(200):
                ru, en = rng.choice(lex[f"noun:{c}"])
                ep_ru, ep_en = rng.choice(lex["epithets"])
                name, name_orig = f"{ru} {ep_ru}", f"{en} {ep_en}"
                if attempt > 50:  # запас, если пары в категории почти кончились
                    extra_ru, extra_en = rng.choice(lex["epithets"])
                    name, name_orig = f"{name} {extra_ru}", f"{name_orig} {extra_en}"
                if name.casefold() not in used:
                    break
            else:
                raise RuntimeError("Не хватает уникальных названий, увеличьте словарь")
            used.add(name.casefold())

            abilities = lex[f"abil:{t}"]
            item = {
                **meta,
                "name": name,
                "name_orig": name_orig,
                "description": " ".join((
                    rng.choice(lex[f"desc_a:{t}"]), rng.choice(lex[f"desc_b:{t}"]),
                    f"Молва связывает это с местом: {meta['place_name']}.")),
                "danger_level": str(rng.randint(1, 5)),
                "first_appearance": f"{rng.choice(lex['chronicles'])}, {rng.randint(900, 1700)} г.",
                "abilities": rng.sample(abilities, rng.randint(1, 3)),
                "image_id": None,
            }
            out.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"Готово: {args.total - len(source)} новых записей в {OUTPUT} "
          f"за {time.time() - started:.0f} с")


if __name__ == "__main__":
    main()
