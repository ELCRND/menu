PRAGMA foreign_keys = ON;

-- 1. Справочник диет и приемов пищи
CREATE TABLE IF NOT EXISTS diets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    default_category TEXT,
    target_calories INTEGER,
    target_proteins REAL,
    target_fats REAL,
    target_carbs REAL
);

CREATE TABLE IF NOT EXISTS meal_times (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- 2. Справочник ТТК
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    base_recipe_number INTEGER NOT NULL,
    ttk_code TEXT UNIQUE NOT NULL,
    section TEXT NOT NULL,
    title TEXT NOT NULL,
    technology TEXT,
    quality_requirements TEXT,
    footnotes TEXT,
    is_checked INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_recipes_base_num ON recipes(base_recipe_number);
CREATE INDEX IF NOT EXISTS idx_recipes_title ON recipes(LOWER(title));

-- 3. Варианты закладки (колонки I, II, III)
CREATE TABLE IF NOT EXISTS recipe_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    output_weight REAL NOT NULL,
    UNIQUE(recipe_id, category)
);

-- 4. Позиции (слоты) закладки внутри рецепта
CREATE TABLE IF NOT EXISTS ingredient_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    variant_id INTEGER NOT NULL REFERENCES recipe_variants(id) ON DELETE CASCADE,
    item_order INTEGER NOT NULL,
    slot_name TEXT,
    is_intermediate INTEGER NOT NULL DEFAULT 0,
    is_accompaniment INTEGER NOT NULL DEFAULT 0,
    exclude_from_requisition INTEGER NOT NULL DEFAULT 0
);

-- 5. Конкретные продукты (альтернативы) для каждого слота
CREATE TABLE IF NOT EXISTS ingredient_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id INTEGER NOT NULL REFERENCES ingredient_slots(id) ON DELETE CASCADE,
    option_order INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL,
    gross_weight REAL NOT NULL,
    net_weight REAL NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_one_default_option_per_slot 
ON ingredient_options(slot_id) WHERE is_default = 1;

-- 6. Таблица КБЖУ
CREATE TABLE IF NOT EXISTS nutrition (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    variant_id INTEGER REFERENCES recipe_variants(id) ON DELETE CASCADE,
    dish_name TEXT,
    variant_note TEXT,
    output_weight REAL NOT NULL,
    proteins_total REAL,
    proteins_animal REAL,
    fats_total REAL,
    fats_vegetable REAL,
    saturated_fatty_acids REAL,
    cholesterol REAL,
    mono_disaccharides REAL,
    starch REAL,
    carbs_total REAL,
    dietary_fiber REAL,
    na REAL,
    k REAL,
    ca REAL,
    mg REAL,
    p REAL,
    fe REAL,
    vit_a REAL,
    carotene REAL,
    retinol_equiv REAL,
    tocopherol_equiv REAL,
    vit_b1 REAL,
    vit_b2 REAL,
    vit_pp REAL,
    niacin_equiv REAL,
    vit_c REAL,
    calories REAL,
    UNIQUE(recipe_id, variant_id)
);

-- 7. Шаблоны цикличного меню
CREATE TABLE IF NOT EXISTS menu_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    days_count INTEGER NOT NULL DEFAULT 7,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS menu_template_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL REFERENCES menu_templates(id) ON DELETE CASCADE,
    day_number INTEGER NOT NULL,
    diet_id INTEGER NOT NULL REFERENCES diets(id) ON DELETE CASCADE,
    meal_time_id INTEGER NOT NULL REFERENCES meal_times(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE RESTRICT,
    variant_id INTEGER NOT NULL REFERENCES recipe_variants(id) ON DELETE RESTRICT,
    portion_multiplier REAL NOT NULL DEFAULT 1.0,
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- 8. Ежедневное меню и контингент (количество питающихся)
CREATE TABLE IF NOT EXISTS daily_menus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    menu_date TEXT NOT NULL,
    template_id INTEGER REFERENCES menu_templates(id) ON DELETE SET NULL,
    day_number INTEGER,
    status TEXT NOT NULL DEFAULT 'draft',
    UNIQUE(menu_date)
);

CREATE TABLE IF NOT EXISTS daily_headcount (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_menu_id INTEGER NOT NULL REFERENCES daily_menus(id) ON DELETE CASCADE,
    diet_id INTEGER NOT NULL REFERENCES diets(id) ON DELETE CASCADE,
    people_count INTEGER NOT NULL DEFAULT 0,
    is_pureed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS daily_menu_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_menu_id INTEGER NOT NULL REFERENCES daily_menus(id) ON DELETE CASCADE,
    diet_id INTEGER NOT NULL REFERENCES diets(id) ON DELETE CASCADE,
    meal_time_id INTEGER NOT NULL REFERENCES meal_times(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE RESTRICT,
    variant_id INTEGER NOT NULL REFERENCES recipe_variants(id) ON DELETE RESTRICT,
    portion_multiplier REAL NOT NULL DEFAULT 1.0
);

-- 9. Выбор конкретных альтернатив в ежедневном меню
CREATE TABLE IF NOT EXISTS daily_menu_item_choices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    daily_menu_item_id INTEGER NOT NULL REFERENCES daily_menu_items(id) ON DELETE CASCADE,
    slot_id INTEGER NOT NULL REFERENCES ingredient_slots(id) ON DELETE CASCADE,
    chosen_option_id INTEGER NOT NULL REFERENCES ingredient_options(id) ON DELETE RESTRICT,
    UNIQUE(daily_menu_item_id, slot_id)
);

-- 10. Избранные рецепты
CREATE TABLE IF NOT EXISTS favorites (
    recipe_id INTEGER PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
