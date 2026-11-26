import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HeartHandshake, Send } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { EntraideData } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const TEINTES: Record<string, string> = { OPEN: "", WIP: "bg-warning/15 text-warning", HOLD: "bg-surface-muted text-muted", DONE: "bg-success/15 text-success", CANC: "bg-surface-muted text-muted" };

export default function EntraidePage() {
  useTitre("Entraide");
  const ouvert = useEspaceOuvert("entraide");
  const qc = useQueryClient();
  const notifier = useToast();
  const donnees = useQuery({ queryKey: ["entraide"], queryFn: () => api<EntraideData>("/portail/entraide/"), enabled: ouvert });
  const vide = { categorie: "", titre: "", description: "", gravite: "MED" };
  const [f, setF] = useState(vide);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const envoyer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api("/portail/entraide/", { method: "POST", body: { ...f, categorie: Number(f.categorie) } });
    },
    onSuccess: () => {
      setF(vide);
      setErreurs({});
      qc.invalidateQueries({ queryKey: ["entraide"] });
      notifier("Demande transmise : les responsables de votre assemblée sont prévenus");
    },
    onError: (e) => setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message }),
  });
  if (!ouvert)
    return <EspaceFerme titre="Rattachez votre compte à une assemblée">Une demande d'aide est transmise aux responsables de votre assemblée : rattachez d'abord votre compte depuis l'application.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Etat requete={donnees} lignes={2}>
        {(d) => (
          <>
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <HeartHandshake className="size-4 text-primary" aria-hidden /> Demander de l'aide
                </CardTitle>
              </CardHeader>
              <form
                className="space-y-4 px-5 pb-5"
                onSubmit={(e) => {
                  e.preventDefault();
                  envoyer.mutate();
                }}
              >
                <p className="text-sm text-muted">
                  Deuil, maladie, difficulté, besoin d'un conseil : votre demande est transmise en toute confidentialité aux responsables de {d.assemblee}.
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="e-categorie">Type de besoin</Label>
                    <Select id="e-categorie" required className="h-10 w-full" value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>
                      <option value="">Choisir…</option>
                      {d.categories.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.nom}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="e-gravite">Urgence</Label>
                    <Select id="e-gravite" className="h-10 w-full" value={f.gravite} onChange={(e) => setF({ ...f, gravite: e.target.value })}>
                      {d.gravites.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.nom}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="e-titre">Objet</Label>
                  <Input id="e-titre" required maxLength={180} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} aria-invalid={!!erreurs.titre} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="e-description">Votre situation</Label>
                  <textarea
                    id="e-description"
                    required
                    rows={4}
                    maxLength={5000}
                    value={f.description}
                    onChange={(e) => setF({ ...f, description: e.target.value })}
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
                  />
                </div>
                {(erreurs.detail || erreurs.categorie || erreurs.titre) && (
                  <p role="alert" className="text-sm text-danger">
                    {erreurs.detail || erreurs.categorie || erreurs.titre}
                  </p>
                )}
                <Button type="submit" disabled={envoyer.isPending}>
                  <Send /> Envoyer ma demande
                </Button>
              </form>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Mes demandes</CardTitle>
              </CardHeader>
              {d.demandes.length ? (
                <ul className="divide-y divide-border px-5 pb-3">
                  {d.demandes.map((x) => (
                    <li key={x.id} className="space-y-1 py-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-foreground">{x.titre}</span>
                        <Badge className={cn("ml-auto", TEINTES[x.statut])}>{x.statut_label}</Badge>
                      </div>
                      <p className="text-xs text-subtle">
                        {[x.categorie, `urgence ${x.gravite_label.toLowerCase()}`, formatDate(x.created_at)].filter(Boolean).join(" · ")}
                      </p>
                      {x.reponse && <p className="rounded-lg bg-surface-muted px-3 py-2 text-foreground">Réponse : {x.reponse}</p>}
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState title="Aucune demande" />
              )}
            </Card>
          </>
        )}
      </Etat>
    </div>
  );
}
