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
                items = data.get("ttk_list") or data.get("recipes") or []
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


def sync_database(recipes_pattern: str, nutrition_pattern: str):
    ttk_list = load_json_files(recipes_pattern)
    nutrition_list = load_json_files(nutrition_pattern)

    if not ttk_list:
        print("Синхронизация прервана: список рецептов в JSON пуст.")
        return

    nutrition_by_recipe = {}
    for item in nutrition_list:
        r_num = int(item["recipe_number"])
        full_name = f"{item.get('dish_name', '')} {item.get('variant_note') or ''}".strip()
        item["_tokens"] = get_word_tokens(full_name)
        nutrition_by_recipe.setdefault(r_num, []).append(item)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        cur.executescript(f.read())

    stats = {"added": 0, "updated": 0, "deleted": 0, "locked": []}
    matched_nutrition = 0
    unmatched_recipes = []

    try:
        seed_dictionaries(cur)

        # Получаем словарь существующих рецептов в БД: {ttk_code: id}
        cur.execute("SELECT ttk_code, id FROM recipes;")
        existing_recipes = dict(cur.fetchall())
        seen_ttk_codes = set()

        for ttk in ttk_list:
            base_num = ttk.get("base_recipe_number") or ttk.get("recipe_number")
            if base_num is None:
                raise ValueError(f"Отсутствует номер рецепта в файле {ttk.get('_source_file')}")
            base_num = int(base_num)
            ttk_code = str(ttk.get("ttk_code") or base_num)
            seen_ttk_codes.add(ttk_code)

            # 1. Обновляем существующий рецепт или вставляем новый
            if ttk_code in existing_recipes:
                recipe_id = existing_recipes[ttk_code]
                cur.execute(
                    """
                    UPDATE recipes
                    SET base_recipe_number = ?, section = ?, title = ?,
                        technology = ?, quality_requirements = ?, footnotes = ?
                    WHERE id = ?;
                    """,
                    (
                        base_num,
                        ttk["section"],
                        ttk["title"],
                        ttk.get("technology"),
                        ttk.get("quality_requirements"),
                        ttk.get("footnotes"),
                        recipe_id,
                    ),
                )
                stats["updated"] += 1
            else:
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
                stats["added"] += 1

            # 2. Синхронизируем варианты (I, II, III), сохраняя их id, если категория уже была
            cur.execute("SELECT category, id FROM recipe_variants WHERE recipe_id = ?;", (recipe_id,))
            existing_variants = dict(cur.fetchall())
            seen_categories = set()

            variants_by_weight = {}
            first_variant_id = None

            for idx, var in enumerate(ttk.get("variants", [])):
                cat = var["category"]
                out_weight = float(var["output_weight"])
                seen_categories.add(cat)

                if cat in existing_variants:
                    variant_id = existing_variants[cat]
                    cur.execute(
                        "UPDATE recipe_variants SET output_weight = ? WHERE id = ?;",
                        (out_weight, variant_id),
                    )
                    # Очищаем старые ингредиенты этого варианта перед перезаписью
                    cur.execute("DELETE FROM ingredients WHERE variant_id = ?;", (variant_id,))
                else:
                    cur.execute(
                        """
                        INSERT INTO recipe_variants (recipe_id, category, output_weight)
                        VALUES (?, ?, ?);
                        """,
                        (recipe_id, cat, out_weight),
                    )
                    variant_id = cur.lastrowid

                if idx == 0:
                    first_variant_id = variant_id
                variants_by_weight[out_weight] = variant_id

                # 3. Записываем свежие ингредиенты
                ingredients_rows = [
                    (
                        variant_id,
                        int(ing["order"]),
                        ing["name"],
                        str(ing["gross_weight"]),
                        float(ing["net_weight"]),
                    )
                    for ing in var.get("ingredients", [])
                ]
                if ingredients_rows:
                    cur.executemany(
                        """
                        INSERT INTO ingredients (
                            variant_id, item_order, name, gross_weight, net_weight
                        ) VALUES (?, ?, ?, ?, ?);
                        """,
                        ingredients_rows,
                    )

            # Удаляем варианты, которые исчезли из JSON (если не заблокированы меню)
            for old_cat, old_var_id in existing_variants.items():
                if old_cat not in seen_categories:
                    try:
                        cur.execute("DELETE FROM recipe_variants WHERE id = ?;", (old_var_id,))
                    except sqlite3.IntegrityError:
                        stats["locked"].append(f"{ttk_code} (вариант {old_cat} используется в меню)")

            # 4. Полностью перезаписываем КБЖУ для рецепта
            cur.execute("DELETE FROM nutrition WHERE recipe_id = ?;", (recipe_id,))
            candidates = nutrition_by_recipe.get(base_num, [])
            nut = find_best_nutrition(ttk["title"], candidates)

            if nut:
                target_weight = float(nut["output_weight"])
                linked_variant_id = variants_by_weight.get(target_weight, first_variant_id)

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
                        linked_variant_id,
                        nut.get("dish_name"),
                        nut.get("variant_note"),
                        target_weight,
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
                matched_nutrition += 1
            else:
                unmatched_recipes.append(f"{ttk_code} — {ttk['title']}")

        # 5. Удаляем рецепты, которые были удалены из JSON-файлов
        for old_code, old_id in existing_recipes.items():
            if old_code not in seen_ttk_codes:
                try:
                    cur.execute("DELETE FROM recipes WHERE id = ?;", (old_id,))
                    stats["deleted"] += 1
                except sqlite3.IntegrityError:
                    stats["locked"].append(f"{old_code} (используется в составленном меню)")

        conn.commit()
        print("=== Синхронизация завершена ===")
        print(f"Добавлено новых ТТК: {stats['added']}")
        print(f"Обновлено существующих ТТК: {stats['updated']}")
        print(f"Удалено устаревших ТТК: {stats['deleted']}")
        print(f"Привязано КБЖУ: {matched_nutrition}")

        if stats["locked"]:
            print("\nНе удалось удалить (используются в меню):")
            for item in stats["locked"]:
                print(f"  - {item}")

        if unmatched_recipes:
            print(f"\nНе найдено КБЖУ для {len(unmatched_recipes)} ТТК:")
            for item in unmatched_recipes:
                print(f"  - {item}")

    except Exception as e:
        conn.rollback()
        print(f"Ошибка при синхронизации, все изменения отменены: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sync_database(
        recipes_pattern="./data/recipes/*.json",
        nutrition_pattern="./data/nutrition/*.json",
    )
