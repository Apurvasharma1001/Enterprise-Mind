import { signOut } from "@/app/sign-in/actions";
import { Menu } from "@/components/Menu";
import { getMe, listDepartments, listTeams } from "@/lib/api/hierarchy";
import { describePosition } from "@/lib/organization";

export default async function SignedInLayout({ children }: LayoutProps<"/">) {
  const [me, departments, teams] = await Promise.all([getMe(), listDepartments(), listTeams()]);

  return (
    <div className="min-h-screen md:grid md:grid-cols-[14rem_minmax(0,1fr)]">
      <header className="flex flex-col gap-4 border-slate-200 bg-slate-50 p-4 max-md:border-b md:sticky md:top-0 md:h-screen md:border-r">
        <p className="px-3 font-semibold">EnterpriseMind</p>
        <Menu />
        <div className="border-t border-slate-200 px-3 pt-4 text-sm md:mt-auto">
          <p className="font-medium">{me.full_name}</p>
          <p className="text-slate-600">{describePosition(me, departments, teams)}</p>
          <form action={signOut}>
            <button className="mt-2 text-blue-700 hover:underline">Sign out</button>
          </form>
        </div>
      </header>
      <main className="p-6 md:p-10">{children}</main>
    </div>
  );
}
