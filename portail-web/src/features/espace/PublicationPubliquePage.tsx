import { useQuery } from "@tanstack/react-query";
import { Navigate, Link, useParams } from "react-router";
import { Avatar } from "@/components/Avatar";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { Publication } from "@/lib/types";
import { ilYa } from "@/lib/utils";
import { MediasPublication, TexteLie } from "./fil/Apercus";

type PubliquePublication = Omit<Publication, "auteur"> & {
  auteur: { nom: string; photo: string | null; eglise: string | null };
  origine?: { indisponible?: boolean; motif?: string; auteur?: { nom: string; photo: string | null }; texte?: string } | null;
};

/**
 * Lien permanent `/portail/p/:id` (partagé depuis l'application ou le portail) : publication « Public » lisible sans
 * compte ; toute autre publication passe par l'espace membre, qui demande la connexion et vérifie la visibilité.
 */
export default function PublicationPubliquePage() {
  useTitre("Publication");
  const { id = "" } = useParams();
  const q = useQuery({
    queryKey: ["publication-publique", id],
    queryFn: () => api<PubliquePublication>(`/portail/publications/${id}/`),
    enabled: /^\d+$/.test(id),
    retry: false,
  });
  if (!/^\d+$/.test(id) || (q.isError && q.error instanceof ApiError && q.error.status === 404))
    return <Navigate to={`/espace/fil/${id}`} replace />;
  if (q.isPending) return <Skeleton className="mx-auto h-48 w-full max-w-2xl" />;
  if (q.isError) return <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} />;
  const p = q.data;
  return (
    <article className="mx-auto max-w-2xl space-y-3 rounded-2xl border border-border bg-surface p-4">
      <header className="flex items-center gap-3">
        <Avatar nom={p.auteur.nom} photo={p.auteur.photo} />
        <div className="min-w-0">
          <p className="truncate font-semibold">{p.auteur.nom}</p>
          <p className="text-xs text-subtle">{[p.auteur.eglise, ilYa(p.created_at)].filter(Boolean).join(" · ")}</p>
        </div>
      </header>
      {p.texte && <TexteLie texte={p.texte} />}
      <MediasPublication p={p as unknown as Publication} />
      {p.origine && (
        <div className="rounded-xl border border-border p-3 text-sm">
          {p.origine.indisponible ? (
            <p className="text-muted">{p.origine.motif}</p>
          ) : (
            <>
              <p className="font-semibold">{p.origine.auteur?.nom}</p>
              {p.origine.texte && <TexteLie texte={p.origine.texte} />}
            </>
          )}
        </div>
      )}
      <p className="text-sm text-muted">
        <Link to={`/espace/fil/${p.id}`} className="font-semibold text-primary">Se connecter pour réagir et commenter</Link>
      </p>
    </article>
  );
}
