import type Redis from "ioredis";

import type { StockLevel } from "./stock";

// Product pages can show levels up to 30 seconds old, so a short cache takes almost all of their
// reads off PostgreSQL. A stock count removes its SKU's copy at once.
const CACHE_SECONDS = 30;

export async function readCachedLevels(redis: Redis, sku: string): Promise<StockLevel[] | null> {
  const cached = await redis.get(cacheKey(sku));
  return cached === null ? null : (JSON.parse(cached) as StockLevel[]);
}

export async function cacheLevels(redis: Redis, sku: string, levels: StockLevel[]): Promise<void> {
  await redis.set(cacheKey(sku), JSON.stringify(levels), "EX", CACHE_SECONDS);
}

export async function forgetLevels(redis: Redis, skus: string[]): Promise<void> {
  await redis.del(...skus.map(cacheKey));
}

function cacheKey(sku: string): string {
  return `stock:${sku}`;
}
