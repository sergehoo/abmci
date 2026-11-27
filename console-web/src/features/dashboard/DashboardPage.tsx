import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertOctagon, AlertTriangle, ArrowDownRight, ArrowUpRight, CalendarDays, ChevronRight, Flag, UserPlus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useScope } from "@/components/layout/preferences";
import { Card, CardHeader, CardTitle, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import type { Activite, DashboardData, Kpi } from "@/lib/types";
import { cn, delta, formatDateTime, formatMoney, formatNumber } from "@/lib/utils";
import { MonthlyColumns } from "./MonthlyColumns";

/** Lien interne à la console (routeur) ou page de l'ancien back-office (navigation complète). */
function SmartLink({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  return href.startsWith("/console/") ? (
    <Link to={href.slice("/console".length)} className={className}>{children}</Link>
  ) : (
    <a href={href} className={className}>{children}</a>
  );
}

const PERIODE_LABEL: Record<number, string> = { 7: "7 jours", 30: "30 jours", 90: "90 jours", 365: "12 mois" };

function KpiCard({ kpi }: { kpi: Kpi }) {
  const d = delta(kpi.value, kpi.previous);
  const valeur = kpi.unit ? formatMoney(kpi.value, kpi.unit) : formatNumber(kpi.value);
  const body = (
    <>
      <p className="text-sm text-muted">{kpi.label}</p>
      <p className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{valeur}</p>
      <div className="mt-1 flex min-h-5 items-center gap-2 text-xs text-subtle">
        {d !== null && d !== 0 && (
          <span className={cn("inline-flex items-center gap-0.5 font-medium", d > 0 ? "text-success" : "text-danger")}>
            {d > 0 ? <ArrowUpRight className="size-3.5" aria-hidden /> : <ArrowDownRight className="size-3.5" aria-hidden />}
            {d > 0 ? "+" : ""}
            {d} %{" "}<span className="sr-only">par rapport à la période précédente</span>
          </span>
        )}
        {d === 0 && <span className="font-medium text-muted">Stable</span>}
        {kpi.hint && <span className="truncate">{kpi.hint}</span>}
        {d !== null && !kpi.hint && <span>vs période précédente</span>}
      </div>
    </>
  );
  return kpi.href ? (
    <SmartLink href={kpi.href} className="group block rounded-(--radius-card) border border-border bg-surface p-4 hover:border-ring">
      {body}
      <span className="mt-2 inline-flex items-center text-xs text-primary opacity-80 group-hover:opacity-100">
        Ouvrir <ChevronRight className="size-3.5" />
      </span>
    </SmartLink>
  ) : (
    <div className="rounded-(--radius-card) border border-border bg-surface p-4">{body}</div>
  );
}

const ACT_ICON: Record<string, typeof UserPlus> = { fidele: UserPlus, evenement: CalendarDays, signalement: Flag };

function ActivityRow({ a }: { a: Activite }) {
  const Icon = ACT_ICON[a.type] ?? Flag;
  const content = (
    <>
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-accent text-primary">
        <Icon className="size-4" aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm text-foreground">{a.detail}</span>
        <span className="block truncate text-xs text-subtle">
          {a.label}
          {a.context ? ` · ${a.context}` : ""} · {formatDateTime(a.date)}
        </span>
      </span>
    </>
  );
  return a.href ? (
    <SmartLink href={a.href} className="flex gap-3 rounded-lg px-2 py-2 hover:bg-surface-muted">{content}</SmartLink>
  ) : (
    <div className="flex gap-3 px-2 py-2">{content}</div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Chargement du tableau de bord">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-28" />)}
      </div>
      <Skeleton className="h-64" />
    </div>
  );
}

export function DashboardPage() {
  const { eglise } = useScope();
  const [periode, setPeriode] = useState(30);
  const [departement, setDepartement] = useState<number | null>(null);

  const params = new URLSearchParams({ periode: String(periode) });
  if (eglise !== null) params.set("eglise", String(eglise));
  if (departement !== null) params.set("departement", String(departement));

  const query = useQuery({
    queryKey: ["dashboard", periode, eglise, departement],
    queryFn: ({ signal }) => api<DashboardData>(`/console/dashboard/?${params}`, { signal }),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Tableau de bord</h1>
          <p className="text-sm text-muted">Données réelles, limitées à votre périmètre.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label="Période" className="inline-flex rounded-lg border border-border bg-surface p-0.5">
            {(query.data?.filters.periodes ?? [7, 30, 90, 365]).map((p) => (
              <button
                key={p}
                type="button"
                aria-pressed={periode === p}
                onClick={() => setPeriode(p)}
                className={cn("rounded-md px-3 py-1.5 text-sm", periode === p ? "bg-accent font-medium text-primary" : "text-muted hover:text-foreground")}
              >
                {PERIODE_LABEL[p] ?? `${p} j`}
              </button>
            ))}
          </div>
          {!!query.data?.filters.departements.length && (
            <Select
              aria-label="Département"
              value={departement ?? ""}
              onChange={(e) => setDepartement(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">Tous les départements</option>
              {query.data.filters.departements.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </Select>
          )}
        </div>
      </div>

      {query.isPending ? (
        <DashboardSkeleton />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => query.refetch()} />
      ) : (
        <div className={cn("space-y-6 transition-opacity", query.isFetching && "opacity-60")}>
          {query.data.alerts.length > 0 && (
            <ul className="space-y-2" aria-label="Alertes">
              {query.data.alerts.map((a) => {
                const Icon = a.level === "critical" ? AlertOctagon : AlertTriangle;
                const inner = (
                  <>
                    <Icon className={cn("size-4 shrink-0", a.level === "critical" ? "text-danger" : "text-warning")} aria-hidden />
                    <span className="sr-only">{a.level === "critical" ? "Critique :" : "Attention :"}</span>
                    <span className="flex-1">{a.message}</span>
                    {a.href && <ChevronRight className="size-4 text-subtle" />}
                  </>
                );
                const cls = "flex items-center gap-3 rounded-lg border border-border bg-surface px-4 py-2.5 text-sm";
                return (
                  <li key={a.message}>
                    {a.href ? <a href={a.href} className={cn(cls, "hover:border-ring")}>{inner}</a> : <div className={cls}>{inner}</div>}
                  </li>
                );
              })}
            </ul>
          )}

          {query.data.kpis.length === 0 ? (
            <Card>
              <EmptyState title="Aucun indicateur disponible">
                Vos droits actuels ne donnent accès à aucun indicateur. Contactez un administrateur.
              </EmptyState>
            </Card>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {query.data.kpis.map((k) => <KpiCard key={k.code} kpi={k} />)}
            </div>
          )}

          <div className="grid gap-6 xl:grid-cols-3">
            {query.data.series.courbes.length > 0 && (
              <Card className="xl:col-span-2">
                <CardHeader>
                  <CardTitle>Évolution de l'engagement</CardTitle>
                  <span className="text-xs text-subtle">12 derniers mois</span>
                </CardHeader>
                <div className="grid gap-6 px-5 pb-5 md:grid-cols-2">
                  {query.data.series.courbes.map((c) => (
                    <MonthlyColumns key={c.code} label={c.label} months={query.data.series.mois} values={c.values} />
                  ))}
                </div>
              </Card>
            )}
            <Card className={cn(query.data.series.courbes.length === 0 && "xl:col-span-3")}>
              <CardHeader>
                <CardTitle>Activités récentes</CardTitle>
                <span className="text-xs text-subtle">{PERIODE_LABEL[periode] ?? ""}</span>
              </CardHeader>
              <div className="px-3 pb-3">
                {query.data.activities.length === 0 ? (
                  <EmptyState title="Rien de nouveau sur la période" />
                ) : (
                  query.data.activities.map((a) => <ActivityRow key={`${a.type}-${a.date}-${a.detail}`} a={a} />)
                )}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
