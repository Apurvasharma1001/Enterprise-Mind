import { Router } from "express";
import type Redis from "ioredis";
import type { Pool } from "pg";

import type { Dependencies } from "./app";
import { cacheLevels, forgetLevels, readCachedLevels } from "./cache";
import { isWholeNumber } from "./validation";

export interface StockLevel {
  warehouse: string;
  onHand: number;
  reserved: number;
  available: number;
}

export async function listStockLevels(pool: Pool, sku: string): Promise<StockLevel[]> {
  const result = await pool.query<{ warehouse: string; on_hand: number; reserved: number }>(
    "SELECT warehouse, on_hand, reserved FROM stock WHERE sku = $1 ORDER BY warehouse",
    [sku],
  );
  return result.rows.map((row) => ({
    warehouse: row.warehouse,
    onHand: row.on_hand,
    reserved: row.reserved,
    available: row.on_hand - row.reserved,
  }));
}

/** Records a stock count, unless it is below the units that reservations hold. */
export async function setStockLevel(
  pool: Pool,
  sku: string,
  warehouse: string,
  onHand: number,
): Promise<boolean> {
  const result = await pool.query(
    `INSERT INTO stock (sku, warehouse, on_hand) VALUES ($1, $2, $3)
     ON CONFLICT (sku, warehouse) DO UPDATE SET on_hand = EXCLUDED.on_hand, updated_at = now()
     WHERE stock.reserved <= EXCLUDED.on_hand`,
    [sku, warehouse, onHand],
  );
  return result.rowCount === 1;
}

async function readStockLevels(pool: Pool, redis: Redis, sku: string): Promise<StockLevel[]> {
  const cached = await readCachedLevels(redis, sku);
  if (cached !== null) {
    return cached;
  }
  const levels = await listStockLevels(pool, sku);
  await cacheLevels(redis, sku, levels);
  return levels;
}

export function stockRoutes({ pool, redis }: Dependencies): Router {
  const router = Router();

  router.get("/:sku", async (request, response) => {
    const sku = request.params.sku;
    const levels = await readStockLevels(pool, redis, sku);
    if (levels.length === 0) {
      response.status(404).json({ error: "No stock is recorded for this SKU" });
      return;
    }
    response.json({ sku, levels });
  });

  router.put("/:sku/:warehouse", async (request, response) => {
    const { sku, warehouse } = request.params;
    const onHand = request.body?.onHand;
    if (!isWholeNumber(onHand, 0)) {
      response.status(400).json({ error: "onHand must be a whole number of 0 or more" });
      return;
    }
    const recorded = await setStockLevel(pool, sku, warehouse, onHand);
    if (!recorded) {
      response.status(409).json({ error: "The count is below the units held by reservations" });
      return;
    }
    await forgetLevels(redis, [sku]);
    response.json({ sku, warehouse, onHand });
  });

  return router;
}
