import assert from "node:assert/strict";
import { test } from "node:test";

import { NextRequest } from "next/server.js";

import { ACCESS_COOKIE, REFRESH_COOKIE } from "./lib/session.ts";
import { proxy } from "./proxy.ts";

const NEW_TOKENS = { access_token: "new-access", refresh_token: "new-refresh", expires_in: 900 };

function openPage(cookie: string) {
  return proxy(new NextRequest("http://localhost:3000/organization", { headers: { cookie } }));
}

test("a sign-in that has run out is renewed for the page and for the browser", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json(NEW_TOKENS));

  const response = await openPage(`${REFRESH_COOKIE}=old-refresh`);

  assert.equal(response.cookies.get(ACCESS_COOKIE)?.value, "new-access");
  assert.equal(response.cookies.get(REFRESH_COOKIE)?.value, "new-refresh");
  // Next.js takes the cookies that the page reads from this header.
  assert.equal(
    response.headers.get("x-middleware-request-cookie"),
    `${REFRESH_COOKIE}=new-refresh; ${ACCESS_COOKIE}=new-access`,
  );
});

test("a sign-in that is still good is not renewed", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json(NEW_TOKENS));

  const response = await openPage(`${ACCESS_COOKIE}=good; ${REFRESH_COOKIE}=good`);

  assert.deepEqual(response.cookies.getAll(), []);
  assert.equal(response.headers.get("location"), null);
});

test("a person without a sign-in, or with one that the API refuses, gets the sign-in page", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({}, { status: 401 }));

  for (const cookie of ["", `${REFRESH_COOKIE}=used-up`]) {
    const response = await openPage(cookie);

    assert.equal(response.status, 303);
    assert.equal(response.headers.get("location"), "http://localhost:3000/sign-in");
  }
});

test("nobody is signed out because the API has failed or is not running", async (t) => {
  const api = t.mock.method(globalThis, "fetch", async () => new Response("", { status: 500 }));
  const afterFailure = await openPage(`${REFRESH_COOKIE}=still-good`);
  api.mock.mockImplementation(() => Promise.reject(new TypeError("fetch failed")));
  const withoutApi = await openPage(`${REFRESH_COOKIE}=still-good`);

  for (const response of [afterFailure, withoutApi]) {
    assert.equal(response.headers.get("location"), null);
  }
});
