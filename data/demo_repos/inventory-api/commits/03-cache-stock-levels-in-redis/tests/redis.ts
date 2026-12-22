import type Redis from "ioredis";
import RedisMock from "ioredis-mock";

// ioredis-mock clients of the same host and port share one store, so each test empties it first.
// Every open client also keeps a listener on that store, so each test disconnects its client.
export async function createTestRedis(): Promise<Redis> {
  const redis = new RedisMock();
  await redis.flushall();
  return redis;
}
