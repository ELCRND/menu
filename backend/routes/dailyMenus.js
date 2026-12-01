import { Router } from "express";
import db from "../db.js";
import { buildOkud0504202Workbook } from "../services/exportOkud0504202.js";

const router = Router();

// Сформировать меню на дату -> POST /api/daily-menus/generate
router.post("/generate", (req, res) => {
  const { menu_date, template_id, day_number, headcounts } = req.body;

  const generateTx = db.transaction(() => {
    db.run("DELETE FROM daily_menus WHERE menu_date = ?", [menu_date]);

    const menuInfo = db.run(
      "INSERT INTO daily_menus (menu_date, template_id, day_number) VALUES (?, ?, ?)",
      [menu_date, template_id ? Number(template_id) : null, Number(day_number)],
    );
    const dailyMenuId = Number(menuInfo.lastInsertRowid);

    const insertHeadcount = db.prepare(`
      INSERT INTO daily_headcount (daily_menu_id, diet_id, people_count, is_pureed)
      VALUES (?, ?, ?, ?)
    `);

    for (const hc of headcounts || []) {
      if (hc.people_count > 0) {
        insertHeadcount.run(
          dailyMenuId,
          Number(hc.diet_id),
          Number(hc.people_count),
          hc.is_pureed ? 1 : 0,
        );
      }
    }

    const activeDietIds = (headcounts || [])
      .filter((h) => h.people_count > 0)
      .map((h) => Number(h.diet_id));

    if (activeDietIds.length > 0 && template_id) {
      const placeholders = activeDietIds.map(() => "?").join(",");
      const templateItems = db
        .query(
          `
          SELECT * FROM menu_template_items 
          WHERE template_id = ? AND day_number = ? AND diet_id IN (${placeholders})
          ORDER BY sort_order, id
          `,
        )
        .all(Number(template_id), Number(day_number), ...activeDietIds);

      const insertDailyItem = db.prepare(`
        INSERT INTO daily_menu_items 
        (daily_menu_id, diet_id, meal_time_id, recipe_id, variant_id, portion_multiplier)
        VALUES (?, ?, ?, ?, ?, ?)
      `);

      for (const item of templateItems) {
        insertDailyItem.run(
          dailyMenuId,
          item.diet_id,
          item.meal_time_id,
          item.recipe_id,
          item.variant_id,
          item.portion_multiplier,
        );
      }
    }

    return dailyMenuId;
  });

  try {
    const dailyMenuId = generateTx();
    res.json({ daily_menu_id: dailyMenuId, menu_date });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// 1. Загрузить уже созданное меню на конкретную дату -> GET /api/daily-menus/:date
router.get("/:date", (req, res) => {
  const { date } = req.params;
  const menu = db
    .query("SELECT * FROM daily_menus WHERE menu_date = ?")
    .get(date);
  if (!menu) return res.json(null);

  const headcounts = db
    .query("SELECT * FROM daily_headcount WHERE daily_menu_id = ?")
    .all(menu.id)
    .map((hc) => ({
      ...hc,
      is_pureed: Boolean(hc.is_pureed),
    }));

  const items = db
    .query(
      `
      SELECT 
        dmi.*,
        r.title AS recipe_title,
        r.base_recipe_number,
        r.ttk_code,
        rv.category AS variant_category,
        rv.output_weight,
        d.code AS diet_code,
        mt.name AS meal_name
      FROM daily_menu_items dmi
      JOIN recipes r ON r.id = dmi.recipe_id
      JOIN recipe_variants rv ON rv.id = dmi.variant_id
      JOIN diets d ON d.id = dmi.diet_id
      JOIN meal_times mt ON mt.id = dmi.meal_time_id
      WHERE dmi.daily_menu_id = ?
      ORDER BY mt.sort_order, d.id, dmi.id
      `,
    )
    .all(menu.id);

  // Оставляем пустые поля совместимости для фронтенда
  const enrichedItems = items.map((item) => ({
    ...item,
    selected_alternatives: {},
    alternatives: [],
  }));

  res.json({ menu, headcounts, items: enrichedItems });
});

// 2. Раздаточная ведомость (порционник для кухни и отделений) -> GET /api/daily-menus/:date/distribution
router.get("/:date/distribution", (req, res) => {
  const { date } = req.params;
  const menu = db
    .query("SELECT * FROM daily_menus WHERE menu_date = ?")
    .get(date);
  if (!menu) return res.status(404).json({ error: "Меню не найдено" });

  const rows = db
    .query(
      `
      SELECT 
        mt.id AS meal_time_id,
        mt.name AS meal_name,
        r.base_recipe_number,
        r.ttk_code,
        r.title AS recipe_title,
        d.code AS diet_code,
        rv.output_weight,
        dmi.portion_multiplier,
        SUM(CASE WHEN dh.is_pureed = 0 THEN dh.people_count ELSE 0 END) AS regular_count,
        SUM(CASE WHEN dh.is_pureed = 1 THEN dh.people_count ELSE 0 END) AS pureed_count
      FROM daily_menu_items dmi
      JOIN meal_times mt ON mt.id = dmi.meal_time_id
      JOIN recipes r ON r.id = dmi.recipe_id
      JOIN diets d ON d.id = dmi.diet_id
      JOIN recipe_variants rv ON rv.id = dmi.variant_id
      JOIN daily_headcount dh ON dh.daily_menu_id = dmi.daily_menu_id AND dh.diet_id = dmi.diet_id
      WHERE dmi.daily_menu_id = ?
      GROUP BY mt.id, r.id, d.id, dmi.id
      ORDER BY mt.sort_order, d.id, dmi.id
      `,
    )
    .all(menu.id);

  res.json(rows);
});

// 3. Обновить контингент на дату -> PUT /api/daily-menus/:date/headcount
router.put("/:date/headcount", (req, res) => {
  const { date } = req.params;
  const { headcounts } = req.body;

  const menu = db
    .query("SELECT id FROM daily_menus WHERE menu_date = ?")
    .get(date);
  if (!menu) {
    return res
      .status(404)
      .json({ error: "Сначала сформируйте меню на эту дату" });
  }

  const updateHeadcountTx = db.transaction(() => {
    db.run("DELETE FROM daily_headcount WHERE daily_menu_id = ?", [menu.id]);

    const insert = db.prepare(`
      INSERT INTO daily_headcount (daily_menu_id, diet_id, people_count, is_pureed)
      VALUES (?, ?, ?, ?)
    `);

    for (const hc of headcounts || []) {
      if (hc.people_count > 0) {
        insert.run(
          menu.id,
          Number(hc.diet_id),
          Number(hc.people_count),
          hc.is_pureed ? 1 : 0,
        );
      }
    }
  });

  try {
    updateHeadcountTx();
    res.json({ updated: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Вспомогательная функция для разбора одного числа или дроби ("1/4", "1 1/2", "0.5")
function parseSingleNumber(str) {
  const cleaned = str.replace(/[^\d./\s]/g, "").trim();
  if (!cleaned) return 0;

  let value = 0;
  if (cleaned.includes("/")) {
    const parts = cleaned.split(/\s+/);
    for (const part of parts) {
      if (part.includes("/")) {
        const [num, den] = part.split("/").map(Number);
        if (den) value += num / den;
      } else {
        value += parseFloat(part) || 0;
      }
    }
  } else {
    value = parseFloat(cleaned) || 0;
  }
  return value;
}

// Разбирает вес из ТТК: дроби ("1/4"), диапазоны ("2–4 шт."), запятые, прочерки
function parseGrossField(rawValue, netWeight, name = "") {
  if (rawValue === null || rawValue === undefined) {
    return { isPieces: false, piecesMin: 0, piecesMax: 0, grams: netWeight };
  }

  const str = String(rawValue).toLowerCase().replace(",", ".").trim();

  if (!str || str === "-" || str === "—") {
    return { isPieces: false, piecesMin: 0, piecesMax: 0, grams: netWeight };
  }

  const isPieces = str.includes("шт");
  const withoutUnits = str.replace(/шт\.?|г\.?/g, "").trim();

  let minVal = 0;
  let maxVal = 0;

  const rangeMatch = withoutUnits.match(/^([\d./\s]+)[-–—]([\d./\s]+)$/);
  if (rangeMatch) {
    minVal = parseSingleNumber(rangeMatch[1]);
    maxVal = parseSingleNumber(rangeMatch[2]);
  } else {
    minVal = parseSingleNumber(withoutUnits);
    maxVal = minVal;
  }

  if (isPieces) {
    const isEgg = String(name).toLowerCase().includes("яйц");
    const estimatedGrams =
      netWeight > 0 ? (isEgg ? netWeight * 1.136 : netWeight) : 0;
    return {
      isPieces: true,
      piecesMin: minVal,
      piecesMax: maxVal,
      grams: estimatedGrams,
    };
  }

  const avgGrams = (minVal + maxVal) / 2;
  return { isPieces: false, piecesMin: 0, piecesMax: 0, grams: avgGrams };
}

function formatPiecesLabel(minVal, maxVal) {
  const minP = Number(minVal.toFixed(2));
  const maxP = Number(maxVal.toFixed(2));
  if (maxP <= 0) return "";
  return minP === maxP ? `${minP} шт.` : `${minP}–${maxP} шт.`;
}

// Единая функция расчета продуктов за день (и для JSON-таблицы, и для шахматки 0504202)
function calculateDailyProducts(menuId) {
  const headcounts = db
    .query(
      "SELECT diet_id, SUM(people_count) as total_people FROM daily_headcount WHERE daily_menu_id = ? GROUP BY diet_id",
    )
    .all(menuId);
  const peopleByDiet = Object.fromEntries(
    headcounts.map((h) => [h.diet_id, h.total_people]),
  );

  const items = db
    .query("SELECT * FROM daily_menu_items WHERE daily_menu_id = ?")
    .all(menuId);
  const getIngredients = db.prepare(
    "SELECT * FROM ingredients WHERE variant_id = ? ORDER BY item_order, id",
  );

  const summary = {};

  for (const item of items) {
    const people = peopleByDiet[item.diet_id] || 0;
    if (people === 0) continue;

    const allIngs = getIngredients.all(item.variant_id);

    for (const activeIng of allIngs) {
      const cleanName = activeIng.name.replace(/^>\s*/, "").trim();
      const net =
        parseFloat(String(activeIng.net_weight ?? 0).replace(",", ".")) || 0;
      const parsedGross = parseGrossField(
        activeIng.gross_weight,
        net,
        cleanName,
      );
      const multiplier = people * (item.portion_multiplier || 1.0);

      if (!summary[cleanName]) {
        summary[cleanName] = {
          name: cleanName,
          gross_grams: 0,
          pieces_min: 0,
          pieces_max: 0,
          net_grams: 0,
          cells: {},
        };
      }

      const grossAdd = parsedGross.grams * multiplier;
      const pMinAdd = parsedGross.piecesMin * multiplier;
      const pMaxAdd = parsedGross.piecesMax * multiplier;
      const netAdd = net * multiplier;

      summary[cleanName].gross_grams += grossAdd;
      summary[cleanName].pieces_min += pMinAdd;
      summary[cleanName].pieces_max += pMaxAdd;
      summary[cleanName].net_grams += netAdd;

      const cellKey = `${item.meal_time_id}_${item.diet_id}`;
      if (!summary[cleanName].cells[cellKey]) {
        summary[cleanName].cells[cellKey] = {
          gross_grams: 0,
          pieces_min: 0,
          pieces_max: 0,
        };
      }
      summary[cleanName].cells[cellKey].gross_grams += grossAdd;
      summary[cleanName].cells[cellKey].pieces_min += pMinAdd;
      summary[cleanName].cells[cellKey].pieces_max += pMaxAdd;
    }
  }

  return Object.values(summary)
    .sort((a, b) => a.name.localeCompare(b.name, "ru"))
    .map((p) => {
      const isPieces = p.pieces_max > 0;
      const formattedCells = {};

      for (const [key, cell] of Object.entries(p.cells)) {
        formattedCells[key] = {
          gross_kg: Number((cell.gross_grams / 1000).toFixed(3)),
          pieces_label: formatPiecesLabel(cell.pieces_min, cell.pieces_max),
        };
      }

      return {
        name: p.name,
        unit: isPieces ? "шт." : "кг",
        gross_grams: p.gross_grams,
        pieces_min: p.pieces_min,
        pieces_max: p.pieces_max,
        pieces_label: formatPiecesLabel(p.pieces_min, p.pieces_max),
        net_grams: p.net_grams,
        gross_kg: Number((p.gross_grams / 1000).toFixed(3)),
        net_kg: Number((p.net_grams / 1000).toFixed(3)),
        cells: formattedCells,
      };
    });
}

// Расчет сводной продуктовой ведомости -> GET /api/daily-menus/:date/products-summary
router.get("/:date/products-summary", (req, res) => {
  const { date } = req.params;
  const menu = db
    .query("SELECT * FROM daily_menus WHERE menu_date = ?")
    .get(date);
  if (!menu)
    return res.status(404).json({ error: "Меню на эту дату не найдено" });

  const products = calculateDailyProducts(menu.id);
  const result = products.map(({ cells, ...rest }) => rest);
  res.json(result);
});

// Выгрузка в Excel по форме ОКУД 0504202 -> GET /api/daily-menus/:date/export-0504202
router.get("/:date/export-0504202", async (req, res) => {
  try {
    const { date } = req.params;
    const menu = db
      .query("SELECT * FROM daily_menus WHERE menu_date = ?")
      .get(date);
    if (!menu)
      return res.status(404).json({ error: "Меню на эту дату не найдено" });

    const activeDiets = db
      .query(
        `
        SELECT DISTINCT d.id, d.code, d.name
        FROM diets d
        JOIN daily_headcount dh ON dh.diet_id = d.id
        WHERE dh.daily_menu_id = ? AND dh.people_count > 0
        ORDER BY d.id
        `,
      )
      .all(menu.id);

    const mealTimes = db
      .query("SELECT id, name FROM meal_times ORDER BY sort_order, id")
      .all();

    const headcounts = db
      .query("SELECT * FROM daily_headcount WHERE daily_menu_id = ?")
      .all(menu.id);

    const matrixRows = calculateDailyProducts(menu.id);

    const workbook = await buildOkud0504202Workbook({
      date,
      diets: activeDiets,
      mealTimes,
      headcounts,
      matrixRows,
    });

    res.setHeader(
      "Content-Type",
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    );
    res.setHeader(
      "Content-Disposition",
      `attachment; filename="Menu_trebovanie_0504202_${date}.xlsx"`,
    );

    await workbook.xlsx.write(res);
    res.end();
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

export default router;
