import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Introuvable } from "@/app/Introuvable";
import { Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { ApiError } from "@/lib/api";

/** Chargement → squelette ; 404 → page introuvable ; erreur → message avec relance. */
export function Etat<T>({ requete, children, lignes = 3 }: { requete: UseQueryResult<T>; children: (d: T) => ReactNode; lignes?: number }) {
  if (requete.isPending) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Chargement">
        {Array.from({ length: lignes }, (_, i) => (
          <Skeleton key={i} className="h-20 w-full" />
        ))}
      </div>
    );
  }
  if (requete.isError) {
    if (requete.error instanceof ApiError && requete.error.status === 404) return <Introuvable />;
    return <ErrorState message={(requete.error as Error).message} onRetry={() => requete.refetch()} />;
  }
  return <>{children(requete.data as T)}</>;
}
