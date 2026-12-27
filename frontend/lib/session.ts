import type { Tokens } from "./api/auth.ts";

// Cookies of localhost reach every program on it, whatever its port, so the names say whose
// they are.
export const ACCESS_COOKIE = "enterprisemind_access";
export const REFRESH_COOKIE = "enterprisemind_refresh";

// As long as the API keeps a refresh token.
const REFRESH_SECONDS = 7 * 24 * 60 * 60;
// The cookie goes a little before its token does, so no page starts with a token that runs out
// on the way.
const MARGIN_SECONDS = 30;

// httpOnly keeps the tokens away from scripts on the page. With sameSite, a form on another site
// cannot act in the person's name.
const OPTIONS = { httpOnly: true, sameSite: "lax", path: "/" } as const;

export function describeCookies(tokens: Tokens) {
  return [
    {
      ...OPTIONS,
      name: ACCESS_COOKIE,
      value: tokens.access_token,
      maxAge: tokens.expires_in - MARGIN_SECONDS,
    },
    { ...OPTIONS, name: REFRESH_COOKIE, value: tokens.refresh_token, maxAge: REFRESH_SECONDS },
  ];
}
