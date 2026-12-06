// Keycloak redirects here after sign-in; the app shell completes the code exchange.
export default function Callback() {
  return <p className="text-muted-foreground">Signing in…</p>;
}
