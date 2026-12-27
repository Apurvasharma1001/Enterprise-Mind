"use client";

import { useActionState } from "react";

import { signIn } from "@/app/sign-in/actions";

const FIELD = "mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 font-normal";

export function SignInForm() {
  const [failure, submit, isPending] = useActionState(signIn, null);

  return (
    <form action={submit} className="space-y-4">
      <label className="block text-sm font-medium">
        Email
        <input
          type="email"
          name="email"
          autoComplete="username"
          required
          defaultValue={failure?.email}
          className={FIELD}
        />
      </label>
      <label className="block text-sm font-medium">
        Password
        <input
          type="password"
          name="password"
          autoComplete="current-password"
          required
          className={FIELD}
        />
      </label>
      {failure && (
        <p role="alert" className="text-sm text-red-700">
          {failure.reason}
        </p>
      )}
      <button
        disabled={isPending}
        className="w-full rounded-md bg-blue-700 px-4 py-2 font-medium text-white hover:bg-blue-800 disabled:opacity-60"
      >
        {isPending ? "Signing in" : "Sign in"}
      </button>
    </form>
  );
}
