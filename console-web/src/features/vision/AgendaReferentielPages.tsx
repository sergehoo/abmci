import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarRange, CheckCheck, Download, ListChecks, Plus, Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSession } from "@/features/auth/session";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import { cn } from "@/lib/utils";
import { type Code, type Codes, dateFr } from "./vision";

function Puces({ codes, valeur, onChange }: { codes: Code[]; valeur: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {codes.map((c) => {
        const actif = valeur.includes(c.code);
        return <button key={c.code} type="button" aria-pressed={actif} onClick={() => onChange(actif ? valeur.filter((x) => x !== c.code) : [...valeur, c.code])}
          className={cn("rounded-full border px-2.5 py-1 text-xs", actif ? "border-primary bg-accent text-primary" : "border-border text-muted")}>{c.libelle}</button>;
      })}
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ temps forts
type TempsFort = { id: number; titre: string; type: string; type_libelle: string; debut: string; fin: string; eglise: { id: number; nom: string } | null;
  references: string[]; themes: string[]; description: string; actif: boolean };

export function VisionTempsFortsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const session = useSession().data ?? undefined;
  const codes = useQuery({ queryKey: ["vision-codes"], queryFn: () => api<Codes>("/console/vision/codes/") });
  const q = useQuery({ queryKey: ["vision-temps-forts"], queryFn: () => api<TempsFort[]>("/console/vision/temps-forts/") });
  const eglises = (session?.eglises ?? []).filter((e) => can(session, "vision.create", e.id));
  const national = codes.data?.droits.create ?? false;
  const [f, setF] = useState<null | { id?: number; titre: string; type: string; debut: string; fin: string; eglise: string; references: string; themes: string[]; description: string }>(null);
  const [erreur, setErreur] = useState("");
  const enregistrer = async () => {
    if (!f) return;
    setErreur("");
    const corps = { ...f, eglise: f.eglise ? Number(f.eglise) : null, references: f.references.split("\n").map((r) => r.trim()).filter(Boolean) };
    try {
      await api(f.id ? `/console/vision/temps-forts/${f.id}/` : "/console/vision/temps-forts/", { method: f.id ? "PATCH" : "POST", body: corps });
      qc.invalidateQueries({ queryKey: ["vision-temps-forts"] });
      qc.invalidateQueries({ queryKey: ["vision-calendrier"] });
      toast.success("Temps fort enregistré.");
      setF(null);
    } catch (e) {
      setErreur(e instanceof ApiError && Object.keys(e.fields).length ? Object.values(e.fields).join(" ") : (e as Error).message);
    }
  };
  const supprimer = async (t: TempsFort) => {
    await api(`/console/vision/temps-forts/${t.id}/`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["vision-temps-forts"] });
    toast.success("Temps fort supprimé.");
  };
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><CalendarRange className="size-5 text-primary" /> Temps forts de l'agenda</h1>
          <p className="text-sm text-muted">Cultes à thème, conventions, jeûnes, prières, événements nationaux et locaux : la Parole du jour s'y adapte (un temps fort local ne concerne que son assemblée).</p>
        </div>
        {(national || eglises.length > 0) && <Button onClick={() => setF({ titre: "", type: "culte", debut: "", fin: "", eglise: national ? "" : String(eglises[0]?.id ?? ""), references: "", themes: [], description: "" })}><Plus /> Nouveau temps fort</Button>}
      </div>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-24" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.length ? (
          <ul className="divide-y divide-border">
            {q.data.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setF({ id: t.id, titre: t.titre, type: t.type, debut: t.debut, fin: t.fin, eglise: t.eglise ? String(t.eglise.id) : "", references: t.references.join("\n"), themes: t.themes, description: t.description })}>
                  <span className="block font-medium">{t.titre}</span>
                  <span className="block text-xs text-subtle">{t.type_libelle} · {dateFr(t.debut)}{t.fin !== t.debut && ` → ${dateFr(t.fin)}`} · {t.eglise?.nom ?? "National"}{t.references.length ? ` · ${t.references.join(", ")}` : ""}</span>
                </button>
                {!t.actif && <Badge className="bg-surface-muted text-muted">Inactif</Badge>}
                <Button variant="ghost" size="icon" aria-label={`Supprimer ${t.titre}`} onClick={() => supprimer(t)}><Trash2 /></Button>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun temps fort">Ajoutez les jeûnes, conventions et cultes à thème de l'année.</EmptyState>}
      </Card>
      {f && codes.data && (
        <Dialog open onOpenChange={(o) => !o && setF(null)} className="max-w-2xl" title={f.id ? "Temps fort" : "Nouveau temps fort"}
          footer={<><Button variant="outline" onClick={() => setF(null)}>Annuler</Button><Button onClick={enregistrer} disabled={!f.titre.trim() || !f.debut}>Enregistrer</Button></>}>
          <div className="grid gap-4 sm:grid-cols-2">
            {erreur && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-800 sm:col-span-2">{erreur}</p>}
            <Field label="Titre" required className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
            <Field label="Type">{(p) => <Select {...p} className="h-10 w-full" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{codes.data!.types_temps_forts.map((c) => <option key={c.code} value={c.code}>{c.libelle}</option>)}</Select>}</Field>
            <Field label="Assemblée">{(p) => <Select {...p} className="h-10 w-full" value={f.eglise} onChange={(e) => setF({ ...f, eglise: e.target.value })}>{national && <option value="">National</option>}{eglises.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>}</Field>
            <Field label="Début" required>{(p) => <Input {...p} type="date" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
            <Field label="Fin" hint="Vide : un seul jour">{(p) => <Input {...p} type="date" value={f.fin} onChange={(e) => setF({ ...f, fin: e.target.value })} />}</Field>
            <Field label="Passages (un par ligne, facultatif)" hint="Donnés en rotation pendant le temps fort" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} value={f.references} onChange={(e) => setF({ ...f, references: e.target.value })} />}</Field>
            <fieldset className="sm:col-span-2"><legend className="mb-1.5 text-sm font-medium">Thèmes (sans passage : choix dans le référentiel)</legend><Puces codes={codes.data.themes} valeur={f.themes} onChange={(v) => setF({ ...f, themes: v })} /></fieldset>
            <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
          </div>
        </Dialog>
      )}
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ référentiel
type Verset = { id: number; reference: string; texte: string; themes: string[]; circonstances: string[]; statut: string; statut_libelle: string; source: string; source_libelle: string; justification: string };
type Page = { count: number; results: Verset[]; totaux: Record<string, number> };

export function VisionReferentielPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const codes = useQuery({ queryKey: ["vision-codes"], queryFn: () => api<Codes>("/console/vision/codes/") });
  const [filtre, setFiltre] = useState({ statut: "propose", tag: "", q: "" });
  const [selection, setSelection] = useState<number[]>([]);
  const [ajout, setAjout] = useState<null | { reference: string; themes: string[]; circonstances: string[] }>(null);
  const [ia, setIa] = useState<null | { sujet: string; tags: string[]; resultats?: { reference: string; texte: string; justification: string; nouveau: boolean }[]; envoi?: boolean }>(null);
  const qs = new URLSearchParams({ page_size: "100", ...(filtre.statut && { statut: filtre.statut }), ...(filtre.tag && { tag: filtre.tag }), ...(filtre.q && { q: filtre.q }) });
  const q = useQuery({ queryKey: ["vision-referentiel", filtre], queryFn: () => api<Page>(`/console/vision/referentiel/?${qs}`) });
  const libelles = Object.fromEntries([...(codes.data?.themes ?? []), ...(codes.data?.circonstances ?? [])].map((c) => [c.code, c.libelle]));
  const rafraichir = () => { setSelection([]); qc.invalidateQueries({ queryKey: ["vision-referentiel"] }); };
  const action = async (nom: string, corps?: object) => {
    try {
      const r = await api<Record<string, unknown>>(`/console/vision/referentiel/actions/${nom}/`, { method: "POST", body: corps });
      rafraichir();
      return r;
    } catch (e) {
      toast.error((e as Error).message);
      return null;
    }
  };
  const statut = async (v: Verset, s: string) => {
    await api(`/console/vision/referentiel/${v.id}/`, { method: "PATCH", body: { statut: s } });
    rafraichir();
  };
  const droits = codes.data?.droits;
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><ListChecks className="size-5 text-primary" /> Référentiel de versets</h1>
          <p className="text-sm text-muted">Passages par thème et circonstance utilisés par la Parole du jour. Seuls les passages validés pastoralement sont diffusés ; le texte vient toujours de l'édition officielle.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {droits?.create && <Button variant="outline" onClick={async () => { const r = await action("importer"); if (r) toast.success(`Catalogue : ${r.crees} passage(s) proposé(s), ${r.existants} déjà présent(s).`); }}><Download /> Importer le catalogue</Button>}
          {droits?.create && <Button variant="outline" onClick={() => setIa({ sujet: "", tags: [] })}><Sparkles /> Suggestions IA</Button>}
          {droits?.create && <Button onClick={() => setAjout({ reference: "", themes: [], circonstances: [] })}><Plus /> Ajouter</Button>}
        </div>
      </div>
      <Card className="flex flex-wrap items-end gap-3 p-4">
        <Select aria-label="Statut" className="h-10" value={filtre.statut} onChange={(e) => setFiltre({ ...filtre, statut: e.target.value })}>
          <option value="">Tous ({Object.values(q.data?.totaux ?? {}).reduce((a, b) => a + b, 0)})</option>
          <option value="propose">À valider ({q.data?.totaux.propose ?? 0})</option>
          <option value="valide">Validés ({q.data?.totaux.valide ?? 0})</option>
          <option value="ecarte">Écartés ({q.data?.totaux.ecarte ?? 0})</option>
        </Select>
        <Select aria-label="Thème ou circonstance" className="h-10" value={filtre.tag} onChange={(e) => setFiltre({ ...filtre, tag: e.target.value })}>
          <option value="">Tous thèmes et circonstances</option>
          <optgroup label="Thèmes">{codes.data?.themes.map((c) => <option key={c.code} value={c.code}>{c.libelle}</option>)}</optgroup>
          <optgroup label="Circonstances">{codes.data?.circonstances.map((c) => <option key={c.code} value={c.code}>{c.libelle}</option>)}</optgroup>
        </Select>
        <Input aria-label="Livre" placeholder="Livre (ex. Jean)" className="w-44" value={filtre.q} onChange={(e) => setFiltre({ ...filtre, q: e.target.value })} />
        <span className="flex-1" />
        {droits?.manage && selection.length > 0 && <Button onClick={async () => { const r = await action("valider", { ids: selection }); if (r) toast.success(`${r.valides} passage(s) validé(s).`); }}><CheckCheck /> Valider la sélection ({selection.length})</Button>}
      </Card>
      <Card>
        {q.isPending ? <Skeleton className="m-5 h-40" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : q.data.results.length ? (
          <ul className="divide-y divide-border">
            {droits?.manage && filtre.statut === "propose" && (
              <li className="px-5 py-2 text-xs"><label className="flex items-center gap-2"><input type="checkbox" className="size-4" checked={selection.length === q.data.results.length}
                onChange={(e) => setSelection(e.target.checked ? q.data.results.map((v) => v.id) : [])} /> Tout sélectionner</label></li>
            )}
            {q.data.results.map((v) => (
              <li key={v.id} className="flex items-start gap-3 px-5 py-3 text-sm">
                {droits?.manage && v.statut === "propose" && <input type="checkbox" aria-label={`Sélectionner ${v.reference}`} className="mt-1 size-4" checked={selection.includes(v.id)} onChange={(e) => setSelection(e.target.checked ? [...selection, v.id] : selection.filter((x) => x !== v.id))} />}
                <div className="min-w-0 flex-1">
                  <p><strong>{v.reference}</strong> <span className="text-xs text-subtle">· {v.source_libelle}</span></p>
                  <p className="line-clamp-2 font-serif text-muted">{v.texte}</p>
                  <div className="mt-1 flex flex-wrap gap-1">{[...v.circonstances, ...v.themes].map((c) => <Badge key={c} className="bg-surface-muted text-muted">{libelles[c] ?? c}</Badge>)}</div>
                  {v.justification && <p className="mt-1 text-xs text-subtle">Suggestion : {v.justification}</p>}
                </div>
                <Badge className={cn(v.statut === "valide" ? "bg-emerald-100 text-emerald-900" : v.statut === "ecarte" ? "bg-red-50 text-red-800" : "bg-amber-100 text-amber-900")}>{v.statut_libelle}</Badge>
                {droits?.manage && v.statut !== "valide" && <Button size="sm" variant="outline" onClick={() => statut(v, "valide")}>Valider</Button>}
                {droits?.manage && v.statut !== "ecarte" && <Button size="sm" variant="ghost" onClick={() => statut(v, "ecarte")}>Écarter</Button>}
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun passage">Importez le catalogue de référence ou ajoutez des passages.</EmptyState>}
      </Card>
      {ajout && codes.data && (
        <Dialog open onOpenChange={(o) => !o && setAjout(null)} className="max-w-2xl" title="Ajouter un passage"
          footer={<><Button variant="outline" onClick={() => setAjout(null)}>Annuler</Button><Button disabled={!ajout.reference.trim()} onClick={async () => {
            try { await api("/console/vision/referentiel/", { method: "POST", body: ajout }); rafraichir(); setAjout(null); toast.success("Passage proposé à la validation."); }
            catch (e) { toast.error(e instanceof ApiError && Object.keys(e.fields).length ? Object.values(e.fields).join(" ") : (e as Error).message); }
          }}>Ajouter</Button></>}>
          <div className="space-y-4">
            <Field label="Référence" hint="Ex. : Romains 8:28 ou Ésaïe 40:29-31">{(p) => <Input {...p} value={ajout.reference} onChange={(e) => setAjout({ ...ajout, reference: e.target.value })} />}</Field>
            <fieldset><legend className="mb-1.5 text-sm font-medium">Thèmes</legend><Puces codes={codes.data.themes} valeur={ajout.themes} onChange={(v) => setAjout({ ...ajout, themes: v })} /></fieldset>
            <fieldset><legend className="mb-1.5 text-sm font-medium">Circonstances</legend><Puces codes={codes.data.circonstances} valeur={ajout.circonstances} onChange={(v) => setAjout({ ...ajout, circonstances: v })} /></fieldset>
          </div>
        </Dialog>
      )}
      {ia && codes.data && (
        <Dialog open onOpenChange={(o) => !o && setIa(null)} className="max-w-3xl" title="Suggestions de l'IA"
          description="L'IA propose seulement des références : le texte est lu dans l'édition officielle et chaque passage reste « à valider » par l'équipe pastorale."
          footer={<><Button variant="outline" onClick={() => setIa(null)}>Fermer</Button><Button disabled={!ia.sujet.trim() || ia.envoi} onClick={async () => {
            setIa({ ...ia, envoi: true });
            const r = await action("suggerer", { sujet: ia.sujet, tags: ia.tags });
            setIa({ ...ia, envoi: false, resultats: (r?.suggestions as never) ?? ia.resultats });
          }}>{ia.envoi ? "Recherche…" : "Proposer"}</Button></>}>
          <div className="space-y-4">
            <Field label="Thème ou circonstance">{(p) => <Input {...p} placeholder="Ex. : témoigner de sa foi au travail" value={ia.sujet} onChange={(e) => setIa({ ...ia, sujet: e.target.value })} />}</Field>
            <fieldset><legend className="mb-1.5 text-sm font-medium">Classer les propositions sous</legend><Puces codes={[...codes.data.themes, ...codes.data.circonstances]} valeur={ia.tags} onChange={(v) => setIa({ ...ia, tags: v })} /></fieldset>
            {ia.resultats && (ia.resultats.length ? (
              <ul className="space-y-2">{ia.resultats.map((s) => <li key={s.reference} className="rounded-lg border border-border p-3 text-sm"><strong>{s.reference}</strong>{!s.nouveau && <span className="text-xs text-subtle"> (déjà présent)</span>}<p className="font-serif text-muted">{s.texte}</p><p className="text-xs text-subtle">{s.justification}</p></li>)}</ul>
            ) : <p className="text-sm text-muted">Aucune référence vérifiable proposée.</p>)}
          </div>
        </Dialog>
      )}
    </div>
  );
}
