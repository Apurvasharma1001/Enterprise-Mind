export interface Config {
  port: number;
  databaseUrl: string;
  redisUrl: string;
}

export function readConfig(environment: NodeJS.ProcessEnv): Config {
  return {
    port: Number(environment.PORT ?? 3000),
    databaseUrl:
      environment.DATABASE_URL ?? "postgres://inventory:inventory@localhost:5432/inventory",
    redisUrl: environment.REDIS_URL ?? "redis://localhost:6379",
  };
}
