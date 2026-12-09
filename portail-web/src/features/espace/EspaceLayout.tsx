import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Baby, Bot, BookOpen, CalendarHeart, BookOpenCheck, Briefcase, Compass, GraduationCap, CalendarCheck, Handshake, HandHeart, HeartHandshake, Home, LifeBuoy, LogOut, MessagesSquare, Mic, Newspaper, NotebookPen, Sparkles, Store, Ticket } from "lucide-react";
import { useEffect, useRef } from "react";
import { Navigate, NavLink, Outlet, useLocation } from "react-router";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/primitives";
import { api, ensureCsrf } from "@/lib/api";
import { useMembre } from "@/lib/queries";
import type { Espaces } from "@/lib/types";
import { cn } from "@/lib/utils";

const ONGLETS: { to: string; label: string; icone: typeof Home; espace?: keyof Espaces }[] = [
  { to: "/espace", label: "Accueil", icone: Home },
  { to: "/espace/fil", label: "Communauté", icone: Newspaper, espace: "fil" },
  { to: "/espace/invitations", label: "Mes invitations", icone: CalendarHeart },
  { to: "/espace/prieres", label: "Prières", icone: Sparkles, espace: "prieres" },
  { to: "/espace/parcours", label: "Parcours", icone: BookOpen, espace: "parcours" },
  { to: "/espace/journal", label: "Journal", icone: NotebookPen, espace: "journal" },
  { to: "/espace/salons", label: "Salons de prière", icone: Mic, espace: "salons_priere" },
  { to: "/espace/messages", label: "Messages", icone: MessagesSquare, espace: "messagerie" },
  { to: "/espace/rendez-vous", label: "Rendez-vous", icone: CalendarCheck, espace: "rendez_vous" },
  { to: "/espace/dons", label: "Dons", icone: HandHeart, espace: "dons" },
  { to: "/espace/entraide", label: "Entraide", icone: HeartHandshake, espace: "entraide" },
  { to: "/espace/solidarite", label: "Solidarité", icone: LifeBuoy, espace: "solidarite" },
  { to: "/espace/benevolat", label: "Bénévolat", icone: Handshake, espace: "benevolat" },
  { to: "/espace/billets", label: "Mes billets", icone: Ticket, espace: "billets" },
  { to: "/espace/academy", label: "Mes cours", icone: GraduationCap, espace: "academy" },
  { to: "/espace/quiz", label: "Quiz", icone: BookOpenCheck, espace: "quiz" },
  { to: "/espace/kids", label: "Kids", icone: Baby, espace: "kids" },
  { to: "/espace/mentorat", label: "Mentorat", icone: Compass, espace: "mentorat" },
  { to: "/espace/assistant", label: "Assistant", icone: Bot, espace: "assistant" },
  { to: "/espace/emploi", label: "Emploi", icone: Briefcase, espace: "emploi" },
  { to: "/espace/business", label: "Business", icone: Store, espace: "business" },
];

export function useEspaceOuvert(espace: keyof Espaces) {
  return Boolean(useMembre().data?.espaces?.[espace]);
}

export default function EspaceLayout() {
  const membre = useMembre();
  const qc = useQueryClient();
  const { pathname, search } = useLocation();
  const deconnexion = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api("/portail/auth/deconnexion/", { method: "POST" });
    },
    onSuccess: () => {
      qc.setQueryData(["membre"], null);
      // Aucune donnée privée ne reste en mémoire après la déconnexion
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "public" && q.queryKey[0] !== "membre" });
    },
  });

  // Sur mobile la barre d'onglets défile : l'onglet de la page courante est ramené dans le champ
  const nav = useRef<HTMLElement>(null);
  const connecte = !!membre.data;
  useEffect(() => {
    nav.current?.querySelector('[aria-current="page"]')?.scrollIntoView?.({ block: "nearest", inline: "center" });
  }, [pathname, connecte]);

  if (membre.isPending) return <Skeleton className="h-64 w-full" />;
  if (!membre.data) return <Navigate to={`/connexion?suite=${encodeURIComponent(pathname + search)}`} replace />;
  const m = membre.data;
  const onglets = ONGLETS.filter((o) => !o.espace || m.espaces?.[o.espace]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Bonjour {m.prenom || m.email}</h1>
          {m.eglise && <p className="text-muted">{m.eglise.nom}</p>}
        </div>
        <Button variant="outline" onClick={() => deconnexion.mutate()} disabled={deconnexion.isPending}>
          <LogOut /> Se déconnecter
        </Button>
      </header>
      <nav ref={nav} aria-label="Mon espace" className="-mx-4 overflow-x-auto px-4">
        <ul className="flex min-w-max gap-1 rounded-xl border border-border bg-surface p-1">
          {onglets.map((o) => (
            <li key={o.to}>
              <NavLink
                to={o.to}
                end={o.to === "/espace"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium",
                    isActive ? "bg-accent text-primary" : "text-muted hover:bg-surface-muted hover:text-foreground",
                  )
                }
              >
                <o.icone className="size-4" aria-hidden /> {o.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <Outlet />
    </div>
  );
}

/** Espace fermé par un flag (ou sans assemblée pour l'entraide) : message clair plutôt qu'un écran vide. */
export function EspaceFerme({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <div className="rounded-(--radius-card) border border-border bg-surface p-8 text-center">
      <h2 className="text-lg font-semibold text-foreground">{titre}</h2>
      <p className="mx-auto mt-2 max-w-md text-sm text-muted">{children}</p>
    </div>
  );
}
