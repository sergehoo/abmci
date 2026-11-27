import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, FileDown, HandHeart, Lock, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { allerVers, urlPaiementSure } from "@/lib/navigation";
import { useTitre } from "@/lib/queries";
import type { Don, DonsData } from "@/lib/types";
import { cn, formatDate, formatMoney } from "@/lib/utils";

const ICONES = { success: CheckCircle2, pending: Clock, failed: XCircle, abandoned: XCircle } as const;

function Retour({ reference, fermer }: { reference: string; fermer: () => void }) {
  const qc = useQueryClient();
  const verif = useQuery({
    queryKey: ["don-verifie", reference],
    queryFn: () => api<Don>(`/portail/dons/${encodeURIComponent(reference)}/verifier/`),
    retry: false,
  });
  useEffect(() => {
    if (verif.data) qc.invalidateQueries({ queryKey: ["dons"] });
  }, [verif.data, qc]);
  if (verif.isPending) return <p className="rounded-lg bg-surface-muted p-4 text-sm text-muted">Vérification du paiement…</p>;
  if (verif.isError) return <p role="alert" className="rounded-lg bg-danger/10 p-4 text-sm text-danger">Paiement introuvable : {(verif.error as Error).message}</p>;
  const d = verif.data;
  const Icone = ICONES[d.statut] ?? Clock;
  return (
    <div role="status" className={cn("flex items-start gap-3 rounded-lg p-4", d.statut === "success" ? "bg-success/10" : "bg-surface-muted")}>
      <Icone className={cn("mt-0.5 size-5 shrink-0", d.statut === "success" ? "text-success" : "text-muted")} aria-hidden />
      <div className="flex-1 text-sm">
        <p className="font-semibold text-foreground">
          {d.statut === "success" ? "Merci pour votre don !" : d.statut === "pending" ? "Paiement en cours de confirmation" : "Le paiement n'a pas abouti"}
        </p>
        <p className="text-muted">
          {formatMoney(d.montant, d.devise)} · {d.categorie} · référence {d.reference}
          {d.statut === "pending" && " — la confirmation de Paystack peut prendre quelques instants."}
        </p>
      </div>
      <Button variant="ghost" size="sm" onClick={fermer}>
        Fermer
      </Button>
    </div>
  );
}

export default function DonsPage() {
  useTitre("Dons");
  const [params, setParams] = useSearchParams();
  const reference = params.get("reference") ?? params.get("trxref");
  const donnees = useQuery({ queryKey: ["dons"], queryFn: () => api<DonsData>("/portail/dons/") });
  const [f, setF] = useState({ categorie: "", montant: "", devise: "", anonyme: false });
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const donner = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<{ reference: string; authorization_url: string }>("/portail/dons/", {
        method: "POST",
        body: { categorie: Number(f.categorie), montant: Number(f.montant), anonyme: f.anonyme, ...(f.devise ? { devise: f.devise } : {}) },
      });
    },
    onSuccess: (r) => {
      if (urlPaiementSure(r.authorization_url)) allerVers(r.authorization_url);
      else setErreurs({ detail: "Adresse de paiement inattendue : opération annulée." });
    },
    onError: (e) => setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message }),
  });

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {reference && <Retour reference={reference} fermer={() => setParams({})} />}
      <Etat requete={donnees} lignes={2}>
        {(d) => {
          const categorie = d.categories.find((c) => String(c.id) === f.categorie);
          const devise = f.devise || d.devises[0] || "XOF";
          return (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <HandHeart className="size-4 text-primary" aria-hidden /> Faire un don
                  </CardTitle>
                </CardHeader>
                {d.disponible ? (
                  <form
                    className="space-y-4 px-5 pb-5"
                    onSubmit={(e) => {
                      e.preventDefault();
                      setErreurs({});
                      donner.mutate();
                    }}
                  >
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div className="space-y-1">
                        <Label htmlFor="d-categorie">Affectation</Label>
                        <Select id="d-categorie" required className="h-10 w-full" value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>
                          <option value="">Choisir…</option>
                          {d.categories.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.nom}
                            </option>
                          ))}
                        </Select>
                        {erreurs.categorie && <p className="text-xs text-danger">{erreurs.categorie}</p>}
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="d-montant">Montant ({devise})</Label>
                        <Input
                          id="d-montant"
                          type="number"
                          inputMode="numeric"
                          required
                          min={categorie?.minimum ?? 1}
                          max={categorie?.maximum}
                          step={1}
                          value={f.montant}
                          onChange={(e) => setF({ ...f, montant: e.target.value })}
                          aria-invalid={!!erreurs.montant}
                          aria-describedby="d-montant-aide"
                        />
                        <p id="d-montant-aide" className={cn("text-xs", erreurs.montant ? "text-danger" : "text-subtle")}>
                          {erreurs.montant ?? (categorie ? `Entre ${formatMoney(categorie.minimum, devise)} et ${formatMoney(categorie.maximum, devise)}` : "")}
                        </p>
                      </div>
                    </div>
                    {d.devises.length > 1 && (
                      <Select aria-label="Devise" value={devise} onChange={(e) => setF({ ...f, devise: e.target.value })}>
                        {d.devises.map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </Select>
                    )}
                    <label className="flex items-center gap-2 text-sm">
                      <input type="checkbox" className="size-4 accent-(--primary)" checked={f.anonyme} onChange={(e) => setF({ ...f, anonyme: e.target.checked })} />
                      Don anonyme (non rattaché à mon compte, absent de mon historique)
                    </label>
                    {erreurs.detail && (
                      <p role="alert" className="text-sm text-danger">
                        {erreurs.detail}
                      </p>
                    )}
                    <Button type="submit" disabled={donner.isPending}>
                      <Lock /> Payer avec Paystack
                    </Button>
                    <p className="text-xs text-subtle">Paiement sécurisé par Paystack (carte bancaire, mobile money). Vous serez redirigé vers sa page de paiement.</p>
                  </form>
                ) : (
                  <p className="px-5 pb-5 text-sm text-muted">Le paiement en ligne n'est pas disponible pour le moment. Vous pouvez donner depuis l'application.</p>
                )}
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Mes dons</CardTitle>
                </CardHeader>
                {d.dons.length ? (
                  <ul className="divide-y divide-border px-5 pb-3">
                    {d.dons.map((don) => (
                      <li key={don.reference} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium text-foreground">
                            {formatMoney(don.montant, don.devise)} · {don.categorie}
                          </span>
                          <span className="block text-xs text-subtle">
                            {formatDate(don.created_at)} · {don.reference}
                          </span>
                        </span>
                        <Badge className={cn(don.statut === "success" ? "bg-success/15 text-success" : don.statut === "pending" ? "" : "bg-surface-muted text-muted")}>
                          {don.statut_label}
                        </Badge>
                        {don.recu && (
                          <a
                            href={don.recu}
                            download
                            aria-label={`Reçu du don ${don.reference}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                          >
                            <FileDown className="size-3.5" aria-hidden /> Reçu
                          </a>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="Aucun don pour l'instant" />
                )}
              </Card>
            </>
          );
        }}
      </Etat>
    </div>
  );
}
