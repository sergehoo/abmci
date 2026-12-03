import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, Flag, ImagePlus, Link2, MessageSquare, Paperclip, Send, Share2, Trash2, UserX, Users, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, apiForm, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { extraireUrls } from "@/lib/liens";
import type { CommentaireSocial, Groupe, LienApercu, Publication } from "@/lib/types";
import { cn, ilYa } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";
import { CarteContenuPartage } from "@/features/partage/CarteContenu";
import { PanneauPartage } from "@/features/partage/PanneauPartage";
import { ApercuLien, apercuLocal, autoplayActif, definirAutoplay, liensDe, MediasPublication, TexteLie } from "./fil/Apercus";

const BASE = "/portail/communaute";
const REACTIONS = [
  { type: "amen", label: "Amen", emoji: "🙏" },
  { type: "coeur", label: "J'aime", emoji: "❤️" },
  { type: "priere", label: "Je prie", emoji: "🕊️" },
  { type: "clap", label: "Acclamer", emoji: "👏" }, // type technique CLAP (mêmes quatre réactions que l'application)
] as const;
const MOTIFS = [
  ["spam", "Spam ou publicité"],
  ["inapproprie", "Contenu inapproprié"],
  ["harcelement", "Harcèlement"],
  ["fausse_info", "Fausse information"],
  ["donnees", "Données personnelles exposées"],
  ["autre", "Autre"],
] as const;
const MAX_PHOTOS = 4;
const MEDIAS = ".mp4,.mov,.m4v,.webm,.mp3,.m4a,.aac,.ogg,.wav,.pdf";

type PageFil = { count?: number; next: string | null; results: Publication[] };

/** Chemin d'API relatif (sans /api/v2) d'une URL « next » : curseur ou numéro de page selon le serveur */
export function cheminSuivant(next: string | null): string | undefined {
  if (!next) return undefined;
  try {
    const u = new URL(next, window.location.origin);
    const i = u.pathname.indexOf("/api/v2/");
    return `${i >= 0 ? u.pathname.slice(i + 7) : u.pathname}${u.search}`;
  } catch {
    return undefined;
  }
}

async function ecrire<T>(chemin: string, method: "POST" | "DELETE", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

function Composer({ groupes, groupe }: { groupes: Groupe[]; groupe: number | null }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [texte, setTexte] = useState("");
  const [visibilite, setVisibilite] = useState("tous");
  const [cible, setCible] = useState<string>(groupe ? String(groupe) : "");
  const [photos, setPhotos] = useState<File[]>([]);
  const [media, setMedia] = useState<File | null>(null);
  const [apercu, setApercu] = useState<LienApercu | null>(null);
  const url = useMemo(() => extraireUrls(texte, 1)[0] ?? null, [texte]);
  useEffect(() => {
    if (!url) {
      setApercu(null);
      return;
    }
    let annule = false;
    const minuteur = setTimeout(async () => {
      setApercu(apercuLocal(url));
      try {
        await ensureCsrf();
        const a = await api<LienApercu>(`${BASE}/apercu/`, { method: "POST", body: { url } });
        if (!annule) setApercu(a);
      } catch {
        /* serveur antérieur ou lien refusé : aperçu local conservé */
      }
    }, 700);
    return () => {
      annule = true;
      clearTimeout(minuteur);
    };
  }, [url]);
  const publier = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      const f = new FormData();
      f.append("texte", texte);
      f.append("visibilite", visibilite);
      if (cible) f.append("groupe", cible);
      photos.forEach((p) => f.append("images", p));
      if (media) f.append("medias", media);
      return apiForm<Publication>(`${BASE}/fil/`, f);
    },
    onSuccess: () => {
      setTexte("");
      setPhotos([]);
      setMedia(null);
      qc.invalidateQueries({ queryKey: ["fil"] });
      notifier("Publication partagée");
    },
  });
  const mesGroupes = groupes.filter((g) => g.mon_statut === "actif");
  return (
    <form
      className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        publier.mutate();
      }}
    >
      <label htmlFor="publication" className="sr-only">
        Votre message
      </label>
      <textarea
        id="publication"
        rows={3}
        maxLength={5000}
        placeholder="Partagez un témoignage, une annonce, un encouragement…"
        value={texte}
        onChange={(e) => setTexte(e.target.value)}
        className="w-full resize-y rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
      />
      {apercu && (
        <div aria-label="Aperçu du lien" className="pointer-events-none">
          <ApercuLien l={apercu} />
        </div>
      )}
      {media && (
        <p className="flex items-center gap-2 rounded-lg bg-surface-muted px-3 py-2 text-sm">
          <Paperclip className="size-4" aria-hidden /> <span className="min-w-0 flex-1 truncate">{media.name}</span>
          <button type="button" aria-label={`Retirer ${media.name}`} onClick={() => setMedia(null)}><X className="size-4" /></button>
        </p>
      )}
      {photos.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Photos jointes">
          {photos.map((p, i) => (
            <li key={`${p.name}-${i}`} className="flex items-center gap-1 rounded-full bg-surface-muted px-3 py-1 text-xs">
              {p.name}
              <button type="button" aria-label={`Retirer ${p.name}`} onClick={() => setPhotos(photos.filter((_, j) => j !== i))}>
                <X className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm hover:bg-surface-muted">
          <ImagePlus className="size-4" aria-hidden /> Photos
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            className="sr-only"
            onChange={(e) => setPhotos([...photos, ...Array.from(e.target.files ?? [])].slice(0, MAX_PHOTOS))}
          />
        </label>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm hover:bg-surface-muted">
          <Paperclip className="size-4" aria-hidden /> Vidéo, audio, PDF
          <input type="file" accept={MEDIAS} className="sr-only" onChange={(e) => setMedia(e.target.files?.[0] ?? null)} />
        </label>
        <Select aria-label="Visibilité" value={visibilite} onChange={(e) => setVisibilite(e.target.value)} disabled={Boolean(cible)}>
          <option value="tous">Toute la communauté</option>
          <option value="assemblee">Mon assemblée</option>
        </Select>
        {mesGroupes.length > 0 && (
          <Select aria-label="Groupe" value={cible} onChange={(e) => setCible(e.target.value)}>
            <option value="">Hors groupe</option>
            {mesGroupes.map((g) => (
              <option key={g.id} value={g.id}>
                {g.nom}
              </option>
            ))}
          </Select>
        )}
        <Button type="submit" className="ml-auto" disabled={publier.isPending || (!texte.trim() && !photos.length && !media)}>
          <Send /> Publier
        </Button>
      </div>
      {publier.isError && (
        <p role="alert" className="text-sm text-danger">
          {(publier.error as Error).message}
        </p>
      )}
    </form>
  );
}

function Commentaires({ p }: { p: Publication }) {
  const qc = useQueryClient();
  const cle = ["fil-commentaires", p.id];
  const liste = useQuery({ queryKey: cle, queryFn: () => api<CommentaireSocial[]>(`${BASE}/publications/${p.id}/commentaires/`) });
  const [texte, setTexte] = useState("");
  const ajouter = useMutation({
    mutationFn: () => ecrire(`${BASE}/publications/${p.id}/commentaires/`, "POST", { texte }),
    onSuccess: () => {
      setTexte("");
      qc.invalidateQueries({ queryKey: cle });
      qc.invalidateQueries({ queryKey: ["fil"] });
    },
  });
  const supprimer = useMutation({
    mutationFn: (id: number) => ecrire(`${BASE}/commentaires/${id}/`, "DELETE"),
    onSuccess: () => qc.invalidateQueries({ queryKey: cle }),
  });
  return (
    <div className="space-y-3 border-t border-border pt-3">
      <Etat requete={liste} lignes={1}>
        {(cs) => (
          <ul className="space-y-2">
            {cs.map((c) => (
              <li key={c.id} className="flex gap-2">
                <Avatar nom={c.auteur.nom} photo={c.auteur.photo} className="size-8 text-xs" />
                <div className="min-w-0 flex-1 rounded-lg bg-surface-muted px-3 py-2 text-sm">
                  <p className="font-medium text-foreground">
                    {c.auteur.nom} <span className="font-normal text-subtle">· {ilYa(c.created_at)}</span>
                  </p>
                  <p className="whitespace-pre-line text-foreground">{c.texte}</p>
                </div>
                {c.supprimable && (
                  <Button variant="ghost" size="icon" aria-label="Supprimer le commentaire" onClick={() => supprimer.mutate(c.id)}>
                    <Trash2 />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Etat>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (texte.trim()) ajouter.mutate();
        }}
      >
        <input
          aria-label="Votre commentaire"
          maxLength={2000}
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Écrire un commentaire…"
          className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-sm"
        />
        <Button type="submit" size="sm" disabled={ajouter.isPending || !texte.trim()}>
          Envoyer
        </Button>
      </form>
    </div>
  );
}

export function CartePublication({ p }: { p: Publication }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [commentaires, setCommentaires] = useState(false);
  const [signalement, setSignalement] = useState(false);
  const [motif, setMotif] = useState("");
  const actualiser = () => qc.invalidateQueries({ queryKey: ["fil"] });
  const reagir = useMutation({
    mutationFn: (type: string) =>
      p.ma_reaction === type
        ? ecrire(`${BASE}/publications/${p.id}/reaction/`, "DELETE")
        : ecrire(`${BASE}/publications/${p.id}/reaction/`, "POST", { type }),
    onSuccess: actualiser,
  });
  const supprimer = useMutation({ mutationFn: () => ecrire(`${BASE}/publications/${p.id}/`, "DELETE"), onSuccess: actualiser });
  const signaler = useMutation({
    mutationFn: () => ecrire<{ detail: string }>(`${BASE}/signalements/`, "POST", { publication: p.id, motif }),
    onSuccess: (r) => {
      setSignalement(false);
      notifier(r.detail);
    },
  });
  const lien = p.lien ?? liensDe(p)[0]?.url ?? "";
  // Panneau de partage universel : fil (republication), story, message, groupe, salon, applications externes
  const [panneau, setPanneau] = useState(false);
  const partager = () => setPanneau(true);
  const copier = async () => {
    if (!lien) return;
    try {
      await navigator.clipboard.writeText(lien);
      notifier("Lien copié");
    } catch {
      notifier("Copie impossible : sélectionnez le lien manuellement.");
    }
  };
  const bloquer = useMutation({
    mutationFn: () => ecrire<{ detail: string }>(`${BASE}/blocages/`, "POST", { utilisateur: p.auteur.id }),
    onSuccess: (r) => {
      notifier(r.detail);
      actualiser();
    },
  });

  return (
    <article className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4" aria-label={`Publication de ${p.auteur.nom}`}>
      <header className="flex items-start gap-3">
        <Avatar nom={p.auteur.nom} photo={p.auteur.photo} />
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-foreground">{p.auteur.nom}</p>
          <p className="text-xs text-subtle">
            {[p.auteur.eglise, ilYa(p.created_at), p.visibilite === "assemblee" ? "Mon assemblée" : null].filter(Boolean).join(" · ")}
          </p>
        </div>
        {p.groupe && (
          <Badge className="gap-1">
            <Users className="size-3" /> {p.groupe.nom}
          </Badge>
        )}
        {p.masque && <Badge className="bg-warning/15 text-warning">Masquée par la modération</Badge>}
      </header>
      {p.texte && <TexteLie texte={p.texte} courts={new Set(liensDe(p).filter((l) => l.type !== "page").map((l) => l.url))} />}
      {p.contenu && <CarteContenuPartage carte={p.contenu} />}
      <MediasPublication p={p} />
      {panneau && <PanneauPartage reference={{ type: "publication", id: String(p.id) }} onFermer={() => setPanneau(false)} />}
      <div className="flex flex-wrap items-center gap-1.5">
        {REACTIONS.map((r) => (
          <button
            key={r.type}
            type="button"
            aria-pressed={p.ma_reaction === r.type}
            onClick={() => reagir.mutate(r.type)}
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-3 py-1 text-sm",
              p.ma_reaction === r.type ? "border-primary bg-accent text-primary" : "border-border text-muted hover:bg-surface-muted",
            )}
          >
            <span aria-hidden>{r.emoji}</span> {r.label}
            {p.reactions[r.type] ? <span className="font-semibold">{p.reactions[r.type]}</span> : null}
          </button>
        ))}
        <button
          type="button"
          aria-expanded={commentaires}
          onClick={() => setCommentaires((c) => !c)}
          className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-sm text-muted hover:bg-surface-muted"
        >
          <MessageSquare className="size-4" aria-hidden /> {p.commentaires ?? 0} commentaire{(p.commentaires ?? 0) > 1 ? "s" : ""}
        </button>
        <span className="ml-auto flex gap-1">
          <Button variant="ghost" size="icon" aria-label="Partager la publication" onClick={partager}>
            <Share2 />
          </Button>
          {lien && (
            <Button variant="ghost" size="icon" aria-label="Copier le lien" onClick={copier}>
              <Link2 />
            </Button>
          )}
          {p.est_auteur ? (
            <Button variant="ghost" size="icon" aria-label="Supprimer la publication" onClick={() => supprimer.mutate()}>
              <Trash2 />
            </Button>
          ) : (
            <>
              <Button variant="ghost" size="icon" aria-label="Signaler la publication" onClick={() => setSignalement((s) => !s)}>
                <Flag />
              </Button>
              <Button variant="ghost" size="icon" aria-label={`Bloquer ${p.auteur.nom}`} onClick={() => bloquer.mutate()}>
                <UserX />
              </Button>
            </>
          )}
        </span>
      </div>
      {signalement && (
        <form
          className="flex flex-wrap items-center gap-2 rounded-lg bg-surface-muted p-3"
          onSubmit={(e) => {
            e.preventDefault();
            signaler.mutate();
          }}
        >
          <Select aria-label="Motif du signalement" required value={motif} onChange={(e) => setMotif(e.target.value)}>
            <option value="">Choisir un motif…</option>
            {MOTIFS.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
          <Button type="submit" size="sm" disabled={!motif || signaler.isPending}>
            Signaler
          </Button>
        </form>
      )}
      {commentaires && <Commentaires p={p} />}
    </article>
  );
}

function Groupes({ groupes, actif, choisir }: { groupes: Groupe[]; actif: number | null; choisir: (id: number | null) => void }) {
  const qc = useQueryClient();
  const adhesion = useMutation({
    mutationFn: ({ id, action }: { id: number; action: "rejoindre" | "quitter" }) => ecrire(`${BASE}/groupes/${id}/${action}/`, "POST"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["groupes"] }),
  });
  return (
    <aside className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4" aria-label="Groupes">
      <h2 className="font-semibold text-foreground">Groupes</h2>
      <button type="button" onClick={() => choisir(null)} className={cn("block text-sm", actif === null ? "font-semibold text-primary" : "text-muted")}>
        Tout le fil
      </button>
      {groupes.length ? (
        <ul className="space-y-2">
          {groupes.map((g) => (
            <li key={g.id} className="flex items-center gap-2 text-sm">
              <button type="button" onClick={() => choisir(g.id)} className={cn("min-w-0 flex-1 truncate text-left", actif === g.id ? "font-semibold text-primary" : "text-foreground")}>
                {g.nom}
                <span className="block text-xs text-subtle">
                  {g.categorie_label}
                  {g.membres !== null ? ` · ${g.membres} membre${g.membres > 1 ? "s" : ""}` : ""}
                </span>
              </button>
              {g.mon_statut === "actif" ? (
                <Button variant="ghost" size="sm" onClick={() => adhesion.mutate({ id: g.id, action: "quitter" })}>
                  Quitter
                </Button>
              ) : g.mon_statut === "en_attente" ? (
                <span className="text-xs text-subtle">En attente</span>
              ) : (
                <Button variant="subtle" size="sm" onClick={() => adhesion.mutate({ id: g.id, action: "rejoindre" })}>
                  Rejoindre
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">Aucun groupe pour votre assemblée.</p>
      )}
    </aside>
  );
}

export default function FilPage() {
  useTitre("Communauté");
  const ouvert = useEspaceOuvert("fil");
  const [groupe, setGroupe] = useState<number | null>(null);
  const groupes = useQuery({
    queryKey: ["groupes"],
    queryFn: () => api<{ results: Groupe[] }>(`${BASE}/groupes/`).then((r) => r.results),
    enabled: ouvert,
  });
  const fil = useInfiniteQuery({
    queryKey: ["fil", groupe],
    // Curseur demandé ; un serveur antérieur pagine par numéro : le lien « next » reste valable dans les deux cas
    queryFn: ({ pageParam }) => api<PageFil>(pageParam ?? `${BASE}/fil/?pagination=curseur&page_size=15${groupe ? `&groupe=${groupe}` : ""}`),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (dernier) => cheminSuivant(dernier.next),
    enabled: ouvert,
  });
  // Déduplication (une publication parue pendant le défilement décale un serveur paginé par numéro)
  const publications = useMemo(() => {
    const vues = new Set<number>();
    return (fil.data?.pages.flatMap((p) => p.results) ?? []).filter((p) => !vues.has(p.id) && vues.add(p.id));
  }, [fil.data]);
  const premier = publications[0]?.id;
  const nouveautes = useQuery({
    queryKey: ["fil-nouveautes", groupe, premier],
    queryFn: () => api<{ nouvelles: number }>(`${BASE}/fil/nouveautes/?apres=${premier}${groupe ? `&groupe=${groupe}` : ""}`).catch(() => ({ nouvelles: 0 })),
    enabled: ouvert && Boolean(premier),
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
  });
  const sentinelle = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage, isError } = fil;
  useEffect(() => {
    const el = sentinelle.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const o = new IntersectionObserver(([e]) => {
      if (e.isIntersecting && hasNextPage && !isFetchingNextPage && !isError) void fetchNextPage();
    }, { rootMargin: "1200px 0px" });
    o.observe(el);
    return () => o.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage, isError, publications.length]);
  const [auto, setAuto] = useState(autoplayActif);
  if (!ouvert)
    return <EspaceFerme titre="Le fil communautaire n'est pas encore ouvert">Il sera disponible ici dès son ouverture pour votre assemblée.</EspaceFerme>;
  const nouvelles = nouveautes.data?.nouvelles ?? 0;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
      <div className="space-y-4">
        <Composer groupes={groupes.data ?? []} groupe={groupe} key={groupe ?? "tous"} />
        <label className="flex items-center justify-end gap-2 text-xs text-muted">
          <input type="checkbox" checked={auto} onChange={(e) => { setAuto(e.target.checked); definirAutoplay(e.target.checked); }} />
          Lecture automatique des vidéos (sans le son)
        </label>
        {nouvelles > 0 && (
          <div className="sticky top-2 z-10 flex justify-center">
            <Button size="sm" className="rounded-full shadow-lg" onClick={async () => { await fil.refetch(); window.scrollTo({ top: 0, behavior: "smooth" }); }}>
              <ArrowUp /> {nouvelles === 1 ? "1 nouvelle publication" : `${nouvelles} nouvelles publications`}
            </Button>
          </div>
        )}
        {fil.isPending ? (
          <Skeleton className="h-40 w-full" />
        ) : fil.isError && !publications.length ? (
          <ErrorState message={(fil.error as Error).message} onRetry={() => fil.refetch()} />
        ) : publications.length ? (
          <>
            {publications.map((p) => (
              <CartePublication key={p.id} p={p} />
            ))}
            <div ref={sentinelle} aria-hidden />
            {fil.isFetchingNextPage && <Skeleton className="h-40 w-full" />}
            {fil.isFetchNextPageError && (
              <div role="alert" className="text-center text-sm text-muted">
                Impossible de charger la suite. <Button variant="ghost" size="sm" onClick={() => fil.fetchNextPage()}>Réessayer</Button>
              </div>
            )}
            {fil.hasNextPage && !fil.isFetchingNextPage && !fil.isFetchNextPageError && (
              <Button variant="outline" className="w-full" onClick={() => fil.fetchNextPage()}>
                Voir plus
              </Button>
            )}
            {!fil.hasNextPage && <p className="py-4 text-center text-sm text-subtle">Vous êtes à jour 🙏</p>}
          </>
        ) : (
          <EmptyState title="Aucune publication pour l'instant">Soyez le premier à partager un message.</EmptyState>
        )}
      </div>
      <Groupes groupes={groupes.data ?? []} actif={groupe} choisir={setGroupe} />
    </div>
  );
}
