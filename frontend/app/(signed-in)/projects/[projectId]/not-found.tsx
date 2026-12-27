import Link from "next/link";

export default function ProjectNotFound() {
  return (
    <>
      <h1 className="text-2xl font-semibold">Project not found</h1>
      <p className="mt-1 mb-4 text-slate-600">There is no such project within your access scope.</p>
      <Link href="/projects" className="text-blue-700 hover:underline">
        See your projects
      </Link>
    </>
  );
}
