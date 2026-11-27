import { useMutation, useQuery } from "@tanstack/react-query";
import { Ticket } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Badge, Select } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { allerVers, urlPaiementSure } from "@/lib/navigation";
import { useMembre } from "@/lib/queries";
import { formatMoney } from "@/lib/utils";
import type { BilletteriePublique, CommandeBillets } from "./types";

/** Billetterie d'un événement : affichée seulement si la billetterie est ouverte et l'événement a des billets. */
export function BilletsEvenement({ code }: { code: string }) {
  const membre = useMembre().data;
  const notifier = useToast();
  const naviguer = useNavigate();
  const [quantites, setQuantites] = useState<Record<number, number>>({});
  const q = useQuery({
    queryKey: ["billetterie", code],
    queryFn: ({ signal }) => api<BilletteriePublique>(`/billetterie/evenements/${encodeURIComponent(code)}/`, { signal }),
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 2,
  });
  const commander = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<CommandeBillets>(`/billetterie/evenements/${encodeURIComponent(code)}/commande/`, {
        method: "POST", body: { lignes: Object.entries(quantites).filter(([, n]) => n > 0).map(([categorie, quantite]) => ({ categorie: Number(categorie), quantite })) },
      });
    },
    onSuccess: (c) => {
      if (c.authorization_url && urlPaiementSure(c.authorization_url)) allerVers(c.authorization_url);
      else naviguer("/espace/billets");
    },
    onError: (e) => notifier((e as Error).message),
  });
  if (!q.data || !q.data.categories.length) return null;
  const b = q.data;
  const total = b.categories.reduce((s, c) => s + c.prix * (quantites[c.id] ?? 0), 0);
  const devise = b.categories.find((c) => c.prix)?.devise ?? "XOF";
  const nb = Object.values(quantites).reduce((s, n) => s + n, 0);
  return (
    <section aria-labelledby="billets-titre" className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-5">
      <h2 id="billets-titre" className="flex items-center gap-2 text-xl font-bold text-foreground"><Ticket className="size-5 text-primary" aria-hidden /> Billets</h2>
      <ul className="divide-y divide-border">
        {b.categories.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-3 py-3">
            <span className="min-w-0 flex-1">
              <span className="block font-medium text-foreground">{c.nom}</span>
              {c.description && <span className="block text-sm text-muted">{c.description}</span>}
            </span>
            <span className="font-semibold">{c.gratuit ? "Gratuit" : formatMoney(c.prix, c.devise)}</span>
            {c.complet ? <Badge className="bg-surface-muted text-muted">Complet</Badge> : !c.en_vente ? <Badge className="bg-surface-muted text-muted">Vente fermée</Badge> : membre ? (
              <Select aria-label={`Nombre de billets ${c.nom}`} value={quantites[c.id] ?? 0} onChange={(e) => setQuantites({ ...quantites, [c.id]: Number(e.target.value) })}>
                {Array.from({ length: c.max_par_commande + 1 }, (_, i) => <option key={i} value={i}>{i}</option>)}
              </Select>
            ) : <span className="text-xs text-subtle">{c.restantes} place(s)</span>}
          </li>
        ))}
      </ul>
      {membre ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => commander.mutate()} disabled={!nb || commander.isPending || (total > 0 && !b.paiement_disponible)}>
            {total ? `Payer ${formatMoney(total, devise)}` : "Réserver gratuitement"}
          </Button>
          {total > 0 && <p className="text-xs text-subtle">Paiement sécurisé Paystack. Vos places sont gardées {b.duree_reservation_minutes} minutes.</p>}
        </div>
      ) : (
        <Button asChild><Link to={`/connexion?suite=${encodeURIComponent(`/evenements/${code}`)}`}>Se connecter pour réserver</Link></Button>
      )}
    </section>
  );
}
