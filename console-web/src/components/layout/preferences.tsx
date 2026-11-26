import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Session } from "@/lib/types";

/** Préférences d'affichage (ADM-13) gardées dans le navigateur ; jamais de données métier. */
function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* stockage indisponible : préférence non conservée */
  }
}

export type Theme = "light" | "dark" | "system";

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(() => (read("console.theme") as Theme) ?? "system");
  useEffect(() => {
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && !!media?.matches);
      document.documentElement.classList.toggle("dark", dark);
    };
    apply();
    write("console.theme", theme === "system" ? null : theme);
    media?.addEventListener?.("change", apply);
    return () => media?.removeEventListener?.("change", apply);
  }, [theme]);
  return [theme, setTheme] as const;
}

export function useSidebarCollapsed() {
  const [collapsed, setCollapsed] = useState(() => read("console.sidebar") === "collapsed");
  useEffect(() => write("console.sidebar", collapsed ? "collapsed" : null), [collapsed]);
  return [collapsed, setCollapsed] as const;
}

/** Sélecteur de périmètre : assemblée courante (null = toutes, si droits nationaux). */
type ScopeCtx = { eglise: number | null; setEglise: (id: number | null) => void };
const Scope = createContext<ScopeCtx>({ eglise: null, setEglise: () => {} });

export function ScopeProvider({ session, children }: { session: Session; children: ReactNode }) {
  const allowed = useMemo(() => new Set(session.eglises.map((e) => e.id)), [session.eglises]);
  const initial = () => {
    const saved = Number(read("console.scope"));
    if (saved && allowed.has(saved)) return saved;
    return session.national || session.eglises.length !== 1 ? null : session.eglises[0].id;
  };
  const [eglise, setState] = useState<number | null>(initial);
  const setEglise = (id: number | null) => {
    if (id !== null && !allowed.has(id)) return;
    setState(id);
    write("console.scope", id === null ? null : String(id));
  };
  return <Scope.Provider value={{ eglise, setEglise }}>{children}</Scope.Provider>;
}

export const useScope = () => useContext(Scope);
