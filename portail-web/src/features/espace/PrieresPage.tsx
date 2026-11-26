import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, Send, Trash2 } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Input, Label, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { CommentairePriere, PagePrieres, Priere } from "@/lib/types";
import { cn, ilYa } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const FILTRES = [
  ["", "Toutes"],
  ["PR", "Prières"],
  ["EX", "Exhortations"],
  ["IN", "Intercessions"],
  ["miennes", "Mes demandes"],
  ["temoignages", "Témoignages"],
] as const;

async function ecrire<T>(chemin: string, method: "POST" | "DELETE", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

function NouvelleDemande({ categories }: { categories: { id: number; nom: string }[] }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const vide = { titre: "", contenu: "", type: "PR", categorie: "", anonyme: false };
  const [f, setF] = useState(vide);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const envoyer = useMutation({
    mutationFn: () =>
      ecrire<Priere>("/portail/prieres/", "POST", { ...f, categorie: f.categorie ? Number(f.categorie) : null }),
    onSuccess: () => {
      setF(vide);
      setErreurs({});
      qc.invalidateQueries({ queryKey: ["prieres"] });
      notifier("Demande publiée : la communauté prie avec vous");
    },
    onError: (e) => setErreurs(e instanceof ApiError ? { ...e.fields, detail: Object.keys(e.fields).length ? "" : e.message } : {}),
  });
  return (
    <form
      aria-label="Nouvelle demande de prière"
      className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        envoyer.mutate();
      }}
    >
      <h2 className="font-semibold text-foreground">Confier un sujet de prière</h2>
      <div className="space-y-1">
        <Label htmlFor="p-titre">Titre</Label>
        <Input id="p-titre" required maxLength={200} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} aria-invalid={!!erreurs.titre} />
        {erreurs.titre && <p className="text-xs text-danger">{erreurs.titre}</p>}
      </div>
      <div className="space-y-1">
        <Label htmlFor="p-contenu">Votre demande</Label>
        <textarea
          id="p-contenu"
          required
          rows={3}
          maxLength={5000}
          value={f.contenu}
          onChange={(e) => setF({ ...f, contenu: e.target.value })}
          className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground"
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
          <option value="PR">Prière</option>
          <option value="EX">Exhortation</option>
          <option value="IN">Intercession</option>
        </Select>
        {categories.length > 0 && (
          <Select aria-label="Catégorie" value={f.categorie} onChange={(e) => setF({ ...f, categorie: e.target.value })}>
            <option value="">Sans catégorie</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nom}
              </option>
            ))}
          </Select>
        )}
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-4 accent-(--primary)" checked={f.anonyme} onChange={(e) => setF({ ...f, anonyme: e.target.checked })} />
          Publier anonymement
        </label>
        <Button type="submit" className="ml-auto" disabled={envoyer.isPending}>
          <Send /> Publier
        </Button>
      </div>
      {erreurs.detail && <p role="alert" className="text-sm text-danger">{erreurs.detail}</p>}
    </form>
  );
}

function Commentaires({ p }: { p: Priere }) {
  const qc = useQueryClient();
  const cle = ["priere-commentaires", p.id];
  const liste = useQuery({ queryKey: cle, queryFn: () => api<CommentairePriere[]>(`/portail/prieres/${p.id}/commentaires/`) });
  const [texte, setTexte] = useState("");
  const ajouter = useMutation({
    mutationFn: () => ecrire(`/portail/prieres/${p.id}/commentaires/`, "POST", { texte }),
    onSuccess: () => {
      setTexte("");
      qc.invalidateQueries({ queryKey: cle });
      qc.invalidateQueries({ queryKey: ["prieres"] });
    },
  });
  return (
    <div className="space-y-2 border-t border-border pt-3">
      <Etat requete={liste} lignes={1}>
        {(cs) => (
          <ul className="space-y-2">
            {cs.map((c) => (
              <li key={c.id} className="rounded-lg bg-surface-muted px-3 py-2 text-sm">
                <p className="font-medium text-foreground">
                  {c.auteur} <span className="font-normal text-subtle">· {ilYa(c.created_at)}</span>
                </p>
                <p className="whitespace-pre-line text-foreground">{c.texte}</p>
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
          aria-label="Votre message d'encouragement"
          maxLength={2000}
          value={texte}
          onChange={(e) => setTexte(e.target.value)}
          placeholder="Un mot d'encouragement…"
          className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-sm"
        />
        <Button type="submit" size="sm" disabled={ajouter.isPending || !texte.trim()}>
          Envoyer
        </Button>
      </form>
    </div>
  );
}

function Temoigner({ p, fermer }: { p: Priere; fermer: () => void }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [texte, setTexte] = useState(p.temoignage);
  const envoyer = useMutation({
    mutationFn: () => ecrire<Priere>(`/portail/prieres/${p.id}/exaucee/`, "POST", { temoignage: texte }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["prieres"] });
      notifier("Merci pour votre témoignage : ceux qui ont prié en sont informés");
      fermer();
    },
  });
  return (
    <form className="space-y-2 rounded-lg bg-success/10 p-3" onSubmit={(e) => { e.preventDefault(); envoyer.mutate(); }}>
      <label htmlFor={`t-${p.id}`} className="text-sm font-medium text-foreground">Racontez comment Dieu a répondu (facultatif)</label>
      <textarea id={`t-${p.id}`} rows={3} maxLength={3000} value={texte} onChange={(e) => setTexte(e.target.value)}
        className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground" />
      <Button type="submit" size="sm" disabled={envoyer.isPending}>Témoigner de l'exaucement</Button>
    </form>
  );
}

function CartePriere({ p }: { p: Priere }) {
  const qc = useQueryClient();
  const [ouvert, setOuvert] = useState(false);
  const [temoigner, setTemoigner] = useState(false);
  const prier = useMutation({
    mutationFn: () => ecrire<{ a_prie: boolean; amen: number }>(`/portail/prieres/${p.id}/amen/`, "POST"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["prieres"] }),
  });
  const retirer = useMutation({
    mutationFn: () => ecrire(`/portail/prieres/${p.id}/`, "DELETE"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["prieres"] }),
  });
  return (
    <article className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4" aria-label={p.titre}>
      <header className="flex flex-wrap items-center gap-2">
        <Badge>{p.type_label}</Badge>
        {p.categorie && <Badge className="bg-surface-muted text-muted">{p.categorie.nom}</Badge>}
        {p.masque && <Badge className="bg-warning/15 text-warning">Masquée par la modération</Badge>}
        {p.exaucee && <Badge className="bg-success/15 text-success">Exaucée 🙏</Badge>}
        <span className="ml-auto text-xs text-subtle">
          {p.auteur}
          {p.est_auteur && p.anonyme ? " (publiée anonymement)" : ""} · {ilYa(p.created_at)}
        </span>
      </header>
      <h3 className="font-semibold text-foreground">{p.titre}</h3>
      <p className="whitespace-pre-line text-foreground">{p.contenu}</p>
      {p.audio && <audio controls preload="none" src={p.audio} className="w-full" aria-label="Message vocal" />}
      {p.exaucee && p.temoignage && (
        <blockquote className="whitespace-pre-line rounded-lg border-l-4 border-success bg-success/5 px-3 py-2 text-sm text-foreground">
          <span className="block text-xs font-semibold uppercase tracking-wide text-success">Témoignage</span>
          {p.temoignage}
        </blockquote>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-pressed={p.a_prie}
          onClick={() => prier.mutate()}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm",
            p.a_prie ? "border-primary bg-accent text-primary" : "border-border text-muted hover:bg-surface-muted",
          )}
        >
          <span aria-hidden>🙏</span> Je prie pour toi {p.amen > 0 && <span className="font-semibold">{p.amen}</span>}
        </button>
        <button
          type="button"
          aria-expanded={ouvert}
          onClick={() => setOuvert((o) => !o)}
          className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-sm text-muted hover:bg-surface-muted"
        >
          <MessageSquare className="size-4" aria-hidden /> {p.commentaires} encouragement{p.commentaires > 1 ? "s" : ""}
        </button>
        {p.est_auteur && !p.exaucee && (
          <Button variant="subtle" size="sm" className="ml-auto" onClick={() => setTemoigner((t) => !t)}>
            Ma prière est exaucée
          </Button>
        )}
        {p.est_auteur && (
          <Button variant="ghost" size="icon" className={p.exaucee ? "ml-auto" : ""} aria-label="Retirer ma demande" onClick={() => retirer.mutate()}>
            <Trash2 />
          </Button>
        )}
      </div>
      {temoigner && <Temoigner p={p} fermer={() => setTemoigner(false)} />}
      {ouvert && <Commentaires p={p} />}
    </article>
  );
}

export default function PrieresPage() {
  useTitre("Mur de prières");
  const ouvert = useEspaceOuvert("prieres");
  const [filtre, setFiltre] = useState("");
  const params = filtre === "miennes" ? "miennes=1" : filtre === "temoignages" ? "temoignages=1" : filtre ? `type=${filtre}` : "";
  const liste = useInfiniteQuery({
    queryKey: ["prieres", filtre],
    queryFn: ({ pageParam }) => api<PagePrieres>(`/portail/prieres/?page=${pageParam}${params ? `&${params}` : ""}`),
    initialPageParam: 1,
    getNextPageParam: (d) => (d.page < d.pages ? d.page + 1 : undefined),
    enabled: ouvert,
  });
  if (!ouvert) return <EspaceFerme titre="Le mur de prières n'est pas ouvert">Il sera disponible ici dès son ouverture.</EspaceFerme>;
  const demandes = liste.data?.pages.flatMap((p) => p.results) ?? [];
  const categories = liste.data?.pages[0]?.categories ?? [];
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <NouvelleDemande categories={categories} />
      <div role="tablist" aria-label="Filtrer les demandes" className="flex flex-wrap gap-1">
        {FILTRES.map(([v, l]) => (
          <button
            key={v}
            role="tab"
            aria-selected={filtre === v}
            onClick={() => setFiltre(v)}
            className={cn("rounded-full px-3 py-1.5 text-sm font-medium", filtre === v ? "bg-accent text-primary" : "text-muted hover:bg-surface-muted")}
          >
            {l}
          </button>
        ))}
      </div>
      {liste.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : liste.isError ? (
        <ErrorState message={(liste.error as Error).message} onRetry={() => liste.refetch()} />
      ) : demandes.length ? (
        <>
          {demandes.map((p) => (
            <CartePriere key={p.id} p={p} />
          ))}
          {liste.hasNextPage && (
            <Button variant="outline" className="w-full" onClick={() => liste.fetchNextPage()} disabled={liste.isFetchingNextPage}>
              Voir plus
            </Button>
          )}
        </>
      ) : (
        <EmptyState title="Aucune demande pour l'instant" />
      )}
    </div>
  );
}
