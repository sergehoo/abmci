import { AccueilPointage, InvitationsPanel } from "./InvitationsPanel";
import { AffichePresence, PresencePanel } from "./PresencePanel";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowLeft, Award, CalendarRange, Download, Globe, MapPin, Pencil, Printer, Repeat, Trash2, UserPlus, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { DataTable, type Page } from "@/components/data/DataTable";
import { FidelePicker } from "@/components/data/FidelePicker";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, Dialog } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import type { EvenementDetail, Participant, ProgrammeItem, Ref } from "@/lib/types";
import { depuisSaisieLocale, formatDate, formatDateTime, formatHeure, formatNumber } from "@/lib/utils";

function Programme({ ev }: { ev: EvenementDetail }) {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["programme", ev.id], queryFn: () => api<ProgrammeItem[]>(`/console/evenements/${ev.id}/programme/`) });
  const [f, setF] = useState({ debut: "", titre: "", intervenant: "", fonction: "", lieu: "" });
  const [erreur, setErreur] = useState<string | null>(null);
  const ajouter = async () => {
    setErreur(null);
    try {
      const r = await api<ProgrammeItem[]>(`/console/evenements/${ev.id}/programme/`, { method: "POST", body: { ...f, debut: depuisSaisieLocale(f.debut) } });
      qc.setQueryData(["programme", ev.id], r);
      setF({ debut: "", titre: "", intervenant: "", fonction: "", lieu: "" });
    } catch (e) {
      setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message);
    }
  };
  const retirer = async (id: number) => {
    try {
      await api(`/console/evenements/${ev.id}/programme/${id}/`, { method: "DELETE" });
      qc.invalidateQueries({ queryKey: ["programme", ev.id] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><CalendarRange className="size-4" /> Programme</CardTitle></CardHeader>
      <div className="space-y-3 px-5 pb-5">
        {q.data?.length ? (
          <ol className="divide-y divide-border text-sm">
            {q.data.map((i) => (
              <li key={i.id} className="flex items-start gap-3 py-2">
                <span className="w-14 shrink-0 font-medium tabular-nums">{formatHeure(i.debut)}</span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium text-foreground">{i.titre}</span>
                  <span className="block text-xs text-subtle">{[i.intervenant && `${i.intervenant}${i.fonction ? ` (${i.fonction})` : ""}`, i.lieu].filter(Boolean).join(" · ")}</span>
                </span>
                {ev.droits.update && <Button size="icon" variant="ghost" aria-label={`Retirer ${i.titre} du programme`} onClick={() => retirer(i.id)}><X /></Button>}
              </li>
            ))}
          </ol>
        ) : <p className="text-sm text-muted">Aucune séquence au programme.</p>}
        {ev.droits.update && (
          <div className="grid gap-2 rounded-lg bg-surface-muted p-3 sm:grid-cols-5">
            <Input aria-label="Heure de début" type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} className="sm:col-span-2" />
            <Input aria-label="Séquence" placeholder="Séquence (ex. Louange)" value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} className="sm:col-span-3" />
            <Input aria-label="Intervenant" placeholder="Intervenant" value={f.intervenant} onChange={(e) => setF({ ...f, intervenant: e.target.value })} className="sm:col-span-2" />
            <Input aria-label="Fonction" placeholder="Fonction" value={f.fonction} onChange={(e) => setF({ ...f, fonction: e.target.value })} />
            <Input aria-label="Salle" placeholder="Salle" value={f.lieu} onChange={(e) => setF({ ...f, lieu: e.target.value })} />
            <Button onClick={ajouter} disabled={!f.debut || !f.titre.trim()}>Ajouter</Button>
            {erreur && <p role="alert" className="text-sm text-danger sm:col-span-5">{erreur}</p>}
          </div>
        )}
      </div>
    </Card>
  );
}

function Participants({ ev }: { ev: EvenementDetail }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { data: session } = useSession();
  const [q, setQ] = useState("");
  const [ordering, setOrdering] = useState("nom");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [ajout, setAjout] = useState(false);
  const [choix, setChoix] = useState<Ref | null>(null);
  const [retrait, setRetrait] = useState<Participant | null>(null);
  const params = new URLSearchParams({ ordering, page: String(page), page_size: String(pageSize) });
  if (q.trim().length >= 2) params.set("q", q.trim());
  const liste = useQuery({
    queryKey: ["participants", ev.id, params.toString()],
    queryFn: () => api<Page<Participant>>(`/console/evenements/${ev.id}/participants/?${params}`),
    placeholderData: keepPreviousData,
  });
  const rafraichir = () => {
    qc.invalidateQueries({ queryKey: ["participants", ev.id] });
    qc.invalidateQueries({ queryKey: ["evenement", ev.id] });
  };
  const gerer = ev.droits.update;

  const columns = useMemo<ColumnDef<Participant, unknown>[]>(() => [
    { id: "nom", header: "Participant", meta: { sortKey: "nom" }, cell: ({ row }) => <Link to={`/fideles/${row.original.fidele.id}`} className="font-medium text-foreground hover:underline">{row.original.fidele.name}</Link> },
    { id: "eglise", header: "Assemblée", meta: { hideBelow: "md" }, cell: ({ row }) => row.original.eglise?.name ?? "—" },
    { id: "date", header: "Inscrit le", meta: { sortKey: "date", hideBelow: "lg" }, cell: ({ row }) => formatDateTime(row.original.date) },
    {
      id: "present", header: "Présent",
      cell: ({ row: { original: p } }) => (
        <Switch checked={p.present} disabled={!gerer} label={`Présence de ${p.fidele.name}`}
          onChange={async (v) => {
            try {
              await api(`/console/evenements/${ev.id}/participants/${p.id}/`, { method: "PATCH", body: { present: v } });
              rafraichir();
            } catch (e) { toast.error((e as Error).message); }
          }} />
      ),
    },
    {
      id: "actions", header: () => <span className="sr-only">Actions</span>,
      cell: ({ row }) => (
        <span className="flex justify-end gap-1">
          {row.original.present && new Date(ev.date_fin) < new Date() && (
            <Button size="icon" variant="ghost" asChild>
              <a href={`/api/v2/console/evenements/${ev.id}/participants/${row.original.id}/attestation/`} download aria-label={`Attestation de présence de ${row.original.fidele.name}`}><Award /></a>
            </Button>
          )}
          {gerer && <Button size="icon" variant="ghost" aria-label={`Retirer ${row.original.fidele.name}`} onClick={() => setRetrait(row.original)}><X /></Button>}
        </span>
      ),
    },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [gerer, ev.id]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Participants</CardTitle>
        <div className="flex flex-wrap gap-2">
          {can(session ?? undefined, "evenements.export") && (
            <Button size="sm" variant="outline" asChild><a href={`/api/v2/console/evenements/${ev.id}/participants/?export=csv`} download><Download /> CSV</a></Button>
          )}
          {gerer && <Button size="sm" onClick={() => { setChoix(null); setAjout(true); }}><UserPlus /> Inscrire</Button>}
        </div>
      </CardHeader>
      <div className="space-y-3 px-5 pb-5">
        <Input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Rechercher un participant…" aria-label="Rechercher un participant" className="h-9 max-w-xs" />
        {liste.isError ? <ErrorState message={liste.error.message} onRetry={() => liste.refetch()} /> : (
          <DataTable columns={columns} page={liste.data} loading={liste.isFetching} ordering={ordering} onOrdering={setOrdering}
            onPage={setPage} pageSize={pageSize} onPageSize={(s) => { setPageSize(s); setPage(1); }}
            empty={<EmptyState title="Aucun participant">Les fidèles s'inscrivent en scannant le QR code avec l'application, ou vous pouvez les inscrire ici.</EmptyState>} />
        )}
      </div>
      <Dialog open={ajout} onOpenChange={setAjout} title="Inscrire un fidèle"
        footer={<><Button variant="outline" onClick={() => setAjout(false)}>Annuler</Button><Button disabled={!choix} onClick={async () => {
          try {
            const r = await api<{ cree: boolean }>(`/console/evenements/${ev.id}/participants/`, { method: "POST", body: { fidele: choix!.id } });
            toast.success(r.cree ? `${choix!.name} est inscrit(e).` : `${choix!.name} était déjà inscrit(e).`);
            setAjout(false);
            rafraichir();
          } catch (e) { toast.error(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
        }}>Inscrire</Button></>}>
        <FidelePicker label="Fidèle" value={choix} onChange={setChoix} required />
      </Dialog>
      <ConfirmDialog open={!!retrait} onOpenChange={(o) => !o && setRetrait(null)} danger title="Retirer ce participant ?"
        message={retrait && <>L'inscription de <strong>{retrait.fidele.name}</strong> (et sa présence) sera supprimée.</>} confirmLabel="Retirer"
        onConfirm={async () => { await api(`/console/evenements/${ev.id}/participants/${retrait!.id}/`, { method: "DELETE" }); rafraichir(); toast.success("Participant retiré."); }} />
    </Card>
  );
}

export function EvenementPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [suppression, setSuppression] = useState(false);
  const [affiche, setAffiche] = useState(false);
  const [params, setParams] = useSearchParams();
  const onglet = params.get("onglet") ?? "apercu";
  const q = useQuery({ queryKey: ["evenement", id], queryFn: () => api<EvenementDetail>(`/console/evenements/${id}/`) });

  if (q.isPending) return <div className="mx-auto max-w-6xl space-y-4"><Skeleton className="h-32" /><Skeleton className="h-64" /></div>;
  if (q.isError) {
    const introuvable = q.error instanceof ApiError && q.error.status === 404;
    return <div className="mx-auto max-w-lg py-10"><ErrorState message={introuvable ? "Cet événement n'existe pas ou n'est pas dans votre périmètre." : q.error.message} onRetry={introuvable ? undefined : () => q.refetch()} /></div>;
  }
  const ev = q.data;
  const memeJour = formatDate(ev.date_debut) === formatDate(ev.date_fin);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <Link to="/evenements" className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground print:hidden"><ArrowLeft className="size-4" /> Agenda</Link>
      {ev.banner && <img src={ev.banner} alt={`Bannière — ${ev.titre}`} className="aspect-[1420/560] w-full rounded-xl border border-border object-cover print:hidden" />}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{ev.titre}</h1>
          <p className="mt-1 text-sm text-muted">
            {formatDate(ev.date_debut)} · {formatHeure(ev.date_debut)} – {memeJour ? formatHeure(ev.date_fin) : `${formatDate(ev.date_fin)} ${formatHeure(ev.date_fin)}`}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
            <span className="inline-flex items-center gap-1"><MapPin className="size-3.5" /> {ev.lieu}</span>
            <span>· {ev.eglise?.name ?? "Toutes les assemblées"}</span>
            {ev.type && <Badge>{ev.type.name}</Badge>}
            {ev.serie && <Badge className="gap-1"><Repeat className="size-3" /> {ev.is_recurrent ? `Série (${ev.occurrences ?? 0} occurrences)` : "Occurrence d'une série"}</Badge>}
            {ev.public && (
              <a href={`/portail/evenements/${ev.code}`} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-medium text-primary hover:underline">
                <Globe className="size-3" /> Publié sur le portail
              </a>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          {ev.droits.update && <Button asChild><Link to={`/evenements/${ev.id}/modifier`}><Pencil /> Modifier</Link></Button>}
          {ev.droits.delete && <Button variant="ghost" className="text-danger" onClick={() => setSuppression(true)}><Trash2 /> Supprimer</Button>}
        </div>
      </div>

      <div role="tablist" aria-label="Sections de l'événement" className="flex flex-wrap gap-1 border-b border-border pb-2 print:hidden">
        {([["apercu", "Vue d'ensemble"], ["invitations", "Invitations et mobilisation"], ["accueil", "Accueil"]] as const).map(([v, l]) => (
          <button key={v} type="button" role="tab" aria-selected={onglet === v} onClick={() => setParams(v === "apercu" ? {} : { onglet: v }, { replace: true })}
            className={onglet === v ? "rounded-md bg-primary px-3 py-1.5 text-sm text-white" : "rounded-md px-3 py-1.5 text-sm text-muted hover:bg-surface-muted"}>{l}</button>
        ))}
      </div>

      {onglet === "invitations" && <InvitationsPanel id={ev.id} />}
      {onglet === "accueil" && <AccueilPointage id={ev.id} />}
      {onglet === "apercu" && <>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Description</CardTitle></CardHeader>
          <p className="px-5 pb-5 text-sm whitespace-pre-line text-muted">{ev.description || "—"}</p>
          <div className="grid grid-cols-2 gap-4 border-t border-border px-5 py-4 text-sm">
            <div><p className="text-xs text-subtle">Inscrits</p><p className="text-lg font-semibold">{formatNumber(ev.participants ?? 0)}</p></div>
            <div><p className="text-xs text-subtle">Présences confirmées</p><p className="text-lg font-semibold">{formatNumber(ev.presents ?? 0)}</p></div>
          </div>
        </Card>
        <Card>
          <CardHeader><CardTitle>QR code de présence</CardTitle></CardHeader>
          <div className="flex flex-col items-center gap-3 px-5 pb-5">
            {ev.qr_code ? <img src={ev.qr_code} alt={`QR code de présence — ${ev.titre}`} className="size-48 rounded-lg border border-border bg-white p-2" /> : <p className="text-sm text-muted">QR code indisponible.</p>}
            <p className="text-center text-xs text-subtle">À afficher sur place : les fidèles le scannent avec l'application (actif 15 min avant le début jusqu'à 6 h après la fin).</p>
            {ev.qr_code && (
              <div className="flex gap-2 print:hidden">
                <Button size="sm" variant="outline" asChild><a href={ev.qr_code} download={`qr-${ev.code}.png`}><Download /> Télécharger</a></Button>
                <Button size="sm" variant="outline" onClick={() => setAffiche(true)}><Printer /> Affiche A4</Button>
              </div>
            )}
          </div>
        </Card>
      </div>

      <div className="print:hidden"><PresencePanel id={ev.id} modifiable={ev.droits.update} /></div>
      <div className="print:hidden"><Programme ev={ev} /></div>
      <div className="print:hidden"><Participants ev={ev} /></div>
      </>}

      {affiche && <AffichePresence id={ev.id} titre={ev.titre} onClose={() => setAffiche(false)} />}

      <ConfirmDialog open={suppression} onOpenChange={setSuppression} danger title="Supprimer cet événement ?"
        message={<>« {ev.titre} » du {formatDate(ev.date_debut)} et ses {ev.participants ?? 0} inscription(s) seront supprimés définitivement.{ev.serie && " Les autres dates de la série sont conservées."}</>}
        confirmLabel="Supprimer"
        onConfirm={async () => {
          await api(`/console/evenements/${ev.id}/`, { method: "DELETE" });
          qc.invalidateQueries({ queryKey: ["evenements"] });
          toast.success("Événement supprimé.");
          navigate("/evenements");
        }} />
    </div>
  );
}
