import type { Express } from "express";
import type Redis from "ioredis";
import type { Pool } from "pg";
import request from "supertest";

import { createApp } from "../src/app";
import { createTestPool } from "./database";
import { createTestRedis } from "./redis";

let pool: Pool;
let redis: Redis;
let app: Express;

beforeEach(async () => {
  pool = await createTestPool();
  redis = await createTestRedis();
  app = createApp({ pool, redis });
});

afterEach(async () => {
  await pool.end();
  redis.disconnect();
});

test("a stock count sets the units on hand of a SKU in a warehouse", async () => {
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 12 }).expect(200);
  await request(app).put("/stock/MUG-RED/bengaluru").send({ onHand: 40 }).expect(200);

  const response = await request(app).get("/stock/MUG-RED").expect(200);

  expect(response.body).toEqual({
    sku: "MUG-RED",
    levels: [
      { warehouse: "bengaluru", onHand: 40, reserved: 0, available: 40 },
      { warehouse: "delhi", onHand: 12, reserved: 0, available: 12 },
    ],
  });
});

test("a new stock count replaces the last one", async () => {
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 12 }).expect(200);
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 9 }).expect(200);

  const response = await request(app).get("/stock/MUG-RED").expect(200);

  expect(response.body.levels).toEqual([
    { warehouse: "delhi", onHand: 9, reserved: 0, available: 9 },
  ]);
});

test("a SKU with no stock count is not found", async () => {
  await request(app).get("/stock/MUG-RED").expect(404);
});

test("a count that is not a whole number of 0 or more is refused", async () => {
  for (const onHand of [-1, 2.5, "12", null]) {
    await request(app).put("/stock/MUG-RED/delhi").send({ onHand }).expect(400);
  }
  await request(app).get("/stock/MUG-RED").expect(404);
});

test("levels that have been read once come from the cache", async () => {
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 12 }).expect(200);
  await request(app).get("/stock/MUG-RED").expect(200);
  await pool.query("UPDATE stock SET on_hand = 0");

  const response = await request(app).get("/stock/MUG-RED").expect(200);

  expect(response.body.levels).toEqual([
    { warehouse: "delhi", onHand: 12, reserved: 0, available: 12 },
  ]);
});

test("a stock count removes the cached levels of its SKU", async () => {
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 12 }).expect(200);
  await request(app).get("/stock/MUG-RED").expect(200);
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 9 }).expect(200);

  const response = await request(app).get("/stock/MUG-RED").expect(200);

  expect(response.body.levels).toEqual([
    { warehouse: "delhi", onHand: 9, reserved: 0, available: 9 },
  ]);
});
