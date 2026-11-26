import { useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Badge, Card, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { DroitsFormation, FormationLigne } from "@/lib/types";
import { cn, formatNumber } from "@/lib/utils";

type Catalogue = { droits: DroitsFormation; themes: { id: string; name: string }[]; results: FormationLigne[] };
export type FormationEdition = Pick<FormationLigne, "id" | "nom" | "theme" | "description" | "duree_mois" | "format" | "actif">;

export function FormationDialog({ formation, themes, open, onOpenChange }: {
  formation: FormationEdition | null; themes: { id: string; name: string }[]; open: boolean; onOpenChange: (o: boolean) => void;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ nom: "", theme: "autre", description: "", duree_mois: "3", format: "", actif: true });
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setErreur(null);
      setF({ nom: formation?.nom ?? "", theme: formation?.theme ?? "autre", description: formation?.description ?? "",
        duree_mois: String(formation?.duree_mois ?? 3), format: formation?.format ?? "", actif: formation?.actif ?? true });
    }
  }, [open, formation]);
  const envoyer = async () => {
    if (f.nom.trim().length < 2) return setErreur("Le nom est obligatoire.");
    try {
      await api(formation ? `/console/formations/${formation.id}/` : "/console/formations/", {
        method: formation ? "PATCH" : "POST", body: { ...f, duree_mois: Number(f.duree_mois) || 0 },
      });
      qc.invalidateQueries({ queryKey: ["formations"] });
      qc.invalidateQueries({ queryKey: ["formation"] });
      toast.success(formation ? "Parcours enregistré." : "Parcours créé.");
      onOpenChange(false);
    } catch (e) { setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={formation ? `Modifier — ${formation.nom}` : "Nouveau parcours"}
      footer={<><Button variant="outline" onClick={() => onOpenChange(false)}>Annuler</Button><Button onClick={envoyer}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nom" required className="sm:col-span-2">{(p) => <Input {...p} value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} />}</Field>
        <Field label="Thème">{(p) => <Select {...p} className="h-10 w-full" value={f.theme} onChange={(e) => setF({ ...f, theme: e.target.value })}>{themes.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>}</Field>
        <Field label="Durée (mois)">{(p) => <Input {...p} type="number" min={0} value={f.duree_mois} onChange={(e) => setF({ ...f, duree_mois: e.target.value })} />}</Field>
        <Field label="Format" hint="Ex. Présentiel, en couple, groupe de 8 à 12" className="sm:col-span-2">{(p) => <Input {...p} value={f.format} onChange={(e) => setF({ ...f, format: e.target.value })} />}</Field>
        <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
        <div className="flex items-center gap-3 text-sm sm:col-span-2"><Switch checked={f.actif} onChange={(v) => setF({ ...f, actif: v })} label="Parcours proposé" /> Proposé au catalogue (visible dans l'application)</div>
        {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger sm:col-span-2">{erreur}</p>}
      </div>
    </Dialog>
  );
}

export function FormationsPage() {
  const [q, setQ] = useState("");
  const [theme, setTheme] = useState("");
  const [creation, setCreation] = useState(false);
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (theme) params.set("theme", theme);
  const cat = useQuery({ queryKey: ["formations", params.toString()], queryFn: () => api<Catalogue>(`/console/formations/?${params}`) });

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Formations</h1>
          <p className="text-sm text-muted">Catalogue national des parcours ; les inscriptions affichées sont celles de votre périmètre.</p>
        </div>
        {cat.data?.droits.creer && <Button onClick={() => setCreation(true)}><Plus /> Nouveau parcours</Button>}
      </div>
      <div className="flex flex-wrap gap-2" role="search">
        <div className="relative min-w-56 flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un parcours…" aria-label="Rechercher un parcours" className="h-9 pl-9" />
        </div>
        <Select aria-label="Thème" value={theme} onChange={(e) => setTheme(e.target.value)}>
          <option value="">Tous les thèmes</option>
          {cat.data?.themes.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
      </div>
      {cat.isPending ? <Skeleton className="h-64" /> : cat.isError ? <ErrorState message={cat.error.message} onRetry={() => cat.refetch()} /> : cat.data.results.length === 0 ? (
        <Card><EmptyState title="Aucun parcours">{cat.data.droits.creer ? "Créez le premier parcours du catalogue." : undefined}</EmptyState></Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {cat.data.results.map((f) => (
            <Link key={f.id} to={`/formations/${f.id}`} className={cn("rounded-(--radius-card) border border-border bg-surface p-4 hover:border-ring", !f.actif && "opacity-60")}>
              <div className="flex items-start justify-between gap-2">
                <GraduationCap className="size-5 text-primary" aria-hidden />
                <Badge>{f.theme_label}</Badge>
              </div>
              <p className="mt-3 font-medium">{f.nom}</p>
              <p className="mt-1 line-clamp-2 text-sm text-muted">{f.description || "—"}</p>
              <p className="mt-3 text-xs text-subtle">
                {f.sessions} session{f.sessions > 1 ? "s" : ""} · {formatNumber(f.inscrits)} inscrit{f.inscrits > 1 ? "s" : ""}{f.duree_mois ? ` · ${f.duree_mois} mois` : ""}{!f.actif && " · non proposé"}
              </p>
            </Link>
          ))}
        </div>
      )}
      {cat.data && <FormationDialog open={creation} onOpenChange={setCreation} formation={null} themes={cat.data.themes} />}
    </div>
  );
}
