import assert from "node:assert/strict";
import { test } from "node:test";

import { ApiError, ApiUnreachable, getFromApi } from "./client.ts";

test("a refusal holds the status and the reason that the API gave", async (t) => {
  const refusal = { detail: "Email or password is incorrect" };
  t.mock.method(globalThis, "fetch", async () => Response.json(refusal, { status: 401 }));

  await assert.rejects(getFromApi("/api/me", "token"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.deepEqual([error.status, error.message], [401, refusal.detail]);
    return true;
  });
});

test("a failure without a readable reason names the status", async (t) => {
  const failures = [
    new Response("Internal Server Error", { status: 500 }),
    Response.json({ detail: [{ msg: "Field required" }] }, { status: 422 }),
  ];
  t.mock.method(globalThis, "fetch", async () => failures.shift());

  await assert.rejects(getFromApi("/api/me", "token"), { message: /status 500/ });
  await assert.rejects(getFromApi("/api/me", "token"), { message: /status 422/ });
});

test("an API that is not running is told apart from one that refuses", async (t) => {
  t.mock.method(globalThis, "fetch", async () => {
    throw new TypeError("fetch failed");
  });

  await assert.rejects(getFromApi("/api/me", "token"), ApiUnreachable);
});
