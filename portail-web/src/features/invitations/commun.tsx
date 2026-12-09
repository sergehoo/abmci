import { CalendarPlus, Check, CircleHelp, Download, MapPin, Navigation, Share2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

export type Invitation = {
  id: number; statut: "en_attente" | "acceptee" | "peut_etre" | "declinee" | "annulee"; statut_libelle: string; peut_repondre: boolean;
  envoyee_le: string | null; repondu_le: string | null; titre: string; message: string; versets: { reference: string; texte: string }[];
  organisateur: string; acces: string; partage_autorise: boolean; inscrit: boolean; present: boolean; termine: boolean;
  evenement: { id: number; code: string; titre: string; date_debut: string; date_fin: string; lieu: string; assemblee: string | null; type: string | null; image: string | null; date: string; heure: string; public: boolean };
  itineraire: string; calendrier_google: string; lien_medias: string; partage: { texte: string; lien: string } | null;
  invite?: { prenom: string; nom: string; desinscrit: boolean } | null; rappels_actifs?: boolean; expire_le?: string; pass_disponible?: boolean; membre?: boolean;
};

export const REPONSES = [
  { v: "acceptee", l: "Je viens", icone: Check, classe: "bg-emerald-600 text-white hover:bg-emerald-700" },
  { v: "peut_etre", l: "Peut-être", icone: CircleHelp, classe: "bg-amber-500 text-white hover:bg-amber-600" },
  { v: "declinee", l: "Je ne peux pas", icone: X, classe: "bg-surface-muted text-foreground hover:bg-border" },
] as const;
export const STATUTS: Record<string, string> = { en_attente: "En attente de votre réponse", acceptee: "Vous avez accepté", peut_etre: "Vous avez répondu « peut-être »", declinee: "Vous avez décliné", annulee: "Invitation annulée" };

/** Carte de l'invitation : visuel, message, verset, informations pratiques. */
export function CarteInvitation({ inv, prenom }: { inv: Invitation; prenom?: string }) {
  const ev = inv.evenement;
  return (
    <article className="overflow-hidden rounded-3xl border border-border bg-surface shadow-sm">
      {ev.image && <img src={ev.image} alt={`Visuel — ${ev.titre}`} className="aspect-[1420/560] w-full object-cover" />}
      <div className="space-y-4 p-6">
        <div>
          <p className="text-xs font-bold tracking-widest text-primary uppercase">Invitation · {inv.organisateur}</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight">{ev.titre}</h1>
          <Badge className={cn("mt-2", inv.statut === "acceptee" ? "bg-emerald-100 text-emerald-900" : inv.statut === "declinee" || inv.statut === "annulee" ? "bg-red-50 text-red-800" : inv.statut === "peut_etre" ? "bg-amber-100 text-amber-900" : "")}>{STATUTS[inv.statut]}</Badge>
        </div>
        {prenom && !inv.message.slice(0, 80).includes(prenom) && <p className="font-medium">Bonjour {prenom},</p>}
        {inv.message && <p className="whitespace-pre-line leading-relaxed text-muted">{inv.message}</p>}
        {inv.versets.map((v) => (
          <blockquote key={v.reference} className="rounded-xl border-l-4 border-primary bg-accent px-4 py-3">
            <p className="font-serif text-lg italic">« {v.texte} »</p>
            <footer className="mt-1 text-sm font-semibold text-primary">{v.reference}</footer>
          </blockquote>
        ))}
        <dl className="grid gap-3 rounded-2xl border border-border p-4 text-sm sm:grid-cols-2">
          <div><dt className="text-xs font-semibold tracking-wide text-primary uppercase">Date</dt><dd className="capitalize">{ev.date}</dd></div>
          <div><dt className="text-xs font-semibold tracking-wide text-primary uppercase">Heure</dt><dd>{ev.heure}</dd></div>
          <div className="sm:col-span-2"><dt className="text-xs font-semibold tracking-wide text-primary uppercase">Lieu</dt><dd className="flex items-center gap-1"><MapPin className="size-4" /> {ev.lieu}{ev.assemblee ? ` · ${ev.assemblee}` : ""}</dd></div>
        </dl>
      </div>
    </article>
  );
}

export function ActionsPratiques({ inv, ics, pass }: { inv: Invitation; ics: string; pass?: string }) {
  const partager = async () => {
    if (!inv.partage) return;
    const donnees = { title: inv.evenement.titre, text: inv.partage.texte, url: inv.partage.lien };
    if (navigator.share) await navigator.share(donnees).catch(() => undefined);
    else await navigator.clipboard?.writeText(`${donnees.text} ${donnees.url}`).catch(() => undefined);
  };
  return (
    <div className="flex flex-wrap gap-2">
      <Button variant="outline" asChild><a href={ics} download><CalendarPlus /> Agenda (.ics)</a></Button>
      <Button variant="outline" asChild><a href={inv.calendrier_google} target="_blank" rel="noopener noreferrer"><CalendarPlus /> Google Agenda</a></Button>
      <Button variant="outline" asChild><a href={inv.itineraire} target="_blank" rel="noopener noreferrer"><Navigation /> Itinéraire</a></Button>
      {pass && <Button asChild><a href={pass} target="_blank" rel="noopener noreferrer"><Download /> Mon pass d'entrée (PDF)</a></Button>}
      {inv.partage && <Button variant="ghost" onClick={partager}><Share2 /> Partager</Button>}
    </div>
  );
}
