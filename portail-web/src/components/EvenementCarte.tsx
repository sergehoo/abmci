import { CalendarDays, MapPin } from "lucide-react";
import { Link } from "react-router";
import type { EvenementResume } from "@/lib/types";
import { formatPlage, pastilleDate } from "@/lib/utils";

export function EvenementCarte({ e }: { e: EvenementResume }) {
  const p = pastilleDate(e.debut);
  return (
    <Link
      to={`/evenements/${e.code}`}
      className="group flex overflow-hidden rounded-(--radius-card) border border-border bg-surface transition-shadow hover:shadow-md"
    >
      {e.banniere ? (
        <img src={e.banniere} alt="" loading="lazy" className="h-auto w-28 shrink-0 object-cover sm:w-36" />
      ) : (
        <div aria-hidden className="flex w-20 shrink-0 flex-col items-center justify-center bg-accent text-primary">
          <span className="text-2xl font-bold leading-none">{p.jour}</span>
          <span className="text-xs uppercase">{p.mois}</span>
        </div>
      )}
      <div className="min-w-0 flex-1 space-y-1 p-4">
        {e.type && <p className="text-xs font-medium uppercase tracking-wide text-primary">{e.type}</p>}
        <h3 className="font-semibold text-foreground group-hover:underline">{e.titre}</h3>
        <p className="flex items-center gap-1.5 text-sm text-muted">
          <CalendarDays className="size-4 shrink-0" aria-hidden /> {formatPlage(e.debut, e.fin)}
        </p>
        {(e.lieu || e.eglise) && (
          <p className="flex items-center gap-1.5 text-sm text-muted">
            <MapPin className="size-4 shrink-0" aria-hidden />
            <span className="truncate">{[e.lieu, e.eglise?.nom].filter(Boolean).join(" · ")}</span>
          </p>
        )}
      </div>
    </Link>
  );
}
