// Panneau de partage universel du portail : aperçu (carte du serveur), mot facultatif, destinations internes
// (fil — visibilité jamais élargie —, story, message, groupe, salon en direct) et externes (WhatsApp, Facebook,
// copie du lien, partage du navigateur). Le serveur fait autorité sur chaque destination ; compteur réel.
import { useQuery } from "@tanstack/react-query";
import { Check, Copy, Layers, Loader2, MessageCircle, MessagesSquare, Mic, Newspaper, Share2, Users, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Input, Skeleton } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { CarteContenuPartage } from "./CarteContenu";
import { chargerCarte, chargerDestinations, copierTexte, envoyer, texteExterne, type Reference } from "./partage";

type Contact = { id: number; nom: string; photo: string | null; eglise: string | null };

/** Logo « f » (les icônes de marque ne sont pas fournies par la bibliothèque d'icônes) */
function Facebook({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={className} fill="currentColor">
      <path d="M13.5 21v-7.5h2.5l.4-3h-2.9V8.6c0-.9.3-1.5 1.5-1.5h1.5V4.4c-.3 0-1.2-.1-2.2-.1-2.2 0-3.7 1.3-3.7 3.8v2.4H8v3h2.6V21h2.9z" />
    </svg>
  );
}
type Choix = null | "fil" | "message" | "groupe" | "salon";

export function PanneauPartage({ reference, commentaireInitial = "", externeAutorise = true, onFermer }: {
  reference: Reference;
  commentaireInitial?: string;
  externeAutorise?: boolean;
  onFermer: () => void;
}) {
  const notifier = useToast();
  const [mot, setMot] = useState(commentaireInitial);
  const [faits, setFaits] = useState<string[]>([]);
  const [enCours, setEnCours] = useState<string | null>(null);
  const [choix, setChoix] = useState<Choix>(null);
  const [partages, setPartages] = useState<number | null>(null);
  const [manuel, setManuel] = useState<string | null>(null); // copie automatique refusée : lien à copier à la main
  const fermer = useRef<HTMLButtonElement>(null);
  const carte = useQuery({ queryKey: ["partage", "carte", reference], queryFn: () => chargerCarte(reference), retry: false });
  const destinations = useQuery({ queryKey: ["partage", "destinations"], queryFn: chargerDestinations, retry: false });
  const d = destinations.data;
  const nombre = partages ?? carte.data?.partages ?? null;

  useEffect(() => {
    fermer.current?.focus();
    const touche = (e: KeyboardEvent) => e.key === "Escape" && onFermer();
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [onFermer]);

  const partager = async (cle: string, destination: Record<string, unknown>, succes: string) => {
    setEnCours(cle);
    setChoix(null);
    try {
      const r = await envoyer(reference, [destination], mot.trim());
      setPartages(r.partages);
      const res = r.resultats[0];
      if (res?.ok) setFaits((f) => [...f, cle]);
      notifier(res?.ok ? succes : (res?.detail ?? "Partage impossible."));
    } catch (e) {
      notifier((e as Error).message);
    } finally {
      setEnCours(null);
    }
  };

  const externe = async (canal: "whatsapp" | "facebook" | "copie" | "natif") => {
    try {
      const r = await envoyer(reference, [{ canal }]); // le serveur autorise (ex. groupe restreint) et compte
      setPartages(r.partages);
    } catch (e) {
      notifier((e as Error).message);
      return;
    }
    const c = carte.data?.carte;
    const lien = c?.lien ?? "";
    const texte = c ? texteExterne(c, mot.trim()) : mot;
    if (canal === "whatsapp") window.open(`https://wa.me/?text=${encodeURIComponent(`${texte}\n${lien}`)}`, "_blank", "noopener");
    if (canal === "facebook") window.open(`https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(lien)}`, "_blank", "noopener");
    const copier = async () => {
      if (await copierTexte(lien || texte)) {
        setManuel(null);
        notifier(lien ? "Lien copié" : "Texte copié");
      } else {
        setManuel(lien || texte);
        notifier("Copie automatique impossible : sélectionnez le lien affiché.");
      }
    };
    if (canal === "copie") await copier();
    if (canal === "natif") {
      if (typeof navigator.share === "function") await navigator.share({ title: c?.titre, text: texte, url: lien || undefined }).catch(() => undefined);
      else await copier();
    }
  };

  const Bouton = ({ cle, icone: Icone, libelle, onClick }: { cle: string; icone: (p: { className?: string }) => React.ReactNode; libelle: string; onClick: () => void }) => (
    <button type="button" onClick={onClick} disabled={enCours === cle}
      className="flex w-24 flex-col items-center gap-1.5 rounded-2xl p-2 text-xs font-semibold text-foreground hover:bg-surface-muted disabled:opacity-60"
      aria-label={faits.includes(cle) ? `${libelle}, déjà partagé` : libelle}>
      <span className="grid size-12 place-items-center rounded-full bg-primary/10 text-primary">
        {enCours === cle ? <Loader2 className="size-5 animate-spin" /> : faits.includes(cle) ? <Check className="size-5" /> : <Icone className="size-5" />}
      </span>
      <span aria-hidden className="text-center leading-tight">{libelle}</span>
    </button>
  );

  return (
    <div className="fixed inset-0 z-50 grid place-items-end bg-black/50 sm:place-items-center" onClick={onFermer}>
      <div role="dialog" aria-modal="true" aria-label="Partager" onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-t-3xl bg-surface p-5 shadow-2xl sm:rounded-3xl">
        <header className="flex items-center gap-2">
          <h2 className="flex-1 text-lg font-extrabold text-foreground">Partager</h2>
          {nombre !== null && <span className="text-sm text-subtle">{nombre === 1 ? "1 partage" : `${nombre} partages`}</span>}
          <Button ref={fermer} variant="ghost" size="icon" aria-label="Fermer" onClick={onFermer}><X /></Button>
        </header>
        {carte.isPending ? <Skeleton className="h-40 w-full" /> : carte.isError ? (
          <p role="alert" className="text-sm text-danger">{(carte.error as Error).message}</p>
        ) : (
          <CarteContenuPartage carte={carte.data.carte} commentaire={carte.data.carte.type === "verset" ? mot : undefined} />
        )}
        <label className="block">
          <span className="sr-only">Ajouter un mot</span>
          <textarea value={mot} onChange={(e) => setMot(e.target.value)} maxLength={2000} rows={2} placeholder="Ajouter un mot (facultatif)"
            className="w-full resize-y rounded-xl border border-border bg-surface px-3 py-2 text-sm text-foreground" />
        </label>

        <section aria-label="Dans Alliance Connect" className="space-y-2">
          <h3 className="text-sm font-bold text-foreground">Dans Alliance Connect</h3>
          {!d ? <Skeleton className="h-16 w-full" /> : (
            <div className="flex flex-wrap gap-1">
              {d.canaux.fil && <Bouton cle="fil" icone={Newspaper} libelle="Fil d’actualité" onClick={() => setChoix(choix === "fil" ? null : "fil")} />}
              {d.canaux.story && <Bouton cle="story" icone={Layers} libelle="Ma story" onClick={() => partager("story", { canal: "story" }, "Ajouté à votre story (24 h).")} />}
              {d.canaux.message && <Bouton cle="message" icone={MessagesSquare} libelle="Message" onClick={() => setChoix(choix === "message" ? null : "message")} />}
              {d.canaux.groupe && d.groupes.length > 0 && <Bouton cle="groupe" icone={Users} libelle="Groupe" onClick={() => setChoix(choix === "groupe" ? null : "groupe")} />}
              {d.canaux.salon && d.salons.length > 0 && <Bouton cle="salon" icone={Mic} libelle="Salon en direct" onClick={() => setChoix(choix === "salon" ? null : "salon")} />}
            </div>
          )}
          {choix === "fil" && (
            <div className="flex flex-wrap gap-2 rounded-2xl bg-surface-muted p-3">
              <Button size="sm" onClick={() => partager("fil", { canal: "fil", visibilite: "tous" }, "Publié dans le fil d’actualité.")}>Toute la communauté</Button>
              <Button size="sm" variant="outline" onClick={() => partager("fil", { canal: "fil", visibilite: "assemblee" }, "Publié pour votre assemblée.")}>Mon assemblée</Button>
              {carte.data?.public && <Button size="sm" variant="outline" onClick={() => partager("fil", { canal: "fil", visibilite: "public" }, "Publié (lien public).")}>Public</Button>}
            </div>
          )}
          {choix === "message" && d && <ChoixMembre conversations={d.conversations} onChoisir={(dest, nom) => partager("message", dest, `Envoyé à ${nom}.`)} />}
          {choix === "groupe" && d && (
            <ul className="divide-y divide-border rounded-2xl bg-surface-muted">
              {d.groupes.map((g) => <li key={g.id}><button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-surface"
                onClick={() => partager("groupe", { canal: "groupe", groupe: g.id }, `Partagé dans « ${g.nom} ».`)}>{g.nom}</button></li>)}
            </ul>
          )}
          {choix === "salon" && d && (
            <ul className="divide-y divide-border rounded-2xl bg-surface-muted">
              {d.salons.map((s) => <li key={s.id}><button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-surface"
                onClick={() => partager("salon", { canal: "salon", salon: s.id }, `Partagé dans « ${s.titre} ».`)}>{s.titre}</button></li>)}
            </ul>
          )}
        </section>

        <section aria-label="Hors de l’application" className="space-y-2">
          <h3 className="text-sm font-bold text-foreground">Hors de l’application</h3>
          {!externeAutorise ? (
            <p className="text-sm text-muted">Contenu réservé à un groupe : il ne peut pas être partagé hors de l’application.</p>
          ) : (
            <div className="flex flex-wrap gap-1">
              <Bouton cle="whatsapp" icone={MessageCircle} libelle="WhatsApp" onClick={() => externe("whatsapp")} />
              <Bouton cle="facebook" icone={Facebook} libelle="Facebook" onClick={() => externe("facebook")} />
              <Bouton cle="copie" icone={Copy} libelle="Copier le lien" onClick={() => externe("copie")} />
              <Bouton cle="natif" icone={Share2} libelle="Plus…" onClick={() => externe("natif")} />
            </div>
          )}
        </section>
        {manuel && (
          <label className="block space-y-1">
            <span className="text-xs text-muted">Copie automatique impossible : sélectionnez le lien et copiez-le.</span>
            <Input readOnly value={manuel} onFocus={(e) => e.currentTarget.select()} autoFocus aria-label="Lien à copier" />
          </label>
        )}
        <Button variant="outline" className="w-full" onClick={onFermer}>Terminer</Button>
      </div>
    </div>
  );
}

function ChoixMembre({ conversations, onChoisir }: { conversations: { id: number; type: string; titre: string; photo: string | null }[];
  onChoisir: (destination: Record<string, unknown>, nom: string) => void }) {
  const [q, setQ] = useState("");
  const contacts = useQuery({
    queryKey: ["partage", "contacts", q],
    queryFn: () => api<Contact[]>(`/portail/messagerie/contacts/?q=${encodeURIComponent(q.trim())}`),
    enabled: q.trim().length >= 2,
  });
  const liste = q.trim().length >= 2 ? contacts.data ?? [] : [];
  return (
    <div className="space-y-2 rounded-2xl bg-surface-muted p-3">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un membre" aria-label="Rechercher un membre" />
      <ul className="max-h-60 divide-y divide-border overflow-y-auto">
        {liste.map((c) => (
          <li key={`u${c.id}`}><button type="button" className="flex w-full items-center gap-2 px-1 py-2 text-left text-sm hover:bg-surface"
            onClick={() => onChoisir({ canal: "message", user: c.id }, c.nom)}>
            <Avatar nom={c.nom} photo={c.photo} className="size-8" /> <span className="flex-1">{c.nom}</span>
            {c.eglise && <span className="text-xs text-subtle">{c.eglise}</span>}
          </button></li>
        ))}
        {liste.length === 0 && conversations.map((c) => (
          <li key={`c${c.id}`}><button type="button" className="flex w-full items-center gap-2 px-1 py-2 text-left text-sm hover:bg-surface"
            onClick={() => onChoisir({ canal: "message", conversation: c.id }, c.titre)}>
            <Avatar nom={c.titre} photo={c.photo} className="size-8" /> <span className="flex-1">{c.titre}</span>
          </button></li>
        ))}
        {liste.length === 0 && conversations.length === 0 && <li className="py-2 text-sm text-muted">Tapez au moins deux lettres du nom d’un membre.</li>}
      </ul>
    </div>
  );
}
