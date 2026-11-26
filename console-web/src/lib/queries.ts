import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { Referentiels } from "./types";

/** Listes de référence des formulaires (mises en cache pour la session). */
export function useReferentiels() {
  return useQuery({
    queryKey: ["referentiels"],
    queryFn: () => api<Referentiels>("/console/referentiels/"),
    staleTime: 10 * 60_000,
  });
}
