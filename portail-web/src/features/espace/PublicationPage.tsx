import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { Publication } from "@/lib/types";
import { CartePublication } from "./FilPage";

/** Publication seule (lien partagé) : mêmes règles de visibilité que le fil. */
export default function PublicationPage() {
  useTitre("Publication");
  const { id } = useParams();
  const q = useQuery({ queryKey: ["fil", "publication", id], queryFn: () => api<Publication>(`/portail/communaute/publications/${id}/`) });
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      {q.isPending ? <Skeleton className="h-48 w-full" /> : q.isError ? <ErrorState message={(q.error as Error).message} onRetry={() => q.refetch()} /> : <CartePublication p={q.data} />}
    </div>
  );
}
