import type { Metadata } from "next";

import { SignInForm } from "@/components/SignInForm";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-sm rounded-lg border border-slate-200 bg-white p-8">
        <h1 className="text-xl font-semibold">EnterpriseMind</h1>
        <p className="mt-1 mb-6 text-slate-600">Sign in to see the projects of your teams.</p>
        <SignInForm />
      </div>
    </main>
  );
}
