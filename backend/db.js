import { Database } from "bun:sqlite";
import fs from "fs";
import path from "path";

// Файл базы будет лежать рядом с app.exe
const dbPath = path.join(process.cwd(), "ttk.sqlite");
const db = new Database(dbPath, { create: true });

// Включаем внешние ключи и быстрый режим работы
db.exec("PRAGMA foreign_keys = ON;");
db.exec("PRAGMA journal_mode = WAL;");

// Автоматически создаем таблицы при первом запуске, если файла базы еще нет
const schemaPath = path.join(process.cwd(), "schema.sql");
if (fs.existsSync(schemaPath)) {
  const schema = fs.readFileSync(schemaPath, "utf-8");
  db.exec(schema);
}

export default db;
