import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import type { Session } from "@/lib/types";

export const SESSION_KEY = ["session"] as const;

/** Session courante ; null si non connecté (401/403). */
export function useSession() {
  return useQuery({
    queryKey: SESSION_KEY,
    queryFn: async () => {
      try {
        return await api<Session>("/console/session/");
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
    retry: (count, e) => !(e instanceof ApiError && e.status > 0 && e.status < 500) && count < 2,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { email: string; password: string }) => {
      await ensureCsrf();
      return api<Session>("/console/auth/login/", { method: "POST", body: vars });
    },
    onSuccess: (session) => qc.setQueryData(SESSION_KEY, session),
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/console/auth/logout/", { method: "POST" }),
    onSettled: () => {
      qc.setQueryData(SESSION_KEY, null); // les écrans abonnés basculent vers la connexion
      // aucune autre donnée de l'utilisateur précédent ne reste en mémoire
      qc.removeQueries({ predicate: (q) => q.queryKey[0] !== SESSION_KEY[0] });
    },
  });
}
