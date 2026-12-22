import { Router } from "express";
import type { Pool } from "pg";

import type { Dependencies } from "./app";

export interface StockLevel {
  warehouse: string;
  onHand: number;
}

export async function listStockLevels(pool: Pool, sku: string): Promise<StockLevel[]> {
  const result = await pool.query<{ warehouse: string; on_hand: number }>(
    "SELECT warehouse, on_hand FROM stock WHERE sku = $1 ORDER BY warehouse",
    [sku],
  );
  return result.rows.map((row) => ({ warehouse: row.warehouse, onHand: row.on_hand }));
}

export function stockRoutes({ pool }: Dependencies): Router {
  const router = Router();

  router.get("/:sku", async (request, response) => {
    const sku = request.params.sku;
    const levels = await listStockLevels(pool, sku);
    if (levels.length === 0) {
      response.status(404).json({ error: "No stock is recorded for this SKU" });
      return;
    }
    response.json({ sku, levels });
  });

  return router;
}
