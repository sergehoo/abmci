// Cartes des contenus partagés (portail) : carte biblique premium (six fonds de la charte, versets numérotés,
// référence, version, commentaire, mention de licence, « Lire le chapitre complet ») et carte générique
// (publication, prédication, événement, salon, témoignage, formation, plan). Un clic ouvre le contenu source.
import { BookOpen, CalendarDays, ChevronRight, GraduationCap, HandHeart, Library, Lock, Mic, PlayCircle, Rss } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { cheminInterne, type CarteContenu } from "./partage";

export const FONDS: Record<string, { nom: string; fond: string; encre: string; accent: string }> = {
  aube: { nom: "Aube", fond: "linear-gradient(135deg,#312E81,#4F46E5 55%,#7C3AED)", encre: "#FFFFFF", accent: "#FACC15" },
  nuit: { nom: "Nuit étoilée", fond: "linear-gradient(135deg,#020617,#0F172A 50%,#1E3A8A)", encre: "#FFFFFF", accent: "#FACC15" },
  olivier: { nom: "Mont des Oliviers", fond: "linear-gradient(135deg,#14532D,#3F6212 55%,#65A30D)", encre: "#FFFFFF", accent: "#FDE68A" },
  pourpre: { nom: "Pourpre royale", fond: "linear-gradient(135deg,#581C87,#7E22CE 55%,#BE185D)", encre: "#FFFFFF", accent: "#FACC15" },
  sable: { nom: "Sable du désert", fond: "linear-gradient(135deg,#FEF3C7,#FDE68A 55%,#F59E0B)", encre: "#3B2106", accent: "#92400E" },
  ocean: { nom: "Mer de Galilée", fond: "linear-gradient(135deg,#083344,#0E7490 55%,#0891B2)", encre: "#FFFFFF", accent: "#A5F3FC" },
};

export function CarteBiblique({
  reference,
  version,
  versets,
  fond = "aube",
  commentaire,
  auteur,
  mention,
  tronque,
  lienChapitre,
  compact,
}: {
  reference: string;
  version: string;
  versets: { numero: number; texte: string }[];
  fond?: string;
  commentaire?: string;
  auteur?: string;
  mention?: string;
  tronque?: boolean;
  lienChapitre?: string | null;
  compact?: boolean;
}) {
  const f = FONDS[fond] ?? FONDS.aube;
  const plusieurs = versets.length > 1;
  return (
    <figure
      aria-label={`Carte biblique : ${reference}, ${version}`}
      className="relative overflow-hidden rounded-3xl p-6 shadow-lg"
      style={{ background: f.fond, color: f.encre }}
    >
      <span aria-hidden className="pointer-events-none absolute -right-14 -top-14 size-48 rounded-full" style={{ background: `${f.encre}12` }} />
      <span aria-hidden className="pointer-events-none absolute left-4 top-0 font-serif text-8xl leading-none opacity-15">“</span>
      <blockquote className={`relative font-serif leading-relaxed ${compact ? "line-clamp-6 text-base" : "text-lg"}`}>
        {versets.length === 0 ? (
          <em className="text-sm opacity-85">Le texte de cette édition est protégé : ouvrez la référence pour la lire.</em>
        ) : (
          versets.map((v) => (
            <span key={v.numero}>
              {plusieurs && <sup className="mr-0.5 font-sans text-[0.65em] font-extrabold" style={{ color: f.accent }}>{v.numero}</sup>}
              {v.texte}{" "}
            </span>
          ))
        )}
        {tronque && "…"}
      </blockquote>
      <figcaption className="relative mt-4 space-y-1">
        <span aria-hidden className="block h-0.5 w-9" style={{ background: f.accent }} />
        <p className="pt-2 text-sm font-extrabold uppercase tracking-widest" style={{ color: f.accent }}>{reference}</p>
        <p className="text-xs opacity-80">{version}</p>
      </figcaption>
      {commentaire?.trim() && (
        <p className="relative mt-3 rounded-2xl p-3 text-sm italic" style={{ background: `${f.encre}1a` }}>
          {auteur && <strong className="not-italic">{auteur} · </strong>}
          {commentaire.trim()}
        </p>
      )}
      {mention && <p className="relative mt-2 text-[10.5px] opacity-70">{mention}</p>}
      <div className="relative mt-4 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-semibold opacity-75">Alliance Connect · ABMCI</span>
        {lienChapitre && <LienInterne lien={lienChapitre} className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-bold"
          style={{ background: `${f.encre}24`, color: f.encre }}>
          <BookOpen className="size-3.5" aria-hidden /> Lire le chapitre complet
        </LienInterne>}
      </div>
    </figure>
  );
}

function LienInterne({ lien, children, className, style }: { lien: string; children: ReactNode; className?: string; style?: React.CSSProperties }) {
  const chemin = cheminInterne(lien);
  return chemin ? (
    <Link to={chemin} className={className} style={style}>{children}</Link>
  ) : (
    <a href={lien} target="_blank" rel="noopener noreferrer" className={className} style={style}>{children}</a>
  );
}

const ICONES: Record<string, typeof Rss> = {
  publication: Rss, media: PlayCircle, evenement: CalendarDays, salon: Mic, temoignage: HandHeart, formation: GraduationCap,
  plan: Library, verset: BookOpen,
};

/** Aperçu interactif d'un contenu partagé. `commentaire` : mot de la personne qui partage (cartes bibliques). */
export function CarteContenuPartage({ carte, commentaire, auteur, compact = true }: { carte: CarteContenu; commentaire?: string; auteur?: string; compact?: boolean }) {
  if (!carte.disponible) {
    return (
      <p className="flex items-center gap-2 rounded-2xl bg-surface-muted p-3 text-sm text-muted">
        <Lock className="size-4 shrink-0" aria-hidden /> {carte.motif ?? "Contenu indisponible."}
      </p>
    );
  }
  if (carte.type === "verset") {
    return (
      <CarteBiblique
        reference={carte.titre ?? ""}
        version={carte.sous_titre ?? ""}
        versets={carte.versets ?? []}
        fond={carte.fond}
        commentaire={commentaire}
        auteur={auteur}
        mention={carte.mention}
        tronque={carte.tronque}
        lienChapitre={carte.lien}
        compact={compact}
      />
    );
  }
  const Icone = ICONES[carte.type] ?? Rss;
  const contenu = (
    <>
      {carte.image && <img src={carte.image} alt="" loading="lazy" className="aspect-video w-full object-cover" />}
      <span className="flex items-start gap-3 p-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary"><Icone className="size-5" aria-hidden /></span>
        <span className="min-w-0 flex-1">
          <span className="block text-[11px] font-extrabold uppercase tracking-wide text-primary">{carte.libelle}</span>
          <span className="line-clamp-2 font-semibold text-foreground">{carte.titre}</span>
          {carte.sous_titre && <span className="block truncate text-xs text-subtle">{carte.sous_titre}</span>}
          {carte.texte && <span className={`mt-1 block text-sm text-muted ${compact ? "line-clamp-3" : ""}`}>{carte.texte}</span>}
        </span>
        <ChevronRight className="size-4 shrink-0 text-subtle" aria-hidden />
      </span>
    </>
  );
  const classe = "block overflow-hidden rounded-2xl border border-border bg-surface-muted text-left hover:bg-surface";
  return carte.lien ? <LienInterne lien={carte.lien} className={classe}>{contenu}</LienInterne> : <div className={classe}>{contenu}</div>;
}
