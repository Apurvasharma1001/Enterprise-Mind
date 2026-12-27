import { NextResponse, type NextRequest } from "next/server.js";

import { renewTokens, type Tokens } from "./lib/api/auth.ts";
import { ACCESS_COOKIE, REFRESH_COOKIE, describeCookies } from "./lib/session.ts";

/** Renews a sign-in that has run out before the page is built, because a page cannot set cookies. */
export async function proxy(request: NextRequest) {
  if (request.cookies.has(ACCESS_COOKIE)) {
    return NextResponse.next();
  }
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  let tokens: Tokens | null;
  try {
    tokens = refreshToken ? await renewTokens(refreshToken) : null;
  } catch {
    // The API has failed, so the person is not signed out. The page fails too and tells them.
    return NextResponse.next();
  }
  if (!tokens) {
    // After a 303, the browser also asks for the page with GET if it has just sent a form.
    return NextResponse.redirect(new URL("/sign-in", request.url), 303);
  }
  const cookies = describeCookies(tokens);
  // The page reads the new tokens from this request; the browser keeps those of the response.
  cookies.forEach(({ name, value }) => request.cookies.set(name, value));
  const response = NextResponse.next({ request });
  cookies.forEach((cookie) => response.cookies.set(cookie));
  return response;
}

export const config = { matcher: "/((?!sign-in|_next/|icon.svg).*)" };
