import { ApiError, postToApi } from "./client.ts";

export type Tokens = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
};

export async function logIn(email: string, password: string): Promise<Tokens> {
  const response = await postToApi("/api/auth/login", { email, password });
  return response.json();
}

/** Returns new tokens, or null if the refresh token has run out or its owner has signed out. */
export async function renewTokens(refreshToken: string): Promise<Tokens | null> {
  try {
    const response = await postToApi("/api/auth/refresh", { refresh_token: refreshToken });
    return await response.json();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return null;
    }
    throw error;
  }
}

export async function logOut(refreshToken: string): Promise<void> {
  await postToApi("/api/auth/logout", { refresh_token: refreshToken });
}
