import glob
import json
import re
import sqlite3

DB_PATH = "ttk.sqlite"
SCHEMA_PATH = "schema.sql"


def get_word_tokens(text: str) -> set:
    if not text:
        return set()
    text = re.sub(r"\(.*?\)", "", text)
    text = text.lower().replace("ё", "е")
    words = re.findall(r"[а-яa-z0-9]+", text)
    stop_words = {"с", "со", "и", "или", "либо", "на", "в", "из", "под", "для", "по", "без", "кроме"}
    tokens = set()
    for w in words:
        if w in stop_words:
            continue
        stem = w[:-2] if len(w) > 5 else (w[:-1] if len(w) > 3 else w)
        tokens.add(stem)
    return tokens


def seed_dictionaries(cur):
    cur.execute("SELECT COUNT(*) FROM meal_times;")
    if cur.fetchone()[0] == 0:
        meal_times = [
            ("Завтрак", 1),
            ("Второй завтрак", 2),
            ("Обед", 3),
            ("Полдник", 4),
            ("Ужин", 5),
            ("На ночь", 6),
        ]
        cur.executemany("INSERT INTO meal_times (name, sort_order) VALUES (?, ?);", meal_times)

    cur.execute("SELECT COUNT(*) FROM diets;")
    if cur.fetchone()[0] == 0:
        diets = [
            ("ОВД", "Основной вариант стандартной диеты", "I, II", 2200, 85.0, 75.0, 300.0),
            ("ЩД", "Щадящая диета", "II", 2100, 80.0, 70.0, 280.0),
            ("ВБД", "Высокобелковая диета", "I", 2400, 115.0, 85.0, 290.0),
            ("НБД", "Низкобелковая диета", "III", 2000, 45.0, 75.0, 290.0),
            ("НКД", "Низкокалорийная диета", "III", 1500, 75.0, 55.0, 170.0),
        ]
        cur.executemany(
            """
            INSERT INTO diets (
                code, name, default_category, target_calories,
                target_proteins, target_fats, target_carbs
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            diets,
        )


def load_json_files(paths_pattern: str) -> list:
    records = []
    files = sorted(glob.glob(paths_pattern))
    if not files:
        print(f"Внимание: не найдены файлы по маске {paths_pattern}")
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            items = []
            if isinstance(data, dict):
                items = data.get("ttk_list") or data.get("recipes") or data.get("nutrition") or []
            elif isinstance(data, list):
                items = data
            for item in items:
                item["_source_file"] = file_path
            records.extend(items)
    return records


def find_best_nutrition(ttk_title: str, candidates: list):
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    ttk_tokens = get_word_tokens(ttk_title)
    if not ttk_tokens:
        return None

    best_cand = None
    best_score = -1.0

    for cand in candidates:
        cand_tokens = cand["_tokens"]
        if not cand_tokens:
            continue
        intersection = len(ttk_tokens & cand_tokens)
        union = len(ttk_tokens | cand_tokens)
        score = intersection / union
        if score > best_score:
            best_score = score
            best_cand = cand

    return best_cand if best_score >= 0.25 else None


def prepare_options(ing: dict, context: str = "") -> list[dict]:
    """Извлекает и валидирует список альтернатив для слота строго из массива options."""
    if "options" not in ing or not isinstance(ing["options"], list):
        raise ValueError(f"Отсутствует или некорректен массив 'options' ({context})")

    options = [opt for opt in ing["options"] if not opt.get("is_ignored")]
    if not options:
        return []

    # Гарантируем, что ровно у одной опции стоит is_default = 1
    has_default = any(bool(opt.get("is_default")) for opt in options)
    default_set = False
    for idx, opt in enumerate(options):
        if (not has_default and idx == 0) or (opt.get("is_default") and not default_set):
            opt["is_default"] = 1
            default_set = True
        else:
            opt["is_default"] = 0

    return options


def import_all(recipes_pattern: str, nutrition_pattern: str, reset_recipes: bool = True):
    ttk_list = load_json_files(recipes_pattern)
    nutrition_list = load_json_files(nutrition_pattern)

    if not ttk_list:
        print("Импорт прерван: список рецептов пуст.")
        return

    # Группируем КБЖУ по ttk_code и дополнительно по базовому номеру рецепта
    nutrition_by_ttk = {}
    nutrition_by_base = {}
    for item in nutrition_list:
        if item.get("is_ignored"):
            continue
        raw_code = item.get("ttk_code") or item.get("recipe_number") or item.get("base_recipe_number")
        if raw_code is None:
            print(f"Предупреждение: пропущена запись КБЖУ без кода в {item.get('_source_file')}")
            continue

        code = str(raw_code).strip()
        full_name = f"{item.get('dish_name', '')} {item.get('variant_note') or ''}".strip()
        item["_tokens"] = get_word_tokens(full_name)

        nutrition_by_ttk.setdefault(code, []).append(item)
        base_part = code.split(".")[0]
        if base_part.isdigit():
            nutrition_by_base.setdefault(int(base_part), []).append(item)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        cur.executescript(f.read())

    total_recipes = 0
    matched_nutrition = 0
    unmatched_recipes = []

    try:
        if reset_recipes:
            cur.execute("DELETE FROM recipes;")
            cur.execute(
                """
                DELETE FROM sqlite_sequence 
                WHERE name IN ('recipes', 'recipe_variants', 'ingredient_slots', 'ingredient_options', 'nutrition');
                """
            )

        seed_dictionaries(cur)

        for ttk in ttk_list:
            if ttk.get("is_ignored"):
                continue

            base_num = ttk.get("base_recipe_number") or ttk.get("recipe_number")
            if base_num is None:
                raise ValueError(f"Отсутствует номер рецепта в файле {ttk.get('_source_file')}")
            base_num = int(base_num)
            ttk_code = str(ttk.get("ttk_code") or base_num).strip()

            cur.execute(
                """
                INSERT INTO recipes (
                    base_recipe_number, ttk_code, section, title,
                    technology, quality_requirements, footnotes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    base_num,
                    ttk_code,
                    ttk["section"],
                    ttk["title"],
                    ttk.get("technology"),
                    ttk.get("quality_requirements"),
                    ttk.get("footnotes"),
                ),
            )
            recipe_id = cur.lastrowid
            total_recipes += 1

            variants_list = []
            for var in ttk.get("variants", []):
                if var.get("is_ignored"):
                    continue

                out_weight = float(var["output_weight"])
                cur.execute(
                    """
                    INSERT INTO recipe_variants (recipe_id, category, output_weight)
                    VALUES (?, ?, ?);
                    """,
                    (recipe_id, var["category"], out_weight),
                )
                variant_id = cur.lastrowid
                variants_list.append((variant_id, out_weight))

                for ing in var.get("ingredients", []):
                    if ing.get("is_ignored"):
                        continue

                    options = prepare_options(ing)
                    if not options:
                        continue

                    cur.execute(
                        """
                        INSERT INTO ingredient_slots (
                            variant_id, item_order, slot_name,
                            is_intermediate, is_accompaniment, exclude_from_requisition
                        ) VALUES (?, ?, ?, ?, ?, ?);
                        """,
                        (
                            variant_id,
                            int(ing["order"]),
                            ing.get("slot_name"),
                            int(bool(ing.get("is_intermediate", False))),
                            int(bool(ing.get("is_accompaniment", False))),
                            int(bool(ing.get("exclude_from_requisition", False))),
                        ),
                    )
                    slot_id = cur.lastrowid

                    options_rows = [
                        (
                            slot_id,
                            int(opt.get("order", idx)),
                            opt["name"],
                            float(opt["gross_weight"]),
                            float(opt["net_weight"]),
                            opt["is_default"],
                        )
                        for idx, opt in enumerate(options, start=1)
                    ]
                    cur.executemany(
                        """
                        INSERT INTO ingredient_options (
                            slot_id, option_order, name, gross_weight, net_weight, is_default
                        ) VALUES (?, ?, ?, ?, ?, ?);
                        """,
                        options_rows,
                    )

            # Сначала ищем точное совпадение по ttk_code, иначе — по base_recipe_number через токены
            candidates = nutrition_by_ttk.get(ttk_code) or nutrition_by_base.get(base_num, [])
            recipe_has_nutrition = False

            for variant_id, out_weight in variants_list:
                weight_candidates = [c for c in candidates if float(c["output_weight"]) == out_weight]
                pool = weight_candidates or candidates

                if ttk_code in nutrition_by_ttk and len(pool) == 1:
                    nut = pool[0]
                else:
                    nut = find_best_nutrition(ttk["title"], pool)

                if nut:
                    cur.execute(
                        """
                        INSERT INTO nutrition (
                            recipe_id, variant_id, dish_name, variant_note, output_weight,
                            proteins_total, proteins_animal, fats_total, fats_vegetable,
                            saturated_fatty_acids, cholesterol, mono_disaccharides, starch,
                            carbs_total, dietary_fiber, na, k, ca, mg, p, fe,
                            vit_a, carotene, retinol_equiv, tocopherol_equiv,
                            vit_b1, vit_b2, vit_pp, niacin_equiv, vit_c, calories
                        ) VALUES (
                            ?, ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, ?, ?, ?, ?, ?,
                            ?, ?, ?, ?,
                            ?, ?, ?, ?, ?, ?
                        );
                        """,
                        (
                            recipe_id,
                            variant_id,
                            nut.get("dish_name"),
                            nut.get("variant_note"),
                            float(nut["output_weight"]),
                            nut.get("proteins_total"),
                            nut.get("proteins_animal"),
                            nut.get("fats_total"),
                            nut.get("fats_vegetable"),
                            nut.get("saturated_fatty_acids"),
                            nut.get("cholesterol"),
                            nut.get("mono_disaccharides"),
                            nut.get("starch"),
                            nut.get("carbs_total"),
                            nut.get("dietary_fiber"),
                            nut.get("na"),
                            nut.get("k"),
                            nut.get("ca"),
                            nut.get("mg"),
                            nut.get("p"),
                            nut.get("fe"),
                            nut.get("vit_a"),
                            nut.get("carotene"),
                            nut.get("retinol_equiv"),
                            nut.get("tocopherol_equiv"),
                            nut.get("vit_b1"),
                            nut.get("vit_b2"),
                            nut.get("vit_pp"),
                            nut.get("niacin_equiv"),
                            nut.get("vit_c"),
                            nut.get("calories"),
                        ),
                    )
                    recipe_has_nutrition = True

            if recipe_has_nutrition:
                matched_nutrition += 1
            else:
                unmatched_recipes.append(f"{ttk_code} — {ttk['title']}")

        conn.commit()
        print(f"Успешно импортировано ТТК: {total_recipes}")
        print(f"Успешно привязано КБЖУ: {matched_nutrition}")

        if unmatched_recipes:
            print(f"\nНе найдено КБЖУ для {len(unmatched_recipes)} ТТК:")
            for item in unmatched_recipes:
                print(f"  - {item}")

    except Exception as e:
        conn.rollback()
        print(f"Ошибка при импорте, транзакция отменена: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    import_all(
        recipes_pattern="./data/recipes/*.json",
        nutrition_pattern="./data/nutrition/*.json",
        reset_recipes=True,
    )
