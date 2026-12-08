import * as Dialog from "@radix-ui/react-dialog";
import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, Menu as MenuIcon, Monitor, Moon, Search, Sun, WifiOff } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet } from "react-router";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/primitives";
import { useLogout } from "@/features/auth/session";
import type { Session } from "@/lib/types";
import { cn } from "@/lib/utils";
import { CommandPalette } from "./CommandPalette";
import { ScopeProvider, useScope, useSidebarCollapsed, useTheme, type Theme } from "./preferences";
import { Sidebar } from "./Sidebar";

function useOnline() {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

function ScopeSelect({ session }: { session: Session }) {
  const { eglise, setEglise } = useScope();
  if (session.eglises.length === 0) return null;
  if (!session.national && session.eglises.length === 1) {
    return <span className="hidden truncate text-sm text-muted sm:block">{session.eglises[0].name}</span>;
  }
  return (
    <Select
      aria-label="Périmètre"
      value={eglise ?? ""}
      onChange={(e) => setEglise(e.target.value ? Number(e.target.value) : null)}
      className="max-w-[11rem] sm:max-w-[16rem]"
    >
      {(session.national || session.eglises.length > 1) && (
        <option value="">{session.national ? "Toutes les assemblées" : "Mes assemblées"}</option>
      )}
      {session.eglises.map((e) => (
        <option key={e.id} value={e.id}>
          {e.name}
        </option>
      ))}
    </Select>
  );
}

const THEMES: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Clair", icon: Sun },
  { value: "dark", label: "Sombre", icon: Moon },
  { value: "system", label: "Système", icon: Monitor },
];

function UserMenu({ session }: { session: Session }) {
  const logout = useLogout();
  const [theme, setTheme] = useTheme();
  const item = "flex cursor-default items-center gap-2 rounded-md px-2 py-1.5 text-sm outline-none data-highlighted:bg-surface-muted";
  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <button
          type="button"
          aria-label={`Compte : ${session.user.name}`}
          className="grid size-9 place-items-center rounded-full bg-accent text-sm font-semibold text-primary"
        >
          {session.user.initials}
        </button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" sideOffset={8} className="z-50 w-64 rounded-xl border border-border bg-surface p-1.5 shadow-lg">
          <div className="px-2 py-2">
            <p className="truncate text-sm font-medium">{session.user.name}</p>
            <p className="truncate text-xs text-subtle">{session.user.email}</p>
          </div>
          <Menu.Separator className="my-1 h-px bg-border" />
          <Menu.Label className="px-2 pt-1 text-xs text-subtle">Thème</Menu.Label>
          <Menu.RadioGroup value={theme} onValueChange={(v) => setTheme(v as Theme)}>
            {THEMES.map(({ value, label, icon: Icon }) => (
              <Menu.RadioItem key={value} value={value} className={cn(item, theme === value && "text-primary")}>
                <Icon className="size-4" /> {label}
              </Menu.RadioItem>
            ))}
          </Menu.RadioGroup>
          <Menu.Separator className="my-1 h-px bg-border" />
          <Menu.Item className={item} onSelect={() => logout.mutate()}>
            <LogOut className="size-4" /> Se déconnecter
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

/** Droits limités au tableau de bord et au paramétrage : rien d'autre à administrer dans la console. */
export function techniqueSeulement(session: Session) {
  const codes = Object.keys(session.permissions);
  return codes.length > 0 && codes.every((p) => p.startsWith("dashboard.") || p.startsWith("parametres."));
}

export function AppShell({ session }: { session: Session }) {
  const [collapsed, setCollapsed] = useSidebarCollapsed();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const online = useOnline();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <ScopeProvider session={session}>
      <div className="flex h-full">
        <aside
          className={cn(
            "console-sidebar hidden shrink-0 transition-[width] lg:block",
            collapsed ? "w-16" : "w-64",
          )}
        >
          <Sidebar navigation={session.navigation} collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
        </aside>

        <Dialog.Root open={drawer} onOpenChange={setDrawer}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40 lg:hidden" />
            <Dialog.Content aria-describedby={undefined} className="console-sidebar fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] shadow-xl lg:hidden">
              <Dialog.Title className="sr-only">Menu</Dialog.Title>
              <Sidebar navigation={session.navigation} collapsed={false} onNavigate={() => setDrawer(false)} />
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-border bg-surface/90 px-3 backdrop-blur sm:px-5">
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Ouvrir le menu" onClick={() => setDrawer(true)}>
              <MenuIcon />
            </Button>
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-lg border border-border bg-surface-muted px-3 text-sm text-subtle sm:max-w-xs"
            >
              <Search className="size-4 shrink-0" />
              <span className="truncate">Aller à une page…</span>
              <kbd className="ml-auto hidden rounded border border-border px-1.5 text-[11px] sm:inline">Ctrl K</kbd>
            </button>
            <div className="ml-auto flex items-center gap-2">
              <ScopeSelect session={session} />
              <UserMenu session={session} />
            </div>
          </header>

          {!online && (
            <div role="status" className="flex items-center gap-2 bg-warning/15 px-5 py-2 text-sm text-warning">
              <WifiOff className="size-4" /> Hors connexion : les données affichées peuvent ne plus être à jour.
            </div>
          )}
          {session.legacy_access && (
            <div role="note" className="border-b border-amber-200 bg-amber-50 px-5 py-2 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
              {session.user.is_superuser ? (
                <>
                  Accès transitoire : votre compte super-utilisateur n'a pas encore de rôle dans la console (seuls les
                  modules de l'ancien back-office sont visibles).{" "}
                  <Link to="/parametres/attributions" className="font-semibold underline underline-offset-2">
                    Attribuez-vous un rôle
                  </Link>{" "}
                  : Administrateur national pour tous les modules, Pasteur (par assemblée) pour la pastorale.
                </>
              ) : (
                <>
                  Accès transitoire : vos droits reprennent ceux de l'ancien back-office. Demandez à un
                  super-administrateur de vous attribuer un rôle.
                </>
              )}
            </div>
          )}

          {!session.legacy_access && techniqueSeulement(session) && (
            // Rôle « Super administrateur » seul : paramétrage technique uniquement (séparation des accès, §7.3) —
            // sans ce message la console paraît vide
            <div role="note" className="border-b border-amber-200 bg-amber-50 px-5 py-2 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
              Votre rôle ne donne accès qu'au paramétrage technique (le rôle « Super administrateur » n'ouvre ni les
              fidèles, ni la pastorale, ni les finances).{" "}
              {session.permissions["parametres.view"] ? (
                <>
                  <Link to="/parametres/attributions" className="font-semibold underline underline-offset-2">
                    Ajoutez-vous un rôle d'administration
                  </Link>{" "}
                  : Administrateur national pour tous les modules, Pasteur (par assemblée) pour la pastorale.
                </>
              ) : (
                <>Demandez à un super-administrateur de vous attribuer un rôle d'administration.</>
              )}
            </div>
          )}

          <main className="console-main flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
      <CommandPalette navigation={session.navigation} open={palette} onOpenChange={setPalette} />
    </ScopeProvider>
  );
}
