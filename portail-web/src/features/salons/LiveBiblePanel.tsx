import { useQueries, useQuery } from "@tanstack/react-query";
import { BookOpen, Check, Columns2, Crown, Headphones, Lightbulb, NotebookPen, Pause, RefreshCw, Search, Share2, Volume2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Chapitre2 } from "@/features/bible/bible2";
import { useEditions } from "@/features/bible/bible2";
import { api } from "@/lib/api";
import type { PositionBible } from "@/lib/types";
import { cn, initiales } from "@/lib/utils";
import { dans, type useLiveBible } from "./liveBible";

type Livre = { code: string; nom: string; chapitres: number };

/** Synthèse vocale du navigateur, verset par verset (arrêt en fin de chapitre) ; `verset` = verset en cours. */
function useSynthese() {
  const generation = useRef(0);
  const [verset, setVerset] = useState<number | null>(null);
  const disponible = typeof window !== "undefined" && "speechSynthesis" in window;
  const arreter = () => { generation.current++; if (disponible) window.speechSynthesis.cancel(); setVerset(null); };
  const lire = (versets: { numero: number; texte: string }[], depuis: number, langue: string, vitesse = 1) => {
    if (!disponible) return;
    const g = ++generation.current;
    window.speechSynthesis.cancel();
    const liste = versets.filter((v) => v.numero >= depuis);
    const suivant = (i: number) => {
      if (g !== generation.current) return;
      if (i >= liste.length) { setVerset(null); return; }
      const u = new SpeechSynthesisUtterance(liste[i].texte);
      u.lang = langue.startsWith("en") ? "en-US" : "fr-FR";
      u.rate = vitesse;
      u.onend = () => suivant(i + 1);
      u.onerror = () => { if (g === generation.current) setVerset(null); };
      setVerset(liste[i].numero);
      window.speechSynthesis.speak(u);
    };
    suivant(0);
  };
  useEffect(() => () => { generation.current++; if (disponible) window.speechSynthesis.cancel(); }, [disponible]);
  return { verset, lire, arreter, disponible };
}
type Personne = { uid: number; nom: string; photo?: string };

const champ = "h-9 rounded-full border border-foreground/15 bg-background px-3 text-sm outline-none focus:border-primary";
const puce = "inline-flex h-9 items-center gap-1.5 rounded-full px-3 text-sm font-medium transition [&_svg]:size-4";

/** Live Bible collaborative : suivre le lecteur (ou lire librement puis revenir), piloter si on est le lecteur,
 *  proposer un passage, confier la lecture, carnet de séance. Le serveur vérifie chaque permission. */
export function LiveBiblePanel({ lb, participants = [], onPartager }: { lb: ReturnType<typeof useLiveBible>; participants?: Personne[]; onPartager?: (texte: string) => void }) {
  const editions = useEditions();
  const [edition, setEdition] = useState("LSG");
  const [suivre, setSuivre] = useState(true);
  const [libre, setLibre] = useState<PositionBible | null>(null);
  const [note, setNote] = useState("");
  const [confier, setConfier] = useState(false);
  const [outils, setOutils] = useState(false); // mobile : navigation repliée, la lecture d'abord
  const [choixComparer, setChoixComparer] = useState(false);
  const [audioSynchro, setAudioSynchro] = useState(true);
  const synthese = useSynthese();
  const lectureSalon = useRef(false);
  // défilement synchronisé : le lecteur signale le premier verset visible (≤ 1 envoi / 400 ms), les suiveurs y vont
  const zone = useRef<HTMLDivElement>(null);
  const envoi = useRef({ dernier: 0, verset: 0, minuteur: 0 as unknown as ReturnType<typeof setTimeout> });
  const signaler = () => {
    if (!pilote || !zone.current) return;
    clearTimeout(envoi.current.minuteur);
    envoi.current.minuteur = setTimeout(() => {
      const z = zone.current;
      if (!z) return;
      const haut = z.getBoundingClientRect().top;
      const p = [...z.querySelectorAll<HTMLElement>("[data-v]")].find((x) => x.getBoundingClientRect().bottom > haut + 8);
      const v = Number(p?.dataset.v);
      if (!v || v === envoi.current.verset) return;
      envoi.current.verset = v;
      envoi.current.dernier = Date.now();
      lb.defiler(v);
    }, Math.max(0, 400 - (Date.now() - envoi.current.dernier)));
  };
  const e = lb.etat;
  const pilote = !!e?.moi?.peut_piloter && suivre;
  const position = suivre ? e?.position ?? null : libre;
  const ref = position ? dans(position, edition) ?? [position.chapitre, position.verset] : null;
  const ed = position && dans(position, edition) ? edition : position?.version ?? edition;
  const livres = useQuery({ queryKey: ["bible", "livres", ed], queryFn: () => api<Livre[]>(`/bible/${ed}/livres/`), enabled: !!position || pilote || !suivre });
  const texte = useQuery({
    queryKey: ["bible", "chapitre", ed, position?.livre, ref?.[0]],
    queryFn: () => api<Chapitre2>(`/bible/${ed}/${position!.livre}/${ref![0]}/`),
    enabled: !!position && !!ref,
  });
  const [choix, setChoix] = useState({ livre: "JHN", chapitre: 1 });
  // le sélecteur suit le passage affiché (lecteur ou lecture libre)
  useEffect(() => { if (position) setChoix({ livre: position.livre, chapitre: position.chapitre }); }, [position?.livre, position?.chapitre]); // eslint-disable-line react-hooks/exhaustive-deps
  const aller = (p: PositionBible = { version: edition, livre: choix.livre, chapitre: choix.chapitre, verset: 1 }) => {
    if (pilote) lb.naviguer(p);
    else { setSuivre(false); setLibre(p); }
  };
  const lecteur = participants.find((p) => p.uid === e?.lecteur);
  // comparaison : éditions choisies par le lecteur, chapitre converti dans chacune
  const comparees = suivre && position ? (e?.comparer ?? []).filter((c) => c !== ed) : [];
  const comparaisons = useQueries({
    queries: comparees.map((code) => {
      const r = position ? dans(position, code) : null;
      return { queryKey: ["bible", "chapitre", code, position?.livre, r?.[0] ?? position?.chapitre],
        queryFn: () => api<Chapitre2>(`/bible/${code}/${position!.livre}/${r?.[0] ?? position!.chapitre}/`), enabled: !!position };
    }),
  });
  const decalage = (code: string) => {
    const a = position ? dans(position, code) : null, b = position ? dans(position, ed) : null;
    return a && b ? a[1] - b[1] : 0; // sans correspondance connue : même numérotation
  };
  // audio synchronisé : le lecteur diffuse le verset lu ; les suiveurs l'écoutent en synthèse locale
  const audio = e?.audio;
  const versetLu = suivre && audio?.etat === "lecture" ? audio.verset : null;
  useEffect(() => {
    if (pilote && lectureSalon.current) {
      if (synthese.verset) lb.audio("lecture", synthese.verset);
      else { lectureSalon.current = false; lb.audio("pause", null); }
    }
  }, [synthese.verset]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (pilote || !suivre || !texte.data) return;
    if (audioSynchro && audio?.etat === "lecture" && audio.verset) {
      if (!synthese.verset || Math.abs(synthese.verset - audio.verset) >= 2) synthese.lire(texte.data.versets, audio.verset, texte.data.langue, audio.vitesse);
    } else if (synthese.verset) synthese.arreter();
  }, [audio?.etat, audio?.verset, audioSynchro, suivre, pilote, texte.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const lirePourTous = () => {
    if (!texte.data) return;
    if (lectureSalon.current) { lectureSalon.current = false; synthese.arreter(); lb.audio("pause", null); return; }
    const z = zone.current, haut = z?.getBoundingClientRect().top ?? 0;
    const premier = Number(z ? [...z.querySelectorAll<HTMLElement>("[data-v]")].find((x) => x.getBoundingClientRect().bottom > haut + 8)?.dataset.v : 0) || texte.data.versets[0]?.numero || 1;
    lectureSalon.current = true;
    synthese.lire(texte.data.versets, premier, texte.data.langue);
  };
  const defilement = e?.defilement;
  useEffect(() => {
    if (!suivre || pilote || !defilement || !zone.current) return;
    const p = zone.current.querySelector<HTMLElement>(`[data-v="${defilement}"]`);
    if (p) zone.current.scrollTo?.({ top: p.offsetTop - 8, behavior: "smooth" }); // zone en position relative : offsetTop mesuré depuis elle
  }, [defilement, suivre, pilote, texte.data]);
  if (lb.exclu) return <p className="p-4 text-sm text-red-500">Vous ne participez plus à ce salon.</p>;
  return (
    <section aria-label="Live Bible" className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2.5">
        <span className="relative grid size-9 shrink-0 place-items-center overflow-hidden rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 text-xs font-semibold text-white">
          {e?.moi?.peut_piloter ? <BookOpen className="size-4" /> : lecteur?.photo ? <img src={lecteur.photo} alt="" className="size-full object-cover" /> : initiales(e?.lecteur_nom ?? "") || <BookOpen className="size-4" />}
        </span>
        <div className="min-w-0 flex-1">
          <strong className="block truncate text-sm">{!lb.connecte ? "Connexion à la Live Bible…" : e?.moi?.peut_piloter ? "Vous lisez pour le salon" : `Lecteur : ${e?.lecteur_nom ?? "organisateur"}`}</strong>
          <span className={cn("text-[11px]", lb.connecte && suivre ? "text-emerald-600 dark:text-emerald-400" : "text-subtle")}>
            {lb.connecte ? (suivre ? "● Synchronisé avec le lecteur" : "Lecture libre — rien ne change pour les autres") : "Reconnexion…"}
          </span>
        </div>
        {e?.moi?.animateur && !e.moi.peut_piloter && <button type="button" className={cn(puce, "bg-amber-400 text-black hover:bg-amber-300")} onClick={lb.reprendre}><Crown /> Reprendre</button>}
        {e?.moi?.animateur && participants.length > 0 && (
          <button type="button" aria-pressed={confier} className={cn(puce, "bg-foreground/10 hover:bg-foreground/15")} onClick={() => setConfier(!confier)}>Confier la lecture</button>
        )}
        <select aria-label="Mon édition" className={champ} value={edition} onChange={(x) => setEdition(x.target.value)}>
          {(editions.data ?? [{ code: "LSG", nom: "Louis Segond", disponible: true }]).filter((x) => x.disponible).map((x) => <option key={x.code} value={x.code}>{x.code}</option>)}
        </select>
      </div>
      {lb.erreur && <p role="alert" className="rounded-lg bg-red-500/10 px-3 py-2 text-sm text-red-600 dark:text-red-400">{lb.erreur}</p>}
      {lb.demandePar && (
        <div role="alertdialog" aria-label="Demande de lecture" className="flex flex-wrap items-center gap-2 rounded-2xl border border-violet-400/50 bg-violet-500/10 p-3 text-sm">
          <BookOpen className="size-5 text-violet-500" aria-hidden />
          <span className="flex-1">{lb.demandePar} vous confie la lecture de la Bible pour tous.</span>
          <button type="button" className={cn(puce, "bg-primary text-primary-fg")} onClick={() => lb.repondre(true)}><Check /> Accepter</button>
          <button type="button" className={cn(puce, "hover:bg-foreground/10")} onClick={() => lb.repondre(false)}><X /> Refuser</button>
        </div>
      )}
      {confier && e?.moi?.animateur && (
        <ul aria-label="Confier la lecture à" className="flex flex-wrap gap-2 rounded-2xl bg-foreground/5 p-2">
          {participants.map((p) => (
            <li key={p.uid}>
              <button type="button" className={cn(puce, "bg-surface hover:bg-foreground/10", p.uid === e.lecteur && "ring-2 ring-amber-400")} onClick={() => { lb.confier(p.uid); setConfier(false); }}>
                {p.photo ? <img src={p.photo} alt="" className="size-6 rounded-full object-cover" /> : <span className="grid size-6 place-items-center rounded-full bg-indigo-500 text-[10px] text-white">{initiales(p.nom)}</span>}
                {p.nom}
              </button>
            </li>
          ))}
        </ul>
      )}
      {choixComparer && pilote && (
        <div role="group" aria-label="Comparer avec" className="flex flex-wrap items-center gap-2 rounded-2xl bg-foreground/5 p-2 text-sm">
          <span className="text-subtle">Comparer avec (2 au plus) :</span>
          {(editions.data ?? []).filter((x) => x.disponible && x.code !== ed).map((x) => {
            const actif = (e?.comparer ?? []).includes(x.code);
            return (
              <button key={x.code} type="button" aria-pressed={actif} className={cn(puce, actif ? "bg-primary text-primary-fg" : "bg-surface hover:bg-foreground/10")}
                onClick={() => { const liste = actif ? (e?.comparer ?? []).filter((c) => c !== x.code) : [...(e?.comparer ?? []), x.code].slice(-2); lb.comparer(liste); }}>
                {x.code}
              </button>
            );
          })}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 sm:hidden">
        <button type="button" aria-expanded={outils} className={cn(puce, "bg-foreground/10")} onClick={() => setOutils(!outils)}><Search /> {outils ? "Masquer la navigation" : "Parcourir"}</button>
        {!suivre && <button type="button" className={cn(puce, "bg-primary text-primary-fg")} onClick={() => setSuivre(true)}><RefreshCw /> Revenir</button>}
        {pilote && <span className="text-xs text-subtle">Touchez un verset pour le surligner</span>}
      </div>
      <div className={cn("flex-wrap items-center gap-2", outils ? "flex" : "hidden sm:flex")}>
        <label className={cn(puce, "cursor-pointer bg-foreground/10")}>
          <input type="checkbox" className="accent-primary" checked={suivre} onChange={(x) => { setSuivre(x.target.checked); if (!x.target.checked) setLibre(e?.position ?? null); }} /> Suivre le lecteur
        </label>
        {!suivre && <button type="button" className={cn(puce, "bg-primary text-primary-fg max-sm:hidden")} onClick={() => setSuivre(true)}><RefreshCw /> Revenir au passage commun</button>}
        <select aria-label="Livre" className={champ} value={choix.livre} onChange={(x) => setChoix({ livre: x.target.value, chapitre: 1 })}>
          {(livres.data ?? [{ code: "JHN", nom: "Jean", chapitres: 21 }]).map((l) => <option key={l.code} value={l.code}>{l.nom}</option>)}
        </select>
        <input aria-label="Chapitre" type="number" min={1} max={150} className={cn(champ, "w-20")} value={choix.chapitre} onChange={(x) => setChoix({ ...choix, chapitre: Number(x.target.value) || 1 })} />
        <button type="button" className={cn(puce, pilote ? "bg-violet-600 text-white hover:bg-violet-500" : "bg-foreground/10 hover:bg-foreground/15")} onClick={() => aller()}>{pilote ? "Afficher pour tous" : "Lire en privé"}</button>
        {!e?.moi?.peut_piloter && position && <button type="button" className={cn(puce, "hover:bg-foreground/10")} onClick={() => lb.proposer(position)}><Lightbulb /> Proposer ce passage</button>}
        {pilote && position && <button type="button" aria-expanded={choixComparer} className={cn(puce, "bg-foreground/10 hover:bg-foreground/15")} onClick={() => setChoixComparer(!choixComparer)}>
          <Columns2 /> {e?.comparer?.length ? `Comparer : ${e.comparer.join(", ")}` : "Comparer"}</button>}
        {pilote && position && synthese.disponible && <button type="button" className={cn(puce, lectureSalon.current ? "bg-primary text-primary-fg" : "bg-foreground/10 hover:bg-foreground/15")} onClick={lirePourTous}>
          {lectureSalon.current ? <><Pause /> Pause pour tous</> : <><Volume2 /> Lire à voix haute pour tous</>}</button>}
        {!pilote && synthese.disponible && <label className={cn(puce, "cursor-pointer bg-foreground/10")}>
          <input type="checkbox" className="accent-primary" checked={audioSynchro} onChange={(x) => setAudioSynchro(x.target.checked)} /><Headphones /> Audio synchronisé</label>}
      </div>
      {e?.moi?.animateur && !!e.propositions.length && (
        <ul aria-label="Propositions" className="flex flex-wrap gap-2">
          {e.propositions.map((p) => (
            <li key={p.id} className="flex items-center gap-2 rounded-full bg-amber-400/15 py-1 pl-3 pr-1 text-sm">
              <Lightbulb className="size-3.5 text-amber-500" aria-hidden />{p.position.livre} {p.position.chapitre}:{p.position.verset} · {p.auteur}
              <button type="button" className="rounded-full bg-amber-400 px-2 py-0.5 text-xs font-semibold text-black" onClick={() => { lb.retenir(p.id); if (e.moi?.peut_piloter) lb.naviguer(p.position); }}>retenir</button>
              <button type="button" aria-label="Écarter" className="grid size-6 place-items-center rounded-full hover:bg-foreground/10" onClick={() => lb.ecarter(p.id)}><X className="size-3.5" /></button>
            </li>
          ))}
        </ul>
      )}
      <div ref={zone} onScroll={signaler} className="relative min-h-0 flex-1 overflow-y-auto rounded-2xl bg-background/60 px-4 py-3 sm:px-6">
        {!position ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 py-8 text-center">
            <BookOpen className="size-10 text-violet-500" aria-hidden />
            <p className="text-sm text-muted">Le lecteur n'a pas encore ouvert de passage.</p>
            {e?.moi?.peut_piloter && <button type="button" className={cn(puce, "bg-violet-600 text-white")} onClick={() => aller()}>Afficher Jean {choix.chapitre} pour tous</button>}
          </div>
        ) : texte.data ? (
          <article className="mx-auto max-w-2xl">
            <h3 className="mb-3 font-serif text-2xl font-semibold">{texte.data.nom} {texte.data.chapitre} <span className="align-middle text-sm font-normal text-subtle">{texte.data.version}</span></h3>
            {texte.data.versets.map((v) => {
              const surligne = suivre && e?.surlignes.includes(v.numero);
              const courant = ref && v.numero === ref[1];
              return (
                <p key={v.numero} data-v={v.numero} className={cn("group relative rounded-lg px-2 py-0.5 font-serif text-[17px] leading-8 transition-colors",
                  surligne && "bg-amber-300/35 dark:bg-amber-400/25", versetLu === v.numero && !surligne && "bg-primary/15", courant && !surligne && versetLu !== v.numero && "bg-violet-500/10", pilote && "cursor-pointer hover:bg-foreground/5")}
                  onClick={pilote && e ? () => lb.surligner(surligne ? e.surlignes.filter((x) => x !== v.numero) : [...e.surlignes, v.numero]) : undefined}
                  onDoubleClick={onPartager ? () => onPartager(`« ${v.texte.trim()} » — ${texte.data!.nom} ${texte.data!.chapitre}:${v.numero} (${texte.data!.version})`) : undefined}>
                  {versetLu === v.numero && <Volume2 className="mr-1 inline size-4 align-text-bottom text-primary" aria-label="Verset lu" />}
                  <sup className="mr-1.5 font-sans text-xs font-bold text-violet-600 dark:text-violet-400">{v.numero}</sup>{v.texte}
                  {comparees.map((code, k) => {
                    const w = comparaisons[k]?.data?.versets.find((x) => x.numero === v.numero + decalage(code));
                    return w ? <span key={code} className="mt-0.5 block pl-3 font-sans text-sm leading-6 text-muted"><strong className="mr-1 text-xs text-teal-600 dark:text-teal-400">{code}</strong>{w.texte}</span> : null;
                  })}
                  {onPartager && <button type="button" aria-label={`Partager le verset ${v.numero} dans la discussion`} className="ml-1 inline-grid size-6 place-items-center rounded-full align-middle opacity-0 hover:bg-foreground/10 focus:opacity-100 group-hover:opacity-100"
                    onClick={(x) => { x.stopPropagation(); onPartager(`« ${v.texte.trim()} » — ${texte.data!.nom} ${texte.data!.chapitre}:${v.numero} (${texte.data!.version})`); }}><Share2 className="size-3.5" /></button>}
                </p>
              );
            })}
            <p className="mt-3 text-xs text-subtle">{pilote ? "Touchez un verset pour le surligner pour tous." : "Le surlignage suit le lecteur."} Votre lecture libre ne change rien pour les autres.</p>
          </article>
        ) : texte.isError ? (
          <p className="text-sm text-muted">Passage indisponible dans cette édition. <button type="button" className="text-primary underline" onClick={() => texte.refetch()}>Réessayer</button></p>
        ) : <p className="text-sm text-muted">Chargement du passage…</p>}
      </div>
      <details className="rounded-2xl bg-foreground/5 px-3 py-2 text-sm">
        <summary className="flex cursor-pointer items-center gap-2 font-medium"><NotebookPen className="size-4" aria-hidden /> Carnet de séance ({e?.carnet?.length ?? 0})</summary>
        <ul className="mt-2 max-h-32 space-y-1 overflow-y-auto">{(e?.carnet ?? []).slice(-10).map((n) => <li key={n.id}><strong>{n.auteur}</strong> : {n.texte}</li>)}</ul>
        <div className="mt-2 flex gap-2">
          <input aria-label="Note du carnet" maxLength={2000} value={note} onChange={(x) => setNote(x.target.value)} placeholder="Note partagée avec le salon" className={cn(champ, "min-w-0 flex-1")} />
          <button type="button" className={cn(puce, "bg-primary text-primary-fg disabled:opacity-40")} disabled={!note.trim()} onClick={() => { lb.noter(note.trim(), position); setNote(""); }}>Ajouter</button>
        </div>
      </details>
    </section>
  );
}
