import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellOff, Smartphone } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { ActionsPratiques, CarteInvitation, type Invitation, REPONSES } from "./commun";

/** Lien personnel d'un invité externe (`/portail/invitation/:jeton`), sans compte.
 *  Ouvrir le lien n'enregistre rien : la réponse exige un clic de confirmation (POST). */
export default function InvitationEvenementPage() {
  const { jeton = "" } = useParams();
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const base = `/invitations/publique/${encodeURIComponent(jeton)}`;
  const q = useQuery({ queryKey: ["invitation-publique", jeton], queryFn: () => api<Invitation>(`${base}/`), retry: false });
  const prechoix = params.get("choix");
  const [choix, setChoix] = useState<string | null>(REPONSES.some((r) => r.v === prechoix) ? prechoix : null);
  const [desinscription, setDesinscription] = useState(params.get("desinscription") === "1");
  const [desinscrit, setDesinscrit] = useState<string | null>(null);
  useTitre(q.data?.evenement.titre ?? "Invitation");

  useEffect(() => {
    if (!q.data) return;
    // Ouverture réelle de la page (script exécuté), jamais un simple passage de robot sur le lien
    api(`${base}/vue/`, { method: "POST" }).catch(() => undefined);
    // Lien mémorisé sur cet appareil : pointage sur place en scannant le QR de l'événement
    try { localStorage.setItem(`abmci.invitation.${q.data.evenement.code}`, jeton); } catch { /* navigation privée */ }
  }, [q.data?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const repondre = useMutation({
    mutationFn: (statut: string) => api<Invitation>(`${base}/reponse/`, { method: "POST", body: { statut } }),
    onSuccess: (r) => { qc.setQueryData(["invitation-publique", jeton], r); setChoix(null); },
  });
  const sedesinscrire = useMutation({
    mutationFn: (portee: "evenement" | "tout") => api(`${base}/desinscription/`, { method: "POST", body: { portee } }),
    onSuccess: (_r, portee) => setDesinscrit(portee === "tout" ? "Vous ne recevrez plus d'e-mails d'Alliance Connect." : "Vous ne recevrez plus de rappels pour cet événement."),
  });

  if (q.isPending) return <Skeleton className="mx-auto h-96 w-full max-w-2xl" />;
  if (q.isError) {
    const message = q.error instanceof ApiError && q.error.status === 410 ? q.error.message : "Invitation introuvable.";
    return <div className="mx-auto max-w-lg py-10"><ErrorState message={message} /></div>;
  }
  const inv = q.data;
  const choisi = REPONSES.find((r) => r.v === choix);
  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <CarteInvitation inv={inv} prenom={inv.invite?.prenom} />
      {inv.peut_repondre ? (
        <Card className="space-y-3 p-5">
          <h2 className="text-lg font-semibold">{inv.statut === "en_attente" ? "Votre réponse" : "Modifier votre réponse"}</h2>
          <div className="flex flex-wrap gap-2">
            {REPONSES.map((r) => (
              <button key={r.v} type="button" aria-pressed={choix === r.v} onClick={() => setChoix(r.v)}
                className={cn("inline-flex items-center gap-2 rounded-full px-5 py-2.5 font-semibold transition", r.classe, inv.statut === r.v && "ring-2 ring-primary ring-offset-2", choix && choix !== r.v && "opacity-60")}>
                <r.icone className="size-4" /> {r.l}
              </button>
            ))}
          </div>
          {choisi && choisi.v !== inv.statut && (
            <div className="rounded-xl bg-accent p-4">
              <p className="text-sm">Confirmez-vous votre réponse : <strong>{choisi.l}</strong> ?</p>
              <div className="mt-2 flex gap-2">
                <Button onClick={() => repondre.mutate(choisi.v)} disabled={repondre.isPending}>Confirmer ma réponse</Button>
                <Button variant="ghost" onClick={() => setChoix(null)}>Annuler</Button>
              </div>
            </div>
          )}
          {repondre.isError && <p role="alert" className="text-sm text-danger">{(repondre.error as Error).message}</p>}
          {repondre.isSuccess && <p role="status" className="text-sm text-success">Réponse enregistrée. Vous pourrez la modifier jusqu'au début de l'événement.</p>}
        </Card>
      ) : (
        <Card className="p-5 text-sm text-muted">{inv.termine ? "L'événement est terminé : merci pour votre intérêt." : "Cette invitation ne peut plus recevoir de réponse."}</Card>
      )}
      {inv.statut === "acceptee" && inv.pass_disponible && (
        <Card className="space-y-1 p-5 text-sm">
          <h2 className="text-lg font-semibold">Le jour J</h2>
          <p className="text-muted">Présentez votre pass à l'accueil, ou scannez le QR code affiché sur place avec l'appareil photo de ce téléphone : votre présence est confirmée sans application. Accepter n'enregistre pas votre présence.</p>
        </Card>
      )}
      <ActionsPratiques inv={inv} ics={`/api/v2${base}/calendrier.ics`} pass={inv.statut === "acceptee" && inv.pass_disponible ? `/api/v2${base}/pass.pdf` : undefined} />
      {inv.termine && inv.lien_medias && <Button asChild><a href={inv.lien_medias} target="_blank" rel="noopener noreferrer">Voir les médias de l'événement</a></Button>}
      <Card className="flex items-start gap-3 bg-surface-muted p-4 text-sm">
        <Smartphone className="mt-0.5 size-5 shrink-0 text-primary" />
        <p className="text-muted"><strong className="text-foreground">Alliance Connect</strong>, l'application de l'ABMCI, est facultative : vous pouvez tout faire depuis cette page. <a href="/telecharger/" className="font-semibold text-primary hover:underline">Télécharger l'application</a></p>
      </Card>
      <div className="text-xs text-subtle">
        {desinscrit ? <p role="status">{desinscrit}</p> : desinscription || inv.invite ? (
          <details open={desinscription} onToggle={(e) => setDesinscription((e.target as HTMLDetailsElement).open)}>
            <summary className="cursor-pointer"><BellOff className="mr-1 inline size-3.5" /> Gérer les e-mails</summary>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => sedesinscrire.mutate("evenement")}>Plus de rappels pour cet événement</Button>
              <Button size="sm" variant="outline" onClick={() => sedesinscrire.mutate("tout")}>Ne plus recevoir d'e-mails</Button>
            </div>
          </details>
        ) : null}
        {inv.expire_le && <p className="mt-2">Lien personnel valable jusqu'au {new Date(inv.expire_le).toLocaleDateString("fr-FR")} : ne le transférez pas.</p>}
      </div>
    </div>
  );
}
