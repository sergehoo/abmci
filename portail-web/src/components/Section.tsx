import type { ReactNode } from "react";
import { Link } from "react-router";

export function Section({ titre, lien, children }: { titre: string; lien?: { to: string; label: string }; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <div className="flex items-end justify-between gap-4">
        <h2 className="text-xl font-bold text-foreground">{titre}</h2>
        {lien && (
          <Link to={lien.to} className="shrink-0 whitespace-nowrap text-sm font-medium text-primary hover:underline">
            {lien.label}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

export function PageTitre({ titre, sousTitre, children }: { titre: string; sousTitre?: string; children?: ReactNode }) {
  return (
    <header className="space-y-2 pb-2">
      <h1 className="text-2xl font-bold text-foreground sm:text-3xl">{titre}</h1>
      {sousTitre && <p className="max-w-2xl text-muted">{sousTitre}</p>}
      {children}
    </header>
  );
}
