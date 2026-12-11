"use client";
// Browser-only shell: Keycloak login (OIDC authorization code + PKCE), session context, navigation.
// Tokens live in sessionStorage (oidc-client-ts default) and are refreshed silently.
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { UserManager, type User } from "oidc-client-ts";
import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { API_URL, ApiError, SessionContext, type Session } from "@/lib/session";

const origin = typeof window !== "undefined" ? window.location.origin : "";
const manager = new UserManager({
  authority: process.env.NEXT_PUBLIC_OIDC_AUTHORITY ?? "http://localhost:8080/realms/securityos",
  client_id: process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "sos-web",
  redirect_uri: `${origin}/callback/`,
  post_logout_redirect_uri: `${origin}/`,
  response_type: "code",
  scope: "openid",
  automaticSilentRenew: true,
});

const NAV = [
  ["/", "Overview"],
  ["/assessment", "Assessment"],
  ["/data-map", "Data map"],
  ["/inventory", "Inventory"],
  ["/vendors", "Vendors"],
  ["/requests", "Rights requests"],
  ["/breaches", "Breaches"],
  ["/notices", "Notice & consent"],
  ["/policies", "Policies"],
  ["/reports", "Audit & reports"],
  ["/integrations", "Integrations"],
  ["/settings", "Settings"],
] as const;

function rolesOf(user: User): string[] {
  const payload = JSON.parse(atob(user.access_token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
  return payload?.realm_access?.roles ?? [];
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        if (window.location.pathname.startsWith("/callback")) {
          const u = await manager.signinRedirectCallback();
          if (live) setUser(u);
          router.replace((u.state as string) || "/");
          return;
        }
        const u = await manager.getUser();
        if (u && !u.expired) {
          if (live) setUser(u);
        } else {
          await manager.signinRedirect({ state: pathname + window.location.search });
        }
      } catch (e) {
        if (live) setError(String(e));
      }
    })();
    const onLoaded = (u: User) => setUser(u);
    manager.events.addUserLoaded(onLoaded);
    return () => {
      live = false;
      manager.events.removeUserLoaded(onLoaded);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const session = useMemo<Session | null>(() => {
    if (!user) return null;
    const api = async <T,>(path: string, init: RequestInit = {}): Promise<T> => {
      const r = await fetch(API_URL + path, {
        ...init,
        headers: { authorization: `Bearer ${user.access_token}`, "content-type": "application/json", ...init.headers },
      });
      if (r.status === 401) await manager.signinRedirect({ state: window.location.pathname + window.location.search });
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new ApiError(r.status, typeof body.detail === "string" ? body.detail : `Request failed (${r.status})`);
      }
      return (r.status === 204 ? null : await r.json()) as T;
    };
    const download = async (path: string, filename: string) => {
      const r = await fetch(API_URL + path, { headers: { authorization: `Bearer ${user.access_token}` } });
      if (!r.ok) throw new ApiError(r.status, `Download failed (${r.status})`);
      const url = URL.createObjectURL(await r.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: filename });
      a.click();
      URL.revokeObjectURL(url);
    };
    return {
      name: (user.profile.email as string) ?? user.profile.sub,
      roles: rolesOf(user),
      api,
      download,
      signOut: () => manager.signoutRedirect(),
    };
  }, [user]);

  if (error) return <p className="p-8 text-destructive">Sign-in failed: {error}</p>;
  if (!session) return <p className="p-8 text-muted-foreground">Signing in…</p>;

  return (
    <SessionContext.Provider value={session}>
      <div className="min-h-screen">
        <header className="border-b">
          <div className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3">
            <span className="whitespace-nowrap font-semibold">Security OS</span>
            <nav className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {NAV.map(([href, label]) => (
                <Link key={href} href={href} prefetch={false}
                      className={pathname === href || (href !== "/" && pathname.startsWith(href))
                        ? "whitespace-nowrap font-medium text-foreground" : "whitespace-nowrap text-muted-foreground hover:text-foreground"}>
                  {label}
                </Link>
              ))}
            </nav>
            <span className="ml-auto text-sm text-muted-foreground">{session.name}</span>
            <Button variant="outline" size="sm" onClick={session.signOut}>Sign out</Button>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </div>
    </SessionContext.Provider>
  );
}
