"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { logIn, logOut, type Tokens } from "@/lib/api/auth";
import { ApiError, ApiUnreachable } from "@/lib/api/client";
import { ACCESS_COOKIE, REFRESH_COOKIE, describeCookies } from "@/lib/session";

export type SignInFailure = { email: string; reason: string };

export async function signIn(
  _previous: SignInFailure | null,
  form: FormData,
): Promise<SignInFailure> {
  const email = String(form.get("email"));
  let tokens: Tokens;
  try {
    tokens = await logIn(email, String(form.get("password")));
  } catch (error) {
    if (error instanceof ApiError) {
      return { email, reason: error.message };
    }
    if (error instanceof ApiUnreachable) {
      return { email, reason: "The API of EnterpriseMind does not answer. Is it running?" };
    }
    throw error;
  }
  const cookieStore = await cookies();
  describeCookies(tokens).forEach((cookie) => cookieStore.set(cookie));
  redirect("/");
}

export async function signOut(): Promise<void> {
  const cookieStore = await cookies();
  const refreshToken = cookieStore.get(REFRESH_COOKIE)?.value;
  cookieStore.delete(ACCESS_COOKIE);
  cookieStore.delete(REFRESH_COOKIE);
  try {
    if (refreshToken) {
      await logOut(refreshToken);
    }
  } catch (error) {
    // The browser forgets the tokens in any case, so the person is signed out here.
    if (!(error instanceof ApiUnreachable)) {
      throw error;
    }
  }
  redirect("/sign-in");
}
