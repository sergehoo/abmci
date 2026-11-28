import { BookOpen, PlayCircle } from "lucide-react";
import type { Bloc, Noeud } from "./types";

/** Rendu des blocs du texte enrichi — nœud par nœud, sans HTML injecté (même structure que l'API publique). */
function EnLigne({ noeuds }: { noeuds: Noeud[] }) {
  return (
    <>
      {noeuds.map((n, i) => {
        if (n.t === "lien")
          return (
            <a key={i} href={n.url} target="_blank" rel="noopener noreferrer nofollow" className="text-primary underline">
              {n.v}
            </a>
          );
        if (n.t === "ref")
          return (
            <a
              key={i}
              href={`/portail/bible/LSG/${encodeURIComponent(n.ref.livre)}/${n.ref.chapitre}#v${n.ref.verset}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-0.5 rounded bg-accent px-1 font-medium text-primary"
              title={`Lire ${n.v} dans la Bible`}
            >
              <BookOpen className="size-3" aria-hidden />
              {n.v}
            </a>
          );
        if (n.style === "gras") return <strong key={i}>{n.v}</strong>;
        if (n.style === "italique") return <em key={i}>{n.v}</em>;
        return <span key={i} className="whitespace-pre-line">{n.v}</span>;
      })}
    </>
  );
}

export function BlocsRendu({ blocs }: { blocs: Bloc[] }) {
  if (!blocs.length) return <p className="text-sm text-subtle">Rien à afficher.</p>;
  return (
    <div className="space-y-3 text-sm leading-relaxed text-foreground">
      {blocs.map((b, i) => {
        switch (b.type) {
          case "titre":
            return b.niveau === 2 ? (
              <h3 key={i} className="pt-2 text-base font-semibold">
                <EnLigne noeuds={b.contenu} />
              </h3>
            ) : (
              <h4 key={i} className="pt-1 font-semibold">
                <EnLigne noeuds={b.contenu} />
              </h4>
            );
          case "citation":
            return (
              <blockquote key={i} className="border-l-4 border-primary/40 pl-3 italic text-muted">
                <EnLigne noeuds={b.contenu} />
              </blockquote>
            );
          case "liste": {
            const Liste = b.ordonnee ? "ol" : "ul";
            return (
              <Liste key={i} className={b.ordonnee ? "list-decimal space-y-1 pl-5" : "list-disc space-y-1 pl-5"}>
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
              <figure key={i} className="overflow-hidden rounded-lg border border-border">
                {b.genre === "image" && b.image ? (
                  <img src={b.image} alt={b.legende} className="max-h-72 w-full object-cover" loading="lazy" />
                ) : b.video?.youtube_id ? (
                  <a
                    href={`https://www.youtube.com/watch?v=${b.video.youtube_id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="relative block"
                    aria-label={`Regarder la vidéo : ${b.legende}`}
                  >
                    <img src={`https://i.ytimg.com/vi/${b.video.youtube_id}/hqdefault.jpg`} alt="" className="max-h-72 w-full object-cover" />
                    <PlayCircle className="absolute inset-0 m-auto size-14 text-white drop-shadow" aria-hidden />
                  </a>
                ) : null}
                {b.legende && <figcaption className="px-3 py-2 text-xs text-muted">{b.legende}</figcaption>}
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
