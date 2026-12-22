import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { Pool } from "pg";

const MIGRATIONS_FOLDER = path.join(__dirname, "..", "migrations");

// Each test drops every table, so the tests never use DATABASE_URL, which may hold real stock.
const TEST_DATABASE_URL =
  process.env.TEST_DATABASE_URL ?? "postgres://inventory:inventory@localhost:5432/inventory_test";

export async function createTestPool(): Promise<Pool> {
  const pool = new Pool({ connectionString: TEST_DATABASE_URL });
  await pool.query("DROP SCHEMA public CASCADE; CREATE SCHEMA public");
  for (const file of readdirSync(MIGRATIONS_FOLDER).sort()) {
    await pool.query(readFileSync(path.join(MIGRATIONS_FOLDER, file), "utf8"));
  }
  return pool;
}
