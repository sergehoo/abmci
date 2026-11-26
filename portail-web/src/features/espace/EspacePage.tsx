import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, LogOut, MessageCircle, Share2, UserPlus, XCircle } from "lucide-react";
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { Navigate } from "react-router";
import { LiensApplication } from "@/app/Layout";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, CardHeader, CardTitle, Skeleton } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { lienWhatsApp, partager } from "@/lib/partage";
import { useMembre, useTitre } from "@/lib/queries";
import type { Carte, MonInvitation } from "@/lib/types";
import { formatDate } from "@/lib/utils";

function QrCarte({ contenu }: { contenu: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let actif = true;
    QRCode.toString(contenu, { type: "svg", margin: 1, errorCorrectionLevel: "M" }).then((svg) => {
      if (actif) setSrc(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`);
    });
    return () => {
      actif = false;
    };
  }, [contenu]);
  return src ? <img src={src} alt="QR code de la carte Alliance ID" className="size-44 rounded-lg bg-white p-2" /> : <Skeleton className="size-44" />;
}

function CarteAlliance() {
  const carte = useQuery({ queryKey: ["carte"], queryFn: ({ signal }) => api<Carte>("/portail/carte/", { signal }), staleTime: 0 });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Ma carte Alliance ID</CardTitle>
      </CardHeader>
      <div className="px-5 pb-5">
        <Etat requete={carte} lignes={2}>
          {(c) => (
            <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-start">
              <QrCarte contenu={c.qr} />
              <dl className="space-y-2 text-sm">
                <div>
                  <dt className="text-muted">Numéro</dt>
                  <dd className="font-mono text-base font-semibold text-foreground">{c.numero}</dd>
                </div>
                <div>
                  <dt className="text-muted">Titulaire</dt>
                  <dd className="font-medium text-foreground">{c.nom}</dd>
                </div>
                {c.eglise && (
                  <div>
                    <dt className="text-muted">Assemblée</dt>
                    <dd className="text-foreground">{c.eglise.name}</dd>
                  </div>
                )}
                <div className="flex flex-wrap gap-2 pt-1">
                  <Badge>{c.statut === "active" ? "Carte active" : c.statut}</Badge>
                  {c.statut_membre && <Badge>{c.statut_membre}</Badge>}
                </div>
                <p className="pt-1 text-xs text-muted">Présentez ce QR code à l'accueil de votre assemblée.</p>
              </dl>
            </div>
          )}
        </Etat>
      </div>
    </Card>
  );
}

function Invitations() {
  const notifier = useToast();
  const qc = useQueryClient();
  const liste = useQuery({ queryKey: ["invitations"], queryFn: ({ signal }) => api<MonInvitation[]>("/portail/invitations/", { signal }) });
  const [message, setMessage] = useState("");
  const creer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<MonInvitation>("/portail/invitations/", { method: "POST", body: { message } });
    },
    onSuccess: () => {
      setMessage("");
      qc.invalidateQueries({ queryKey: ["invitations"] });
      notifier("Lien d'invitation créé");
    },
    onError: (e) => notifier((e as Error).message),
  });
  const desactiver = useMutation({
    mutationFn: async (jeton: string) => {
      await ensureCsrf();
      return api(`/portail/invitations/${jeton}/`, { method: "DELETE" });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["invitations"] }),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Mes invitations</CardTitle>
      </CardHeader>
      <div className="space-y-4 px-5 pb-5">
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            creer.mutate();
          }}
        >
          <label htmlFor="message" className="text-sm text-muted">
            Invitez un proche à découvrir l'ABMCI (message facultatif, seul votre prénom sera affiché).
          </label>
          <textarea
            id="message"
            maxLength={280}
            rows={2}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
          />
          <Button type="submit" disabled={creer.isPending}>
            <UserPlus /> Créer un lien d'invitation
          </Button>
        </form>
        <Etat requete={liste} lignes={2}>
          {(invitations) =>
            invitations.length ? (
              <ul className="divide-y divide-border">
                {invitations.map((i) => (
                  <li key={i.jeton} className="flex flex-wrap items-center gap-3 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-foreground">{i.evenement ? i.evenement.titre : "Découvrir l'ABMCI"}</p>
                      <p className="flex items-center gap-1 text-xs text-muted">
                        <Eye className="size-3.5" aria-hidden /> {i.vues} ouverture{i.vues > 1 ? "s" : ""} · créé le {formatDate(i.created_at)}
                        {!i.active && " · désactivé"}
                      </p>
                    </div>
                    {i.active && (
                      <div className="flex gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="Partager le lien"
                          onClick={async () => {
                            if ((await partager({ titre: "Invitation ABMCI", url: i.url })) === "copie") notifier("Lien copié");
                          }}
                        >
                          <Share2 />
                        </Button>
                        <Button variant="ghost" size="icon" aria-label="Envoyer par WhatsApp" asChild>
                          <a href={lienWhatsApp("Je vous invite à découvrir l'ABMCI :", i.url)} target="_blank" rel="noopener noreferrer">
                            <MessageCircle />
                          </a>
                        </Button>
                        <Button variant="ghost" size="icon" aria-label="Désactiver le lien" onClick={() => desactiver.mutate(i.jeton)}>
                          <XCircle />
                        </Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="Aucune invitation pour l'instant">Partagez un événement ou créez un lien ci-dessus.</EmptyState>
            )
          }
        </Etat>
      </div>
    </Card>
  );
}

export default function EspacePage() {
  useTitre("Mon espace");
  const membre = useMembre();
  const qc = useQueryClient();
  const deconnexion = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api("/portail/auth/deconnexion/", { method: "POST" });
    },
    onSuccess: () => {
      qc.setQueryData(["membre"], null);
      qc.removeQueries({ queryKey: ["carte"] });
      qc.removeQueries({ queryKey: ["invitations"] });
    },
  });

  if (membre.isPending) return <Skeleton className="h-64 w-full" />;
  if (!membre.data) return <Navigate to="/connexion?suite=%2Fespace" replace />;
  const m = membre.data;
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Bonjour {m.prenom || m.email}</h1>
          {m.eglise && <p className="text-muted">{m.eglise.nom}</p>}
        </div>
        <Button variant="outline" onClick={() => deconnexion.mutate()} disabled={deconnexion.isPending}>
          <LogOut /> Se déconnecter
        </Button>
      </header>
      <div className="grid gap-6 lg:grid-cols-2">
        <CarteAlliance />
        <Invitations />
      </div>
      <Card className="p-5">
        <LiensApplication titre="Prières, dons, communauté et messagerie : dans l'application Alliance Connect" />
      </Card>
    </div>
  );
}
