import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, Users } from "lucide-react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { Salon } from "@/lib/types";
import { formatDateTime, formatHeure } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

export default function SalonsPage() {
  useTitre("Salons de prière");
  const ouvert = useEspaceOuvert("salons_priere");
  const qc = useQueryClient();
  const notifier = useToast();
  const salons = useQuery({ queryKey: ["salons"], queryFn: () => api<Salon[]>("/portail/salons-priere/"), enabled: ouvert, refetchInterval: 60_000 });
  const inscription = useMutation({
    mutationFn: async ({ s, venir }: { s: Salon; venir: boolean }) => {
      await ensureCsrf();
      return api(`/portail/salons-priere/${s.id}/inscription/`, { method: venir ? "POST" : "DELETE" });
    },
    onSuccess: (_r, { venir }) => {
      qc.invalidateQueries({ queryKey: ["salons"] });
      if (venir) notifier("Inscription enregistrée : vous serez prévenu avant le début");
    },
  });
  if (!ouvert) return <EspaceFerme titre="Les salons de prière ne sont pas encore ouverts">Ils seront disponibles ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Etat requete={salons} lignes={3}>
        {(liste) => liste.length ? (
          <ul className="space-y-3">
            {liste.map((s) => (
              <li key={s.id}>
                <Card className="space-y-2 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Mic className="size-4 text-primary" aria-hidden />
                    <h2 className="font-semibold text-foreground">{s.titre}</h2>
                    {s.en_cours && <Badge className="bg-success/15 text-success">En cours</Badge>}
                  </div>
                  <p className="text-sm text-muted">{formatDateTime(s.debut)} – {formatHeure(s.fin)}{s.eglise ? ` · ${s.eglise}` : ""}</p>
                  {s.moderateurs.length > 0 && <p className="text-xs text-subtle">Animé par {s.moderateurs.join(", ")}</p>}
                  {s.sujets && <p className="whitespace-pre-line rounded-lg bg-surface-muted px-3 py-2 text-sm text-foreground">{s.sujets}</p>}
                  <div className="flex flex-wrap items-center gap-2">
                    {s.lien && /^https:\/\//.test(s.lien) && (
                      <Button asChild><a href={s.lien} target="_blank" rel="noopener noreferrer"><Mic /> Rejoindre le salon</a></Button>
                    )}
                    {s.inscrit ? (
                      <>
                        {!s.lien && <span className="text-sm text-muted">Le lien sera disponible à {formatHeure(s.ouverture)}.</span>}
                        <Button variant="ghost" size="sm" onClick={() => inscription.mutate({ s, venir: false })}>Me désinscrire</Button>
                      </>
                    ) : (
                      <Button variant="subtle" onClick={() => inscription.mutate({ s, venir: true })} disabled={inscription.isPending}>Je participe</Button>
                    )}
                    {s.inscrits !== null && <span className="ml-auto flex items-center gap-1 text-xs text-subtle"><Users className="size-3.5" aria-hidden /> {s.inscrits}</span>}
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        ) : <EmptyState title="Aucun salon de prière programmé" />}
      </Etat>
    </div>
  );
}
