import { Router } from "express";
import db from "../db.js";

const router = Router();

// Получить все рецепты -> GET /api/recipes
router.get("/", (req, res) => {
  try {
    const { from, to } = req.query;
    const conditions = [];
    const params = [];

    // Фильтруем по базовому номеру рецепта (или замените на r.id, если нужен диапазон ID)
    if (from !== undefined && from !== "") {
      conditions.push("r.base_recipe_number >= ?");
      params.push(Number(from));
    }

    if (to !== undefined && to !== "") {
      conditions.push("r.base_recipe_number <= ?");
      params.push(Number(to));
    }

    const whereClause =
      conditions.length > 0 ? `WHERE ${conditions.join(" AND ")}` : "";

    const query = `
      SELECT 
        r.*,
        CASE WHEN f.recipe_id IS NOT NULL THEN 1 ELSE 0 END AS is_favorite,
        COALESCE(
          (
            SELECT json_group_array(
              json_object(
                'id', v.id,
                'recipe_id', v.recipe_id,
                'category', v.category,
                'output_weight', v.output_weight,
                'ingredients', COALESCE(
                  (
                    SELECT json_group_array(
                      json_object(
                        'id', i.id,
                        'variant_id', i.variant_id,
                        'order', i.item_order,
                        'name', i.name,
                        'gross_weight', i.gross_weight,
                        'net_weight', i.net_weight,
                        'is_intermediate', i.is_intermediate,
                        'is_accompaniment', i.is_accompaniment,
                        'exclude_from_requisition', i.exclude_from_requisition
                      )
                    )
                    FROM (SELECT * FROM ingredients WHERE variant_id = v.id ORDER BY item_order) i
                  ),
                  json('[]')
                )
              )
            )
            FROM (SELECT * FROM recipe_variants WHERE recipe_id = r.id ORDER BY id) v
          ),
          json('[]')
        ) AS variants,
        COALESCE(
          (
            SELECT json_group_array(
              json_object(
                'id', n.id,
                'variant_id', n.variant_id,
                'output_weight', n.output_weight,
                'proteins_total', n.proteins_total,
                'fats_total', n.fats_total,
                'carbs_total', n.carbs_total,
                'calories', n.calories
              )
            )
            FROM nutrition n
            LEFT JOIN recipe_variants nv ON n.variant_id = nv.id
            WHERE n.recipe_id = r.id
          ),
          json('[]')
        ) AS nutrition
      FROM recipes r
      LEFT JOIN favorites f ON f.recipe_id = r.id
      ${whereClause}
      ORDER BY 
        r.base_recipe_number ASC,
        CASE WHEN INSTR(r.ttk_code, '.') > 0 THEN 1 ELSE 0 END ASC,
        CAST(SUBSTR(r.ttk_code, INSTR(r.ttk_code, '.') + 1) AS INTEGER) ASC;
    `;

    // Передаём массив параметров в .all()
    const rawRows = db.query(query).all(...params);

    const rows = rawRows.map((row) => {
      const parsedVariants = JSON.parse(row.variants).map((variant) => ({
        ...variant,
        ingredients:
          typeof variant.ingredients === "string"
            ? JSON.parse(variant.ingredients)
            : variant.ingredients || [],
      }));

      return {
        ...row,
        is_favorite: Boolean(row.is_favorite),
        is_checked: Boolean(row.is_checked),
        variants: parsedVariants,
        nutrition: JSON.parse(row.nutrition),
      };
    });

    res.json(rows);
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
    // Проверяем, существует ли рецепт с таким ID
    const existing = db
      .query("SELECT id FROM recipes WHERE id = ?")
      .get(recipeId);
    if (!existing) {
      return res.status(404).json({ error: "Рецепт не найден" });
    }

    // Обновляем статус проверки в БД
    db.run("UPDATE recipes SET is_checked = 1 WHERE id = ?", [recipeId]);

    res.json({ id: recipeId, is_checked: true });
  } catch (err) {
    console.error("Ошибка при подтверждении рецепта:", err);
    res.status(500).json({ error: "Ошибка сервера при обновлении статуса" });
  }
});

export default router;

//  json_object(
//                 'id', n.id,
//                 'recipe_id', n.recipe_id,
//                 'variant_id', n.variant_id,
//                 'var_cat', nv.category,
//                 'dish_name', n.dish_name,
//                 'variant_note', n.variant_note,
//                 'output_weight', n.output_weight,
//                 'proteins_total', n.proteins_total,
//                 'proteins_animal', n.proteins_animal,
//                 'fats_total', n.fats_total,
//                 'fats_vegetable', n.fats_vegetable,
//                 'saturated_fatty_acids', n.saturated_fatty_acids,
//                 'cholesterol', n.cholesterol,
//                 'mono_disaccharides', n.mono_disaccharides,
//                 'starch', n.starch,
//                 'carbs_total', n.carbs_total,
//                 'dietary_fiber', n.dietary_fiber,
//                 'na', n.na,
//                 'k', n.k,
//                 'ca', n.ca,
//                 'mg', n.mg,
//                 'p', n.p,
//                 'fe', n.fe,
//                 'vit_a', n.vit_a,
//                 'carotene', n.carotene,
//                 'retinol_equiv', n.retinol_equiv,
//                 'tocopherol_equiv', n.tocopherol_equiv,
//                 'vit_b1', n.vit_b1,
//                 'vit_b2', n.vit_b2,
//                 'vit_pp', n.vit_pp,
//                 'niacin_equiv', n.niacin_equiv,
//                 'vit_c', n.vit_c,
//                 'calories', n.calories
//               )
