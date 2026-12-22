import { Router, type Request, type Response } from "express";
import type { Pool, PoolClient } from "pg";

import type { Dependencies } from "./app";
import { forgetLevels } from "./cache";
import { inTransaction } from "./database";
import { isText, isWholeNumber } from "./validation";

export interface ReservationItem {
  sku: string;
  quantity: number;
}

export interface ReservationRequest {
  orderId: string;
  warehouse: string;
  items: ReservationItem[];
}

export type ReservationOutcome = "confirmed" | "released";

export class OrderAlreadyReserved extends Error {}

export class StockTooLow extends Error {
  constructor(readonly sku: string) {
    super(`Not enough stock of ${sku}`);
  }
}

export class ReservationNotFound extends Error {}

export class ReservationNotPending extends Error {}

const INVALID_RESERVATION =
  "Send an orderId, a warehouse and items with distinct SKUs and quantities of 1 or more";

// Nine digits always fit PostgreSQL's integer type, so a longer id cannot name a reservation.
const RESERVATION_ID = /^[1-9][0-9]{0,8}$/;

// Confirmed units leave the warehouse with the order, so they also come off the units on hand.
const STOCK_UPDATE_FOR: Record<ReservationOutcome, string> = {
  confirmed: `UPDATE stock SET on_hand = on_hand - $3, reserved = reserved - $3
              WHERE sku = $1 AND warehouse = $2`,
  released: "UPDATE stock SET reserved = reserved - $3 WHERE sku = $1 AND warehouse = $2",
};

export async function createReservation(pool: Pool, request: ReservationRequest): Promise<number> {
  return inTransaction(pool, async (client) => {
    const id = await insertReservation(client, request);
    // Reservations lock their stock rows in SKU order, so two of them cannot deadlock.
    for (const item of [...request.items].sort(bySku)) {
      await holdUnits(client, request.warehouse, item);
      await client.query(
        "INSERT INTO reservation_items (reservation_id, sku, quantity) VALUES ($1, $2, $3)",
        [id, item.sku, item.quantity],
      );
    }
    return id;
  });
}

/** Ends a pending reservation and returns the SKUs whose stock levels changed. */
export async function endReservation(
  pool: Pool,
  id: number,
  outcome: ReservationOutcome,
): Promise<string[]> {
  return inTransaction(pool, async (client) => {
    // Only a pending reservation can end, so a callback that comes twice changes the stock once.
    const ended = await client.query<{ warehouse: string }>(
      `UPDATE reservations SET status = $2
       WHERE id = $1 AND status = 'pending' RETURNING warehouse`,
      [id, outcome],
    );
    if (ended.rows.length === 0) {
      const found = await client.query("SELECT 1 FROM reservations WHERE id = $1", [id]);
      if (found.rows.length === 0) {
        throw new ReservationNotFound(`No reservation ${id}`);
      }
      throw new ReservationNotPending(`Reservation ${id} is not pending`);
    }
    const warehouse = ended.rows[0].warehouse;
    const items = await client.query<ReservationItem>(
      "SELECT sku, quantity FROM reservation_items WHERE reservation_id = $1",
      [id],
    );
    for (const item of items.rows.sort(bySku)) {
      await client.query(STOCK_UPDATE_FOR[outcome], [item.sku, warehouse, item.quantity]);
    }
    return items.rows.map((item) => item.sku);
  });
}

async function insertReservation(client: PoolClient, request: ReservationRequest): Promise<number> {
  const inserted = await client.query<{ id: number }>(
    `INSERT INTO reservations (order_id, warehouse) VALUES ($1, $2)
     ON CONFLICT (order_id) DO NOTHING RETURNING id`,
    [request.orderId, request.warehouse],
  );
  if (inserted.rows.length === 0) {
    throw new OrderAlreadyReserved(request.orderId);
  }
  return inserted.rows[0].id;
}

async function holdUnits(
  client: PoolClient,
  warehouse: string,
  item: ReservationItem,
): Promise<void> {
  // The check and the change are one statement, so two checkouts cannot both take the last unit.
  const held = await client.query(
    `UPDATE stock SET reserved = reserved + $3
     WHERE sku = $1 AND warehouse = $2 AND on_hand - reserved >= $3`,
    [item.sku, warehouse, item.quantity],
  );
  if (held.rowCount === 0) {
    throw new StockTooLow(item.sku);
  }
}

function bySku(first: ReservationItem, second: ReservationItem): number {
  return first.sku < second.sku ? -1 : 1;
}

function readReservationRequest(body: unknown): ReservationRequest | null {
  const { orderId, warehouse, items } = (body ?? {}) as Record<string, unknown>;
  if (!isText(orderId) || !isText(warehouse) || !Array.isArray(items) || items.length === 0) {
    return null;
  }
  const reservationItems: ReservationItem[] = [];
  for (const item of items) {
    const { sku, quantity } = (item ?? {}) as Record<string, unknown>;
    if (!isText(sku) || !isWholeNumber(quantity, 1)) {
      return null;
    }
    reservationItems.push({ sku, quantity });
  }
  const skus = new Set(reservationItems.map((item) => item.sku));
  return skus.size === reservationItems.length
    ? { orderId, warehouse, items: reservationItems }
    : null;
}

function endReservationRoute({ pool, redis }: Dependencies, outcome: ReservationOutcome) {
  return async (request: Request<{ id: string }>, response: Response) => {
    if (!RESERVATION_ID.test(request.params.id)) {
      response.status(404).json({ error: "Reservation not found" });
      return;
    }
    const id = Number(request.params.id);
    try {
      const skus = await endReservation(pool, id, outcome);
      await forgetLevels(redis, skus);
      response.json({ id, status: outcome });
    } catch (error) {
      if (error instanceof ReservationNotFound) {
        response.status(404).json({ error: "Reservation not found" });
      } else if (error instanceof ReservationNotPending) {
        response.status(409).json({ error: "The reservation has already ended" });
      } else {
        throw error;
      }
    }
  };
}

export function reservationRoutes(dependencies: Dependencies): Router {
  const { pool, redis } = dependencies;
  const router = Router();

  router.post("/", async (request, response) => {
    const reservation = readReservationRequest(request.body);
    if (reservation === null) {
      response.status(400).json({ error: INVALID_RESERVATION });
      return;
    }
    try {
      const id = await createReservation(pool, reservation);
      const skus = reservation.items.map((item) => item.sku);
      await forgetLevels(redis, skus);
      response.status(201).json({ id, status: "pending", ...reservation });
    } catch (error) {
      if (error instanceof StockTooLow) {
        response.status(409).json({ error: `Not enough ${error.sku} in ${reservation.warehouse}` });
      } else if (error instanceof OrderAlreadyReserved) {
        response.status(409).json({ error: "This order already has a reservation" });
      } else {
        throw error;
      }
    }
  });
  router.post("/:id/confirm", endReservationRoute(dependencies, "confirmed"));
  router.post("/:id/release", endReservationRoute(dependencies, "released"));

  return router;
}
