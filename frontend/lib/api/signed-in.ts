import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

import { ACCESS_COOKIE } from "@/lib/session";

import { ApiError, getFromApi } from "./client";

/** Reads from the API as the signed-in person. The API alone decides what this person may see. */
export async function getAsSignedIn<Reply>(path: string): Promise<Reply> {
  const accessToken = (await cookies()).get(ACCESS_COOKIE)?.value ?? "";
  try {
    return await getFromApi<Reply>(path, accessToken);
  } catch (error) {
    if (error instanceof ApiError) {
      // For example, the person has been deactivated since they signed in.
      if (error.status === 401) {
        redirect("/sign-in");
      }
      // 404 stands for what does not exist and for what is hidden from the person, 422 for an
      // address that holds no possible id.
      if (error.status === 404 || error.status === 422) {
        notFound();
      }
    }
    throw error;
  }
}
