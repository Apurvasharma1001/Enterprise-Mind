import Redis from "ioredis";
import { Pool } from "pg";

import { createApp } from "./app";
import { readConfig } from "./config";

const config = readConfig(process.env);
const app = createApp({
  pool: new Pool({ connectionString: config.databaseUrl }),
  redis: new Redis(config.redisUrl),
});

app.listen(config.port, () => {
  console.log(`inventory-api listening on port ${config.port}`);
});
