import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Megaphone, Plus, Rocket, Send, Sun, Undo2 } from "lucide-react";
import { useState } from "react";
import { BlocsRendu } from "@/features/communication/eglise/BlocsRendu";
import { EditeurTexte } from "@/features/communication/eglise/EditeurTexte";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { type Codes, dateFr, fond, FONDS, MOIS, STATUTS, type Theme, type ThemeCourt } from "./vision";

const vide = { id: 0, niveau: "annuel", annee: String(new Date().getFullYear()), mois: "", titre: "", sous_titre: "", debut: "", fin: "",
  references: "", version: "LSG", exhortation: "", credo: "", auteur: "", video_url: "", fond: "aube", themes: [] as string[],
  publier_fil: true, notifier: true };
type Brouillon = typeof vide;

function brouillonDe(t: Theme): Brouillon {
  return { id: t.id, niveau: t.niveau, annee: String(t.annee), mois: t.mois ? String(t.mois) : "", titre: t.titre, sous_titre: t.sous_titre,
    debut: t.debut, fin: t.fin, references: t.references.join("\n"), version: t.version, exhortation: t.exhortation_source,
    credo: t.credo_source, auteur: t.auteur, video_url: t.video_url, fond: t.fond, themes: t.themes, publier_fil: t.publier_fil, notifier: t.notifier };
}

/** Aperçu mobile : hero du thème, passages, exhortation et credo tels que l'application les affiche. */
function ApercuMobile({ t }: { t: Theme }) {
  const f = fond(t.fond);
  return (
    <div className="mx-auto w-[300px] rounded-[2.2rem] border-8 border-neutral-900 bg-neutral-50 shadow-xl">
      <div className="h-[560px] overflow-y-auto rounded-[1.6rem]">
        <div className="relative min-h-52 p-5 text-white" style={{ background: f.fond, color: f.encre }}>
          {t.visuel && <img src={t.visuel} alt="" className="absolute inset-0 size-full object-cover opacity-90" />}
          <div className="relative mt-24 rounded-xl bg-black/35 p-3 backdrop-blur-sm">
            <p className="text-[10px] font-semibold uppercase tracking-widest" style={{ color: f.accent }}>{t.niveau === "annuel" ? `Thème de l'année ${t.annee}` : `Thème du mois · ${t.periode}`}</p>
            <p className="font-serif text-xl font-semibold leading-tight text-white">{t.titre}</p>
            <p className="text-xs text-white/85">{t.references.join(" · ")}</p>
          </div>
        </div>
        <div className="space-y-3 p-4 text-sm text-neutral-800">
          {t.passages.map((p) => (
            <blockquote key={p.reference} className="rounded-lg border-l-4 border-indigo-500 bg-white p-3 shadow-sm">
              <p className={cn("font-serif italic", p.introuvable && "text-red-600")}>{p.introuvable ? "Passage introuvable dans l'édition" : p.texte}</p>
              <p className="mt-1 text-xs font-semibold text-indigo-700">{p.reference}</p>
            </blockquote>
          ))}
          {t.exhortation.length > 0 && <div className="rounded-lg bg-white p-3 shadow-sm"><p className="mb-1 text-xs font-semibold uppercase text-neutral-500">Exhortation{t.auteur && ` · ${t.auteur}`}</p><BlocsRendu blocs={t.exhortation} /></div>}
          {t.credo.length > 0 && (
            <div className="rounded-lg p-3 text-white" style={{ background: f.fond, color: f.encre }}>
              <p className="mb-2 text-xs font-semibold uppercase" style={{ color: f.accent }}>Credo</p>
              <ol className="space-y-1.5 font-serif">{t.credo.map((l, i) => <li key={i}>{l}</li>)}</ol>
            </div>
          )}
          {!t.exhortation.length && !t.credo.length && <p className="text-center text-xs text-neutral-500">Exhortation et credo non encore saisis (jamais générés automatiquement).</p>}
        </div>
      </div>
    </div>
  );
}

function Editeur({ initial, codes, onClose }: { initial: Brouillon; codes: Codes; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState(initial);
  const [id, setId] = useState(initial.id);
  const [fichiers, setFichiers] = useState<Record<string, File | null>>({});
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const [motif, setMotif] = useState("");
  const theme = useQuery({ queryKey: ["vision-theme", id], queryFn: () => api<Theme>(`/console/vision/themes/${id}/`), enabled: id > 0 });
  const t = theme.data;
  const verrouille = t?.statut === "valide" && !codes.droits.manage;

  const enregistrer = async () => {
    setEnvoi(true);
    setErreurs({});
    const form = new FormData();
    const champs = { ...f, references: JSON.stringify(f.references.split("\n").map((r) => r.trim()).filter(Boolean)), themes: JSON.stringify(f.themes) };
    for (const [k, v] of Object.entries(champs)) if (k !== "id") form.append(k, typeof v === "boolean" ? String(v) : String(v ?? ""));
    for (const [k, v] of Object.entries(fichiers)) if (v) form.append(k, v);
    try {
      const r = await apiForm<Theme>(id ? `/console/vision/themes/${id}/` : "/console/vision/themes/", form, id ? "PATCH" : "POST");
      setId(r.id);
      setF(brouillonDe(r));
      setFichiers({});
      qc.setQueryData(["vision-theme", r.id], r);
      qc.invalidateQueries({ queryKey: ["vision-themes"] });
      toast.success("Thème enregistré.");
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };
  const agir = async (action: string) => {
    try {
      const r = action === "lancer"
        ? await api<Theme>(`/console/vision/themes/${id}/lancer/`, { method: "POST" })
        : await api<Theme>(`/console/vision/themes/${id}/statut/`, { method: "POST", body: { action, motif } });
      qc.setQueryData(["vision-theme", id], r);
      qc.invalidateQueries({ queryKey: ["vision-themes"] });
      setMotif("");
      toast.success(action === "lancer" ? "Lancement officiel effectué." : `Statut : ${STATUTS[r.statut].libelle}.`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const fichier = (champ: string, accept: string, libelle: string, actuel?: string | null) => (
    <Field label={libelle} hint={actuel ? "Un fichier est déjà enregistré ; en choisir un autre le remplace." : undefined}>
      {(p) => <input {...p} type="file" accept={accept} disabled={verrouille} className="block w-full text-sm" onChange={(e) => setFichiers({ ...fichiers, [champ]: e.target.files?.[0] ?? null })} />}
    </Field>
  );

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} className="max-w-6xl" title={id ? `Thème : ${f.titre}` : "Nouveau thème"}
      description="Contenu officiel : titre, passages, exhortation et credo sont saisis par l'équipe puis validés pastoralement. Rien n'est généré."
      footer={<><Button variant="outline" onClick={onClose}>Fermer</Button><Button onClick={enregistrer} disabled={envoi || verrouille || !f.titre.trim()}>Enregistrer</Button></>}>
      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          {erreurs.detail && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{erreurs.detail}</p>}
          {t && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border p-3 text-sm">
              <Badge className={STATUTS[t.statut].classe}>{STATUTS[t.statut].libelle}</Badge>
              {t.lance_le && <Badge className="bg-indigo-100 text-indigo-900">Lancé le {new Date(t.lance_le).toLocaleDateString("fr-FR")}</Badge>}
              {t.valide_par && <span className="text-xs text-subtle">Validé par {t.valide_par}</span>}
              <span className="flex-1" />
              {t.statut === "brouillon" && <Button size="sm" variant="outline" onClick={() => agir("soumettre")}><Send /> Soumettre à la validation</Button>}
              {codes.droits.manage && (t.statut === "en_validation" || t.statut === "brouillon") && <Button size="sm" onClick={() => agir("valider")}><CheckCircle2 /> Valider pastoralement</Button>}
              {codes.droits.manage && t.statut === "en_validation" && <Button size="sm" variant="outline" disabled={!motif.trim()} onClick={() => agir("refuser")}><Undo2 /> Renvoyer</Button>}
              {codes.droits.manage && t.statut === "valide" && !t.lance_le && t.en_cours && <Button size="sm" variant="subtle" onClick={() => agir("lancer")}><Rocket /> Lancer maintenant</Button>}
              {codes.droits.manage && t.statut !== "retire" && <Button size="sm" variant="ghost" onClick={() => agir("retirer")}>Retirer</Button>}
              {codes.droits.manage && t.statut === "retire" && <Button size="sm" variant="ghost" onClick={() => agir("restaurer")}>Restaurer</Button>}
              {codes.droits.manage && t.statut === "en_validation" && (
                <Input className="mt-2 w-full" placeholder="Observations pastorales (obligatoires pour renvoyer)" value={motif} onChange={(e) => setMotif(e.target.value)} />
              )}
              {t.motif && <p className="w-full text-xs text-muted">Observations : {t.motif}</p>}
            </div>
          )}
          <fieldset disabled={verrouille} className="grid gap-4 sm:grid-cols-3">
            <Field label="Niveau">{(p) => <Select {...p} className="h-10 w-full" value={f.niveau} onChange={(e) => setF({ ...f, niveau: e.target.value })}><option value="annuel">Thème annuel</option><option value="mensuel">Thème mensuel</option></Select>}</Field>
            <Field label="Année" error={erreurs.annee}>{(p) => <Input {...p} type="number" min={2000} max={2100} value={f.annee} onChange={(e) => setF({ ...f, annee: e.target.value })} />}</Field>
            {f.niveau === "mensuel" ? (
              <Field label="Mois" error={erreurs.mois}>{(p) => <Select {...p} className="h-10 w-full" value={f.mois} onChange={(e) => setF({ ...f, mois: e.target.value })}><option value="">—</option>{MOIS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select>}</Field>
            ) : <div />}
            <Field label="Titre" required error={erreurs.titre} className="sm:col-span-2">{(p) => <Input {...p} maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} />}</Field>
            <Field label="Fond des cartes">{(p) => <Select {...p} className="h-10 w-full" value={f.fond} onChange={(e) => setF({ ...f, fond: e.target.value })}>{codes.fonds.map((c) => <option key={c} value={c}>{FONDS[c]?.nom ?? c}</option>)}</Select>}</Field>
            <Field label="Sous-titre" className="sm:col-span-3">{(p) => <Input {...p} maxLength={200} value={f.sous_titre} onChange={(e) => setF({ ...f, sous_titre: e.target.value })} />}</Field>
            <Field label="Début" hint="Vide : début de l'année ou du mois" error={erreurs.debut}>{(p) => <Input {...p} type="date" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} />}</Field>
            <Field label="Fin" error={erreurs.fin}>{(p) => <Input {...p} type="date" value={f.fin} onChange={(e) => setF({ ...f, fin: e.target.value })} />}</Field>
            <Field label="Édition biblique">{(p) => <Input {...p} maxLength={16} value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })} />}</Field>
            <Field label="Passages (un par ligne)" required hint="Ex. : Ésaïe 60:20-22 — vérifiés dans l'édition" error={erreurs.references} className="sm:col-span-3">
              {(p) => <Textarea {...p} rows={3} value={f.references} onChange={(e) => setF({ ...f, references: e.target.value })} />}
            </Field>
            <fieldset className="sm:col-span-3">
              <legend className="mb-1.5 text-sm font-medium">Thèmes pour la Parole du jour</legend>
              <div className="flex flex-wrap gap-1.5">
                {codes.themes.map((c) => {
                  const actif = f.themes.includes(c.code);
                  return <button key={c.code} type="button" aria-pressed={actif} onClick={() => setF({ ...f, themes: actif ? f.themes.filter((x) => x !== c.code) : [...f.themes, c.code] })}
                    className={cn("rounded-full border px-2.5 py-1 text-xs", actif ? "border-primary bg-accent text-primary" : "border-border text-muted")}>{c.libelle}</button>;
                })}
              </div>
            </fieldset>
            <Field label="Exhortation" className="sm:col-span-3">{(p) => <EditeurTexte id={p.id} valeur={f.exhortation} onChange={(v) => setF({ ...f, exhortation: v })} medias={[]} lignes={8} desactive={verrouille} apercuUrl="/console/vision/apercu/" />}</Field>
            <Field label="Auteur de l'exhortation">{(p) => <Input {...p} maxLength={120} value={f.auteur} onChange={(e) => setF({ ...f, auteur: e.target.value })} />}</Field>
            <Field label="Vidéo (lien https)" className="sm:col-span-2" error={erreurs.video_url}>{(p) => <Input {...p} value={f.video_url} onChange={(e) => setF({ ...f, video_url: e.target.value })} />}</Field>
            <Field label="Credo (une déclaration par ligne)" className="sm:col-span-3">{(p) => <Textarea {...p} rows={6} value={f.credo} onChange={(e) => setF({ ...f, credo: e.target.value })} />}</Field>
            {fichier("visuel", "image/jpeg,image/png,image/webp", "Visuel officiel HD (15 Mo)", t?.visuel_hd)}
            {fichier("audio", "audio/*", "Exhortation audio", t?.audio)}
            {fichier("credo_audio", "audio/*", "Credo audio", t?.credo_audio)}
            <div className="flex flex-wrap gap-6 sm:col-span-3">
              <label className="flex items-center gap-2 text-sm"><Switch checked={f.publier_fil} onChange={(v) => setF({ ...f, publier_fil: v })} label="Publier dans le fil" /> Publier dans le fil au lancement</label>
              <label className="flex items-center gap-2 text-sm"><Switch checked={f.notifier} onChange={(v) => setF({ ...f, notifier: v })} label="Notifier" /> Notifier les membres au lancement</label>
            </div>
          </fieldset>
        </div>
        <aside className="space-y-2">
          <p className="text-center text-xs font-medium text-muted">Aperçu mobile {id ? "(dernier enregistrement)" : ""}</p>
          {t ? <ApercuMobile t={t} /> : <p className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted">Enregistrez le brouillon pour voir l'aperçu.</p>}
        </aside>
      </div>
    </Dialog>
  );
}

function Ligne({ t, onOpen }: { t: ThemeCourt; onOpen: () => void }) {
  return (
    <li>
      <button type="button" onClick={onOpen} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left text-sm hover:bg-surface-muted">
        <span className="h-10 w-16 shrink-0 rounded-md bg-cover bg-center" style={{ background: t.visuel ? `center/cover url(${t.visuel})` : fond(t.fond).fond }} />
        <span className="min-w-0 flex-1">
          <span className="block font-medium text-foreground">{t.titre}</span>
          <span className="block text-xs text-subtle">{t.periode} · {t.references.join(" · ") || "aucun passage"} · du {dateFr(t.debut)} au {dateFr(t.fin)}</span>
        </span>
        {t.en_cours && t.statut === "valide" && <Badge className="bg-indigo-100 text-indigo-900">En cours</Badge>}
        {t.a_venir && t.statut === "valide" && <Badge>Programmé</Badge>}
        {!t.a_visuel && <Badge className="bg-amber-50 text-amber-800">Visuel manquant</Badge>}
        <Badge className={STATUTS[t.statut].classe}>{STATUTS[t.statut].libelle}</Badge>
      </button>
    </li>
  );
}

export function VisionThemesPage() {
  const [annee, setAnnee] = useState(String(new Date().getFullYear()));
  const codes = useQuery({ queryKey: ["vision-codes"], queryFn: () => api<Codes>("/console/vision/codes/") });
  const q = useQuery({ queryKey: ["vision-themes", annee], queryFn: () => api<ThemeCourt[]>(`/console/vision/themes/${annee ? `?annee=${annee}` : ""}`) });
  const [ouvert, setOuvert] = useState<Brouillon | null>(null);
  const annuels = (q.data ?? []).filter((t) => t.niveau === "annuel");
  const mensuels = (q.data ?? []).filter((t) => t.niveau === "mensuel");
  const ouvrir = async (t: ThemeCourt) => setOuvert(brouillonDe(await api<Theme>(`/console/vision/themes/${t.id}/`)));
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Sun className="size-5 text-primary" /> Vision spirituelle</h1>
          <p className="text-sm text-muted">Thèmes annuels et mensuels officiels : passages, exhortation, credo, visuel. Validation pastorale, lancement automatique à la date (fil et notification), archives.</p>
        </div>
        <div className="flex gap-2">
          <Select aria-label="Année" className="h-10" value={annee} onChange={(e) => setAnnee(e.target.value)}>
            <option value="">Toutes les années</option>
            {Array.from({ length: 8 }, (_, i) => new Date().getFullYear() + 2 - i).map((a) => <option key={a} value={a}>{a}</option>)}
          </Select>
          {codes.data?.droits.create && <Button onClick={() => setOuvert({ ...vide, annee: annee || vide.annee })}><Plus /> Nouveau thème</Button>}
        </div>
      </div>
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : !q.data.length ? (
        <EmptyState title="Aucun thème pour cette période">Créez le thème de l'année puis ses thèmes mensuels.</EmptyState>
      ) : (
        <>
          <Card><h2 className="flex items-center gap-2 border-b border-border px-5 py-3 text-sm font-semibold"><Megaphone className="size-4" /> Thèmes annuels</h2>
            <ul className="divide-y divide-border">{annuels.map((t) => <Ligne key={t.id} t={t} onOpen={() => ouvrir(t)} />)}</ul></Card>
          <Card><h2 className="border-b border-border px-5 py-3 text-sm font-semibold">Thèmes mensuels</h2>
            {mensuels.length ? <ul className="divide-y divide-border">{mensuels.map((t) => <Ligne key={t.id} t={t} onOpen={() => ouvrir(t)} />)}</ul>
              : <p className="px-5 py-4 text-sm text-muted">Aucun thème mensuel.</p>}</Card>
        </>
      )}
      {ouvert && codes.data && <Editeur initial={ouvert} codes={codes.data} onClose={() => setOuvert(null)} />}
    </div>
  );
}
