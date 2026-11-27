import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Clock, Lock, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type Enfant = { id: number; prenom: string; annee_naissance: number; avatar: string; tranche: string; minutes_par_jour: number; heure_debut: string | null; heure_fin: string | null; types_autorises: string[]; minutes_aujourdhui: number; acces: boolean; raison: string };
type Parent = { code_defini: boolean; enfants: Enfant[]; avatars: string[]; types: { code: string; label: string }[] };
type ContenuKids = { id: number; titre: string; type: string; type_label: string; resume: string; image: string | null; duree_minutes: number; jeu: string; reference: string;
  texte?: string; youtube_id?: string; audio?: string | null; mots?: string[]; questions?: { id: number; texte: string; choix: string[] }[] };
const EMOJI: Record<string, string> = { lion: "🦁", agneau: "🐑", colombe: "🕊️", poisson: "🐟", baleine: "🐋", chameau: "🐫", etoile: "⭐", "arc-en-ciel": "🌈" };
const TYPES_EMOJI: Record<string, string> = { histoire: "📖", chant: "🎵", video: "🎬", jeu: "🧩" };

function useEnvoi() {
  const qc = useQueryClient();
  const notifier = useToast();
  return useMutation({
    mutationFn: async ({ chemin, method, body }: { chemin: string; method: "POST" | "PATCH" | "PUT" | "DELETE"; body?: unknown }) => { await ensureCsrf(); return api(chemin, { method, body }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kids"] }),
    onError: (e) => notifier((e as Error).message),
  });
}

function Jeu({ c, onFin }: { c: ContenuKids; onFin: (extra: Record<string, unknown>) => Promise<Record<string, unknown>> }) {
  const [ordre, setOrdre] = useState<string[]>([]);
  const [reponses, setReponses] = useState<Record<number, number>>({});
  const [resultat, setResultat] = useState<Record<string, unknown> | null>(null);
  if (resultat) {
    return <p role="status" className="rounded-2xl bg-accent p-6 text-center text-2xl font-bold text-primary">{"bonnes" in resultat ? `Bravo ! ${resultat.bonnes} / ${resultat.total} 🎉` : resultat.juste ? "Bravo, c'est juste ! 🎉" : `Presque ! ${String(resultat.verset)} (${String(resultat.reference)})`}</p>;
  }
  if (c.jeu === "verset" && c.mots) {
    const restants = [...c.mots];
    ordre.forEach((m) => restants.splice(restants.indexOf(m), 1));
    return (
      <div className="space-y-4">
        <p className="min-h-16 rounded-2xl border-2 border-dashed border-primary p-4 text-xl">{ordre.join(" ") || "Touche les mots dans le bon ordre…"}</p>
        <div className="flex flex-wrap gap-2">{restants.map((m, i) => <button key={`${m}-${i}`} type="button" onClick={() => setOrdre([...ordre, m])} className="rounded-xl bg-accent px-4 py-3 text-xl font-semibold text-primary">{m}</button>)}</div>
        <div className="flex gap-2"><Button variant="outline" onClick={() => setOrdre([])}>Recommencer</Button><Button disabled={restants.length > 0} onClick={async () => setResultat(await onFin({ ordre }))}>Vérifier</Button></div>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {c.questions?.map((q) => (
        <fieldset key={q.id} className="space-y-2 rounded-2xl bg-surface p-4"><legend className="text-lg font-semibold">{q.texte}</legend>
          <div className="grid gap-2 sm:grid-cols-2">{q.choix.map((x, i) => <button key={i} type="button" aria-pressed={reponses[q.id] === i} onClick={() => setReponses({ ...reponses, [q.id]: i })} className={cn("rounded-xl border-2 p-3 text-lg", reponses[q.id] === i ? "border-primary bg-accent" : "border-border")}>{x}</button>)}</div>
        </fieldset>
      ))}
      <Button disabled={Object.keys(reponses).length < (c.questions?.length ?? 0)} onClick={async () => setResultat(await onFin({ reponses }))}>J'ai fini !</Button>
    </div>
  );
}

function ModeEnfant({ enfant, onQuitter }: { enfant: Enfant; onQuitter: () => void }) {
  const qc = useQueryClient();
  const [type, setType] = useState("");
  const [ouvert, setOuvert] = useState<number | null>(null);
  const [code, setCode] = useState("");
  const [sortie, setSortie] = useState(false);
  const debut = useRef(Date.now());
  const liste = useQuery({ queryKey: ["kids", "contenus", enfant.id, type], queryFn: ({ signal }) => api<{ acces: boolean; raison?: string; contenus: ContenuKids[] }>(`/kids/enfants/${enfant.id}/contenus/${type ? `?type=${type}` : ""}`, { signal }) });
  const contenu = useQuery({ queryKey: ["kids", "contenu", enfant.id, ouvert], queryFn: ({ signal }) => api<ContenuKids>(`/kids/enfants/${enfant.id}/contenus/${ouvert}/`, { signal }), enabled: ouvert !== null });
  useEffect(() => { debut.current = Date.now(); }, [ouvert]);
  const terminer = async (extra: Record<string, unknown> = {}) => {
    await ensureCsrf();
    const r = await api<Record<string, unknown>>(`/kids/enfants/${enfant.id}/activites/`, { method: "POST", body: { contenu: ouvert, duree_secondes: Math.round((Date.now() - debut.current) / 1000), ...extra } });
    qc.invalidateQueries({ queryKey: ["kids"] });
    return r;
  };
  const quitter = async () => {
    await ensureCsrf();
    const r = await api<{ valide: boolean }>("/kids/code/", { method: "POST", body: { code } });
    if (r.valide) onQuitter(); else setCode("");
  };
  // Plein écran au-dessus de l'espace membre : aucune navigation (communauté, messages…) accessible sans le code parent
  return (
    <div role="dialog" aria-modal="true" aria-label={`Espace de ${enfant.prenom}`} className="fixed inset-0 z-50 overflow-y-auto bg-surface p-4">
    <div className="mx-auto max-w-3xl space-y-5 rounded-3xl bg-gradient-to-b from-accent to-surface p-5">
      <div className="flex items-center gap-3">
        <span className="text-4xl" aria-hidden>{EMOJI[enfant.avatar] ?? "🐑"}</span>
        <h2 className="flex-1 text-2xl font-bold text-primary">Bonjour {enfant.prenom} !</h2>
        {sortie ? (
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); quitter(); }}>
            <Input aria-label="Code parent" type="password" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} className="w-28" />
            <Button type="submit" size="sm">OK</Button>
          </form>
        ) : <Button variant="ghost" size="sm" onClick={() => setSortie(true)}><Lock /> Parent</Button>}
      </div>
      {ouvert !== null ? (
        <Etat requete={contenu}>{(c) => (
          <article className="space-y-4">
            <button type="button" onClick={() => setOuvert(null)} className="flex items-center gap-1 text-primary"><ArrowLeft className="size-4" /> Retour</button>
            <h3 className="text-2xl font-bold">{TYPES_EMOJI[c.type]} {c.titre}</h3>
            {c.image && <img src={c.image} alt="" className="max-h-72 w-full rounded-2xl object-cover" />}
            {c.youtube_id && <iframe title={c.titre} src={`https://www.youtube-nocookie.com/embed/${c.youtube_id}?rel=0&modestbranding=1`} className="aspect-video w-full rounded-2xl" allow="encrypted-media" allowFullScreen />}
            {c.audio && <audio controls src={c.audio} className="w-full" />}
            {c.texte && <p className="whitespace-pre-line text-xl leading-relaxed">{c.texte}</p>}
            {c.reference && <p className="text-sm text-muted">{c.reference}</p>}
            {c.type === "jeu" ? <Jeu c={c} onFin={terminer} /> : <Button onClick={async () => { await terminer(); setOuvert(null); }}>J'ai fini ✔</Button>}
          </article>
        )}</Etat>
      ) : (
        <Etat requete={liste}>{(l) => !l.acces ? <p className="rounded-2xl bg-surface p-6 text-center text-xl">{l.raison} 🌙</p> : (
          <>
            <div className="flex flex-wrap gap-2">{[["", "Tout"], ["histoire", "📖 Histoires"], ["chant", "🎵 Chants"], ["video", "🎬 Vidéos"], ["jeu", "🧩 Jeux"]].map(([v, lbl]) => <button key={v} type="button" aria-pressed={type === v} onClick={() => setType(v)} className={cn("rounded-full px-4 py-2 text-lg", type === v ? "bg-primary text-white" : "bg-surface")}>{lbl}</button>)}</div>
            {l.contenus.length ? <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">{l.contenus.map((c) => (
              <button key={c.id} type="button" onClick={() => setOuvert(c.id)} className="flex flex-col items-center gap-2 rounded-2xl bg-surface p-4 text-center shadow-sm hover:shadow-md">
                {c.image ? <img src={c.image} alt="" className="aspect-square w-full rounded-xl object-cover" /> : <span className="text-5xl" aria-hidden>{TYPES_EMOJI[c.type]}</span>}
                <span className="text-lg font-semibold">{c.titre}</span>
              </button>
            ))}</div> : <EmptyState title="Bientôt de nouvelles histoires !" />}
          </>
        )}</Etat>
      )}
    </div>
    </div>
  );
}

function Reglages({ enfant, parent, code }: { enfant: Enfant; parent: Parent; code: string }) {
  const envoi = useEnvoi();
  const [f, setF] = useState({ minutes_par_jour: String(enfant.minutes_par_jour), heure_debut: enfant.heure_debut?.slice(0, 5) ?? "", heure_fin: enfant.heure_fin?.slice(0, 5) ?? "", types: enfant.types_autorises });
  const journal = useQuery({ queryKey: ["kids", "journal", enfant.id], queryFn: ({ signal }) => api<{ par_jour: { jour: string; minutes: number }[]; activites: { le: string; type: string; titre: string; minutes: number; score: string }[] }>(`/kids/enfants/${enfant.id}/journal/`, { signal }) });
  return (
    <div className="space-y-3 border-t border-border px-5 py-4 text-sm">
      <div className="grid gap-2 sm:grid-cols-3">
        <div className="space-y-1"><Label htmlFor={`m${enfant.id}`}>Minutes par jour</Label><Input id={`m${enfant.id}`} type="number" min={5} max={240} value={f.minutes_par_jour} onChange={(e) => setF({ ...f, minutes_par_jour: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor={`d${enfant.id}`}>Disponible de</Label><Input id={`d${enfant.id}`} type="time" value={f.heure_debut} onChange={(e) => setF({ ...f, heure_debut: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor={`f${enfant.id}`}>à</Label><Input id={`f${enfant.id}`} type="time" value={f.heure_fin} onChange={(e) => setF({ ...f, heure_fin: e.target.value })} /></div>
      </div>
      <fieldset className="flex flex-wrap gap-3"><legend className="text-xs text-subtle">Contenus autorisés (aucun coché : tous)</legend>
        {parent.types.map((t) => <label key={t.code} className="flex items-center gap-1"><input type="checkbox" checked={f.types.includes(t.code)} onChange={() => setF({ ...f, types: f.types.includes(t.code) ? f.types.filter((x) => x !== t.code) : [...f.types, t.code] })} /> {t.label}</label>)}
      </fieldset>
      <div className="flex gap-2">
        <Button size="sm" variant="outline" onClick={() => envoi.mutate({ chemin: `/kids/enfants/${enfant.id}/`, method: "PATCH", body: { minutes_par_jour: Number(f.minutes_par_jour), heure_debut: f.heure_debut || null, heure_fin: f.heure_fin || null, types_autorises: f.types, code_parent: code } })}>Enregistrer</Button>
        <Button size="sm" variant="ghost" className="text-danger" onClick={() => window.confirm(`Supprimer le profil de ${enfant.prenom} et son journal ?`) && envoi.mutate({ chemin: `/kids/enfants/${enfant.id}/`, method: "DELETE", body: { code_parent: code } })}>Supprimer le profil</Button>
      </div>
      {(journal.data?.activites?.length ?? 0) > 0 && journal.data && (
        <details><summary className="cursor-pointer text-primary">Journal des 14 derniers jours</summary>
          <ul className="mt-2 space-y-1">{journal.data.activites.slice(0, 15).map((a, i) => <li key={i} className="flex gap-2"><span className="w-28 text-subtle">{new Date(a.le).toLocaleDateString("fr-FR")}</span><span className="flex-1">{a.type} · {a.titre}</span><span>{a.minutes} min {a.score && `· ${a.score}`}</span></li>)}</ul>
        </details>
      )}
    </div>
  );
}

export default function KidsEspacePage() {
  useTitre("Alliance Kids");
  const ouvert = useEspaceOuvert("kids");
  const envoi = useEnvoi();
  const q = useQuery({ queryKey: ["kids", "parent"], queryFn: ({ signal }) => api<Parent>("/kids/", { signal }), enabled: ouvert });
  const [code, setCode] = useState("");
  const [nouveau, setNouveau] = useState({ prenom: "", annee_naissance: String(new Date().getFullYear() - 6), avatar: "agneau" });
  const [enfantActif, setEnfantActif] = useState<Enfant | null>(null);
  if (!ouvert) return <EspaceFerme titre="Alliance Kids n'est pas encore ouvert">L'espace des enfants, sous votre contrôle, arrivera ici.</EspaceFerme>;
  if (enfantActif) return <ModeEnfant enfant={enfantActif} onQuitter={() => setEnfantActif(null)} />;
  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Etat requete={q}>{(p) => (
        <>
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><Lock className="size-4" /> Code parent</CardTitle><Badge>{p.code_defini ? "Défini" : "À définir"}</Badge></CardHeader>
            <form className="flex flex-wrap items-end gap-2 px-5 pb-5" onSubmit={(e) => { e.preventDefault(); if (!p.code_defini) envoi.mutate({ chemin: "/kids/code/", method: "PUT", body: { code } }); }}>
              <div className="space-y-1"><Label htmlFor="code-parent">{p.code_defini ? "Votre code (pour modifier les réglages)" : "Choisissez un code (4 à 6 chiffres)"}</Label>
                <Input id="code-parent" type="password" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} className="w-40" /></div>
              {!p.code_defini && <Button type="submit" disabled={code.length < 4}>Définir</Button>}
              <p className="w-full text-xs text-subtle">Le code est demandé pour quitter le mode enfant et pour modifier les profils. Il n'est jamais affiché.</p>
            </form>
          </Card>
          {p.enfants.map((e) => (
            <Card key={e.id}>
              <CardHeader><CardTitle>{EMOJI[e.avatar]} {e.prenom} <span className="text-sm font-normal text-muted">({e.tranche} ans)</span></CardTitle>
                <Button onClick={() => setEnfantActif(e)} disabled={!p.code_defini}>Mode enfant</Button></CardHeader>
              <p className="flex items-center gap-1 px-5 pb-2 text-sm text-muted"><Clock className="size-4" /> {e.minutes_aujourdhui} / {e.minutes_par_jour} min aujourd'hui{!e.acces && ` · ${e.raison}`}</p>
              <Reglages enfant={e} parent={p} code={code} />
            </Card>
          ))}
          {p.code_defini && p.enfants.length < 6 && (
            <form className="grid gap-2 rounded-(--radius-card) border border-border bg-surface p-4 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); envoi.mutate({ chemin: "/kids/enfants/", method: "POST", body: { ...nouveau, annee_naissance: Number(nouveau.annee_naissance), code_parent: code } }); }}>
              <Input aria-label="Prénom de l'enfant" placeholder="Prénom" maxLength={40} value={nouveau.prenom} onChange={(e) => setNouveau({ ...nouveau, prenom: e.target.value })} />
              <Input aria-label="Année de naissance" type="number" value={nouveau.annee_naissance} onChange={(e) => setNouveau({ ...nouveau, annee_naissance: e.target.value })} />
              <Select aria-label="Avatar" value={nouveau.avatar} onChange={(e) => setNouveau({ ...nouveau, avatar: e.target.value })}>{p.avatars.map((a) => <option key={a} value={a}>{EMOJI[a]} {a}</option>)}</Select>
              <Button type="submit" disabled={!nouveau.prenom.trim() || code.length < 4}><Plus /> Ajouter</Button>
              <p className="text-xs text-subtle sm:col-span-4">Seuls le prénom, l'année de naissance et un avatar sont enregistrés. Saisissez votre code parent ci-dessus pour confirmer.</p>
            </form>
          )}
        </>
      )}</Etat>
    </div>
  );
}
