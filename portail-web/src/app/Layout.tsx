import { Menu, UserRound, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, ScrollRestoration, useLocation } from "react-router";
import { MiniSalle } from "@/features/salons/MiniSalle";
import { SalleProvider } from "@/features/salons/salle";
import { useAccueil, useMembre } from "@/lib/queries";
import { cn } from "@/lib/utils";

const ENTREES: { to: string; label: string; alternative?: string }[] = [
  { to: "/evenements", label: "Événements" },
  { to: "/assemblees", label: "Assemblées" },
  { to: "/formations", label: "Formations" },
  { to: "/predications", label: "Prédications", alternative: "/mediatheque" },
  { to: "/bible", label: "Bible" },
  { to: "/decouvrir", label: "Découvrir" },
];

/** La médiathèque, une fois ouverte, remplace l'entrée « Prédications » (qui reste accessible depuis elle). */
function useNav() {
  const accueil = useAccueil().data;
  const mediatheque = accueil?.mediatheque;
  const entrees = ENTREES.map((e) => (e.alternative && mediatheque ? { to: e.alternative, label: "Médiathèque" } : e));
  if (accueil?.modules?.eglise) entrees.splice(0, 0, { to: "/eglise", label: "Notre Église" });
  if (accueil?.modules?.emploi) entrees.push({ to: "/emploi", label: "Emploi" });
  if (accueil?.modules?.annuaire) entrees.push({ to: "/annuaire", label: "Annuaire" });
  if (accueil?.modules?.academy) entrees.push({ to: "/academy", label: "Academy" });
  return entrees;
}

function lienNav({ isActive }: { isActive: boolean }) {
  return cn(
    "rounded-lg px-3 py-2 text-sm font-medium transition-colors",
    isActive ? "bg-accent text-primary" : "text-muted hover:bg-surface-muted hover:text-foreground",
  );
}

export function Layout() {
  const [ouvert, setOuvert] = useState(false);
  const { pathname } = useLocation();
  const membre = useMembre();
  const accueil = useAccueil();
  const NAV = useNav();
  useEffect(() => setOuvert(false), [pathname]);

  return (
    <SalleProvider>
    <div className="flex min-h-full flex-col">
      <a href="#contenu" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        Aller au contenu
      </a>
      {accueil.data?.apercu && (
        <p className="bg-warning px-4 py-1.5 text-center text-xs font-medium text-white">
          Aperçu réservé à l'équipe Communication — le portail n'est pas encore ouvert au public.
        </p>
      )}
      <header className="sticky top-0 z-20 border-b border-border bg-surface/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4">
          <Link to="/" className="flex items-center gap-2.5" aria-label="ABMCI — accueil">
            <img src="/portail/icons/icon-192.png" alt="" className="size-9 rounded-lg" />
            <span className="leading-tight">
              <span className="block text-base font-bold text-foreground">ABMCI</span>
              <span className="block text-xs text-muted">Alliance Connect</span>
            </span>
          </Link>
          <nav aria-label="Navigation principale" className="ml-auto hidden items-center gap-1 md:flex">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} className={lienNav}>
                {n.label}
              </NavLink>
            ))}
          </nav>
          <Link
            to={membre.data ? "/espace" : "/connexion"}
            className="ml-auto inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-fg hover:opacity-90 md:ml-2"
          >
            <UserRound className="size-4" aria-hidden />
            <span className="hidden sm:inline">{membre.data ? membre.data.prenom || "Mon espace" : "Mon espace"}</span>
          </Link>
          <button
            type="button"
            className="rounded-lg p-2 text-foreground hover:bg-surface-muted md:hidden"
            aria-expanded={ouvert}
            aria-controls="menu-mobile"
            aria-label={ouvert ? "Fermer le menu" : "Ouvrir le menu"}
            onClick={() => setOuvert((o) => !o)}
          >
            {ouvert ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
        {ouvert && (
          <nav id="menu-mobile" aria-label="Navigation principale" className="border-t border-border px-4 py-2 md:hidden">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} className={({ isActive }) => cn(lienNav({ isActive }), "block")}>
                {n.label}
              </NavLink>
            ))}
          </nav>
        )}
      </header>

      <main id="contenu" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-border bg-surface">
        <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 text-sm sm:grid-cols-3">
          <div className="space-y-1">
            <p className="font-semibold text-foreground">ABMCI — Alliance Connect</p>
            <p className="text-muted">La communauté de l'ABMCI, ses assemblées et ses rendez-vous.</p>
            <Contact />
          </div>
          <nav aria-label="Pied de page" className="flex flex-col gap-1.5">
            {NAV.map((n) => (
              <Link key={n.to} to={n.to} className="text-muted hover:text-foreground">
                {n.label}
              </Link>
            ))}
          </nav>
          <LiensApplication />
        </div>
      </footer>
      <ScrollRestoration />
      <MiniSalle />
    </div>
    </SalleProvider>
  );
}

export function LiensApplication({ titre = "L'application Alliance Connect" }: { titre?: string }) {
  const app = useAccueil().data?.application;
  if (!app?.android && !app?.ios) return null;
  return (
    <div className="space-y-2">
      <p className="font-semibold text-foreground">{titre}</p>
      <div className="flex flex-wrap gap-2">
        {app.android && (
          <a href={app.android} target="_blank" rel="noopener noreferrer" className="rounded-lg border border-border px-3 py-2 font-medium hover:bg-surface-muted">
            Google Play
          </a>
        )}
        {app.ios && (
          <a href={app.ios} target="_blank" rel="noopener noreferrer" className="rounded-lg border border-border px-3 py-2 font-medium hover:bg-surface-muted">
            App Store
          </a>
        )}
      </div>
    </div>
  );
}

function Contact() {
  const c = useAccueil().data?.contact;
  if (!c) return null;
  const reseaux = [
    ["Facebook", c.facebook],
    ["YouTube", c.youtube],
  ].filter(([, url]) => url && /^https:\/\//.test(url)) as [string, string][];
  return (
    <address className="space-y-0.5 pt-2 not-italic text-muted">
      {c.adresse && <p>{c.adresse}</p>}
      {c.telephone && (
        <p>
          <a href={`tel:${c.telephone.replace(/[^+\d]/g, "")}`} className="hover:text-foreground">
            {c.telephone}
          </a>
        </p>
      )}
      {c.email && (
        <p>
          <a href={`mailto:${c.email}`} className="hover:text-foreground">
            {c.email}
          </a>
        </p>
      )}
      {reseaux.length > 0 && (
        <p className="flex gap-3 pt-1">
          {reseaux.map(([nom, url]) => (
            <a key={nom} href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">
              {nom}
            </a>
          ))}
        </p>
      )}
    </address>
  );
}
