import type { Session } from "./types";

/**
 * Lecture des droits renvoyés par le serveur — uniquement pour adapter l'affichage.
 * Le contrôle effectif est toujours fait côté Django (ADM-16).
 */
export function can(session: Session | undefined, permission: string, egliseId?: number | null): boolean {
  const scope = session?.permissions[permission];
  if (!scope) return false;
  if (egliseId === undefined || egliseId === null || scope === "all") return true;
  return scope.includes(egliseId);
}
