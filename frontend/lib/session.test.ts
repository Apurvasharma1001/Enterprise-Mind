import assert from "node:assert/strict";
import { test } from "node:test";

import { describeCookies } from "./session.ts";

test("scripts and other sites cannot use the cookies, and none outlives its token", () => {
  const [access, refresh] = describeCookies({
    access_token: "access",
    refresh_token: "refresh",
    expires_in: 900,
  });

  for (const cookie of [access, refresh]) {
    assert.deepEqual([cookie.httpOnly, cookie.sameSite], [true, "lax"]);
  }
  assert.ok(access.maxAge > 0 && access.maxAge < 900);
  assert.equal(refresh.maxAge, 7 * 24 * 60 * 60);
});
