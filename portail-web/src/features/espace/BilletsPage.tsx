import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Download, MapPin } from "lucide-react";
import { useEffect } from "react";
import { Link, useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Qr } from "@/components/Qr";
import { Button } from "@/components/ui/button";
import { Badge, Card } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { allerVers, urlPaiementSure } from "@/lib/navigation";
import { useTitre } from "@/lib/queries";
import { cn, formatDateTime, formatMoney, formatPlage } from "@/lib/utils";
import type { CommandeBillets } from "@/features/billetterie/types";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

type Portefeuille = { a_venir: CommandeBillets[]; historique: CommandeBillets[] };

function CommandeCarte({ c, avecQr }: { c: CommandeBillets; avecQr: boolean }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const annuler = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api(`/billetterie/commandes/${c.reference}/`, { method: "DELETE" }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billets"] }),
    onError: (e) => notifier((e as Error).message),
  });
  const valides = c.billets.filter((b) => b.qr);
  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Link to={`/evenements/${c.evenement.code}`} className="font-semibold text-foreground hover:underline">{c.evenement.titre}</Link>
        <Badge className={cn("ml-auto", ["payee", "confirmee"].includes(c.statut) ? "bg-success/15 text-success" : "bg-surface-muted text-muted")}>{c.statut_label}</Badge>
      </div>
      <p className="flex items-center gap-1.5 text-sm text-muted"><CalendarDays className="size-4" aria-hidden /> {formatPlage(c.evenement.debut, c.evenement.fin)}</p>
      {c.evenement.lieu && <p className="flex items-center gap-1.5 text-sm text-muted"><MapPin className="size-4" aria-hidden /> {[c.evenement.lieu, c.evenement.eglise].filter(Boolean).join(" · ")}</p>}
      <p className="text-xs text-subtle">Commande {c.reference} · {c.montant ? formatMoney(c.montant, c.devise) : "gratuite"} · {formatDateTime(c.created_at)}</p>
      {avecQr && valides.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2">
          {valides.map((b) => (
            <li key={b.code} className="flex flex-col items-center gap-1 rounded-lg border border-border p-3 text-center">
              <Qr contenu={b.qr!} label={`QR du billet ${b.categorie} ${b.code}`} />
              <span className="font-mono text-sm font-semibold tracking-wider">{b.code}</span>
              <span className="text-xs text-muted">{b.categorie}{b.titulaire ? ` · ${b.titulaire}` : ""}</span>
            </li>
          ))}
        </ul>
      )}
      {!avecQr && c.billets.length > 0 && <p className="text-xs text-muted">{c.billets.map((b) => `${b.categorie} (${b.statut_label})`).join(" · ")}</p>}
      <div className="flex flex-wrap gap-2">
        {valides.length > 0 && <Button variant="outline" size="sm" asChild><a href={`/api/v2/billetterie/commandes/${c.reference}/billets.pdf`} download><Download /> Billets PDF</a></Button>}
        {c.statut === "en_attente" && c.authorization_url && urlPaiementSure(c.authorization_url) && <Button size="sm" onClick={() => allerVers(c.authorization_url!)}>Finaliser le paiement</Button>}
        {c.annulable && <Button variant="ghost" size="sm" onClick={() => annuler.mutate()} disabled={annuler.isPending}>Annuler</Button>}
      </div>
    </Card>
  );
}

export default function BilletsPage() {
  useTitre("Mes billets");
  const ouvert = useEspaceOuvert("billets");
  const qc = useQueryClient();
  const notifier = useToast();
  const [params, setParams] = useSearchParams();
  const reference = params.get("reference");
  const portefeuille = useQuery({ queryKey: ["billets"], queryFn: ({ signal }) => api<Portefeuille>("/billetterie/mes-billets/", { signal }), enabled: ouvert });
  useEffect(() => {
    if (!reference || !ouvert) return;
    api<CommandeBillets>(`/billetterie/commandes/${encodeURIComponent(reference)}/`).then((c) => {
      notifier(c.statut === "payee" ? "Paiement confirmé : vos billets sont prêts" : `Commande : ${c.statut_label}`);
      qc.invalidateQueries({ queryKey: ["billets"] });
    }).catch(() => undefined).finally(() => setParams({}, { replace: true }));
  }, [reference, ouvert, notifier, qc, setParams]);
  if (!ouvert) return <EspaceFerme titre="La billetterie n'est pas encore ouverte">Vos billets d'événements apparaîtront ici.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Etat requete={portefeuille}>
        {(p) => (
          <>
            <section className="space-y-3" aria-label="Billets à venir">
              <h2 className="text-lg font-bold text-foreground">Billets à venir</h2>
              {p.a_venir.length ? p.a_venir.map((c) => <CommandeCarte key={c.reference} c={c} avecQr />) : <EmptyState title="Aucun billet à venir"><Link to="/evenements" className="text-primary hover:underline">Voir les événements</Link></EmptyState>}
            </section>
            {p.historique.length > 0 && (
              <section className="space-y-3" aria-label="Historique">
                <h2 className="text-lg font-bold text-foreground">Historique</h2>
                {p.historique.map((c) => <CommandeCarte key={c.reference} c={c} avecQr={false} />)}
              </section>
            )}
          </>
        )}
      </Etat>
    </div>
  );
}
