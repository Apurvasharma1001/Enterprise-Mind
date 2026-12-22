import express, { type NextFunction, type Request, type Response } from "express";
import type Redis from "ioredis";
import type { Pool } from "pg";

import { reservationRoutes } from "./reservations";
import { stockRoutes } from "./stock";

export interface Dependencies {
  pool: Pool;
  redis: Redis;
}

export function createApp(dependencies: Dependencies): express.Express {
  const app = express();
  app.use(express.json());

  app.get("/health", (_request, response) => {
    response.json({ status: "ok" });
  });
  app.use("/stock", stockRoutes(dependencies));
  app.use("/reservations", reservationRoutes(dependencies));

  // Express knows an error handler by its four parameters, so _next stays although it is unused.
  app.use((error: unknown, _request: Request, response: Response, _next: NextFunction) => {
    console.error(error);
    response.status(500).json({ error: "Internal error" });
  });
  return app;
}
