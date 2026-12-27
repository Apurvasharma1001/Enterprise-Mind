"use client";

export default function ErrorPage({ retry }: { retry: () => void }) {
  return (
    <main className="mx-auto max-w-xl space-y-4 p-10">
      <h1 className="text-2xl font-semibold">This page could not be loaded</h1>
      <p>Check that the API of EnterpriseMind is running, then try again.</p>
      <button
        type="button"
        onClick={() => retry()}
        className="rounded-md bg-blue-700 px-4 py-2 font-medium text-white hover:bg-blue-800"
      >
        Try again
      </button>
    </main>
  );
}
