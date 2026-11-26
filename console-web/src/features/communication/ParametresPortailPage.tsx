import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Save, Settings2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Card, CardHeader, CardTitle, Input, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api";
import type { ParametresPortail } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

const CHAMPS = ["youtube_chaine", "lien_youtube", "lien_facebook", "email_contact", "telephone_contact", "adresse"] as const;
type Formulaire = Record<(typeof CHAMPS)[number], string>;

export function ParametresPortailPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["portail-parametres"], queryFn: () => api<ParametresPortail>("/console/portail/parametres/") });
  const [f, setF] = useState<Formulaire | null>(null);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [envoi, setEnvoi] = useState(false);
  useEffect(() => {
    if (q.data) setF(Object.fromEntries(CHAMPS.map((c) => [c, q.data[c] ?? ""])) as Formulaire);
  }, [q.data]);

  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  if (!q.data || !f) return <Skeleton className="h-64 w-full" />;
  const donnees = q.data;
  const champ = (c: keyof Formulaire) => ({ value: f[c], onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [c]: e.target.value }) });
  const enregistrer = async () => {
    setEnvoi(true);
    setErreurs({});
    try {
      const r = await api<ParametresPortail>("/console/portail/parametres/", { method: "PATCH", body: f });
      qc.setQueryData(["portail-parametres"], r);
      toast.success("Paramètres du portail enregistrés.");
    } catch (e) {
      if (e instanceof ApiError && Object.keys(e.fields).length) setErreurs(e.fields);
      else toast.error((e as Error).message);
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <Settings2 className="size-5 text-primary" /> Paramètres du portail
        </h1>
        <p className="text-sm text-muted">Prédications, réseaux et contact affichés sur le portail public. Dernière modification : {formatDateTime(donnees.updated_at)}.</p>
      </div>
      <fieldset disabled={!donnees.modifiable} className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>Prédications (YouTube)</CardTitle>
          </CardHeader>
          <div className="grid gap-4 px-5 pb-5">
            <Field label="Identifiant de la chaîne" error={erreurs.youtube_chaine} hint="24 caractères commençant par « UC » (YouTube → Paramètres → Paramètres avancés). Les dernières vidéos s'affichent automatiquement.">
              {(p) => <Input {...p} maxLength={24} placeholder="UC…" {...champ("youtube_chaine")} />}
            </Field>
            <Field label="Page YouTube" error={erreurs.lien_youtube}>
              {(p) => <Input {...p} type="url" placeholder="https://www.youtube.com/@…" {...champ("lien_youtube")} />}
            </Field>
          </div>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Contact et réseaux</CardTitle>
          </CardHeader>
          <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
            <Field label="E-mail de contact" error={erreurs.email_contact}>
              {(p) => <Input {...p} type="email" {...champ("email_contact")} />}
            </Field>
            <Field label="Téléphone" error={erreurs.telephone_contact}>
              {(p) => <Input {...p} type="tel" maxLength={40} {...champ("telephone_contact")} />}
            </Field>
            <Field label="Adresse du siège" error={erreurs.adresse} className="sm:col-span-2">
              {(p) => <Input {...p} maxLength={250} {...champ("adresse")} />}
            </Field>
            <Field label="Page Facebook" error={erreurs.lien_facebook} className="sm:col-span-2">
              {(p) => <Input {...p} type="url" {...champ("lien_facebook")} />}
            </Field>
          </div>
        </Card>
        {donnees.modifiable && (
          <Button onClick={enregistrer} disabled={envoi}>
            <Save /> Enregistrer
          </Button>
        )}
      </fieldset>
      {!donnees.modifiable && <p className="text-sm text-muted">Modification réservée à la Communication nationale.</p>}
    </div>
  );
}
