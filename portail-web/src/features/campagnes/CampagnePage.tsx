import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, FileText, Lock } from "lucide-react";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { TexteBrut } from "@/components/TexteBrut";
import { Button } from "@/components/ui/button";
import { Card, Input, Label } from "@/components/ui/primitives";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { allerVers, urlPaiementSure } from "@/lib/navigation";
import { useMembre, useTitre } from "@/lib/queries";
import type { CampagneDetail, Don } from "@/lib/types";
import { formatDate, formatMoney } from "@/lib/utils";
import { Progression } from "./CampagnesPage";

function Donner({ c }: { c: CampagneDetail }) {
  const membre = useMembre();
  const [montant, setMontant] = useState("");
  const [anonyme, setAnonyme] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const donner = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<{ authorization_url: string }>(`/campagnes/${c.slug}/don/`, { method: "POST", body: { montant: Number(montant), anonyme } });
    },
    onSuccess: (r) => (urlPaiementSure(r.authorization_url) ? allerVers(r.authorization_url) : setErreur("Adresse de paiement inattendue : opération annulée.")),
    onError: (e) => setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message),
  });
  if (!c.active) return <p className="text-sm text-muted">{c.cloturee ? "Cette campagne est terminée. Merci à tous les donateurs !" : "Cette campagne n'est pas encore ouverte aux dons."}</p>;
  if (!membre.data)
    return (
      <Button asChild>
        <Link to={`/connexion?suite=${encodeURIComponent(`/campagnes/${c.slug}`)}`}>Se connecter pour donner</Link>
      </Button>
    );
  return (
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setErreur(null); donner.mutate(); }}>
      <div className="space-y-1">
        <Label htmlFor="c-montant">Montant ({c.devise})</Label>
        <Input id="c-montant" type="number" min={1} required inputMode="numeric" value={montant} onChange={(e) => setMontant(e.target.value)} />
      </div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-(--primary)" checked={anonyme} onChange={(e) => setAnonyme(e.target.checked)} /> Don anonyme</label>
      {erreur && <p role="alert" className="text-sm text-danger">{erreur}</p>}
      <Button type="submit" disabled={donner.isPending || !montant}><Lock /> Donner avec Paystack</Button>
    </form>
  );
}

function Retour({ reference }: { reference: string }) {
  const q = useQuery({ queryKey: ["don-verifie", reference], queryFn: () => api<Don>(`/portail/dons/${encodeURIComponent(reference)}/verifier/`), retry: false });
  if (!q.data) return null;
  return (
    <p role="status" className="flex items-center gap-2 rounded-lg bg-success/10 px-4 py-3 text-sm">
      <CheckCircle2 className="size-5 text-success" aria-hidden />
      {q.data.statut === "success" ? `Merci ! Votre don de ${formatMoney(q.data.montant, q.data.devise)} est confirmé.` : "Paiement en cours de confirmation."}
    </p>
  );
}

export default function CampagnePage() {
  const { slug = "" } = useParams();
  const [params] = useSearchParams();
  const reference = params.get("reference") ?? params.get("trxref");
  const q = useQuery({ queryKey: ["public", "campagne", slug], queryFn: () => api<CampagneDetail>(`/campagnes/${encodeURIComponent(slug)}/`) });
  useTitre(q.data?.titre);
  return (
    <Etat requete={q}>
      {(c) => (
        <article className="mx-auto max-w-4xl space-y-6">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to="/campagnes" className="hover:underline">Campagnes</Link> / <span className="text-foreground">{c.titre}</span></nav>
          {reference && <Retour reference={reference} />}
          {c.image && <img src={c.image} alt="" className="max-h-96 w-full rounded-(--radius-card) object-cover" />}
          <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
            <div className="space-y-4">
              <h1 className="text-3xl font-bold text-foreground">{c.titre}</h1>
              {c.resume && <p className="text-lg text-muted">{c.resume}</p>}
              {c.description && <TexteBrut texte={c.description} />}
            </div>
            <Card className="h-fit space-y-4 p-5">
              <Progression c={c} />
              <Donner c={c} />
              <p className="text-xs text-subtle">Aucun classement des donateurs n'est publié.</p>
            </Card>
          </div>
          <section className="space-y-3">
            <h2 className="text-xl font-bold text-foreground">Utilisation des fonds</h2>
            {c.justificatifs.length ? (
              <>
                <p className="text-sm text-muted">{formatMoney(c.utilise, c.devise)} justifiés à ce jour.</p>
                <ul className="space-y-3">
                  {c.justificatifs.map((j, i) => (
                    <li key={i} className="rounded-(--radius-card) border border-border bg-surface p-4">
                      <p className="font-medium text-foreground">{j.titre}{j.montant_utilise ? ` — ${formatMoney(j.montant_utilise, c.devise)}` : ""}</p>
                      <p className="text-xs text-subtle">{formatDate(j.date)}</p>
                      {j.texte && <p className="mt-1 whitespace-pre-line text-sm text-foreground">{j.texte}</p>}
                      {j.fichier && <a href={j.fichier} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-sm text-primary hover:underline"><FileText className="size-4" aria-hidden /> Voir le justificatif</a>}
                    </li>
                  ))}
                </ul>
              </>
            ) : <p className="text-sm text-muted">Les justificatifs seront publiés au fil du projet.</p>}
          </section>
          <Partage titre={c.titre} chemin={`/campagnes/${c.slug}`} />
        </article>
      )}
    </Etat>
  );
}
