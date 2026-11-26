import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRightLeft, History, Pencil, Printer, RotateCcw, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router";
import { z } from "@/lib/zod";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Field, Textarea } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { useReferentiels } from "@/lib/queries";
import type { FideleFiche, HistoriqueEntree } from "@/lib/types";
import { cn, formatDate, formatDateTime } from "@/lib/utils";


function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-subtle">{label}</dt>
      <dd className="mt-0.5 truncate text-sm text-foreground">{children || "—"}</dd>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="break-inside-avoid">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <dl className="grid gap-x-6 gap-y-3 px-5 pb-5 sm:grid-cols-2">{children}</dl>
    </Card>
  );
}

const transfertSchema = z.object({
  eglise: z.string().min(1, "Choisissez l'assemblée d'accueil."),
  motif: z.string().trim().min(3, "Indiquez le motif du transfert."),
});

function TransfertDialog({ fidele, open, onOpenChange }: { fidele: FideleFiche; open: boolean; onOpenChange: (o: boolean) => void }) {
  const ref = useReferentiels();
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const [erreur, setErreur] = useState<string | null>(null);
  const { register, handleSubmit, formState, reset } = useForm<z.infer<typeof transfertSchema>>({ resolver: zodResolver(transfertSchema) });

  const envoyer = handleSubmit(async (v) => {
    setErreur(null);
    try {
      const r = await api<{ visible: boolean; eglise: { name: string } }>(`/console/fideles/${fidele.id}/transfert/`, {
        method: "POST",
        body: { eglise: Number(v.eglise), motif: v.motif },
      });
      qc.invalidateQueries({ queryKey: ["fideles"] });
      toast.success(`${fidele.nom} est transféré(e) à ${r.eglise.name}.`);
      onOpenChange(false);
      reset();
      if (r.visible) qc.invalidateQueries({ queryKey: ["fidele", fidele.id] });
      else navigate("/fideles"); // la fiche sort de votre périmètre
    } catch (e) {
      setErreur((e as Error).message);
    }
  });

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Transférer vers une autre assemblée"
      description="Le transfert est historisé ; les responsables des deux assemblées et le fidèle sont prévenus par e-mail."
      footer={
        <>
          <Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button>
          <Button onClick={envoyer} disabled={formState.isSubmitting}>
            <ArrowRightLeft /> Transférer
          </Button>
        </>
      }
    >
      <form onSubmit={envoyer} className="space-y-4">
        <Field label="Assemblée d'accueil" required error={formState.errors.eglise?.message}>
          {(p) => (
            <Select {...p} className="h-10 w-full" {...register("eglise")} defaultValue="">
              <option value="" disabled>Choisir…</option>
              {ref.data?.eglises.filter((e) => e.id !== fidele.eglise?.id).map((e) => (
                <option key={e.id} value={e.id}>{e.name}</option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Motif" required error={formState.errors.motif?.message}>
          {(p) => <Textarea {...p} {...register("motif")} />}
        </Field>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
      </form>
    </Dialog>
  );
}

function CarteAction({ id, action, label, message, danger }: { id: number; action: string; label: string; message: string; danger?: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [ouvert, setOuvert] = useState(false);
  return (
    <>
      <Button size="sm" variant={danger ? "ghost" : "outline"} className={danger ? "text-danger" : undefined} onClick={() => setOuvert(true)}>{label}</Button>
      <ConfirmDialog open={ouvert} onOpenChange={setOuvert} danger={danger} title={`${label} ?`} message={message} confirmLabel={label}
        onConfirm={async () => {
          await api(`/console/fideles/${id}/alliance-id/`, { method: "POST", body: { action } });
          qc.invalidateQueries({ queryKey: ["fidele", id] });
          toast.success("Carte Alliance ID mise à jour.");
        }} />
    </>
  );
}

function Historique({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["fidele", id, "historique"], queryFn: () => api<HistoriqueEntree[]>(`/console/fideles/${id}/historique/`) });
  if (q.isPending) return <Skeleton className="h-40" />;
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />;
  if (q.data.length === 0) return <EmptyState title="Aucune modification enregistrée" />;
  return (
    <ol className="space-y-3">
      {q.data.map((e, i) => (
        <li key={i} className="rounded-lg border border-border bg-surface px-4 py-3">
          <p className="text-sm">
            <span className="font-medium">{e.type}</span>
            <span className="text-subtle"> · {formatDateTime(e.date)}{e.par ? ` · ${e.par}` : ""}</span>
          </p>
          {e.changements.length > 0 && (
            <ul className="mt-2 space-y-1 text-sm">
              {e.changements.map((c) => (
                <li key={c.champ} className="text-muted">
                  <span className="font-medium text-foreground">{c.champ}</span> : {c.avant ?? "vide"} → {c.apres ?? "vide"}
                </li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ol>
  );
}

export function FidelePage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [onglet, setOnglet] = useState<"fiche" | "transferts" | "historique">("fiche");
  const [transfert, setTransfert] = useState(false);
  const [suppression, setSuppression] = useState(false);
  const q = useQuery({ queryKey: ["fidele", id], queryFn: () => api<FideleFiche>(`/console/fideles/${id}/`), enabled: Number.isFinite(id) });

  if (q.isPending) return <div className="mx-auto max-w-5xl space-y-4"><Skeleton className="h-24" /><Skeleton className="h-64" /></div>;
  if (q.isError) {
    const introuvable = q.error instanceof ApiError && q.error.status === 404;
    return (
      <div className="mx-auto max-w-lg py-10">
        <ErrorState message={introuvable ? "Cette fiche n'existe pas ou n'est pas dans votre périmètre." : q.error.message}
          onRetry={introuvable ? undefined : () => q.refetch()} />
      </div>
    );
  }
  const f = q.data;
  const initiales = `${f.first_name[0] ?? ""}${f.last_name[0] ?? ""}`.toUpperCase();

  return (
    <div className="mx-auto max-w-5xl space-y-5 print:max-w-none">
      <Link to={f.supprime ? "/fideles/corbeille" : "/fideles"} className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground print:hidden">
        <ArrowLeft className="size-4" /> {f.supprime ? "Corbeille" : "Fidèles"}
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-center gap-4">
          {f.photo ? (
            <img src={f.photo} alt="" className="size-16 rounded-2xl object-cover" />
          ) : (
            <span className="grid size-16 place-items-center rounded-2xl bg-accent text-xl font-semibold text-primary">{initiales || "?"}</span>
          )}
          <div>
            <h1 className="text-xl font-semibold tracking-tight">{f.nom}</h1>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
              <Badge>{f.statut}</Badge>
              {f.supprime && <Badge className="bg-danger/10 text-danger">Dans la corbeille</Badge>}
              <span>{f.eglise?.name ?? "Sans assemblée"}</span>
              <span className="text-subtle">· {f.qlook_id}</span>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          <Button variant="outline" onClick={() => window.print()}><Printer /> Imprimer</Button>
          {!f.supprime && f.droits.transfer && <Button variant="outline" onClick={() => setTransfert(true)}><ArrowRightLeft /> Transférer</Button>}
          {!f.supprime && f.droits.update && <Button asChild><Link to={`/fideles/${f.id}/modifier`}><Pencil /> Modifier</Link></Button>}
          {!f.supprime && f.droits.delete && <Button variant="ghost" className="text-danger" onClick={() => setSuppression(true)}><Trash2 /> Retirer</Button>}
          {f.supprime && f.droits.delete && (
            <Button
              onClick={async () => {
                try {
                  await api(`/console/fideles/${f.id}/restaurer/`, { method: "POST" });
                  qc.invalidateQueries({ queryKey: ["fideles"] });
                  qc.invalidateQueries({ queryKey: ["fidele", f.id] });
                  toast.success("Fiche restaurée dans le référentiel.");
                } catch (e) {
                  toast.error((e as Error).message);
                }
              }}
            >
              <RotateCcw /> Restaurer
            </Button>
          )}
        </div>
      </div>

      <div role="tablist" aria-label="Sections de la fiche" className="flex gap-1 border-b border-border print:hidden">
        {([["fiche", "Fiche"], ["transferts", `Transferts (${f.transferts.length})`], ["historique", "Historique"]] as const).map(([k, l]) => (
          <button key={k} role="tab" type="button" aria-selected={onglet === k} onClick={() => setOnglet(k)}
            className={cn("-mb-px border-b-2 px-3 py-2 text-sm", onglet === k ? "border-primary font-medium text-primary" : "border-transparent text-muted hover:text-foreground")}>
            {k === "historique" && <History className="mr-1 inline size-3.5" />}{l}
          </button>
        ))}
      </div>

      {onglet === "fiche" && (
        <div className="grid gap-4 lg:grid-cols-2 print:grid-cols-2">
          <Section title="Identité">
            <Item label="Prénom">{f.first_name}</Item>
            <Item label="Nom">{f.last_name}</Item>
            <Item label="Sexe">{f.sexe}</Item>
            <Item label="Naissance">{f.birthdate ? `${formatDate(f.birthdate)}${f.age !== null ? ` (${f.age} ans)` : ""}` : null}</Item>
            <Item label="Situation">{f.situation_matrimoniale}</Item>
            <Item label="Enfants">{f.nbr_enfants ?? null}</Item>
            <Item label="Nationalité">{f.nationalite}</Item>
            <Item label="Pays">{f.contry}</Item>
          </Section>
          <Section title="Coordonnées et compte">
            <Item label="E-mail">{f.email}</Item>
            <Item label="Téléphone">{f.phone}</Item>
            <Item label="Inscrit le">{formatDate(f.created_at)}</Item>
            <Item label="Dernière connexion">{f.derniere_connexion ? formatDateTime(f.derniere_connexion) : "Jamais"}</Item>
          </Section>
          <Section title="Vie d'église">
            <Item label="Assemblée">{f.eglise?.name}</Item>
            <Item label="Statut">{f.statut}</Item>
            <Item label="Type de membre">{f.type_membre?.name}</Item>
            <Item label="Date d'entrée">{f.date_entree ? formatDate(f.date_entree) : null}</Item>
            <Item label="Département">{f.departement?.name}</Item>
            <Item label="Fonction">{f.fonction?.name}</Item>
            <Item label="Rôles">{f.roles.join(", ")}</Item>
            <Item label="Église d'origine">{f.eglise_origine}</Item>
          </Section>
          <Section title="Alliance ID">
            <Item label="Numéro">{f.alliance_id.numero}</Item>
            <Item label="Carte">{f.alliance_id.statut === "actif" ? `Active (version ${f.alliance_id.version})` : "Suspendue"}</Item>
            {f.droits.update && (
              <div className="flex flex-wrap gap-2 sm:col-span-2 print:hidden">
                <CarteAction id={f.id} action="reemettre" label="Réémettre la carte" message="Une nouvelle carte est émise : les cartes précédentes (perdue, capture d'écran…) ne sont plus valides." />
                {f.alliance_id.statut === "actif"
                  ? <CarteAction id={f.id} action="suspendre" label="Suspendre" message="La carte ne sera plus acceptée tant qu'elle n'est pas réactivée." danger />
                  : <CarteAction id={f.id} action="reactiver" label="Réactiver" message="La carte redevient valide." />}
              </div>
            )}
          </Section>
          <Section title="Baptême, famille, profession">
            <Item label="Baptême">{[f.type_bapteme, f.date_bapteme && formatDate(f.date_bapteme), f.lieu_bapteme].filter(Boolean).join(" · ")}</Item>
            <Item label="Conjoint(e)">{f.conjoint && <Link className="text-primary hover:underline" to={`/fideles/${f.conjoint.id}`}>{f.conjoint.name}</Link>}</Item>
            <Item label="Père">{f.pere && <Link className="text-primary hover:underline" to={`/fideles/${f.pere.id}`}>{f.pere.name}</Link>}</Item>
            <Item label="Mère">{f.mere && <Link className="text-primary hover:underline" to={`/fideles/${f.mere.id}`}>{f.mere.name}</Link>}</Item>
            <Item label="Profession">{f.profession}</Item>
            <Item label="Entreprise">{f.entreprise}</Item>
          </Section>
        </div>
      )}

      {onglet === "transferts" && (
        f.transferts.length === 0 ? <Card><EmptyState title="Aucun transfert" /></Card> : (
          <ol className="space-y-3">
            {f.transferts.map((t, i) => (
              <li key={i} className="rounded-lg border border-border bg-surface px-4 py-3 text-sm">
                <p><span className="font-medium">{t.de?.name ?? "Sans assemblée"}</span> → <span className="font-medium">{t.vers?.name}</span></p>
                <p className="mt-1 text-muted">{t.motif}</p>
                <p className="mt-1 text-xs text-subtle">{formatDateTime(t.date)}{t.par ? ` · ${t.par}` : ""}</p>
              </li>
            ))}
          </ol>
        )
      )}

      {onglet === "historique" && <Historique id={f.id} />}

      <TransfertDialog fidele={f} open={transfert} onOpenChange={setTransfert} />
      <ConfirmDialog
        open={suppression}
        onOpenChange={setSuppression}
        danger
        title="Retirer cette fiche du référentiel ?"
        message={<>La fiche de <strong>{f.nom}</strong> passe dans la corbeille. Aucune donnée n'est effacée et elle peut être restaurée.</>}
        confirmLabel="Retirer"
        onConfirm={async () => {
          await api(`/console/fideles/${f.id}/`, { method: "DELETE" });
          qc.invalidateQueries({ queryKey: ["fideles"] });
          toast.success("Fiche placée dans la corbeille.");
          navigate("/fideles");
        }}
      />
    </div>
  );
}
