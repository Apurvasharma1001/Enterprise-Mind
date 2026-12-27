import assert from "node:assert/strict";
import { test } from "node:test";

import { renewTokens } from "./auth.ts";
import { ApiError } from "./client.ts";

test("a refresh token that the API refuses gives no tokens", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({}, { status: 401 }));

  assert.equal(await renewTokens("used up"), null);
});

test("a failure of the API does not count as signed out", async (t) => {
  t.mock.method(globalThis, "fetch", async () => new Response("", { status: 500 }));

  await assert.rejects(renewTokens("still good"), ApiError);
});
