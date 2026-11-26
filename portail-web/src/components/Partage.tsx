import { Link2, MessageCircle, Share2, UserPlus } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { lienWhatsApp, partager, urlAbsolue } from "@/lib/partage";
import { useMembre } from "@/lib/queries";
import type { MonInvitation } from "@/lib/types";

/** Partage d'une page publique + invitation personnelle (INN-27) pour les membres connectés. */
export function Partage({ titre, chemin, evenement }: { titre: string; chemin: string; evenement?: string }) {
  const notifier = useToast();
  const membre = useMembre();
  const url = urlAbsolue(`/portail${chemin}`);
  const [invitation, setInvitation] = useState<MonInvitation | null>(null);
  const creer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<MonInvitation>("/portail/invitations/", { method: "POST", body: { evenement: evenement ?? "" } });
    },
    onSuccess: async (inv) => {
      setInvitation(inv);
      const r = await partager({ titre, texte: `${membre.data?.prenom ?? ""} vous invite : ${titre}`, url: inv.url });
      if (r === "copie") notifier("Lien d'invitation copié");
    },
    onError: (e) => notifier((e as Error).message),
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={async () => {
            if ((await partager({ titre, url })) === "copie") notifier("Lien copié");
          }}
        >
          <Share2 /> Partager
        </Button>
        <Button variant="outline" asChild>
          <a href={lienWhatsApp(titre, url)} target="_blank" rel="noopener noreferrer">
            <MessageCircle /> WhatsApp
          </a>
        </Button>
        {membre.data ? (
          <Button onClick={() => creer.mutate()} disabled={creer.isPending}>
            <UserPlus /> Inviter un proche
          </Button>
        ) : (
          <Button variant="subtle" asChild>
            <Link to={`/connexion?suite=${encodeURIComponent(chemin)}`}>
              <UserPlus /> Inviter un proche
            </Link>
          </Button>
        )}
      </div>
      {invitation && (
        <p className="flex items-center gap-2 text-sm text-muted">
          <Link2 className="size-4 shrink-0" aria-hidden />
          <span className="truncate">Votre lien : {invitation.url}</span>
        </p>
      )}
    </div>
  );
}
