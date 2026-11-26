import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Save, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Switch, Textarea } from "@/components/ui/field";
import { Card, CardHeader, CardTitle, Input, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import { usePeutGerer } from "./RolesPage";

type Parametres = {
  build_minimum_android: number;
  build_recommande_android: number;
  build_minimum_ios: number;
  build_recommande_ios: number;
  url_android: string;
  url_ios: string;
  maintenance: boolean;
  message_maintenance: string;
  message_mise_a_jour: string;
  updated_at: string;
};

/** Paramétrage distant de l'application (versions minimale / recommandée, maintenance). */
export function MobilePage() {
  const gerer = usePeutGerer();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["parametres-mobile"], queryFn: () => api<Parametres>("/console/parametres/mobile/") });
  const [f, setF] = useState<Parametres | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  useEffect(() => { if (q.data) setF(q.data); }, [q.data]);

  if (q.isPending || !f) return q.isError ? <ErrorState message={q.error.message} onRetry={() => q.refetch()} /> : <Skeleton className="mx-auto h-96 max-w-3xl" />;
  const num = (k: keyof Parametres) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: Number(e.target.value) || 0 });
  const txt = (k: keyof Parametres) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <form className="mx-auto max-w-3xl space-y-4" onSubmit={async (e) => {
      e.preventDefault();
      setErreurs({});
      try {
        const { updated_at: _, ...body } = f;
        const r = await api<Parametres>("/console/parametres/mobile/", { method: "PATCH", body });
        qc.setQueryData(["parametres-mobile"], r);
        toast.success("Paramètres de l'application enregistrés (pris en compte sous 5 minutes).");
      } catch (err) {
        if (err instanceof ApiError && Object.keys(err.fields).length) setErreurs(err.fields);
        else toast.error((err as Error).message);
      }
    }}>
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Smartphone className="size-5 text-primary" /> Application mobile</h1>
        <p className="text-sm text-muted">Versions acceptées et maintenance, lues par l'application à chaque ouverture. Dernière modification : {formatDateTime(f.updated_at)}.</p>
      </div>
      <fieldset disabled={!gerer} className="space-y-4">
        <Card>
          <CardHeader><CardTitle>Versions (numéro de build)</CardTitle></CardHeader>
          <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
            <Field label="Android — minimum" error={erreurs.build_minimum_android} hint="En dessous : mise à jour obligatoire (0 = aucune)">{(p) => <Input {...p} type="number" min={0} value={f.build_minimum_android} onChange={num("build_minimum_android")} />}</Field>
            <Field label="Android — recommandé" error={erreurs.build_recommande_android} hint="En dessous : mise à jour proposée">{(p) => <Input {...p} type="number" min={0} value={f.build_recommande_android} onChange={num("build_recommande_android")} />}</Field>
            <Field label="iOS — minimum" error={erreurs.build_minimum_ios}>{(p) => <Input {...p} type="number" min={0} value={f.build_minimum_ios} onChange={num("build_minimum_ios")} />}</Field>
            <Field label="iOS — recommandé" error={erreurs.build_recommande_ios}>{(p) => <Input {...p} type="number" min={0} value={f.build_recommande_ios} onChange={num("build_recommande_ios")} />}</Field>
            <Field label="Lien Play Store" error={erreurs.url_android} className="sm:col-span-2">{(p) => <Input {...p} type="url" value={f.url_android} onChange={txt("url_android")} />}</Field>
            <Field label="Lien App Store" error={erreurs.url_ios} className="sm:col-span-2">{(p) => <Input {...p} type="url" value={f.url_ios} onChange={txt("url_ios")} />}</Field>
            <Field label="Message de mise à jour" className="sm:col-span-2" hint="Affiché avec la proposition ou l'obligation de mise à jour">{(p) => <Textarea {...p} rows={2} maxLength={300} value={f.message_mise_a_jour} onChange={txt("message_mise_a_jour")} />}</Field>
          </div>
        </Card>
        <Card>
          <CardHeader><CardTitle>Maintenance</CardTitle></CardHeader>
          <div className="space-y-4 px-5 pb-5">
            <div className="flex items-center gap-3 text-sm"><Switch checked={f.maintenance} onChange={(v) => setF({ ...f, maintenance: v })} label="Mode maintenance" disabled={!gerer} /> Afficher l'écran de maintenance à l'ouverture de l'application</div>
            <Field label="Message de maintenance">{(p) => <Textarea {...p} rows={2} maxLength={300} value={f.message_maintenance} onChange={txt("message_maintenance")} />}</Field>
          </div>
        </Card>
      </fieldset>
      {gerer && <div className="flex justify-end"><Button type="submit"><Save /> Enregistrer</Button></div>}
    </form>
  );
}
