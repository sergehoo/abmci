import {
  BookOpen,
  CalendarDays,
  Church,
  Contact,
  Eye,
  Flag,
  HandHeart,
  History,
  Landmark,
  LibraryBig,
  Map,
  Megaphone,
  Network,
  PlayCircle,
  Tv,
  Users,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router";
import type { Bloc, Noeud } from "./types";

/** Icônes des rubriques (noms communs à l'application Flutter). */
export const ICONES: Record<string, LucideIcon> = {
  history: History,
  church: Church,
  visibility: Eye,
  flag: Flag,
  menu_book: BookOpen,
  groups: Users,
  account_tree: Network,
  diversity_3: HandHeart,
  map: Map,
  event: CalendarDays,
  live_tv: Tv,
  campaign: Megaphone,
  local_library: LibraryBig,
  contact_phone: Contact,
  waving_hand: HandHeart,
};
export const iconeDe = (nom: string) => ICONES[nom] ?? Landmark;

/** Lien vers le passage dans la Bible du portail (le verset est mis en évidence). */
export const cheminReference = (ref: { livre: string; chapitre: number; verset: number }) =>
  `/bible/LSG/${encodeURIComponent(ref.livre)}/${ref.chapitre}#v${ref.verset}`;

function EnLigne({ noeuds }: { noeuds: Noeud[] }) {
  return (
    <>
      {noeuds.map((n, i) => {
        if (n.t === "lien") {
          const externe = !n.url.startsWith("mailto:") && !n.url.startsWith("tel:");
          return (
            <a key={i} href={n.url} className="font-medium text-primary underline-offset-2 hover:underline" {...(externe ? { target: "_blank", rel: "noopener noreferrer nofollow" } : {})}>
              {n.v}
            </a>
          );
        }
        if (n.t === "ref")
          return (
            <Link
              key={i}
              to={cheminReference(n.ref)}
              className="inline-flex items-baseline gap-1 rounded-md bg-accent px-1.5 py-0.5 text-[0.95em] font-medium text-primary hover:underline"
              title={`Lire ${n.v} dans la Bible`}
            >
              <BookOpen className="size-3.5 self-center" aria-hidden />
              {n.v}
            </Link>
          );
        if (n.style === "gras") return <strong key={i} className="font-semibold text-foreground">{n.v}</strong>;
        if (n.style === "italique") return <em key={i}>{n.v}</em>;
        return (
          <span key={i} className="whitespace-pre-line">
            {n.v}
          </span>
        );
      })}
    </>
  );
}

/** Texte enrichi rendu nœud par nœud : aucun HTML injecté. */
export function Blocs({ blocs }: { blocs: Bloc[] }) {
  return (
    <div className="space-y-4 text-[1.02rem] leading-relaxed text-foreground/90">
      {blocs.map((b, i) => {
        switch (b.type) {
          case "titre":
            return b.niveau === 2 ? (
              <h2 key={i} className="pt-2 text-xl font-bold text-foreground">
                <EnLigne noeuds={b.contenu} />
              </h2>
            ) : (
              <h3 key={i} className="pt-1 text-lg font-semibold text-foreground">
                <EnLigne noeuds={b.contenu} />
              </h3>
            );
          case "citation":
            return (
              <blockquote key={i} className="rounded-r-xl border-l-4 border-primary bg-accent/50 px-4 py-3 italic text-foreground">
                <EnLigne noeuds={b.contenu} />
              </blockquote>
            );
          case "liste": {
            const Liste = b.ordonnee ? "ol" : "ul";
            return (
              <Liste key={i} className={b.ordonnee ? "list-decimal space-y-2 pl-6" : "list-disc space-y-2 pl-6"}>
                {b.elements.map((el, j) => (
                  <li key={j}>
                    <EnLigne noeuds={el} />
                  </li>
                ))}
              </Liste>
            );
          }
          case "media":
            return (
              <figure key={i} className="overflow-hidden rounded-(--radius-card) border border-border bg-surface">
                {b.genre === "image" && b.image ? (
                  <img src={b.image} alt={b.legende} loading="lazy" className="max-h-[28rem] w-full object-cover" />
                ) : b.video ? (
                  <a href={b.video.url} target="_blank" rel="noopener noreferrer" className="group relative block" aria-label={`Regarder sur YouTube : ${b.legende}`}>
                    <img src={b.video.miniature} alt="" loading="lazy" className="aspect-video w-full object-cover" />
                    <span className="absolute inset-0 grid place-items-center bg-black/25 transition group-hover:bg-black/35">
                      <PlayCircle className="size-16 text-white drop-shadow-lg" aria-hidden />
                    </span>
                  </a>
                ) : null}
                {(b.legende || b.credit) && (
                  <figcaption className="px-4 py-2 text-sm text-muted">
                    {b.legende}
                    {b.credit ? <span className="text-subtle"> — {b.credit}</span> : null}
                  </figcaption>
                )}
              </figure>
            );
          default:
            return (
              <p key={i}>
                <EnLigne noeuds={b.contenu} />
              </p>
            );
        }
      })}
    </div>
  );
}
