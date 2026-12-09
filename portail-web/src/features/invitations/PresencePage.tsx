import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Mail, Smartphone, Ticket, UserRound } from "lucide-react";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Card, Input, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";

type Info = {
  evenement: { code: string; titre: string; lieu: string; date: string; heure: string; assemblee: string | null; image: string | null };
  pointage: "a_venir" | "ouvert" | "ferme"; ouverture: string; fermeture: string; qr_dynamique: boolean; sans_invitation: boolean; application: string;
};
type Resultat = { type: "membre" | "externe"; nom: string; deja: boolean; pointe_le: string; evenement: string };

/** QR de l'événement lu par l'appareil photo (`/q/<code>` → `/portail/presence/<code>`) : présence sans application. */
export default function PresencePage() {
  const { code = "" } = useParams();
  const [params] = useSearchParams();
  const d = params.get("d");
  const qr = d ? `${window.location.origin}/q/${code}?d=${d}` : undefined;  // QR dynamique : preuve de présence sur place
  const membre = useMembre();
  const info = useQuery({ queryKey: ["presence-web", code], queryFn: () => api<Info>(`/presence-web/${encodeURIComponent(code)}/`), retry: false });
  useTitre(info.data ? `Présence · ${info.data.evenement.titre}` : "Confirmer ma présence");
  const jeton = (() => { try { return localStorage.getItem(`abmci.invitation.${code}`); } catch { return null; } })();
  const [email, setEmail] = useState("");
  const [codeOtp, setCodeOtp] = useState("");
  const [identite, setIdentite] = useState({ prenom: "", nom: "" });
  const [codeEnvoye, setCodeEnvoye] = useState(false);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const erreur = (e: unknown) => (e instanceof ApiError ? e.message : (e as Error).message);
  const confirmer = useMutation({
    mutationFn: (corps: Record<string, unknown>) => api<Resultat>(`/presence-web/${encodeURIComponent(code)}/confirmer/`, { method: "POST", body: { ...corps, qr } }),
    onSuccess: setResultat,
  });
  const commeMembre = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api<Resultat>(`/presence-web/${encodeURIComponent(code)}/membre/`, { method: "POST", body: { qr } }); },
    onSuccess: setResultat,
  });
  const demanderCode = useMutation({
    mutationFn: () => api(`/presence-web/${encodeURIComponent(code)}/code/`, { method: "POST", body: { email } }),
    onSuccess: () => setCodeEnvoye(true),
  });

  if (info.isPending) return <Skeleton className="mx-auto h-80 w-full max-w-lg" />;
  if (info.isError) return <div className="mx-auto max-w-lg py-10"><ErrorState message="QR code inconnu : scannez le QR code affiché sur place." /></div>;
  const i = info.data;
  if (resultat) {
    return (
      <Card className="mx-auto max-w-lg space-y-3 p-8 text-center">
        <CheckCircle2 className="mx-auto size-14 text-success" />
        <h1 className="text-2xl font-bold">{resultat.deja ? "Présence déjà enregistrée" : "Présence confirmée"}</h1>
        <p className="text-muted">{resultat.nom} · {i.evenement.titre}</p>
        <p className="text-sm text-subtle">{resultat.deja ? `Enregistrée à ${new Date(resultat.pointe_le).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}.` : "Bienvenue ! Les rappels de présence s'arrêtent."}</p>
        {i.application && <p className="text-sm"><Smartphone className="mr-1 inline size-4" />La prochaine fois, pointez en un geste avec <a className="font-semibold text-primary hover:underline" href={i.application}>Alliance Connect</a> (facultatif).</p>}
      </Card>
    );
  }
  const ferme = i.pointage !== "ouvert";
  return (
    <div className="mx-auto max-w-lg space-y-4">
      <Card className="overflow-hidden">
        {i.evenement.image && <img src={i.evenement.image} alt="" className="aspect-[1420/560] w-full object-cover" />}
        <div className="p-5">
          <p className="text-xs font-bold tracking-widest text-primary uppercase">Confirmer ma présence</p>
          <h1 className="mt-1 text-2xl font-bold">{i.evenement.titre}</h1>
          <p className="text-sm text-muted capitalize">{i.evenement.date} · {i.evenement.heure} · {i.evenement.lieu}</p>
        </div>
      </Card>
      {ferme ? (
        <Card className="p-5 text-sm">{i.pointage === "a_venir" ? `Le pointage ouvre à ${new Date(i.ouverture).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}.` : "Le pointage de cet événement est fermé."}</Card>
      ) : (
        <>
          {i.qr_dynamique && !d && <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Scannez le QR code affiché à l'écran sur place (il change toutes les 30 secondes).</p>}
          {jeton && (
            <Card className="space-y-2 p-5">
              <h2 className="flex items-center gap-2 font-semibold"><Ticket className="size-4" /> Avec mon invitation</h2>
              <p className="text-sm text-muted">Votre invitation a été ouverte sur ce téléphone.</p>
              <Button onClick={() => confirmer.mutate({ jeton })} disabled={confirmer.isPending}>Confirmer ma présence</Button>
            </Card>
          )}
          {membre.data && (
            <Card className="space-y-2 p-5">
              <h2 className="flex items-center gap-2 font-semibold"><UserRound className="size-4" /> Connecté(e) au portail</h2>
              <Button onClick={() => commeMembre.mutate()} disabled={commeMembre.isPending}>Confirmer ma présence ({membre.data.prenom ?? "mon compte"})</Button>
              {commeMembre.isError && <p role="alert" className="text-sm text-danger">{erreur(commeMembre.error)}</p>}
            </Card>
          )}
          <Card className="space-y-3 p-5">
            <h2 className="flex items-center gap-2 font-semibold"><Mail className="size-4" /> Avec un code reçu par e-mail</h2>
            {!codeEnvoye ? (
              <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); demanderCode.mutate(); }}>
                <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Votre adresse e-mail" aria-label="Adresse e-mail" className="min-w-56 flex-1" />
                <Button type="submit" disabled={demanderCode.isPending}>Recevoir un code</Button>
                {!i.sans_invitation && <p className="w-full text-xs text-subtle">Événement sur invitation : utilisez l'adresse à laquelle vous avez été invité(e).</p>}
              </form>
            ) : (
              <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); confirmer.mutate({ email, code: codeOtp, ...identite }); }}>
                <p className="text-sm text-muted">Si cette adresse peut pointer pour cet événement, un code à 6 chiffres vient de lui être envoyé (valable 10 minutes).</p>
                <Input inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={codeOtp} onChange={(e) => setCodeOtp(e.target.value.replace(/\D/g, ""))} placeholder="Code à 6 chiffres" aria-label="Code reçu par e-mail" />
                {i.sans_invitation && <div className="grid grid-cols-2 gap-2"><Input value={identite.prenom} onChange={(e) => setIdentite({ ...identite, prenom: e.target.value })} placeholder="Prénom" aria-label="Prénom" /><Input value={identite.nom} onChange={(e) => setIdentite({ ...identite, nom: e.target.value })} placeholder="Nom" aria-label="Nom" /></div>}
                <div className="flex gap-2"><Button type="submit" disabled={confirmer.isPending || codeOtp.length !== 6}>Confirmer ma présence</Button><Button type="button" variant="ghost" onClick={() => { setCodeEnvoye(false); setCodeOtp(""); }}>Changer d'adresse</Button></div>
              </form>
            )}
            {demanderCode.isError && <p role="alert" className="text-sm text-danger">{erreur(demanderCode.error)}</p>}
          </Card>
          {confirmer.isError && <p role="alert" className="text-sm text-danger">{erreur(confirmer.error)}</p>}
        </>
      )}
      {i.application && <p className="text-center text-xs text-subtle">Vous avez l'application ? Scannez ce QR code avec le bouton « Scanner » d'Alliance Connect. <a className="text-primary hover:underline" href={i.application}>Télécharger (facultatif)</a></p>}
    </div>
  );
}
