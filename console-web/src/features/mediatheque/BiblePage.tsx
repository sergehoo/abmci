import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, CircleAlert, Download, FilePlus2, Pencil, ShieldCheck, Trash2, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

type Integrite = {
  versets?: number;
  erreurs?: string[];
  versets_manquants?: number;
  exemples_manquants?: string[];
  livres_approches?: string[];
  date?: string;
};
type Edition = {
  id: number;
  code: string;
  name: string;
  language: string;
  edition: string;
  licence: "domaine_public" | "licence_accordee" | "licence_requise";
  licence_label: string;
  licence_detail: string;
  partage_autorise?: boolean;
  partage_max_versets?: number;
  mention_partage?: string;
  source_url: string;
  versification: string;
  ordre: number;
  telechargeable: boolean;
  publiee: boolean;
  total_verses: number;
  integrite: Integrite;
  integrite_ok: boolean;
  api_historique: boolean;
  fichier_sqlite_taille: number;
};
type ImportBible = { id: number; version: string; format: string; nom_fichier: string; statut: string; statut_label: string; rapport: Record<string, unknown>; created_at: string };
type Donnees = {
  editions: Edition[];
  imports: ImportBible[];
  droits: { update: boolean; manage: boolean };
  licences: { value: string; label: string }[];
  formats: { value: string; label: string }[];
};
type VerseJour = { id: number; date: string; reference: string; version: string; texte: string };
type Stats = { usages: Record<string, Record<string, number>>; fonctions: Record<string, number> };

const LIVRES: [string, string][] = [
  ["GEN", "Genèse"], ["EXO", "Exode"], ["LEV", "Lévitique"], ["NUM", "Nombres"], ["DEU", "Deutéronome"], ["JOS", "Josué"], ["JDG", "Juges"],
  ["RUT", "Ruth"], ["1SA", "1 Samuel"], ["2SA", "2 Samuel"], ["1KI", "1 Rois"], ["2KI", "2 Rois"], ["1CH", "1 Chroniques"], ["2CH", "2 Chroniques"],
  ["EZR", "Esdras"], ["NEH", "Néhémie"], ["EST", "Esther"], ["JOB", "Job"], ["PSA", "Psaumes"], ["PRO", "Proverbes"], ["ECC", "Ecclésiaste"],
  ["SNG", "Cantique des Cantiques"], ["ISA", "Ésaïe"], ["JER", "Jérémie"], ["LAM", "Lamentations"], ["EZK", "Ézéchiel"], ["DAN", "Daniel"],
  ["HOS", "Osée"], ["JOL", "Joël"], ["AMO", "Amos"], ["OBA", "Abdias"], ["JON", "Jonas"], ["MIC", "Michée"], ["NAM", "Nahum"], ["HAB", "Habacuc"],
  ["ZEP", "Sophonie"], ["HAG", "Aggée"], ["ZEC", "Zacharie"], ["MAL", "Malachie"], ["MAT", "Matthieu"], ["MRK", "Marc"], ["LUK", "Luc"],
  ["JHN", "Jean"], ["ACT", "Actes"], ["ROM", "Romains"], ["1CO", "1 Corinthiens"], ["2CO", "2 Corinthiens"], ["GAL", "Galates"],
  ["EPH", "Éphésiens"], ["PHP", "Philippiens"], ["COL", "Colossiens"], ["1TH", "1 Thessaloniciens"], ["2TH", "2 Thessaloniciens"],
  ["1TI", "1 Timothée"], ["2TI", "2 Timothée"], ["TIT", "Tite"], ["PHM", "Philémon"], ["HEB", "Hébreux"], ["JAS", "Jacques"],
  ["1PE", "1 Pierre"], ["2PE", "2 Pierre"], ["1JN", "1 Jean"], ["2JN", "2 Jean"], ["3JN", "3 Jean"], ["JUD", "Jude"], ["REV", "Apocalypse"],
];

const COULEUR_LICENCE: Record<Edition["licence"], string> = {
  domaine_public: "bg-success/15 text-success",
  licence_accordee: "bg-accent text-primary",
  licence_requise: "bg-warning/15 text-warning",
};

function EditionDialog({ e, licences, onClose }: { e: Partial<Edition>; licences: Donnees["licences"]; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState<Partial<Edition>>({ language: "fr", licence: "licence_requise", versification: "fr", ordre: 100, telechargeable: false, ...e });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const enregistrer = async () => {
    setErreurs({});
    try {
      const corps = { code: f.code, name: f.name, language: f.language, edition: f.edition ?? "", licence: f.licence, licence_detail: f.licence_detail ?? "", partage_autorise: !!f.partage_autorise, partage_max_versets: f.partage_max_versets ?? 5, mention_partage: f.mention_partage ?? "", source_url: f.source_url ?? "", versification: f.versification, ordre: f.ordre, telechargeable: f.telechargeable };
      await api(e.id ? `/console/bible/editions/${e.id}/` : "/console/bible/editions/", { method: e.id ? "PATCH" : "POST", body: corps });
      await qc.invalidateQueries({ queryKey: ["bible-console"] });
      toast.success("Édition enregistrée.");
      onClose();
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setErreurs(err.fields);
      else setErreurs({ detail: (err as Error).message });
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={e.id ? `Édition ${e.code}` : "Nouvelle édition"}
      description="Une édition sous droits reste au catalogue sans texte tant qu'aucun accord de licence n'est documenté."
      className="max-w-2xl"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            Annuler
          </Button>
          <Button onClick={enregistrer}>Enregistrer</Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Code" required error={erreurs.code}>
          {(p) => <Input {...p} maxLength={16} value={f.code ?? ""} disabled={!!e.id && !!e.total_verses} onChange={(x) => setF({ ...f, code: x.target.value.toUpperCase() })} />}
        </Field>
        <Field label="Nom" required error={erreurs.name}>
          {(p) => <Input {...p} value={f.name ?? ""} onChange={(x) => setF({ ...f, name: x.target.value })} />}
        </Field>
        <Field label="Langue" error={erreurs.language}>
          {(p) => (
            <Select {...p} className="w-full" value={f.language} onChange={(x) => setF({ ...f, language: x.target.value, versification: x.target.value === "en" ? "en" : "fr" })}>
              <option value="fr">Français</option>
              <option value="en">Anglais</option>
            </Select>
          )}
        </Field>
        <Field label="Édition (année)" error={erreurs.edition}>
          {(p) => <Input {...p} value={f.edition ?? ""} onChange={(x) => setF({ ...f, edition: x.target.value })} />}
        </Field>
        <Field label="Licence" error={erreurs.licence}>
          {(p) => (
            <Select {...p} className="w-full" value={f.licence} onChange={(x) => setF({ ...f, licence: x.target.value as Edition["licence"] })}>
              {licences.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Source" error={erreurs.source_url}>
          {(p) => <Input {...p} type="url" value={f.source_url ?? ""} onChange={(x) => setF({ ...f, source_url: x.target.value })} />}
        </Field>
        <Field label="Conditions de licence" error={erreurs.licence_detail} hint="Référence de l'accord, usages autorisés, mention obligatoire" className="sm:col-span-2">
          {(p) => <Textarea {...p} rows={3} value={f.licence_detail ?? ""} onChange={(x) => setF({ ...f, licence_detail: x.target.value })} />}
        </Field>
        {f.licence === "licence_accordee" && (
          <>
            <div className="flex items-center gap-3 pt-6 text-sm sm:col-span-2">
              <Switch checked={!!f.partage_autorise} onChange={(v) => setF({ ...f, partage_autorise: v })} label="Partage de versets autorisé par la licence" />
              Partage de versets autorisé par la licence (cartes bibliques)
            </div>
            {f.partage_autorise && (
              <>
                <Field label="Versets par partage" error={erreurs.partage_max_versets} hint="Limite fixée par le contrat (1 à 20)">
                  {(p) => <Input {...p} type="number" min={1} max={20} value={f.partage_max_versets ?? 5} onChange={(x) => setF({ ...f, partage_max_versets: Number(x.target.value) || 1 })} />}
                </Field>
                <Field label="Mention obligatoire" error={erreurs.mention_partage} hint="Affichée sur chaque carte partagée">
                  {(p) => <Input {...p} value={f.mention_partage ?? ""} onChange={(x) => setF({ ...f, mention_partage: x.target.value })} />}
                </Field>
              </>
            )}
          </>
        )}
        <Field label="Ordre d'affichage" error={erreurs.ordre}>
          {(p) => <Input {...p} type="number" min={0} value={f.ordre ?? 100} onChange={(x) => setF({ ...f, ordre: Number(x.target.value) || 0 })} />}
        </Field>
        <div className="flex items-center gap-3 pt-6 text-sm">
          <Switch checked={!!f.telechargeable} onChange={(v) => setF({ ...f, telechargeable: v })} label="Téléchargeable hors ligne" /> Téléchargeable hors ligne
        </div>
        {erreurs.detail && (
          <p role="alert" className="text-sm text-danger sm:col-span-2">
            {erreurs.detail}
          </p>
        )}
      </div>
    </Dialog>
  );
}

function Import({ donnees }: { donnees: Donnees }) {
  const qc = useQueryClient();
  const toast = useToast();
  const autorisees = donnees.editions.filter((e) => e.licence !== "licence_requise");
  const [version, setVersion] = useState<number | "">(autorisees[0]?.id ?? "");
  const [format, setFormat] = useState("usfm");
  const [fichier, setFichier] = useState<File | null>(null);
  const [suivi, setSuivi] = useState<ImportBible | null>(null);
  useEffect(() => {
    if (!suivi || ["termine", "echec"].includes(suivi.statut)) return;
    const t = setTimeout(async () => {
      const i = await api<ImportBible>(`/console/bible/imports/${suivi.id}/`);
      setSuivi(i);
      if (["termine", "echec"].includes(i.statut)) qc.invalidateQueries({ queryKey: ["bible-console"] });
    }, 2000);
    return () => clearTimeout(t);
  }, [suivi, qc]);
  const lancer = async () => {
    if (!fichier || !version) return;
    const form = new FormData();
    form.append("version", String(version));
    form.append("format", format);
    form.append("fichier", fichier);
    try {
      setSuivi(await apiForm<ImportBible>("/console/bible/imports/", form));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Card className="space-y-3 p-5">
      <h2 className="flex items-center gap-2 font-semibold">
        <Upload className="size-4 text-primary" /> Importer un texte
      </h2>
      <p className="text-sm text-muted">Fichier de l'éditeur ou d'une source libre vérifiée. L'import met l'édition à jour sans doublon, puis contrôle son intégrité.</p>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Édition à mettre à jour">
          {(p) => (
            <Select {...p} value={version} onChange={(e) => setVersion(Number(e.target.value))}>
              {autorisees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.code} — {e.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Format">
          {(p) => (
            <Select {...p} value={format} onChange={(e) => setFormat(e.target.value)}>
              {donnees.formats.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Fichier">{(p) => <Input {...p} type="file" accept=".zip,.usfm,.sfm,.usx,.xml,.json,.sqlite,.db,.sql" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} />}</Field>
        <Button onClick={lancer} disabled={!fichier || !version || !donnees.droits.update}>
          <Upload /> Importer
        </Button>
      </div>
      {suivi && (
        <p role="status" className="rounded-lg bg-surface-muted px-3 py-2 text-sm">
          Import {suivi.version} ({suivi.nom_fichier}) : <strong>{suivi.statut_label}</strong>
          {suivi.statut === "termine" &&
            ` — ${suivi.rapport.ajoutes} ajoutés, ${suivi.rapport.modifies} modifiés, ${suivi.rapport.retires} retirés, ${suivi.rapport.inchanges} inchangés ; intégrité ${suivi.rapport.integrite_ok ? "OK" : "à corriger"}`}
          {suivi.statut === "echec" && ` — ${String(suivi.rapport.erreur ?? "")}`}
        </p>
      )}
    </Card>
  );
}

function VersetsDuJour({ peut, editions }: { peut: boolean; editions: Edition[] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["bible-console", "vdj"], queryFn: () => api<VerseJour[]>("/console/bible/versets-du-jour/") });
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), livre: "JHN", chapitre: "3", verset: "16", verset_fin: "", version: "LSG" });
  const [suppression, setSuppression] = useState<VerseJour | null>(null);
  const programmer = async () => {
    try {
      await api("/console/bible/versets-du-jour/", { method: "POST", body: f });
      await qc.invalidateQueries({ queryKey: ["bible-console", "vdj"] });
      toast.success("Verset du jour programmé.");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Card className="space-y-3 p-5">
      <h2 className="flex items-center gap-2 font-semibold">
        <BookOpen className="size-4 text-primary" /> Versets du jour programmés
      </h2>
      <p className="text-sm text-muted">Prioritaires sur la sélection automatique, dans l'application et sur le portail.</p>
      {peut && (
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Date">{(p) => <Input {...p} type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />}</Field>
          <Field label="Livre">
            {(p) => (
              <Select {...p} value={f.livre} onChange={(e) => setF({ ...f, livre: e.target.value })}>
                {LIVRES.map(([c, n]) => (
                  <option key={c} value={c}>
                    {n}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Chapitre">{(p) => <Input {...p} className="w-20" inputMode="numeric" value={f.chapitre} onChange={(e) => setF({ ...f, chapitre: e.target.value })} />}</Field>
          <Field label="Verset">{(p) => <Input {...p} className="w-20" inputMode="numeric" value={f.verset} onChange={(e) => setF({ ...f, verset: e.target.value })} />}</Field>
          <Field label="Jusqu'au">{(p) => <Input {...p} className="w-20" inputMode="numeric" value={f.verset_fin} onChange={(e) => setF({ ...f, verset_fin: e.target.value })} />}</Field>
          <Field label="Édition du verset">
            {(p) => (
              <Select {...p} value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })}>
                {editions.filter((e) => e.publiee).map((e) => (
                  <option key={e.code}>{e.code}</option>
                ))}
              </Select>
            )}
          </Field>
          <Button onClick={programmer}>Programmer</Button>
        </div>
      )}
      {q.data?.length ? (
        <ul className="divide-y divide-border text-sm">
          {q.data.map((v) => (
            <li key={v.id} className="flex items-start gap-3 py-2">
              <span className="w-24 shrink-0 font-medium">{v.date}</span>
              <span className="flex-1">
                <strong>{v.reference}</strong> ({v.version}) — <span className="text-muted">{v.texte}</span>
              </span>
              {peut && (
                <Button variant="ghost" size="icon" aria-label={`Supprimer le verset du ${v.date}`} onClick={() => setSuppression(v)}>
                  <Trash2 />
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-subtle">Aucun verset programmé : sélection automatique.</p>
      )}
      <ConfirmDialog
        open={!!suppression}
        onOpenChange={(o) => !o && setSuppression(null)}
        title="Retirer ce verset programmé ?"
        message="La sélection automatique reprendra pour cette date."
        confirmLabel="Retirer"
        onConfirm={async () => {
          await api(`/console/bible/versets-du-jour/${suppression!.id}/`, { method: "DELETE" });
          await qc.invalidateQueries({ queryKey: ["bible-console", "vdj"] });
        }}
      />
    </Card>
  );
}

const METRIQUES: Record<string, string> = { lecture: "Chapitres lus", recherche: "Recherches", comparaison: "Comparaisons", telechargement: "Téléchargements" };

function Statistiques() {
  const q = useQuery({ queryKey: ["bible-console", "stats"], queryFn: () => api<Stats>("/console/bible/statistiques/") });
  if (!q.data) return null;
  return (
    <Card className="space-y-3 p-5">
      <h2 className="font-semibold">Usage (30 jours, compteurs anonymes)</h2>
      <div className="grid gap-3 sm:grid-cols-4">
        {Object.entries(METRIQUES).map(([m, label]) => (
          <div key={m} className="rounded-lg border border-border p-3">
            <p className="text-xs text-muted">{label}</p>
            <p className="text-2xl font-semibold">{Object.values(q.data.usages[m] ?? {}).reduce((a, b) => a + b, 0)}</p>
            <p className="truncate text-xs text-subtle">
              {Object.entries(q.data.usages[m] ?? {})
                .map(([v, n]) => `${v} ${n}`)
                .join(" · ") || "—"}
            </p>
          </div>
        ))}
      </div>
      <p className="text-xs text-muted">
        Fonctions personnelles (volumes seulement, contenus jamais visibles) : {q.data.fonctions.surlignages} surlignages, {q.data.fonctions.notes} notes,{" "}
        {q.data.fonctions.favoris} favoris, {q.data.fonctions.lecteurs_actifs_30j} lecteurs actifs.
      </p>
    </Card>
  );
}

export function BiblePage() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["bible-console", "editions"], queryFn: () => api<Donnees>("/console/bible/editions/") });
  const [edition, setEdition] = useState<Partial<Edition> | null>(null);
  const [detail, setDetail] = useState<number | null>(null);
  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const d = q.data;
  const agir = async (e: Edition, action: string, message: string) => {
    try {
      await api(`/console/bible/editions/${e.id}/${action}/`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["bible-console"] });
      toast.success(message);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <BookOpen className="size-5 text-primary" /> Bible : éditions et licences
          </h1>
          <p className="max-w-3xl text-sm text-muted">
            Éditions du domaine public importées depuis des sources vérifiées ; éditions sous droits au catalogue sans texte jusqu'à l'accord de l'éditeur. Une édition
            n'est publiée qu'après un contrôle d'intégrité concluant.
          </p>
        </div>
        {d.droits.update && (
          <Button variant="outline" onClick={() => setEdition({})}>
            <FilePlus2 /> Nouvelle édition
          </Button>
        )}
      </div>
      <Card className="overflow-x-auto">
        {d.editions.length ? (
          <table className="w-full text-sm">
            <thead className="border-b border-border text-left text-xs text-muted uppercase">
              <tr>
                <th className="px-4 py-2">Édition</th>
                <th className="px-2 py-2">Licence</th>
                <th className="px-2 py-2">Versets</th>
                <th className="px-2 py-2">Intégrité</th>
                <th className="px-2 py-2">État</th>
                <th className="px-2 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {d.editions.map((e) => (
                <tr key={e.id} className="align-top">
                  <td className="px-4 py-2">
                    <p className="font-medium">
                      {e.code} — {e.name}
                    </p>
                    <p className="text-xs text-muted">
                      {e.language === "en" ? "Anglais" : "Français"} {e.edition && `· ${e.edition}`} {e.api_historique && "· synchronisée par l'application publiée"}
                    </p>
                    {detail === e.id && e.integrite?.date && (
                      <div className="mt-2 rounded-lg bg-surface-muted p-2 text-xs">
                        <p>
                          {e.integrite.versets} versets · {e.integrite.versets_manquants} verset(s) de référence sans équivalent
                          {e.integrite.exemples_manquants?.length ? ` (ex. ${e.integrite.exemples_manquants.slice(0, 6).join(", ")})` : ""}
                        </p>
                        {!!e.integrite.livres_approches?.length && <p>Correspondance approchée : {e.integrite.livres_approches.join(", ")}</p>}
                        {!!e.integrite.erreurs?.length && <p className="text-danger">{e.integrite.erreurs.join(" ; ")}</p>}
                        <p className="text-subtle">Contrôlé le {formatDateTime(e.integrite.date)}</p>
                      </div>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    <Badge className={COULEUR_LICENCE[e.licence]}>{e.licence_label}</Badge>
                  </td>
                  <td className="px-2 py-2">{e.total_verses.toLocaleString("fr-FR")}</td>
                  <td className="px-2 py-2">
                    {e.total_verses ? (
                      <button type="button" className="flex items-center gap-1" onClick={() => setDetail(detail === e.id ? null : e.id)} aria-expanded={detail === e.id}>
                        {e.integrite_ok ? <CheckCircle2 className="size-4 text-success" /> : <CircleAlert className="size-4 text-warning" />}
                        <span className="underline">{e.integrite_ok ? "Conforme" : e.integrite?.date ? "À corriger" : "Non contrôlée"}</span>
                      </button>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-2 py-2">
                    {e.publiee ? <Badge className="bg-success/15 text-success">Publiée</Badge> : <Badge className="bg-surface-muted text-muted">Non publiée</Badge>}
                    {e.publiee && e.telechargeable && (
                      <p className="mt-1 flex items-center gap-1 text-xs text-muted">
                        <Download className="size-3" /> {e.fichier_sqlite_taille ? `${(e.fichier_sqlite_taille / 1e6).toFixed(1)} Mo` : "export à générer"}
                      </p>
                    )}
                  </td>
                  <td className="px-2 py-2">
                    <div className="flex flex-wrap justify-end gap-1">
                      {d.droits.update && (
                        <Button variant="ghost" size="icon" aria-label={`Modifier ${e.code}`} onClick={() => setEdition(e)}>
                          <Pencil />
                        </Button>
                      )}
                      {d.droits.update && e.total_verses > 0 && (
                        <Button variant="ghost" size="sm" onClick={() => agir(e, "integrite", "Intégrité contrôlée.")}>
                          <ShieldCheck /> Contrôler
                        </Button>
                      )}
                      {d.droits.manage && !e.publiee && e.licence !== "licence_requise" && e.total_verses > 0 && (
                        <Button variant="subtle" size="sm" disabled={!e.integrite_ok} title={e.integrite_ok ? "" : "Contrôle d'intégrité requis"} onClick={() => agir(e, "publier", `${e.code} publiée.`)}>
                          Publier
                        </Button>
                      )}
                      {d.droits.manage && e.publiee && !e.api_historique && (
                        <Button variant="ghost" size="sm" onClick={() => agir(e, "retirer", `${e.code} retirée.`)}>
                          Retirer
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState title="Aucune édition" />
        )}
      </Card>
      {d.droits.update && <Import donnees={d} />}
      <VersetsDuJour peut={d.droits.manage} editions={d.editions} />
      <Statistiques />
      {edition && <EditionDialog e={edition} licences={d.licences} onClose={() => setEdition(null)} />}
    </div>
  );
}
