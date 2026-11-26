import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "./api";
import type { Accueil, Membre } from "./types";

/** Données publiques : fraîches 5 minutes (le serveur les met aussi en cache). */
export function usePublic<T>(cle: unknown[], chemin: string | null) {
  return useQuery({
    queryKey: ["public", ...cle],
    queryFn: ({ signal }) => api<T>(`/public${chemin}`, { signal }),
    enabled: chemin !== null,
    staleTime: 5 * 60_000,
  });
}

export function useAccueil() {
  return usePublic<Accueil>(["accueil"], "/accueil/");
}

export function useMembre() {
  return useQuery({
    queryKey: ["membre"],
    queryFn: ({ signal }) => api<{ membre: Membre | null }>("/portail/session/", { signal }).then((r) => r.membre),
    staleTime: 60_000,
  });
}

/** Titre de l'onglet lors de la navigation côté client (le serveur fournit celui du premier affichage). */
export function useTitre(titre: string | undefined) {
  useEffect(() => {
    if (titre) document.title = titre.startsWith("ABMCI") ? titre : `${titre} · ABMCI`;
  }, [titre]);
}

/** Médiathèque publique (API /api/v2/mediatheque/, ouverte indépendamment du portail). */
export function useMediatheque<T>(cle: unknown[], chemin: string | null) {
  return useQuery({
    queryKey: ["mediatheque", ...cle],
    queryFn: ({ signal }) => api<T>(`/mediatheque${chemin}`, { signal }),
    enabled: chemin !== null,
    staleTime: 5 * 60_000,
  });
}
