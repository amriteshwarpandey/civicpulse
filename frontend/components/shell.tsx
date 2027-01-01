"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSession } from "./session";

export function Shell({ children }: { children: React.ReactNode }) {
  const { user, signOut } = useSession();
  const pathname = usePathname();
  const staff = user?.role === "staff" || user?.role === "admin";
  const tabs: [string, string][] = [["/", "Map"], ["/city", "City figures"]];
  if (user) tabs.push(["/mine", "My reports"]);
  if (staff) tabs.push(["/work", "Work list"]);
  if (user?.role === "admin") tabs.push(["/people", "People"]);

  return (
    <div className="flex min-h-dvh flex-col">
      {/* A gantry sign has a white line just inside its edge. */}
      <header className="bg-gantry p-1.5 text-white">
        <div className="flex flex-wrap items-center gap-x-7 gap-y-1 rounded-md border-2 border-white px-4 py-2">
          <Link href="/" className="pt-0.5 text-2xl font-extrabold tracking-tight focus-visible:outline-white">
            CivicPulse
          </Link>
          <nav aria-label="Main" className="flex flex-wrap gap-x-5 pt-1">
            {tabs.map(([href, label]) => (
              <Link
                key={href}
                href={href}
                aria-current={pathname === href ? "page" : undefined}
                className="border-b-[3px] border-transparent font-semibold hover:border-white/50 focus-visible:outline-white aria-[current=page]:border-warning"
              >
                {label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            {user && (
              <button className="link pt-1 focus-visible:outline-white" title={user.email} onClick={() => void signOut()}>
                Sign out
              </button>
            )}
            {user === null && pathname !== "/login" && (
              <Link className="link pt-1 focus-visible:outline-white" href="/login">
                Sign in
              </Link>
            )}
            <Link className="button warn focus-visible:outline-white" href="/report">
              Report a fault
            </Link>
          </div>
        </div>
      </header>
      {children}
    </div>
  );
}

export function Page({ title, children, wide }: { title?: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <main className={`mx-auto w-full px-4 pb-20 pt-8 sm:px-6 ${wide ? "max-w-6xl" : "max-w-3xl"}`}>
      {title && <h1 className="mb-6">{title}</h1>}
      {children}
    </main>
  );
}

export function Problem({ message }: { message: string | undefined }) {
  return message ? (
    <p role="alert" className="error">
      {message}
    </p>
  ) : null;
}
