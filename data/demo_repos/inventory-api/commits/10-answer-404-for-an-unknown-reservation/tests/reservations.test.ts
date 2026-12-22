import type { Express } from "express";
import type Redis from "ioredis";
import type { Pool } from "pg";
import request from "supertest";

import { createApp } from "../src/app";
import type { ReservationItem } from "../src/reservations";
import { createTestPool } from "./database";
import { createTestRedis } from "./redis";

let pool: Pool;
let redis: Redis;
let app: Express;

beforeEach(async () => {
  pool = await createTestPool();
  redis = await createTestRedis();
  app = createApp({ pool, redis });
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 10 }).expect(200);
  await request(app).put("/stock/TEE-BLUE-M/delhi").send({ onHand: 2 }).expect(200);
});

afterEach(async () => {
  await pool.end();
  redis.disconnect();
});

function reserve(orderId: string, items: ReservationItem[]) {
  return request(app).post("/reservations").send({ orderId, warehouse: "delhi", items });
}

async function readDelhiLevel(sku: string) {
  const response = await request(app).get(`/stock/${sku}`).expect(200);
  return response.body.levels[0];
}

test("a reservation holds units, which are then no longer available", async () => {
  const response = await reserve("order-1", [{ sku: "MUG-RED", quantity: 3 }]).expect(201);

  expect(response.body).toMatchObject({
    orderId: "order-1",
    warehouse: "delhi",
    status: "pending",
  });
  expect(await readDelhiLevel("MUG-RED")).toEqual({
    warehouse: "delhi",
    onHand: 10,
    reserved: 3,
    available: 7,
  });
});

test("a reservation holds every item or none", async () => {
  const response = await reserve("order-1", [
    { sku: "MUG-RED", quantity: 3 },
    { sku: "TEE-BLUE-M", quantity: 5 },
  ]).expect(409);

  expect(response.body.error).toBe("Not enough TEE-BLUE-M in delhi");
  expect(await readDelhiLevel("MUG-RED")).toMatchObject({ reserved: 0, available: 10 });
});

test("two checkouts cannot both take the last units", async () => {
  const responses = await Promise.all([
    reserve("order-1", [{ sku: "TEE-BLUE-M", quantity: 2 }]),
    reserve("order-2", [{ sku: "TEE-BLUE-M", quantity: 2 }]),
  ]);

  const statuses = responses.map((response) => response.status);
  expect(statuses.sort((first, second) => first - second)).toEqual([201, 409]);
  expect(await readDelhiLevel("TEE-BLUE-M")).toMatchObject({ reserved: 2, available: 0 });
});

test("an order holds one reservation at most", async () => {
  await reserve("order-1", [{ sku: "MUG-RED", quantity: 1 }]).expect(201);
  await reserve("order-1", [{ sku: "MUG-RED", quantity: 1 }]).expect(409);

  expect(await readDelhiLevel("MUG-RED")).toMatchObject({ reserved: 1 });
});

test("a reservation without valid items is refused", async () => {
  const invalidItems = [
    [],
    [{ sku: "MUG-RED", quantity: 0 }],
    [
      { sku: "MUG-RED", quantity: 1 },
      { sku: "MUG-RED", quantity: 2 },
    ],
  ];
  for (const items of invalidItems) {
    await reserve("order-1", items).expect(400);
  }
  expect(await readDelhiLevel("MUG-RED")).toMatchObject({ reserved: 0 });
});

test("a reservation removes the cached levels of its SKUs", async () => {
  await readDelhiLevel("MUG-RED");
  await reserve("order-1", [{ sku: "MUG-RED", quantity: 3 }]).expect(201);

  expect(await readDelhiLevel("MUG-RED")).toMatchObject({ reserved: 3 });
});

test("a stock count below the units held is refused", async () => {
  await reserve("order-1", [{ sku: "MUG-RED", quantity: 4 }]).expect(201);

  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 3 }).expect(409);
  await request(app).put("/stock/MUG-RED/delhi").send({ onHand: 4 }).expect(200);

  expect(await readDelhiLevel("MUG-RED")).toEqual({
    warehouse: "delhi",
    onHand: 4,
    reserved: 4,
    available: 0,
  });
});

test("confirming a reservation takes its units off the units on hand", async () => {
  const reservation = await reserve("order-1", [{ sku: "MUG-RED", quantity: 3 }]).expect(201);

  const response = await request(app)
    .post(`/reservations/${reservation.body.id}/confirm`)
    .expect(200);

  expect(response.body).toEqual({ id: reservation.body.id, status: "confirmed" });
  expect(await readDelhiLevel("MUG-RED")).toEqual({
    warehouse: "delhi",
    onHand: 7,
    reserved: 0,
    available: 7,
  });
});

test("releasing a reservation puts its units back on sale", async () => {
  const reservation = await reserve("order-1", [{ sku: "MUG-RED", quantity: 3 }]).expect(201);

  await request(app).post(`/reservations/${reservation.body.id}/release`).expect(200);

  expect(await readDelhiLevel("MUG-RED")).toEqual({
    warehouse: "delhi",
    onHand: 10,
    reserved: 0,
    available: 10,
  });
});

test("a reservation ends once", async () => {
  const reservation = await reserve("order-1", [{ sku: "MUG-RED", quantity: 3 }]).expect(201);
  await request(app).post(`/reservations/${reservation.body.id}/confirm`).expect(200);

  await request(app).post(`/reservations/${reservation.body.id}/confirm`).expect(409);
  await request(app).post(`/reservations/${reservation.body.id}/release`).expect(409);

  expect(await readDelhiLevel("MUG-RED")).toMatchObject({ onHand: 7, reserved: 0 });
});

test("an unknown reservation is not found", async () => {
  await request(app).post("/reservations/999/confirm").expect(404);
  await request(app).post("/reservations/order-1/release").expect(404);
  await request(app).post("/reservations/12345678901/confirm").expect(404);
});
