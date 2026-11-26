import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, FilePlus2, Globe, Megaphone, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { PagePortail, PagesPortail } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

type Brouillon = Omit<PagePortail, "id" | "updated_at"> & { id?: number };
const VIDE: Brouillon = { slug: "", titre: "", resume: "", contenu: "", publiee: false, ordre: 0 };

/** « Notre histoire » → « notre-histoire » */
export function versSlug(titre: string) {
  return titre
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/œ/g, "oe")
    .replace(/æ/g, "ae")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);
}

function Editeur({ page, onClose, peutModifier }: { page: Brouillon; onClose: () => void; peutModifier: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState<Brouillon>(page);
  const [slugManuel, setSlugManuel] = useState(Boolean(page.id));
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  const creation = !page.id;

  const enregistrer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      const { id, ...corps } = f;
      await api(creation ? "/console/portail/pages/" : `/console/portail/pages/${id}/`, { method: creation ? "POST" : "PATCH", body: corps });
      await qc.invalidateQueries({ queryKey: ["portail-pages"] });
      toast.success(f.publiee ? "Page enregistrée et publiée sur le portail." : "Page enregistrée (brouillon).");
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
      title={creation ? "Nouvelle page" : "Modifier la page"}
      description="Texte brut : une ligne vide sépare les paragraphes, « ## » en début de ligne crée un intertitre."
      className="max-w-2xl"
      footer={
        <>
          <Button variant="outline" onClick={onClose}>
            Annuler
          </Button>
          <Button onClick={enregistrer} disabled={envoi || !peutModifier || !f.titre.trim() || !f.slug}>
            Enregistrer
          </Button>
        </>
      }
    >
      <fieldset disabled={!peutModifier} className="space-y-4">
        <Field label="Titre" required error={erreurs.titre}>
          {(p) => (
            <Input
              {...p}
              maxLength={160}
              value={f.titre}
              onChange={(e) => setF({ ...f, titre: e.target.value, slug: slugManuel ? f.slug : versSlug(e.target.value) })}
            />
          )}
        </Field>
        <Field label="Adresse" required error={erreurs.slug} hint={`/portail/decouvrir/${f.slug || "…"}`}>
          {(p) => (
            <Input
              {...p}
              maxLength={80}
              value={f.slug}
              onChange={(e) => {
                setSlugManuel(true);
                setF({ ...f, slug: e.target.value });
              }}
            />
          )}
        </Field>
        <Field label="Résumé" error={erreurs.resume} hint="Affiché dans les listes et lors du partage (300 caractères)">
          {(p) => <Textarea {...p} rows={2} maxLength={300} value={f.resume} onChange={(e) => setF({ ...f, resume: e.target.value })} />}
        </Field>
        <Field label="Contenu" error={erreurs.contenu}>
          {(p) => <Textarea {...p} rows={12} value={f.contenu} onChange={(e) => setF({ ...f, contenu: e.target.value })} />}
        </Field>
        <div className="flex flex-wrap items-center gap-6">
          <Field label="Ordre d'affichage" error={erreurs.ordre}>
            {(p) => <Input {...p} type="number" min={0} className="w-28" value={f.ordre} onChange={(e) => setF({ ...f, ordre: Number(e.target.value) || 0 })} />}
          </Field>
          <div className="flex items-center gap-3 pt-5 text-sm">
            <Switch checked={f.publiee} onChange={(v) => setF({ ...f, publiee: v })} label="Publier la page" /> Publiée sur le portail
          </div>
        </div>
        {erreurs.detail && (
          <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
            {erreurs.detail}
          </p>
        )}
      </fieldset>
    </Dialog>
  );
}

export function PagesPortailPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["portail-pages"], queryFn: () => api<PagesPortail>("/console/portail/pages/") });
  const [edition, setEdition] = useState<Brouillon | null>(null);
  const [suppression, setSuppression] = useState<PagePortail | null>(null);

  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const { pages, droits, portail_ouvert } = q.data;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <Megaphone className="size-5 text-primary" /> Pages du portail
          </h1>
          <p className="text-sm text-muted">
            Rubrique « Découvrir » du portail public : histoire, convictions, ministères…{" "}
            {portail_ouvert ? "Le portail est ouvert au public." : "Le portail n'est pas encore ouvert (fonctionnalité « portail » désactivée) : aperçu réservé."}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild>
            <a href="/portail/decouvrir" target="_blank" rel="noopener noreferrer">
              <ExternalLink /> Voir le portail
            </a>
          </Button>
          {droits.create && (
            <Button onClick={() => setEdition(VIDE)}>
              <FilePlus2 /> Nouvelle page
            </Button>
          )}
        </div>
      </div>
      <Card>
        {pages.length ? (
          <ul className="divide-y divide-border">
            {pages.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-foreground">{p.titre}</p>
                  <p className="truncate text-xs text-muted">
                    /portail/decouvrir/{p.slug} · modifiée le {formatDateTime(p.updated_at)}
                  </p>
                </div>
                {p.publiee ? (
                  <Badge className="gap-1">
                    <Globe className="size-3" /> Publiée
                  </Badge>
                ) : (
                  <Badge className="bg-surface-muted text-muted">Brouillon</Badge>
                )}
                <Button variant="ghost" size="sm" onClick={() => setEdition(p)} aria-label={`Modifier ${p.titre}`}>
                  <Pencil /> {droits.update ? "Modifier" : "Voir"}
                </Button>
                {droits.delete && (
                  <Button variant="ghost" size="icon" className="text-danger" aria-label={`Supprimer ${p.titre}`} onClick={() => setSuppression(p)}>
                    <Trash2 />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="Aucune page">Créez la première page (« Qui sommes-nous », « Nos convictions »…).</EmptyState>
        )}
      </Card>
      {edition && <Editeur page={edition} onClose={() => setEdition(null)} peutModifier={edition.id ? droits.update : droits.create} />}
      <ConfirmDialog
        open={!!suppression}
        onOpenChange={(o) => !o && setSuppression(null)}
        title="Supprimer la page ?"
        message={`« ${suppression?.titre} » disparaîtra du portail. Pour la retirer temporairement, dépubliez-la plutôt.`}
        confirmLabel="Supprimer"
        danger
        onConfirm={async () => {
          await api(`/console/portail/pages/${suppression!.id}/`, { method: "DELETE" });
          await qc.invalidateQueries({ queryKey: ["portail-pages"] });
          toast.success("Page supprimée.");
        }}
      />
    </div>
  );
}
