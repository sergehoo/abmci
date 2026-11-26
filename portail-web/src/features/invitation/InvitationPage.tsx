import { HeartHandshake } from "lucide-react";
import { Link, useParams } from "react-router";
import { LiensApplication } from "@/app/Layout";
import { Etat } from "@/components/Etat";
import { EvenementCarte } from "@/components/EvenementCarte";
import { usePublic, useTitre } from "@/lib/queries";
import type { InvitationPublique } from "@/lib/types";

export default function InvitationPage() {
  const { jeton = "" } = useParams();
  const requete = usePublic<InvitationPublique>(["invitation", jeton], `/invitations/${encodeURIComponent(jeton)}/`);
  const inv = requete.data;
  useTitre(inv ? `${inv.prenom} vous invite` : undefined);
  return (
    <Etat requete={requete}>
      {(i) => (
        <div className="mx-auto max-w-2xl space-y-6 text-center">
          <HeartHandshake className="mx-auto size-10 text-primary" aria-hidden />
          <h1 className="text-3xl font-bold text-foreground">
            {i.prenom} vous invite{i.evenement ? "" : " à rejoindre la communauté ABMCI"}
          </h1>
          {i.message && <blockquote className="text-lg italic text-muted">« {i.message} »</blockquote>}
          {i.evenement && (
            <div className="text-left">
              <EvenementCarte e={i.evenement} />
            </div>
          )}
          {i.eglise && (
            <p className="text-muted">
              Assemblée de {i.prenom} :{" "}
              <Link to={`/assemblees/${i.eglise.id}`} className="font-medium text-primary hover:underline">
                {i.eglise.nom}
              </Link>
            </p>
          )}
          <div className="flex flex-wrap justify-center gap-3">
            <Link to="/assemblees" className="rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-fg">
              Trouver une assemblée
            </Link>
            <Link to="/evenements" className="rounded-lg border border-border px-4 py-2.5 text-sm font-semibold text-foreground">
              Tous les événements
            </Link>
          </div>
          <div className="flex justify-center">
            <LiensApplication titre="Rejoindre Alliance Connect" />
          </div>
        </div>
      )}
    </Etat>
  );
}
