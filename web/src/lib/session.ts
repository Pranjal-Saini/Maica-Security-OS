"use client";
// Session context, kept free of the OIDC library so pages can import it during prerender.
import { createContext, useContext } from "react";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Session = {
  name: string;
  roles: string[];
  api: <T = unknown>(path: string, init?: RequestInit) => Promise<T>;
  download: (path: string, filename: string) => Promise<void>;
  signOut: () => void;
};

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const s = useContext(SessionContext);
  if (!s) throw new Error("useSession outside the app shell");
  return s;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function canAny(s: Session, ...roles: string[]) {
  return roles.some((r) => s.roles.includes(r));
}
