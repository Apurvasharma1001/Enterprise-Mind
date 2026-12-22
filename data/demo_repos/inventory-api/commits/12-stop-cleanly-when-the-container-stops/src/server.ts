import Redis from "ioredis";
import { Pool } from "pg";

import { createApp } from "./app";
import { readConfig } from "./config";

const config = readConfig(process.env);
const pool = new Pool({ connectionString: config.databaseUrl });
const redis = new Redis(config.redisUrl);

const server = createApp({ pool, redis }).listen(config.port, () => {
  console.log(`inventory-api listening on port ${config.port}`);
});

// Node runs as process 1 in the container, which ignores SIGTERM unless it has a handler, so
// without this Docker waits 10 seconds and then kills the API in the middle of its requests.
process.on("SIGTERM", () => {
  server.close(async () => {
    await pool.end();
    await redis.quit();
  });
});
