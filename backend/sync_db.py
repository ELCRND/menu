import glob
import json
import sqlite3

DB_PATH = "ttk.sqlite"
SCHEMA_PATH = "schema.sql"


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


def sync_database(recipes_pattern: str, nutrition_pattern: str):
    ttk_list = load_json_files(recipes_pattern)
    nutrition_list = load_json_files(nutrition_pattern)

    if not ttk_list:
        print("Синхронизация прервана: список рецептов в JSON пуст.")
        return

    # Группируем КБЖУ по ttk_code, пропуская записи с is_ignored
    nutrition_by_ttk = {}
    for item in nutrition_list:
        if item.get("is_ignored"):
            continue
        raw_code = item.get("ttk_code") or item.get("recipe_number")
        if raw_code is None:
            print(f"Предупреждение: пропущена запись КБЖУ без ttk_code в {item.get('_source_file')}")
            continue
        code = str(raw_code).strip()
        nutrition_by_ttk.setdefault(code, []).append(item)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        cur.executescript(f.read())

    stats = {"added": 0, "updated": 0, "deleted": 0, "ignored": 0, "locked": []}
    matched_nutrition_recipes = 0
    unmatched_recipes = []

    try:
        seed_dictionaries(cur)

        # Получаем словарь существующих рецептов в БД: {ttk_code: id}
        cur.execute("SELECT ttk_code, id FROM recipes;")
        existing_recipes = dict(cur.fetchall())
        seen_ttk_codes = set()

        for ttk in ttk_list:
            # Если стоит флаг is_ignored, не добавляем в seen_ttk_codes.
            # Если рецепт уже был в БД, он удалится на шаге 5.
            if ttk.get("is_ignored"):
                stats["ignored"] += 1
                continue

            base_num = ttk.get("base_recipe_number") or ttk.get("recipe_number")
            if base_num is None:
                raise ValueError(f"Отсутствует номер рецепта в файле {ttk.get('_source_file')}")
            base_num = int(base_num)
            ttk_code = str(ttk.get("ttk_code") or base_num).strip()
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
                if var.get("is_ignored"):
                    continue

                cat = var["category"]
                out_weight = float(var["output_weight"])
                seen_categories.add(cat)

                if cat in existing_variants:
                    variant_id = existing_variants[cat]
                    cur.execute(
                        "UPDATE recipe_variants SET output_weight = ? WHERE id = ?;",
                        (out_weight, variant_id),
                    )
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

                if first_variant_id is None:
                    first_variant_id = variant_id
                variants_by_weight[out_weight] = variant_id

                # 3. Записываем свежие ингредиенты с учетом флага is_intermediate
                ingredients_rows = [
                    (
                        variant_id,
                        int(ing["order"]),
                        ing["name"],
                        float(ing["gross_weight"]),
                        float(ing["net_weight"]),
                        int(bool(ing.get("is_intermediate", False))),
                        int(bool(ing.get("is_accompaniment", False))),
                        int(bool(ing.get("exclude_from_requisition", False))),
                    )
                    for ing in var.get("ingredients", [])
                    if not ing.get("is_ignored")
                ]
                if ingredients_rows:
                    cur.executemany(
                        """
                        INSERT INTO ingredients (
                            variant_id, item_order, name, gross_weight, net_weight, is_intermediate, is_accompaniment, exclude_from_requisition
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        ingredients_rows,
                    )

            # Удаляем варианты, которые исчезли из JSON или получили is_ignored
            for old_cat, old_var_id in existing_variants.items():
                if old_cat not in seen_categories:
                    try:
                        cur.execute("DELETE FROM recipe_variants WHERE id = ?;", (old_var_id,))
                    except sqlite3.IntegrityError:
                        stats["locked"].append(f"{ttk_code} (вариант {old_cat} используется в меню)")

            # 4. Полностью перезаписываем КБЖУ для рецепта по ttk_code
            cur.execute("DELETE FROM nutrition WHERE recipe_id = ?;", (recipe_id,))
            nut_records = nutrition_by_ttk.get(ttk_code, [])

            if nut_records:
                for nut in nut_records:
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
                matched_nutrition_recipes += 1
            else:
                unmatched_recipes.append(f"{ttk_code} — {ttk['title']}")

                # 5. Удаляем рецепты, которые были удалены из JSON-файлов или помечены is_ignored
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
        print(f"Удалено устаревших/игнорируемых ТТК: {stats['deleted']}")
        print(f"Пропущено по флагу is_ignored: {stats['ignored']}")
        print(f"Привязано КБЖУ (для ТТК): {matched_nutrition_recipes}")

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
