import glob
import json
import os
import shutil

RECIPES_PATTERN = "./data/recipes/*.json"
BACKUP_DIR = "./data/recipes_backup"


def convert_ingredient(ing: dict) -> dict:
    """Преобразует плоский ингредиент в слот с массивом options."""
    # Если уже в новом формате — возвращаем как есть
    if "options" in ing and isinstance(ing["options"], list):
        return ing

    slot = {
        "order": int(ing["order"]),
    }

    # Сохраняем необязательные флаги слота, если они присутствуют
    optional_slot_keys = (
        "slot_name",
        "is_intermediate",
        "is_accompaniment",
        "exclude_from_requisition",
        "is_ignored",
    )
    for key in optional_slot_keys:
        if key in ing:
            slot[key] = ing[key]

    slot["options"] = [
        {
            "order": 1,
            "name": ing["name"],
            "gross_weight": ing["gross_weight"],
            "net_weight": ing["net_weight"],
            "is_default": True,
        }
    ]

    return slot


def migrate_files(pattern: str = RECIPES_PATTERN, backup_dir: str = BACKUP_DIR):
    files = sorted(glob.glob(pattern))
    if not files:
        print(f"Файлы по маске {pattern} не найдены.")
        return

    os.makedirs(backup_dir, exist_ok=True)

    converted_ingredients_count = 0
    processed_files_count = 0

    for file_path in files:
        # 1. Делаем резервную копию
        backup_path = os.path.join(backup_dir, os.path.basename(file_path))
        shutil.copy2(file_path, backup_path)

        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Определяем, где лежит массив рецептов
        if isinstance(data, list):
            recipes = data
        elif isinstance(data, dict):
            recipes = data.get("ttk_list") or data.get("recipes") or []
        else:
            print(f"Пропущен файл неизвестной структуры: {file_path}")
            continue

        file_changed = False

        for ttk in recipes:
            for variant in ttk.get("variants", []):
                old_ingredients = variant.get("ingredients", [])
                new_ingredients = []

                for ing in old_ingredients:
                    if "options" not in ing:
                        converted_ingredients_count += 1
                        file_changed = True
                    new_ingredients.append(convert_ingredient(ing))

                variant["ingredients"] = new_ingredients

        # 2. Перезаписываем файл с сохранением кириллицы и читаемыми отступами
        if file_changed:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            processed_files_count += 1
            print(f"Обновлен: {file_path}")
        else:
            print(f"Без изменений (уже в новом формате): {file_path}")

    print("\n=== Миграция завершена ===")
    print(f"Резервные копии сохранены в: {backup_dir}")
    print(f"Обновлено файлов: {processed_files_count} из {len(files)}")
    print(f"Конвертировано ингредиентов: {converted_ingredients_count}")


if __name__ == "__main__":
    migrate_files()
