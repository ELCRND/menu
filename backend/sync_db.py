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


def normalize_slot_options(ing: dict, context: str = "") -> list[dict]:
    """Приводит описание ингредиента к списку опций с гарантированным одним is_default = True."""
    raw_options = ing.get("options")
    if isinstance(raw_options, list):
        valid_options = [opt for opt in raw_options if not opt.get("is_ignored")]
    elif "name" in ing:
        valid_options = [{
            "name": ing["name"],
            "gross_weight": ing["gross_weight"],
            "net_weight": ing["net_weight"],
            "is_default": True,
        }]
    else:
        raise ValueError(f"Отсутствует массив 'options' или поле 'name' ({context})")

    if not valid_options:
        return []

    has_default = any(bool(opt.get("is_default")) for opt in valid_options)
    default_assigned = False
    for idx, opt in enumerate(valid_options):
        if (not has_default and idx == 0) or (opt.get("is_default") and not default_assigned):
            opt["is_default"] = True
            default_assigned = True
        else:
            opt["is_default"] = False

    return valid_options


def sync_database(recipes_pattern: str, nutrition_pattern: str):
    ttk_list = load_json_files(recipes_pattern)
    nutrition_list = load_json_files(nutrition_pattern)

    if not ttk_list:
        print("Синхронизация прервана: список рецептов в JSON пуст.")
        return

    # Группируем КБЖУ по ttk_code и по базовому номеру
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

    stats = {"added": 0, "updated": 0, "deleted": 0, "ignored": 0, "locked": []}
    matched_nutrition_recipes = 0
    unmatched_recipes = []

    try:
        seed_dictionaries(cur)

        # Словарь существующих рецептов в БД: {ttk_code: id}
        cur.execute("SELECT ttk_code, id FROM recipes;")
        existing_recipes = dict(cur.fetchall())
        seen_ttk_codes = set()

        for ttk in ttk_list:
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

            # 2. Синхронизируем варианты закладки (I, II, III)
            cur.execute("SELECT category, id FROM recipe_variants WHERE recipe_id = ?;", (recipe_id,))
            existing_variants = dict(cur.fetchall())
            seen_categories = set()
            variants_list = []

            for var in ttk.get("variants", []):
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
                else:
                    cur.execute(
                        """
                        INSERT INTO recipe_variants (recipe_id, category, output_weight)
                        VALUES (?, ?, ?);
                        """,
                        (recipe_id, cat, out_weight),
                    )
                    variant_id = cur.lastrowid

                variants_list.append((variant_id, out_weight))

                # 3. Синхронизируем слоты ингредиентов
                cur.execute(
                    "SELECT item_order, id FROM ingredient_slots WHERE variant_id = ?;",
                    (variant_id,),
                )
                existing_slots = dict(cur.fetchall())
                seen_slot_orders = set()

                for ing in var.get("ingredients", []):
                    if ing.get("is_ignored"):
                        continue

                    context = f"ТТК {ttk_code}, вариант {cat}, слот {ing.get('order')}"
                    options = normalize_slot_options(ing, context)
                    if not options:
                        continue

                    item_order = int(ing["order"])
                    seen_slot_orders.add(item_order)

                    slot_name = ing.get("slot_name")
                    is_intermediate = int(bool(ing.get("is_intermediate", False)))
                    is_accompaniment = int(bool(ing.get("is_accompaniment", False)))
                    exclude_req = int(bool(ing.get("exclude_from_requisition", False)))

                    if item_order in existing_slots:
                        slot_id = existing_slots[item_order]
                        cur.execute(
                            """
                            UPDATE ingredient_slots
                            SET slot_name = ?, is_intermediate = ?,
                                is_accompaniment = ?, exclude_from_requisition = ?
                            WHERE id = ?;
                            """,
                            (slot_name, is_intermediate, is_accompaniment, exclude_req, slot_id),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO ingredient_slots (
                                variant_id, item_order, slot_name,
                                is_intermediate, is_accompaniment, exclude_from_requisition
                            ) VALUES (?, ?, ?, ?, ?, ?);
                            """,
                            (variant_id, item_order, slot_name, is_intermediate, is_accompaniment, exclude_req),
                        )
                        slot_id = cur.lastrowid

                    # 4. Синхронизируем опции внутри слота
                    cur.execute(
                        "SELECT option_order, id FROM ingredient_options WHERE slot_id = ?;",
                        (slot_id,),
                    )
                    existing_options = dict(cur.fetchall())
                    seen_option_orders = set()

                    cur.execute("UPDATE ingredient_options SET is_default = 0 WHERE slot_id = ?;", (slot_id,))

                    for opt_idx, opt in enumerate(options, start=1):
                        opt_order = int(opt.get("order", opt_idx))
                        seen_option_orders.add(opt_order)

                        opt_name = opt["name"]
                        gross_w = float(opt["gross_weight"])
                        net_w = float(opt["net_weight"])
                        is_def = int(bool(opt.get("is_default", False)))

                        if opt_order in existing_options:
                            opt_id = existing_options[opt_order]
                            cur.execute(
                                """
                                UPDATE ingredient_options
                                SET name = ?, gross_weight = ?, net_weight = ?, is_default = ?
                                WHERE id = ?;
                                """,
                                (opt_name, gross_w, net_w, is_def, opt_id),
                            )
                        else:
                            cur.execute(
                                """
                                INSERT INTO ingredient_options (
                                    slot_id, option_order, name, gross_weight, net_weight, is_default
                                ) VALUES (?, ?, ?, ?, ?, ?);
                                """,
                                (slot_id, opt_order, opt_name, gross_w, net_w, is_def),
                            )

                    for old_opt_order, old_opt_id in existing_options.items():
                        if old_opt_order not in seen_option_orders:
                            try:
                                cur.execute("DELETE FROM ingredient_options WHERE id = ?;", (old_opt_id,))
                            except sqlite3.IntegrityError:
                                stats["locked"].append(
                                    f"ТТК {ttk_code} (вариант {cat}, слот {item_order}, опция {old_opt_order} выбрана в меню)"
                                )

                for old_order, old_slot_id in existing_slots.items():
                    if old_order not in seen_slot_orders:
                        try:
                            cur.execute("DELETE FROM ingredient_slots WHERE id = ?;", (old_slot_id,))
                        except sqlite3.IntegrityError:
                            stats["locked"].append(
                                f"ТТК {ttk_code} (вариант {cat}, слот {old_order} используется в меню)"
                            )

            for old_cat, old_var_id in existing_variants.items():
                if old_cat not in seen_categories:
                    try:
                        cur.execute("DELETE FROM recipe_variants WHERE id = ?;", (old_var_id,))
                    except sqlite3.IntegrityError:
                        stats["locked"].append(f"ТТК {ttk_code} (вариант {old_cat} используется в меню)")

            # 5. Перезаписываем КБЖУ для рецепта без дублирования на один вариант
            cur.execute("DELETE FROM nutrition WHERE recipe_id = ?;", (recipe_id,))
            candidates = nutrition_by_ttk.get(ttk_code) or nutrition_by_base.get(base_num, [])
            recipe_has_nutrition = False
            used_nut_ids = set()

            for variant_id, out_weight in variants_list:
                available = [c for c in candidates if id(c) not in used_nut_ids]
                if not available:
                    break

                weight_candidates = [c for c in available if float(c["output_weight"]) == out_weight]
                pool = weight_candidates or available

                if ttk_code in nutrition_by_ttk and len(pool) == 1:
                    nut = pool[0]
                else:
                    nut = find_best_nutrition(ttk["title"], pool)

                if nut:
                    used_nut_ids.add(id(nut))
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
                matched_nutrition_recipes += 1
            else:
                unmatched_recipes.append(f"{ttk_code} — {ttk['title']}")

        # 6. Удаляем рецепты, которых больше нет в JSON
        for old_code, old_id in existing_recipes.items():
            if old_code not in seen_ttk_codes:
                try:
                    cur.execute("DELETE FROM recipes WHERE id = ?;", (old_id,))
                    stats["deleted"] += 1
                except sqlite3.IntegrityError:
                    stats["locked"].append(f"ТТК {old_code} (используется в составленном меню)")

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


