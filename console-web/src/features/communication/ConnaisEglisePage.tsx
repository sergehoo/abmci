import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Church,
  Eye,
  FilePlus2,
  History,
  Pencil,
  Send,
  Trash2,
  Undo2,
} from "lucide-react";
import { Fragment, useMemo, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import { BlocsRendu } from "./eglise/BlocsRendu";
import { EditeurTexte } from "./eglise/EditeurTexte";
import type { Accueil, Article, Bloc, Contenu, EntreeHistorique, Media, Rubrique, Statut, TypeContenu } from "./eglise/types";
import { titreDe } from "./eglise/types";

const ONGLETS: { code: TypeContenu | "validation"; label: string }[] = [
  { code: "rubriques", label: "Rubriques et articles" },
  { code: "dirigeants", label: "Dirigeants" },
  { code: "ministeres", label: "Ministères" },
  { code: "medias", label: "Médias" },
  { code: "validation", label: "À valider" },
];

const COULEURS: Record<Statut, string> = {
  brouillon: "bg-surface-muted text-muted",
  en_validation: "bg-warning/15 text-warning",
  publie: "bg-success/15 text-success",
  archive: "bg-surface-muted text-subtle line-through",
};

function StatutBadge({ c }: { c: Contenu }) {
  return (
    <span className="flex items-center gap-1">
      <Badge className={COULEURS[c.statut]}>{c.statut_label}</Badge>
      {c.modifie_depuis_publication && c.statut !== "publie" && (
        <Badge className="bg-accent text-primary" title="Une version publiée reste en ligne jusqu'à la validation des modifications">
          Version publiée en ligne
        </Badge>
      )}
    </span>
  );
}

/** Actions du flux éditorial selon le statut et les droits. */
function ActionsFlux({ type, c, droits, onFait }: { type: TypeContenu; c: Contenu; droits: Accueil["droits"]; onFait: () => void }) {
  const toast = useToast();
  const [renvoi, setRenvoi] = useState(false);
  const [commentaire, setCommentaire] = useState("");
  const agir = async (action: string, corps?: unknown) => {
    try {
      await api(`/console/eglise/${type}/${c.id}/${action}/`, { method: "POST", body: corps ?? {} });
      toast.success(
        { soumettre: "Soumis à validation.", publier: "Validé et publié.", renvoyer: "Renvoyé en rédaction.", archiver: "Retiré de la publication." }[action] ??
          "Fait.",
      );
      onFait();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const peutSoumettre = droits.update && (c.statut === "brouillon" || c.statut === "archive" || (c.statut === "publie" && c.modifie_depuis_publication));
  return (
    <>
      {peutSoumettre && (
        <Button variant="ghost" size="sm" onClick={() => agir("soumettre")}>
          <Send /> Soumettre
        </Button>
      )}
      {droits.manage && c.statut === "en_validation" && (
        <>
          <Button variant="subtle" size="sm" onClick={() => agir("publier")}>
            <CheckCircle2 /> Valider et publier
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setRenvoi(true)}>
            <Undo2 /> Renvoyer
          </Button>
        </>
      )}
      {droits.manage && c.publie_le && (
        <Button variant="ghost" size="icon" aria-label={`Retirer ${titreDe(c)} de la publication`} title="Retirer de la publication" onClick={() => agir("archiver")}>
          <Archive />
        </Button>
      )}
      <Dialog
        open={renvoi}
        onOpenChange={setRenvoi}
        title="Renvoyer en rédaction"
        footer={
          <Button
            onClick={async () => {
              await agir("renvoyer", { commentaire });
              setRenvoi(false);
            }}
          >
            Renvoyer
          </Button>
        }
      >
        <Field label="Commentaire pour la rédaction">{(p) => <Textarea {...p} rows={3} maxLength={500} value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />}</Field>
      </Dialog>
    </>
  );
}

function HistoriqueDialog({ type, c, onClose }: { type: TypeContenu; c: Contenu; onClose: () => void }) {
  const q = useQuery({ queryKey: ["eglise-historique", type, c.id], queryFn: () => api<EntreeHistorique[]>(`/console/eglise/${type}/${c.id}/historique/`) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Historique — ${titreDe(c)}`} className="max-w-xl">
      {q.isPending ? (
        <Skeleton className="h-40" />
      ) : q.isError ? (
        <ErrorState message={(q.error as Error).message} />
      ) : (
        <ol className="space-y-2 text-sm">
          {q.data.map((h, i) => (
            <li key={i} className="rounded-lg border border-border px-3 py-2">
              <p className="font-medium">
                {h.type} · {formatDateTime(h.date)} · {h.auteur}
              </p>
              <p className="text-xs text-muted">
                Statut : {h.statut}
                {h.champs.length ? ` · champs : ${h.champs.join(", ")}` : ""}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Dialog>
  );
}

type Champ = { cle: string; label: string; type: "texte" | "long" | "riche" | "image" | "select" | "url"; requis?: boolean; options?: { value: string; label: string }[]; aide?: string; max?: number };

function champsDe(type: TypeContenu, accueil: Accueil): Champ[] {
  const rubriques = accueil.rubriques.map((r) => ({ value: String(r.id), label: r.titre }));
  switch (type) {
    case "rubriques":
      return [
        { cle: "titre", label: "Titre", type: "texte", requis: true, max: 120 },
        { cle: "code", label: "Code", type: "texte", requis: true, max: 40, aide: "Identifiant stable utilisé par l'application (ex. doctrine)" },
        { cle: "sous_titre", label: "Sous-titre", type: "texte", max: 200 },
        { cle: "icone", label: "Icône", type: "texte", max: 40, aide: "ex. history, menu_book, groups, map, event, live_tv" },
        { cle: "image", label: "Image d'illustration", type: "image" },
        { cle: "introduction", label: "Introduction", type: "riche" },
        { cle: "module_lie", label: "Module de l'application à ouvrir", type: "select", options: accueil.modules },
        { cle: "lien_externe", label: "Lien officiel", type: "url", aide: `Domaines autorisés : ${accueil.domaines_autorises.join(", ")}` },
        { cle: "libelle_lien", label: "Libellé du lien", type: "texte", max: 80 },
      ];
    case "articles":
      return [
        { cle: "rubrique", label: "Rubrique", type: "select", requis: true, options: rubriques },
        { cle: "titre", label: "Titre", type: "texte", requis: true, max: 200 },
        { cle: "slug", label: "Adresse (slug)", type: "texte", requis: true, max: 90 },
        { cle: "resume", label: "Résumé", type: "long", max: 400 },
        { cle: "contenu", label: "Contenu", type: "riche" },
        { cle: "image", label: "Image", type: "image" },
        { cle: "video_url", label: "Vidéo YouTube", type: "url" },
      ];
    case "dirigeants":
      return [
        { cle: "nom", label: "Nom", type: "texte", requis: true, max: 120 },
        { cle: "fonction", label: "Fonction", type: "texte", requis: true, max: 160 },
        { cle: "resume", label: "Présentation courte", type: "long", max: 400 },
        { cle: "photo", label: "Photo officielle", type: "image" },
        { cle: "biographie", label: "Biographie", type: "riche" },
      ];
    case "ministeres":
      return [
        { cle: "nom", label: "Nom", type: "texte", requis: true, max: 120 },
        { cle: "slug", label: "Adresse (slug)", type: "texte", requis: true, max: 90 },
        { cle: "accroche", label: "Accroche", type: "texte", max: 160 },
        { cle: "image", label: "Image", type: "image" },
        { cle: "description", label: "Description", type: "riche" },
      ];
    case "medias":
      return [
        { cle: "type", label: "Type", type: "select", requis: true, options: [{ value: "image", label: "Image" }, { value: "video", label: "Vidéo YouTube" }] },
        { cle: "rubrique", label: "Rubrique", type: "select", options: [{ value: "", label: "—" }, ...rubriques] },
        { cle: "titre", label: "Titre", type: "texte", max: 160 },
        { cle: "legende", label: "Légende", type: "texte", max: 300 },
        { cle: "credit", label: "Crédit", type: "texte", max: 160 },
        { cle: "image", label: "Image", type: "image" },
        { cle: "video_url", label: "Lien YouTube", type: "url" },
      ];
  }
}

function Editeur({
  type,
  contenu,
  accueil,
  medias,
  onClose,
}: {
  type: TypeContenu;
  contenu: Partial<Contenu> & { id?: number };
  accueil: Accueil;
  medias: Media[];
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const champs = champsDe(type, accueil);
  const [f, setF] = useState<Record<string, unknown>>(() => ({ ...contenu }));
  const [fichiers, setFichiers] = useState<Record<string, File>>({});
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const creation = !contenu.id;
  const peut = creation ? accueil.droits.create : accueil.droits.update;

  const enregistrer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      const corps: Record<string, unknown> = {};
      for (const c of champs) if (c.type !== "image") corps[c.cle] = f[c.cle] ?? (c.cle === "rubrique" ? null : "");
      if (corps.rubrique === "") corps.rubrique = null;
      const chemin = creation ? `/console/eglise/${type}/` : `/console/eglise/${type}/${contenu.id}/`;
      if (Object.keys(fichiers).length) {
        const form = new FormData();
        for (const [k, v] of Object.entries(corps)) if (v !== null && v !== undefined) form.append(k, String(v));
        for (const [k, v] of Object.entries(fichiers)) form.append(k, v);
        await apiForm(chemin, form, creation ? "POST" : "PATCH");
      } else {
        await api(chemin, { method: creation ? "POST" : "PATCH", body: corps });
      }
      await qc.invalidateQueries({ queryKey: ["eglise"] });
      toast.success(creation ? "Brouillon créé : soumettez-le à validation pour le publier." : "Modifications enregistrées (à soumettre à validation).");
      onClose();
    } catch (e) {
      if (e instanceof ApiError && Object.keys(e.fields).length) setErreurs(e.fields);
      else setErreurs({ detail: (e as Error).message });
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <Dialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={{ rubriques: ["Nouvelle rubrique", "Modifier la rubrique"], articles: ["Nouvel article", "Modifier l'article"], dirigeants: ["Nouveau dirigeant", "Modifier le dirigeant"], ministeres: ["Nouveau ministère", "Modifier le ministère"], medias: ["Nouveau média", "Modifier le média"] }[type][creation ? 0 : 1]}
      description="Les modifications ne sont visibles du public qu'après validation éditoriale."
      className="max-w-5xl"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            Annuler
          </Button>
          <Button onClick={enregistrer} disabled={envoi || !peut}>
            Enregistrer
          </Button>
        </>
      }
    >
      <fieldset disabled={!peut} className="grid gap-4 sm:grid-cols-2">
        {champs.map((c) => {
          const valeur = (f[c.cle] ?? "") as string;
          const large = c.type === "riche" || c.type === "long";
          return (
            <div key={c.cle} className={large ? "sm:col-span-2" : undefined}>
              {c.type === "riche" ? (
                <Field label={c.label} error={erreurs[c.cle]}>
                  {(p) => <EditeurTexte id={p.id} valeur={valeur} onChange={(v) => setF({ ...f, [c.cle]: v })} medias={medias} desactive={!peut} />}
                </Field>
              ) : (
                <Field label={c.label} required={c.requis} error={erreurs[c.cle]} hint={c.aide}>
                  {(p) =>
                    c.type === "long" ? (
                      <Textarea {...p} rows={2} maxLength={c.max} value={valeur} onChange={(e) => setF({ ...f, [c.cle]: e.target.value })} />
                    ) : c.type === "select" ? (
                      <Select {...p} className="w-full" value={String(f[c.cle] ?? "")} onChange={(e) => setF({ ...f, [c.cle]: e.target.value })}>
                        {c.requis && f[c.cle] === undefined && <option value="">Choisir…</option>}
                        {c.options?.map((o) => (
                          <option key={o.value} value={o.value}>
                            {o.label}
                          </option>
                        ))}
                      </Select>
                    ) : c.type === "image" ? (
                      <div className="flex items-center gap-3">
                        {typeof f[c.cle] === "string" && (f[c.cle] as string) !== "" && !fichiers[c.cle] ? (
                          <img src={f[c.cle] as string} alt="" className="size-14 rounded-lg object-cover" />
                        ) : null}
                        <Input
                          {...p}
                          type="file"
                          accept="image/jpeg,image/png,image/webp"
                          onChange={(e) => {
                            const fichier = e.target.files?.[0];
                            if (fichier) setFichiers({ ...fichiers, [c.cle]: fichier });
                          }}
                        />
                      </div>
                    ) : (
                      <Input {...p} type={c.type === "url" ? "url" : "text"} maxLength={c.max} value={valeur} onChange={(e) => setF({ ...f, [c.cle]: e.target.value })} />
                    )
                  }
                </Field>
              )}
            </div>
          );
        })}
        {contenu.source_url && (
          <p className="text-xs text-subtle sm:col-span-2">
            Source officielle :{" "}
            <a className="underline" href={contenu.source_url} target="_blank" rel="noopener noreferrer nofollow">
              {contenu.source_url}
            </a>
          </p>
        )}
        {contenu.commentaire_validation && (
          <p className="rounded-lg bg-warning/10 px-3 py-2 text-sm text-warning sm:col-span-2">Commentaire de validation : {contenu.commentaire_validation}</p>
        )}
        {erreurs.detail && (
          <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">
            {erreurs.detail}
          </p>
        )}
      </fieldset>
    </Dialog>
  );
}

function Ligne({
  type,
  c,
  accueil,
  index,
  total,
  onMonter,
  onDescendre,
  onEditer,
  onHistorique,
  onSupprimer,
  extra,
  vignette,
}: {
  type: TypeContenu;
  c: Contenu;
  accueil: Accueil;
  index: number;
  total: number;
  onMonter: () => void;
  onDescendre: () => void;
  onEditer: () => void;
  onHistorique: () => void;
  onSupprimer: () => void;
  extra?: ReactNode;
  vignette?: string | null;
}) {
  const qc = useQueryClient();
  const { droits } = accueil;
  return (
    <li className="flex flex-wrap items-center gap-2 px-4 py-3">
      {droits.update && (
        <span className="flex flex-col">
          <Button variant="ghost" size="icon" className="size-6" aria-label={`Monter ${titreDe(c)}`} disabled={index === 0} onClick={onMonter}>
            <ArrowUp />
          </Button>
          <Button variant="ghost" size="icon" className="size-6" aria-label={`Descendre ${titreDe(c)}`} disabled={index === total - 1} onClick={onDescendre}>
            <ArrowDown />
          </Button>
        </span>
      )}
      {vignette ? <img src={vignette} alt="" className="size-10 rounded-lg object-cover" /> : null}
      <div className="min-w-[14rem] flex-1">
        <p className="font-medium">{titreDe(c)}</p>
        <p className="text-xs text-muted">
          Modifié le {formatDateTime(c.updated_at)}
          {c.valide_par ? ` · validé par ${c.valide_par}` : ""}
          {extra}
        </p>
      </div>
      <StatutBadge c={c} />
      <Button variant="ghost" size="sm" onClick={onEditer} aria-label={`Modifier ${titreDe(c)}`}>
        <Pencil /> {droits.update ? "Modifier" : "Voir"}
      </Button>
      <Button variant="ghost" size="icon" aria-label={`Historique de ${titreDe(c)}`} title="Historique" onClick={onHistorique}>
        <History />
      </Button>
      <ActionsFlux type={type} c={c} droits={droits} onFait={() => qc.invalidateQueries({ queryKey: ["eglise"] })} />
      {droits.delete && (
        <Button variant="ghost" size="icon" className="text-danger" aria-label={`Supprimer ${titreDe(c)}`} onClick={onSupprimer}>
          <Trash2 />
        </Button>
      )}
    </li>
  );
}

function ListeContenus({
  type,
  accueil,
  medias,
  filtre,
  titreVide,
}: {
  type: TypeContenu;
  accueil: Accueil;
  medias: Media[];
  filtre?: { rubrique: number };
  titreVide: string;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const cle = ["eglise", type, filtre?.rubrique ?? "tous"];
  const q = useQuery({
    queryKey: cle,
    queryFn: () => api<Contenu[]>(`/console/eglise/${type}/${filtre ? `?rubrique=${filtre.rubrique}` : ""}`),
  });
  const [edition, setEdition] = useState<(Partial<Contenu> & { id?: number }) | null>(null);
  const [historique, setHistorique] = useState<Contenu | null>(null);
  const [suppression, setSuppression] = useState<Contenu | null>(null);

  if (q.isPending) return <Skeleton className="h-24 w-full" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const items = q.data;

  const deplacer = async (i: number, sens: -1 | 1) => {
    const ids = items.map((x) => x.id);
    [ids[i], ids[i + sens]] = [ids[i + sens], ids[i]];
    try {
      await api(`/console/eglise/${type}/ordre/`, { method: "POST", body: { ids } });
      await qc.invalidateQueries({ queryKey: ["eglise"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <div>
      {accueil.droits.create && (
        <div className="flex justify-end px-4 pt-3">
          <Button size="sm" variant="outline" onClick={() => setEdition(filtre ? ({ rubrique: filtre.rubrique } as Partial<Article>) : type === "medias" ? ({ type: "image" } as Partial<Media>) : {})}>
            <FilePlus2 /> Ajouter
          </Button>
        </div>
      )}
      {items.length ? (
        <ul className="divide-y divide-border">
          {items.map((c, i) => (
            <Ligne
              key={c.id}
              type={type}
              c={c}
              accueil={accueil}
              index={i}
              total={items.length}
              onMonter={() => deplacer(i, -1)}
              onDescendre={() => deplacer(i, 1)}
              onEditer={() => setEdition(c)}
              onHistorique={() => setHistorique(c)}
              onSupprimer={() => setSuppression(c)}
              vignette={"photo" in c ? c.photo : "image" in c ? c.image : null}
            />
          ))}
        </ul>
      ) : (
        <EmptyState title={titreVide} />
      )}
      {edition && <Editeur type={type} contenu={edition} accueil={accueil} medias={medias} onClose={() => setEdition(null)} />}
      {historique && <HistoriqueDialog type={type} c={historique} onClose={() => setHistorique(null)} />}
      <ConfirmDialog
        open={!!suppression}
        onOpenChange={(o) => !o && setSuppression(null)}
        title="Supprimer définitivement ?"
        message={`« ${suppression ? titreDe(suppression) : ""} » sera supprimé (y compris sa version publiée). Pour le retirer temporairement, utilisez « Retirer de la publication ».`}
        confirmLabel="Supprimer"
        danger
        onConfirm={async () => {
          await api(`/console/eglise/${type}/${suppression!.id}/`, { method: "DELETE" });
          await qc.invalidateQueries({ queryKey: ["eglise"] });
          toast.success("Supprimé.");
        }}
      />
    </div>
  );
}

function Rubriques({ accueil, medias }: { accueil: Accueil; medias: Media[] }) {
  const [ouverte, setOuverte] = useState<number | null>(null);
  const qc = useQueryClient();
  const toast = useToast();
  const [edition, setEdition] = useState<Partial<Rubrique> | null>(null);
  const [historique, setHistorique] = useState<Rubrique | null>(null);
  const [suppression, setSuppression] = useState<Rubrique | null>(null);
  const items = accueil.rubriques;
  const deplacer = async (i: number, sens: -1 | 1) => {
    const ids = items.map((x) => x.id);
    [ids[i], ids[i + sens]] = [ids[i + sens], ids[i]];
    await api(`/console/eglise/rubriques/ordre/`, { method: "POST", body: { ids } }).catch((e) => toast.error((e as Error).message));
    await qc.invalidateQueries({ queryKey: ["eglise"] });
  };
  return (
    <div>
      {accueil.droits.create && (
        <div className="flex justify-end px-4 pt-3">
          <Button size="sm" variant="outline" onClick={() => setEdition({})}>
            <FilePlus2 /> Nouvelle rubrique
          </Button>
        </div>
      )}
      {items.length ? (
        <ul className="divide-y divide-border">
          {items.map((r, i) => (
            <Fragment key={r.id}>
              <Ligne
                type="rubriques"
                c={r}
                accueil={accueil}
                index={i}
                total={items.length}
                onMonter={() => deplacer(i, -1)}
                onDescendre={() => deplacer(i, 1)}
                onEditer={() => setEdition(r)}
                onHistorique={() => setHistorique(r)}
                onSupprimer={() => setSuppression(r)}
                vignette={r.image}
                extra={
                  <>
                    {" · "}
                    <button type="button" className="text-primary underline" aria-expanded={ouverte === r.id} onClick={() => setOuverte(ouverte === r.id ? null : r.id)}>
                      {r.nb_articles ?? 0} article{(r.nb_articles ?? 0) > 1 ? "s" : ""}
                    </button>
                    {r.module_lie ? ` · ouvre le module « ${accueil.modules.find((m) => m.value === r.module_lie)?.label ?? r.module_lie} »` : ""}
                  </>
                }
              />
              {ouverte === r.id && (
                <li className="ml-10 list-none border-l-2 border-primary/20 bg-surface-muted/40">
                  <ListeContenus type="articles" accueil={accueil} medias={medias} filtre={{ rubrique: r.id }} titreVide="Aucun article dans cette rubrique" />
                </li>
              )}
            </Fragment>
          ))}
        </ul>
      ) : (
        <EmptyState title="Aucune rubrique">
          Importez les contenus officiels (<code>python manage.py importer_connais_ton_eglise</code>) ou créez une rubrique.
        </EmptyState>
      )}
      {edition && <Editeur type="rubriques" contenu={edition} accueil={accueil} medias={medias} onClose={() => setEdition(null)} />}
      {historique && <HistoriqueDialog type="rubriques" c={historique} onClose={() => setHistorique(null)} />}
      <ConfirmDialog
        open={!!suppression}
        onOpenChange={(o) => !o && setSuppression(null)}
        title="Supprimer la rubrique ?"
        message={`« ${suppression?.titre} » et ses articles seront supprimés définitivement.`}
        confirmLabel="Supprimer"
        danger
        onConfirm={async () => {
          await api(`/console/eglise/rubriques/${suppression!.id}/`, { method: "DELETE" });
          await qc.invalidateQueries({ queryKey: ["eglise"] });
          toast.success("Rubrique supprimée.");
        }}
      />
    </div>
  );
}

function AValider({ accueil, medias }: { accueil: Accueil; medias: Media[] }) {
  const types: TypeContenu[] = ["rubriques", "articles", "dirigeants", "ministeres", "medias"];
  const q = useQuery({
    queryKey: ["eglise", "a-valider"],
    queryFn: async () => (await Promise.all(types.map((t) => api<Contenu[]>(`/console/eglise/${t}/?statut=en_validation`)))).map((l, i) => ({ type: types[i], items: l })),
  });
  const [edition, setEdition] = useState<{ type: TypeContenu; c: Contenu } | null>(null);
  if (q.isPending) return <Skeleton className="h-24 w-full" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const total = q.data.reduce((n, g) => n + g.items.length, 0);
  if (!total) return <EmptyState title="Rien à valider">Tous les contenus soumis ont été traités.</EmptyState>;
  return (
    <div className="divide-y divide-border">
      {!accueil.droits.manage && (
        <p className="px-4 py-3 text-sm text-muted">La validation éditoriale est réservée aux responsables disposant du droit « Administrer / valider » de la Communication.</p>
      )}
      {q.data.map((g) =>
        g.items.map((c) => (
          <div key={`${g.type}-${c.id}`} className="flex flex-wrap items-center gap-2 px-4 py-3">
            <Badge className="bg-surface-muted text-muted">{ONGLETS.find((o) => o.code === g.type)?.label}</Badge>
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{titreDe(c)}</p>
              <p className="text-xs text-muted">
                Soumis {c.soumis_le ? `le ${formatDateTime(c.soumis_le)}` : "par l'import officiel"}
                {c.soumis_par ? ` par ${c.soumis_par}` : ""}
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setEdition({ type: g.type, c })}>
              <Eye /> Relire
            </Button>
            <ActionsFlux type={g.type} c={c} droits={accueil.droits} onFait={() => q.refetch()} />
          </div>
        )),
      )}
      {edition && <Editeur type={edition.type} contenu={edition.c} accueil={accueil} medias={medias} onClose={() => setEdition(null)} />}
    </div>
  );
}

type Public = { rubriques: { code: string; titre: string; sous_titre: string; introduction: Bloc[]; articles: { id: number; titre: string; blocs: Bloc[] }[] }[] };

function ApercuPublic({ onClose }: { onClose: () => void }) {
  const q = useQuery({ queryKey: ["eglise", "public"], queryFn: () => api<Public>("/console/eglise/public/") });
  const [code, setCode] = useState<string | null>(null);
  const rubrique = useMemo(() => q.data?.rubriques.find((r) => r.code === code) ?? q.data?.rubriques[0], [q.data, code]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Aperçu public" description="Versions publiées uniquement : ce que voient l'application et le portail." className="max-w-4xl">
      {q.isPending ? (
        <Skeleton className="h-64" />
      ) : q.isError ? (
        <ErrorState message={(q.error as Error).message} />
      ) : !q.data.rubriques.length ? (
        <EmptyState title="Rien de publié">Aucun contenu validé pour l'instant.</EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-[200px_1fr]">
          <nav aria-label="Rubriques publiées" className="space-y-1">
            {q.data.rubriques.map((r) => (
              <button
                key={r.code}
                type="button"
                onClick={() => setCode(r.code)}
                className={`block w-full rounded-md px-2 py-1.5 text-left text-sm ${rubrique?.code === r.code ? "bg-accent font-medium text-primary" : "hover:bg-surface-muted"}`}
              >
                {r.titre}
              </button>
            ))}
          </nav>
          {rubrique && (
            <article className="space-y-4">
              <header>
                <h3 className="text-lg font-semibold">{rubrique.titre}</h3>
                <p className="text-sm text-muted">{rubrique.sous_titre}</p>
              </header>
              <BlocsRendu blocs={rubrique.introduction} />
              {rubrique.articles.map((a) => (
                <section key={a.id} className="rounded-lg border border-border p-3">
                  <h4 className="mb-2 font-semibold">{a.titre}</h4>
                  <BlocsRendu blocs={a.blocs} />
                </section>
              ))}
            </article>
          )}
        </div>
      )}
    </Dialog>
  );
}

export function ConnaisEglisePage() {
  const q = useQuery({ queryKey: ["eglise", "accueil"], queryFn: () => api<Accueil>("/console/eglise/") });
  const medias = useQuery({ queryKey: ["eglise", "medias", "tous"], queryFn: () => api<Media[]>("/console/eglise/medias/") });
  const [onglet, setOnglet] = useState<(typeof ONGLETS)[number]["code"]>("rubriques");
  const [apercu, setApercu] = useState(false);

  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const accueil = q.data;
  const listeMedias = medias.data ?? [];

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <Church className="size-5 text-primary" /> Connais ton Église
          </h1>
          <p className="max-w-3xl text-sm text-muted">
            Présentation officielle de l'ABMCI dans l'application et sur le portail, accessible sans compte. Chaque contenu est rédigé, soumis puis validé par
            une autre personne avant publication ; la version publiée reste en ligne pendant la rédaction d'une nouvelle version.{" "}
            {accueil.module_actif ? "Module activé." : "Module non activé (fonctionnalité « connais_eglise ») : visible seulement en aperçu."}
          </p>
        </div>
        <Button variant="outline" onClick={() => setApercu(true)}>
          <Eye /> Aperçu public
        </Button>
      </div>
      <div role="tablist" aria-label="Contenus" className="flex flex-wrap gap-1 border-b border-border">
        {ONGLETS.map((o) => (
          <button
            key={o.code}
            role="tab"
            type="button"
            aria-selected={onglet === o.code}
            onClick={() => setOnglet(o.code)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${onglet === o.code ? "border-primary font-medium text-primary" : "border-transparent text-muted hover:text-foreground"}`}
          >
            {o.label}
            {o.code === "validation" && accueil.a_valider > 0 && <Badge className="ml-1.5 bg-warning/15 text-warning">{accueil.a_valider}</Badge>}
          </button>
        ))}
      </div>
      <Card role="tabpanel">
        {onglet === "rubriques" && <Rubriques accueil={accueil} medias={listeMedias} />}
        {onglet === "dirigeants" && <ListeContenus type="dirigeants" accueil={accueil} medias={listeMedias} titreVide="Aucun dirigeant" />}
        {onglet === "ministeres" && <ListeContenus type="ministeres" accueil={accueil} medias={listeMedias} titreVide="Aucun ministère" />}
        {onglet === "medias" && <ListeContenus type="medias" accueil={accueil} medias={listeMedias} titreVide="Aucun média" />}
        {onglet === "validation" && <AValider accueil={accueil} medias={listeMedias} />}
      </Card>
      {apercu && <ApercuPublic onClose={() => setApercu(false)} />}
    </div>
  );
}
