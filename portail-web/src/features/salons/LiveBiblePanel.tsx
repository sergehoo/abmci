import { useQuery } from "@tanstack/react-query";
import { BookOpen, Lightbulb, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Badge, Input } from "@/components/ui/primitives";
import type { Chapitre2 } from "@/features/bible/bible2";
import { useEditions } from "@/features/bible/bible2";
import { api } from "@/lib/api";
import type { PositionBible } from "@/lib/types";
import { cn } from "@/lib/utils";
import { dans, useLiveBible } from "./liveBible";

type Livre = { code: string; nom: string; chapitres: number };

/** Live Bible collaborative : suivre le lecteur (ou lire librement puis revenir), piloter si on est le lecteur,
 *  proposer un passage, carnet de séance. */
export function LiveBiblePanel({ salon, participants = [], onPartager }: { salon: number; participants?: { uid: number; nom: string }[]; onPartager?: (texte: string) => void }) {
  const lb = useLiveBible(salon);
  const editions = useEditions();
  const [edition, setEdition] = useState("LSG");
  const [suivre, setSuivre] = useState(true);
  const [libre, setLibre] = useState<PositionBible | null>(null);
  const [note, setNote] = useState("");
  const e = lb.etat;
  const pilote = !!e?.moi?.peut_piloter && suivre;
  const position = suivre ? e?.position ?? null : libre;
  const ref = position ? dans(position, edition) ?? [position.chapitre, position.verset] : null;
  const ed = position && dans(position, edition) ? edition : position?.version ?? edition;
  const livres = useQuery({ queryKey: ["bible", "livres", ed], queryFn: () => api<Livre[]>(`/bible/${ed}/livres/`), enabled: !!position || pilote });
  const texte = useQuery({
    queryKey: ["bible", "chapitre", ed, position?.livre, ref?.[0]],
    queryFn: () => api<Chapitre2>(`/bible/${ed}/${position!.livre}/${ref![0]}/`),
    enabled: !!position && !!ref,
  });
  const [choix, setChoix] = useState({ livre: "JHN", chapitre: 1 });
  const aller = () => {
    const p: PositionBible = { version: edition, livre: choix.livre, chapitre: choix.chapitre, verset: 1 };
    if (pilote) lb.naviguer(p);
    else { setSuivre(false); setLibre(p); }
  };
  if (lb.exclu) return <p className="p-4 text-sm text-danger">Vous ne participez plus à ce salon.</p>;
  return (
    <section aria-label="Live Bible" className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <BookOpen className="size-4 text-primary" aria-hidden />
        <strong className="text-sm">{!lb.connecte ? "Connexion à la Live Bible…" : e?.moi?.peut_piloter ? "Vous lisez pour le salon" : `Lecteur : ${e?.lecteur_nom ?? "organisateur"}`}</strong>
        {e?.moi?.animateur && !e.moi.peut_piloter && <Button size="sm" variant="ghost" onClick={lb.reprendre}>Reprendre</Button>}
        <select aria-label="Mon édition" className="ml-auto h-8 rounded-md border border-border bg-background px-2 text-sm" value={edition} onChange={(x) => setEdition(x.target.value)}>
          {(editions.data ?? [{ code: "LSG", nom: "Louis Segond", disponible: true }]).filter((x) => x.disponible).map((x) => <option key={x.code} value={x.code}>{x.code}</option>)}
        </select>
      </div>
      {lb.erreur && <p role="alert" className="text-sm text-danger">{lb.erreur}</p>}
      {lb.demandePar && (
        <div role="alertdialog" aria-label="Demande de lecture" className="flex flex-wrap items-center gap-2 rounded-lg border border-primary bg-accent/40 p-3 text-sm">
          <span className="flex-1">{lb.demandePar} vous confie la lecture de la Bible pour tous.</span>
          <Button size="sm" onClick={() => lb.repondre(true)}>Accepter</Button>
          <Button size="sm" variant="ghost" onClick={() => lb.repondre(false)}>Refuser</Button>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-1"><input type="checkbox" checked={suivre} onChange={(x) => { setSuivre(x.target.checked); if (!x.target.checked) setLibre(e?.position ?? null); }} /> Suivre le lecteur</label>
        {!suivre && <Button size="sm" variant="outline" onClick={() => setSuivre(true)}><RefreshCw /> Revenir au passage commun</Button>}
        <select aria-label="Livre" className="h-8 rounded-md border border-border bg-background px-2" value={choix.livre} onChange={(x) => setChoix({ livre: x.target.value, chapitre: 1 })}>
          {(livres.data ?? []).map((l) => <option key={l.code} value={l.code}>{l.nom}</option>)}
        </select>
        <Input aria-label="Chapitre" type="number" min={1} max={150} className="h-8 w-20" value={choix.chapitre} onChange={(x) => setChoix({ ...choix, chapitre: Number(x.target.value) || 1 })} />
        <Button size="sm" variant={pilote ? "primary" : "outline"} onClick={aller}>{pilote ? "Afficher pour tous" : "Lire en privé"}</Button>
        {!e?.moi?.peut_piloter && position && <Button size="sm" variant="ghost" onClick={() => lb.proposer(position)}><Lightbulb /> Proposer ce passage</Button>}
      </div>
      {e?.moi?.animateur && participants.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-subtle">Confier la lecture :</span>
          {participants.map((p) => <Button key={p.uid} size="sm" variant="ghost" onClick={() => lb.confier(p.uid)}>{p.nom}</Button>)}
        </div>
      )}
      {e?.moi?.animateur && !!e.propositions.length && (
        <ul aria-label="Propositions" className="flex flex-wrap gap-2">
          {e.propositions.map((p) => (
            <li key={p.id}><Badge className="gap-2">{p.position.livre} {p.position.chapitre}:{p.position.verset} · {p.auteur}
              <button type="button" className="underline" onClick={() => { lb.retenir(p.id); if (e.moi?.peut_piloter) lb.naviguer(p.position); }}>retenir</button>
              <button type="button" aria-label="Écarter" onClick={() => lb.ecarter(p.id)}>×</button></Badge></li>
          ))}
        </ul>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border border-border p-3">
        {!position ? <p className="text-sm text-muted">Le lecteur n'a pas encore ouvert de passage.</p> : texte.data ? (
          <>
            <h3 className="mb-2 font-serif text-lg font-semibold">{texte.data.nom} {texte.data.chapitre} <span className="text-sm text-subtle">({texte.data.version})</span></h3>
            {texte.data.versets.map((v) => {
              const surligne = suivre && e?.surlignes.includes(v.numero);
              return (
                <p key={v.numero} className={cn("cursor-default rounded px-1 font-serif leading-relaxed", surligne && "bg-primary/20", ref && v.numero === ref[1] && !surligne && "bg-accent/40", pilote && "cursor-pointer")}
                  onClick={pilote && e ? () => lb.surligner(surligne ? e.surlignes.filter((x) => x !== v.numero) : [...e.surlignes, v.numero]) : undefined}
                  onDoubleClick={onPartager ? () => onPartager(`« ${v.texte.trim()} » — ${texte.data!.nom} ${texte.data!.chapitre}:${v.numero} (${texte.data!.version})`) : undefined}>
                  <sup className="mr-1 font-sans text-xs font-bold text-primary">{v.numero}</sup>{v.texte}
                </p>
              );
            })}
            <p className="mt-2 text-xs text-subtle">Double-clic sur un verset : le partager dans la discussion. Votre lecture libre ne change rien pour les autres.</p>
          </>
        ) : texte.isError ? (
          <p className="text-sm text-muted">Passage indisponible dans cette édition. <button type="button" className="text-primary underline" onClick={() => texte.refetch()}>Réessayer</button></p>
        ) : <p className="text-sm text-muted">Chargement du passage…</p>}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer">Carnet de séance ({e?.carnet?.length ?? 0})</summary>
        <ul className="mt-2 space-y-1">{(e?.carnet ?? []).slice(-10).map((n) => <li key={n.id}><strong>{n.auteur}</strong> : {n.texte}</li>)}</ul>
        <div className="mt-2 flex gap-2">
          <Input aria-label="Note du carnet" maxLength={2000} value={note} onChange={(x) => setNote(x.target.value)} placeholder="Note partagée avec le salon" />
          <Button size="sm" disabled={!note.trim()} onClick={() => { lb.noter(note.trim(), position); setNote(""); }}>Ajouter</Button>
        </div>
      </details>
    </section>
  );
}
