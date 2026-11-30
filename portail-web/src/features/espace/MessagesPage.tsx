import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileText, Paperclip, Search, Send, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Avatar } from "@/components/Avatar";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Input, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { api, apiForm, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import type { ContactMessagerie, Conversation, Message, PageMessages } from "@/lib/types";
import { cn, formatHeure, ilYa } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";
import { CarteContenuPartage } from "@/features/partage/CarteContenu";
import { useMessagerieTempsReel } from "./tempsReel";

const BASE = "/portail/messagerie";
const ACCEPT = "image/jpeg,image/png,image/webp,application/pdf,audio/mp4,audio/aac,audio/mpeg,audio/ogg,.m4a,.opus,.wav";

function NouvelleConversation() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const contacts = useQuery({
    queryKey: ["contacts", q],
    queryFn: () => api<ContactMessagerie[]>(`${BASE}/contacts/?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length >= 2,
  });
  const ouvrir = useMutation({
    mutationFn: async (user: number) => {
      await ensureCsrf();
      return api<Conversation>(`${BASE}/conversations/`, { method: "POST", body: { type: "privee", user } });
    },
    onSuccess: (c) => {
      qc.invalidateQueries({ queryKey: ["conversations"] });
      setQ("");
      navigate(`/espace/messages/${c.id}`);
    },
  });
  return (
    <div className="space-y-2">
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle" aria-hidden />
        <Input aria-label="Écrire à…" placeholder="Écrire à… (nom)" className="pl-9" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {q.trim().length >= 2 && (
        <ul className="max-h-60 overflow-y-auto rounded-lg border border-border bg-surface" aria-label="Personnes joignables">
          {contacts.data?.length ? (
            contacts.data.map((c) => (
              <li key={c.id}>
                <button type="button" onClick={() => ouvrir.mutate(c.id)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-surface-muted">
                  <Avatar nom={c.nom} photo={c.photo} className="size-8 text-xs" />
                  <span>
                    <span className="block font-medium text-foreground">{c.nom}</span>
                    {c.eglise && <span className="block text-xs text-subtle">{c.eglise}</span>}
                  </span>
                </button>
              </li>
            ))
          ) : (
            <li className="px-3 py-2 text-sm text-muted">{contacts.isFetching ? "Recherche…" : "Personne trouvée dans votre assemblée ou vos groupes."}</li>
          )}
        </ul>
      )}
    </div>
  );
}

function ListeConversations({ actif, rafraichir }: { actif: number | null; rafraichir: number | false }) {
  const liste = useQuery({ queryKey: ["conversations"], queryFn: () => api<Conversation[]>(`${BASE}/conversations/`), refetchInterval: rafraichir });
  return (
    <Etat requete={liste} lignes={3}>
      {(convs) =>
        convs.length ? (
          <ul className="divide-y divide-border" aria-label="Conversations">
            {convs.map((c) => (
              <li key={c.id}>
                <Link
                  to={`/espace/messages/${c.id}`}
                  aria-current={actif === c.id ? "page" : undefined}
                  className={cn("flex items-center gap-3 px-3 py-3 hover:bg-surface-muted", actif === c.id && "bg-accent")}
                >
                  <Avatar nom={c.titre} photo={c.photo} />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="truncate font-medium text-foreground">{c.titre}</span>
                      {c.dernier_message && <span className="shrink-0 text-xs text-subtle">{ilYa(c.dernier_message.created_at)}</span>}
                    </span>
                    <span className="block truncate text-sm text-muted">{c.dernier_message?.texte ?? "Nouvelle conversation"}</span>
                  </span>
                  {c.non_lus > 0 && (
                    <span className="grid min-w-5 place-items-center rounded-full bg-primary px-1.5 text-xs font-semibold text-primary-fg" aria-label={`${c.non_lus} non lus`}>
                      {c.non_lus}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="Aucune conversation">Recherchez une personne de votre assemblée pour lui écrire.</EmptyState>
        )
      }
    </Etat>
  );
}

function Bulle({ m, moi, lu, onSupprimer }: { m: Message; moi: boolean; lu: boolean; onSupprimer: () => void }) {
  return (
    <li className={cn("group flex", moi ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[80%] space-y-1 rounded-2xl px-3 py-2 text-sm", moi ? "bg-primary text-primary-fg" : "bg-surface-muted text-foreground")}>
        {!moi && m.auteur && <p className="text-xs font-semibold opacity-80">{m.auteur.nom}</p>}
        {m.supprime ? (
          <p className="italic opacity-70">Message supprimé</p>
        ) : (
          <>
            {m.type === "image" && m.fichier && (
              <a href={m.fichier} target="_blank" rel="noopener noreferrer">
                <img src={m.fichier} alt={m.nom_fichier || "Photo"} className="max-h-64 rounded-lg" />
              </a>
            )}
            {m.type === "audio" && m.fichier && <audio controls preload="none" src={m.fichier} aria-label="Message vocal" />}
            {m.type === "fichier" && m.fichier && (
              <a href={m.fichier} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 underline">
                <FileText className="size-4" aria-hidden /> {m.nom_fichier || "Document"}
              </a>
            )}
            {m.texte && !(m.contenu?.type === "verset") && <p className="whitespace-pre-line break-words">{m.texte}</p>}
            {m.contenu && (
              <div className="min-w-64 text-left">
                <CarteContenuPartage carte={m.contenu} commentaire={m.contenu.type === "verset" ? m.texte : undefined} />
              </div>
            )}
          </>
        )}
        <p className="flex items-center justify-end gap-2 text-[11px] opacity-70">
          {formatHeure(m.created_at)}
          {moi && lu && <span>· Lu</span>}
          {moi && !m.supprime && (
            <button type="button" aria-label="Supprimer pour tous" onClick={onSupprimer} className="opacity-0 group-hover:opacity-100 focus:opacity-100">
              <Trash2 className="size-3.5" />
            </button>
          )}
        </p>
      </div>
    </li>
  );
}

function Fil({ id, rafraichir }: { id: number; rafraichir: number | false }) {
  const qc = useQueryClient();
  const moi = useMembre().data?.id;
  const conv = useQuery({ queryKey: ["conversations"], queryFn: () => api<Conversation[]>(`${BASE}/conversations/`), select: (cs) => cs.find((c) => c.id === id) });
  const pages = useInfiniteQuery({
    queryKey: ["messages", id],
    queryFn: ({ pageParam }) => api<PageMessages>(`${BASE}/conversations/${id}/messages/${pageParam ? `?avant=${pageParam}` : ""}`),
    initialPageParam: 0,
    getNextPageParam: (d) => (d.plus_anciens && d.messages.length ? d.messages[0].id : undefined),
    refetchInterval: rafraichir,
  });
  const [texte, setTexte] = useState("");
  const [fichier, setFichier] = useState<File | null>(null);
  const bas = useRef<HTMLDivElement>(null);
  const messages = [...(pages.data?.pages ?? [])].reverse().flatMap((p) => p.messages);
  const dernier = messages.at(-1);
  const lectures = pages.data?.pages[0]?.lectures ?? [];

  const envoyer = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      const f = new FormData();
      f.append("texte", texte);
      if (fichier) f.append("fichier", fichier);
      return apiForm<Message>(`${BASE}/conversations/${id}/messages/`, f);
    },
    onSuccess: () => {
      setTexte("");
      setFichier(null);
      qc.invalidateQueries({ queryKey: ["messages", id] });
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
  const supprimer = useMutation({
    mutationFn: async (mid: number) => {
      await ensureCsrf();
      return api(`${BASE}/messages/${mid}/`, { method: "DELETE" });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["messages", id] }),
  });

  // Accusé de lecture du dernier message reçu (une fois par nouveau message)
  const dernierId = dernier?.id;
  const dernierAuteur = dernier?.auteur?.id;
  useEffect(() => {
    if (!dernierId || dernierAuteur === moi) return;
    ensureCsrf()
      .then(() => api(`${BASE}/conversations/${id}/lu/`, { method: "POST", body: { message: dernierId } }))
      .then(() => qc.invalidateQueries({ queryKey: ["conversations"] }))
      .catch(() => undefined);
  }, [dernierId, dernierAuteur, id, moi, qc]);
  useEffect(() => {
    if (typeof bas.current?.scrollIntoView === "function") bas.current.scrollIntoView({ block: "end" });
  }, [dernierId]);

  if (pages.isPending) return <Skeleton className="h-80 w-full" />;
  if (pages.isError) return <ErrorState message={(pages.error as Error).message} onRetry={() => pages.refetch()} />;
  const c = conv.data;
  const prive = c?.type === "privee";
  const luParAutre = (mid: number) => prive && lectures.some((l) => (l.dernier_lu ?? 0) >= mid);
  const monDernier = [...messages].reverse().find((m) => m.auteur?.id === moi)?.id;

  return (
    <section className="flex h-[70vh] flex-col" aria-label={c ? `Conversation avec ${c.titre}` : "Conversation"}>
      <header className="flex items-center gap-3 border-b border-border px-4 py-3">
        <Link to="/espace/messages" className="md:hidden" aria-label="Retour aux conversations">
          <ArrowLeft className="size-5" />
        </Link>
        {c && <Avatar nom={c.titre} photo={c.photo} className="size-9" />}
        <div className="min-w-0">
          <h2 className="truncate font-semibold text-foreground">{c?.titre ?? "Conversation"}</h2>
          {c?.type === "groupe" && <p className="truncate text-xs text-subtle">{c.participants.map((p) => p.nom).join(", ")}</p>}
        </div>
      </header>
      <div className="flex-1 overflow-y-auto px-4 py-3">
        {pages.hasNextPage && (
          <div className="mb-3 text-center">
            <Button variant="ghost" size="sm" onClick={() => pages.fetchNextPage()} disabled={pages.isFetchingNextPage}>
              Messages plus anciens
            </Button>
          </div>
        )}
        <ul className="space-y-2">
          {messages.map((m) => (
            <Bulle key={m.id} m={m} moi={m.auteur?.id === moi} lu={m.id === monDernier && luParAutre(m.id)} onSupprimer={() => supprimer.mutate(m.id)} />
          ))}
        </ul>
        <div ref={bas} />
      </div>
      {c?.bloque ? (
        <p className="border-t border-border px-4 py-3 text-center text-sm text-muted">Cette conversation est bloquée.</p>
      ) : (
        <form
          className="space-y-2 border-t border-border p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (texte.trim() || fichier) envoyer.mutate();
          }}
        >
          {fichier && (
            <p className="flex items-center gap-2 text-xs text-muted">
              <Paperclip className="size-3.5" aria-hidden /> {fichier.name}
              <button type="button" aria-label="Retirer la pièce jointe" onClick={() => setFichier(null)}>
                <X className="size-3.5" />
              </button>
            </p>
          )}
          <div className="flex items-end gap-2">
            <label className="cursor-pointer rounded-lg p-2 text-muted hover:bg-surface-muted" aria-label="Joindre une photo, un vocal ou un PDF">
              <Paperclip className="size-5" aria-hidden />
              <input type="file" accept={ACCEPT} className="sr-only" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} />
            </label>
            <textarea
              aria-label="Votre message"
              rows={1}
              maxLength={4000}
              value={texte}
              onChange={(e) => setTexte(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  if (texte.trim() || fichier) envoyer.mutate();
                }
              }}
              placeholder="Écrire un message…"
              className="max-h-32 flex-1 resize-none rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
            />
            <Button type="submit" size="icon" aria-label="Envoyer" disabled={envoyer.isPending || (!texte.trim() && !fichier)}>
              <Send />
            </Button>
          </div>
          {envoyer.isError && (
            <p role="alert" className="text-sm text-danger">
              {(envoyer.error as Error).message}
            </p>
          )}
        </form>
      )}
    </section>
  );
}

export default function MessagesPage() {
  useTitre("Messages");
  const ouvert = useEspaceOuvert("messagerie");
  const { id } = useParams();
  const actif = id && /^\d+$/.test(id) ? Number(id) : null;
  const connecte = useMessagerieTempsReel(ouvert);
  const rafraichir = connecte ? false : 10_000;
  if (!ouvert) return <EspaceFerme titre="La messagerie n'est pas encore ouverte">Elle sera disponible ici dès son ouverture pour votre assemblée.</EspaceFerme>;
  return (
    <div className="grid overflow-hidden rounded-(--radius-card) border border-border bg-surface md:grid-cols-[20rem_1fr]">
      <aside className={cn("space-y-3 border-border p-3 md:border-r", actif && "hidden md:block")}>
        <NouvelleConversation />
        <ListeConversations actif={actif} rafraichir={rafraichir} />
      </aside>
      <div className={cn(!actif && "hidden md:block")}>
        {actif ? (
          <Fil id={actif} rafraichir={rafraichir} key={actif} />
        ) : (
          <EmptyState title="Choisissez une conversation">Vos messages sont privés : seuls les participants les lisent.</EmptyState>
        )}
      </div>
    </div>
  );
}
