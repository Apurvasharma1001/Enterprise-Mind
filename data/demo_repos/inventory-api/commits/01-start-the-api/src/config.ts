export interface Config {
  port: number;
  databaseUrl: string;
}

export function readConfig(environment: NodeJS.ProcessEnv): Config {
  return {
    port: Number(environment.PORT ?? 3000),
    databaseUrl:
      environment.DATABASE_URL ?? "postgres://inventory:inventory@localhost:5432/inventory",
  };
}
