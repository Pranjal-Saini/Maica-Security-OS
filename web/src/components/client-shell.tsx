"use client";
// The authenticated app renders only in the browser: the OIDC library and sessionStorage don't exist
// during the static build, so the shell module is not even imported there.
import dynamic from "next/dynamic";

const AppShell = dynamic(() => import("./app-shell"), {
  ssr: false,
  loading: () => <p className="p-8 text-muted-foreground">Loading…</p>,
});

export default function ClientShell({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
