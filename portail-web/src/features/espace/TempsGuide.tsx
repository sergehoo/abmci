import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BookOpen, Brain, Check, Footprints, HandHeart, Lightbulb, NotebookPen, Pause, Play, RotateCcw, Timer, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import type { Chapitre2 } from "@/features/bible/bible2";
import { api } from "@/lib/api";
import type { JourLecture, Lecture } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Dégradé stable par catégorie (mêmes couleurs que l'application) */
export function degrade(categorie?: string | null) {
  const palettes = ["from-indigo-700 to-violet-600", "from-amber-700 to-amber-400", "from-teal-700 to-teal-400", "from-pink-700 to-pink-400", "from-blue-700 to-sky-400", "from-green-700 to-green-400"];
  const connus: Record<string, number> = { thematique: 1, priere: 1, annuelle: 0, bible: 0, evangiles: 4, jeunes: 3, famille: 2 };
  const c = categorie ?? "";
  return palettes[connus[c] ?? [...c].reduce((a, x) => a + x.charCodeAt(0), 0) % palettes.length];
}

export type Etape = { cle: string; titre: string; consigne: string; icone: typeof BookOpen; couleur: string; fond: string };
export const ETAPES: Record<string, Etape> = {
  lire: { cle: "lire", titre: "Lire", consigne: "Lisez lentement le passage, à voix haute si vous le pouvez.", icone: BookOpen, couleur: "bg-indigo-600", fond: "border-indigo-500/40 bg-indigo-500/5" },
  meditation: { cle: "meditation", titre: "Méditer", consigne: "Relisez la phrase qui vous touche et laissez-la résonner en vous.", icone: Lightbulb, couleur: "bg-violet-600", fond: "border-violet-500/40 bg-violet-500/5" },
  priere: { cle: "priere", titre: "Prier", consigne: "Parlez à Dieu simplement, avec vos mots. Prenez le temps.", icone: HandHeart, couleur: "bg-amber-500", fond: "border-amber-500/40 bg-amber-500/5" },
  question: { cle: "question", titre: "Réfléchir", consigne: "Laissez la question vous interroger, sans vous presser.", icone: Brain, couleur: "bg-teal-600", fond: "border-teal-500/40 bg-teal-500/5" },
  application: { cle: "application", titre: "Appliquer", consigne: "Un pas concret pour aujourd'hui.", icone: Footprints, couleur: "bg-green-600", fond: "border-green-500/40 bg-green-500/5" },
  noter: { cle: "noter", titre: "Noter", consigne: "Gardez une trace de ce que Dieu vous a dit (visible par vous seul).", icone: NotebookPen, couleur: "bg-pink-600", fond: "border-pink-500/40 bg-pink-500/5" },
};
export const PRIERE_PAR_DEFAUT = "Louez Dieu pour qui il est, confiez-lui ce qui vous pèse, remerciez-le, puis priez pour les autres.";

/** Étapes d'une journée : celles sans contenu validé sont omises (la prière reste, avec une aide par défaut). */
export function etapesDe(j: JourLecture, inscrit: boolean) {
  return [ETAPES.lire, ...(j.meditation ? [ETAPES.meditation] : []), ETAPES.priere, ...(j.question ? [ETAPES.question] : []),
    ...(j.application ? [ETAPES.application] : []), ...(inscrit ? [ETAPES.noter] : [])];
}

/** Minuteur de prière (2, 5 ou 10 minutes), pause et reprise. */
export function MinuteurPriere() {
  const [duree, setDuree] = useState(300);
  const [restant, setRestant] = useState(300);
  const [actif, setActif] = useState(false);
  const fin = useRef<number | null>(null);
  useEffect(() => {
    if (!actif) return;
    fin.current = Date.now() + restant * 1000;
    const t = setInterval(() => {
      const r = Math.max(0, Math.round((fin.current! - Date.now()) / 1000));
      setRestant(r);
      if (r === 0) { setActif(false); navigator.vibrate?.(200); }
    }, 250);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [actif]);
  const p = duree ? 1 - restant / duree : 0;
  const mm = String(Math.floor(restant / 60)).padStart(2, "0"), ss = String(restant % 60).padStart(2, "0");
  return (
    <section aria-label="Temps de prière" className="rounded-2xl border border-amber-500/30 bg-amber-500/5 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Timer className="size-4 text-amber-600" aria-hidden /><span className="flex-1 text-sm font-semibold">Temps de prière</span>
        {[2, 5, 10].map((m) => (
          <button key={m} type="button" disabled={actif} aria-pressed={duree === m * 60} onClick={() => { setDuree(m * 60); setRestant(m * 60); }}
            className={cn("rounded-full px-3 py-1 text-xs font-medium disabled:opacity-50", duree === m * 60 ? "bg-amber-500 text-black" : "bg-foreground/10")}>{m} min</button>
        ))}
      </div>
      <div className="mt-3 flex flex-col items-center gap-3">
        <div className="relative grid size-32 place-items-center rounded-full" style={{ background: `conic-gradient(rgb(245 158 11) ${p * 360}deg, color-mix(in srgb, currentColor 10%, transparent) 0deg)` }}>
          <div className="grid size-[112px] place-items-center rounded-full bg-surface">
            <span className="font-mono text-2xl font-bold tabular-nums" role="timer" aria-live="off">{restant === 0 ? "Amen 🙏" : `${mm}:${ss}`}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => { if (restant === 0) setRestant(duree); setActif(!actif); }}
            className="inline-flex h-10 items-center gap-2 rounded-full bg-amber-500 px-4 text-sm font-semibold text-black">
            {actif ? <><Pause className="size-4" /> Pause</> : <><Play className="size-4" /> {restant === duree ? "Commencer" : restant === 0 ? "Recommencer" : "Reprendre"}</>}
          </button>
          {!actif && restant !== duree && <button type="button" onClick={() => setRestant(duree)} className="inline-flex h-10 items-center gap-1 rounded-full px-3 text-sm hover:bg-foreground/10"><RotateCcw className="size-4" /> Réinitialiser</button>}
        </div>
      </div>
    </section>
  );
}

/** Texte du passage (premier chapitre, versets du passage) dans l'édition choisie */
function Passage({ version, l }: { version: string; l: Lecture }) {
  const livre = l.code ?? l.livre;
  const multi = l.fin !== l.debut && !l.verset_debut;
  const c = useQuery({ queryKey: ["bible", "chapitre", version, livre, l.debut], queryFn: () => api<Chapitre2>(`/bible/${version}/${livre}/${l.debut}/`), enabled: !multi });
  const lien = `/bible/${encodeURIComponent(version)}/${encodeURIComponent(l.livre)}/${l.debut}${l.verset_debut ? `#v${l.verset_debut}` : ""}`;
  const versets = (c.data?.versets ?? []).filter((v) => (!l.verset_debut || v.numero >= l.verset_debut) && (l.fin !== l.debut || !l.verset_fin || v.numero <= l.verset_fin));
  return (
    <article className="rounded-2xl bg-surface-muted p-4">
      <div className="mb-2 flex items-center gap-2">
        <h4 className="flex-1 font-semibold">{l.livre} {l.debut}{l.verset_debut ? `:${l.verset_debut}${l.verset_fin ? `-${l.verset_fin}` : ""}` : l.fin !== l.debut ? `-${l.fin}` : ""}</h4>
        <Link to={lien} className="text-sm text-primary hover:underline">Ouvrir dans la Bible</Link>
      </div>
      {multi ? <p className="text-sm text-muted">Passage sur plusieurs chapitres : lisez-le dans la Bible.</p>
        : c.isPending ? <p className="text-sm text-muted">Chargement du passage…</p>
        : c.isError ? <p className="text-sm text-muted">Passage indisponible hors ligne. <Link to={lien} className="text-primary underline">Lire dans la Bible</Link></p>
        : <p className="font-serif text-[17px] leading-8">{versets.map((v) => <span key={v.numero}><sup className="mr-1 font-sans text-xs font-bold text-primary">{v.numero}</sup>{v.texte.trim()} </span>)}</p>}
    </article>
  );
}

function Bloc({ e, children }: { e: Etape; children: ReactNode }) {
  return <div className={cn("whitespace-pre-line rounded-2xl border-l-4 px-4 py-3 text-[16px] leading-relaxed", e.fond)}>{children}</div>;
}

/** Temps guidé d'une journée : Lire → Méditer → Prier → Réfléchir → Appliquer → Noter, puis « Marquer comme lu ». */
export function TempsGuide({ j, version, titrePlan, categorie, inscrit, lus, total, note, onLu, onFermer }: {
  j: JourLecture; version: string; titrePlan: string; categorie?: string | null; inscrit: boolean; lus?: number; total?: number;
  note: ReactNode; onLu: () => Promise<unknown>; onFermer: () => void;
}) {
  const etapes = etapesDe(j, inscrit);
  const [i, setI] = useState(0);
  const [fini, setFini] = useState(false);
  const [envoi, setEnvoi] = useState(false);
  const e = etapes[i];
  const derniere = i === etapes.length - 1;
  useEffect(() => {
    const f = (x: KeyboardEvent) => x.key === "Escape" && onFermer();
    window.addEventListener("keydown", f);
    const avant = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", f); document.body.style.overflow = avant; };
  }, [onFermer]);
  const [erreur, setErreur] = useState<string | null>(null);
  const terminer = async () => {
    setEnvoi(true);
    setErreur(null);
    try { if (!j.lu) await onLu(); setFini(true); } catch (x) { setErreur(`Enregistrement impossible : ${(x as Error).message}`); } finally { setEnvoi(false); }
  };
  const progression = total ? Math.min(1, ((lus ?? 0) + (j.lu ? 0 : 1)) / total) : null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 backdrop-blur-sm sm:items-center sm:p-6" onClick={onFermer}>
      <div role="dialog" aria-modal="true" aria-label={`Temps guidé — jour ${j.numero}`} onClick={(x) => x.stopPropagation()}
        className="flex max-h-[100dvh] w-full max-w-2xl flex-col overflow-hidden bg-surface text-foreground shadow-2xl sm:max-h-[90vh] sm:rounded-3xl">
        <header className={cn("relative bg-gradient-to-br px-5 pb-4 pt-5 text-white", degrade(categorie))}>
          <button type="button" aria-label="Fermer le temps guidé" onClick={onFermer} className="absolute right-3 top-3 grid size-9 place-items-center rounded-full bg-white/15 hover:bg-white/25"><X className="size-4" /></button>
          <p className="text-sm text-white/85">{titrePlan} · Jour {j.numero}</p>
          <h3 className="pr-10 text-xl font-bold leading-tight">{j.titre || j.libelle}</h3>
          <p className="text-xs text-white/80">{j.libelle} · {version}</p>
        </header>
        {fini ? (
          <div className="flex flex-col items-center gap-3 px-6 py-10 text-center">
            <span className="grid size-20 place-items-center rounded-full bg-gradient-to-br from-green-600 to-green-400 text-white shadow-lg animate-[guide-pop_0.6s_cubic-bezier(.2,1.6,.4,1)]"><Check className="size-10" /></span>
            <h4 className="text-xl font-bold">Jour {j.numero} accompli</h4>
            <p className="text-sm text-muted">{progression !== null ? `${(lus ?? 0) + (j.lu ? 0 : 1)} / ${total} jours · ${Math.round(progression * 100)} % du parcours. À demain pour la suite !` : "Merci pour ce temps avec Dieu. À demain pour la suite !"}</p>
            {progression !== null && <div className="h-2 w-full max-w-xs overflow-hidden rounded-full bg-surface-muted"><div className="h-full bg-green-500" style={{ width: `${progression * 100}%` }} /></div>}
            <button type="button" onClick={onFermer} className="mt-2 h-11 rounded-full bg-primary px-6 font-semibold text-primary-fg">Continuer</button>
          </div>
        ) : (
          <>
            <nav aria-label="Étapes" className="flex px-3 pb-1 pt-4">
              {etapes.map((x, k) => (
                <div key={x.cle} className="relative flex min-w-0 flex-1 flex-col items-center">
                  {k > 0 && <span aria-hidden className={cn("absolute left-[-50%] right-[50%] top-4 h-0.5 -translate-y-1/2", k <= i ? x.couleur : "bg-foreground/15")} />}
                  <button type="button" aria-current={k === i ? "step" : undefined} aria-label={`Étape ${k + 1} : ${x.titre}`} onClick={() => setI(k)}
                    className="relative flex flex-col items-center gap-1 rounded-xl px-1 outline-none focus-visible:ring-2 focus-visible:ring-ring">
                    <span className="grid size-8 place-items-center">
                      <span className={cn("grid place-items-center rounded-full text-white ring-4 ring-surface transition-all", k === i ? "size-9 shadow-lg" : "size-8", k <= i ? x.couleur : "bg-surface-muted text-muted")}>
                        {k < i ? <Check className="size-4" /> : <x.icone className="size-4" />}
                      </span>
                    </span>
                    <span className={cn("truncate text-[11px]", k === i ? "font-bold" : "text-muted")}>{x.titre}</span>
                  </button>
                </div>
              ))}
            </nav>
            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4">
              <div className="flex items-center gap-2.5">
                <span className={cn("grid size-9 place-items-center rounded-xl text-white", e.couleur)}><e.icone className="size-5" /></span>
                <h4 className="text-lg font-bold">{e.titre}</h4>
              </div>
              <p className="text-sm text-muted">{e.consigne}</p>
              {e.cle === "lire" && j.lectures.map((l, k) => <Passage key={k} version={version} l={l} />)}
              {e.cle === "meditation" && <Bloc e={e}>{j.meditation}</Bloc>}
              {e.cle === "priere" && <><Bloc e={e}>{j.priere || PRIERE_PAR_DEFAUT}</Bloc><MinuteurPriere /></>}
              {e.cle === "question" && <Bloc e={e}>{j.question}</Bloc>}
              {e.cle === "application" && <Bloc e={e}>{j.application}</Bloc>}
              {e.cle === "noter" && note}
            </div>
            {erreur && <p role="alert" className="mx-4 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
            <footer className="flex items-center gap-2 border-t border-border px-4 py-3">
              {i > 0 && <button type="button" aria-label="Étape précédente" onClick={() => setI(i - 1)} className="grid size-11 place-items-center rounded-full border border-border hover:bg-surface-muted"><ArrowLeft className="size-4" /></button>}
              {!derniere ? (
                <button type="button" onClick={() => setI(i + 1)} className={cn("h-11 flex-1 rounded-full font-semibold text-white", etapes[i + 1].couleur)}>Suivant : {etapes[i + 1].titre}</button>
              ) : inscrit ? (
                <button type="button" disabled={envoi} onClick={terminer} className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-full bg-green-600 font-semibold text-white disabled:opacity-60">
                  <Check className="size-4" /> {j.lu ? "Terminer" : "Terminer et marquer comme lu"}
                </button>
              ) : <p className="flex-1 text-center text-sm text-muted">Commencez ce plan pour suivre votre progression.</p>}
            </footer>
          </>
        )}
      </div>
    </div>
  );
}
