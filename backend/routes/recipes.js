import { Router } from "express";
import db from "../db.js";

const router = Router();

router.get("/", (req, res) => {
  try {
    const { from, to } = req.query;
    const conditions = [];
    const params = [];

    if (from !== undefined && from !== "") {
      conditions.push("r.base_recipe_number >= ?");
      params.push(Number(from));
    }
    if (to !== undefined && to !== "") {
      conditions.push("r.base_recipe_number <= ?");
      params.push(Number(to));
    }

    const whereClause = conditions.length
      ? `WHERE ${conditions.join(" AND ")}`
      : "";

    // 1. Получаем сами рецепты + избранное
    const recipes = db
      .query(
        `
      SELECT 
        r.*,
        CASE WHEN f.recipe_id IS NOT NULL THEN 1 ELSE 0 END AS is_favorite
      FROM recipes r
      LEFT JOIN favorites f ON f.recipe_id = r.id
      ${whereClause}
      ORDER BY 
        r.base_recipe_number ASC,
        CASE WHEN INSTR(r.ttk_code, '.') > 0 THEN 1 ELSE 0 END ASC,
        CAST(SUBSTR(r.ttk_code, INSTR(r.ttk_code, '.') + 1) AS INTEGER) ASC
    `,
      )
      .all(...params);

    if (recipes.length === 0) return res.json([]);

    // Фильтр по нужным рецептам (если переданы from/to, не тянем всю базу)
    const recipeIds = recipes.map((r) => r.id);
    const placeholders = recipeIds.map(() => "?").join(",");

    // 2. Получаем все связанные сущности плоскими запросами
    const variants = db
      .query(
        `
      SELECT * FROM recipe_variants 
      WHERE recipe_id IN (${placeholders}) 
      ORDER BY id ASC
    `,
      )
      .all(...recipeIds);

    const nutritionList = db
      .query(
        `
      SELECT n.* FROM nutrition n
      LEFT JOIN recipe_variants nv ON n.variant_id = nv.id
      WHERE n.recipe_id IN (${placeholders})
      ORDER BY nv.id ASC, n.id ASC
    `,
      )
      .all(...recipeIds);

    const variantIds = variants.map((v) => v.id);
    let slots = [];
    let options = [];

    if (variantIds.length > 0) {
      const vPlaceholders = variantIds.map(() => "?").join(",");
      slots = db
        .query(
          `
        SELECT * FROM ingredient_slots 
        WHERE variant_id IN (${vPlaceholders}) 
        ORDER BY item_order ASC
      `,
        )
        .all(...variantIds);

      const slotIds = slots.map((s) => s.id);
      if (slotIds.length > 0) {
        const sPlaceholders = slotIds.map(() => "?").join(",");
        options = db
          .query(
            `
          SELECT * FROM ingredient_options 
          WHERE slot_id IN (${sPlaceholders}) 
          ORDER BY option_order ASC
        `,
          )
          .all(...slotIds);
      }
    }

    // 3. Собираем дерево за O(N) с помощью Map
    const optionsBySlot = new Map();
    const defaultOptBySlot = new Map();

    for (const opt of options) {
      const formattedOpt = {
        ...opt,
        order: opt.option_order,
        is_default: Boolean(opt.is_default),
      };
      if (!optionsBySlot.has(opt.slot_id)) optionsBySlot.set(opt.slot_id, []);
      optionsBySlot.get(opt.slot_id).push(formattedOpt);
      if (opt.is_default === 1) defaultOptBySlot.set(opt.slot_id, opt);
    }

    const slotsByVariant = new Map();
    for (const s of slots) {
      const defOpt = defaultOptBySlot.get(s.id);
      const formattedSlot = {
        id: s.id,
        variant_id: s.variant_id,
        order: s.item_order,
        slot_name: s.slot_name,
        name: defOpt?.name ?? s.slot_name ?? "",
        gross_weight: defOpt?.gross_weight ?? 0,
        net_weight: defOpt?.net_weight ?? 0,
        default_option_id: defOpt?.id ?? null,
        is_intermediate: Boolean(s.is_intermediate),
        is_accompaniment: Boolean(s.is_accompaniment),
        exclude_from_requisition: Boolean(s.exclude_from_requisition),
        options: optionsBySlot.get(s.id) || [],
      };
      if (!slotsByVariant.has(s.variant_id))
        slotsByVariant.set(s.variant_id, []);
      slotsByVariant.get(s.variant_id).push(formattedSlot);
    }

    const variantsByRecipe = new Map();
    for (const v of variants) {
      const formattedVariant = {
        ...v,
        ingredients: slotsByVariant.get(v.id) || [],
      };
      if (!variantsByRecipe.has(v.recipe_id))
        variantsByRecipe.set(v.recipe_id, []);
      variantsByRecipe.get(v.recipe_id).push(formattedVariant);
    }

    const nutritionByRecipe = new Map();
    for (const n of nutritionList) {
      if (!nutritionByRecipe.has(n.recipe_id))
        nutritionByRecipe.set(n.recipe_id, []);
      nutritionByRecipe.get(n.recipe_id).push(n);
    }

    // 4. Финальная сборка
    const result = recipes.map((r) => ({
      ...r,
      is_favorite: Boolean(r.is_favorite),
      is_checked: Boolean(r.is_checked),
      variants: variantsByRecipe.get(r.id) || [],
      nutrition: nutritionByRecipe.get(r.id) || [],
    }));

    res.json(result);
  } catch (err) {
    console.error("Ошибка при получении списка ТТК:", err);
    res.status(500).json({ error: "Ошибка сервера при загрузке рецептов" });
  }
});

// Переключить избранное -> POST /api/recipes/favorites/:id
router.post("/favorites/:id", (req, res) => {
  const recipeId = Number(req.params.id);

  if (!Number.isInteger(recipeId)) {
    return res.status(400).json({ error: "Некорректный ID рецепта" });
  }

  try {
    const info = db.run("DELETE FROM favorites WHERE recipe_id = ?", [
      recipeId,
    ]);

    if (info.changes > 0) {
      return res.json({ is_favorite: false });
    }

    db.run("INSERT INTO favorites (recipe_id) VALUES (?)", [recipeId]);
    res.json({ is_favorite: true });
  } catch (err) {
    console.error("Ошибка при обновлении избранного:", err);
    res.status(500).json({ error: "Ошибка сервера при работе с избранным" });
  }
});

// Подтвердить проверку рецепта -> PATCH /api/recipes/:id/verify
router.patch("/:id/verify", (req, res) => {
  const recipeId = Number(req.params.id);

  if (!Number.isInteger(recipeId)) {
    return res.status(400).json({ error: "Некорректный ID рецепта" });
  }

  try {
    const existing = db
      .query("SELECT id FROM recipes WHERE id = ?")
      .get(recipeId);
    if (!existing) {
      return res.status(404).json({ error: "Рецепт не найден" });
    }

    db.run("UPDATE recipes SET is_checked = 1 WHERE id = ?", [recipeId]);

    res.json({ id: recipeId, is_checked: true });
  } catch (err) {
    console.error("Ошибка при подтверждении рецепта:", err);
    res.status(500).json({ error: "Ошибка сервера при обновлении статуса" });
  }
});

export default router;
