/** Client de l'API v2 : même origine, cookie de session Django, jeton CSRF sur les requêtes modifiantes. */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Erreurs par champ renvoyées par DRF (400), pour les afficher sous chaque champ */
    public fields: Record<string, string> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function fieldErrors(data: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (data && typeof data === "object" && !Array.isArray(data)) {
    for (const [k, v] of Object.entries(data as Record<string, unknown>)) {
      if (Array.isArray(v) && typeof v[0] === "string") out[k] = v[0];
    }
  }
  return out;
}

export function getCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

function messageFrom(data: unknown, status: number): string {
  if (data && typeof data === "object") {
    const d = data as Record<string, unknown>;
    if (typeof d.detail === "string") return d.detail;
    const first = Object.values(d).find((v) => Array.isArray(v) && typeof v[0] === "string") as string[] | undefined;
    if (first) return first[0];
  }
  if (status >= 500) return "Le serveur ne répond pas correctement. Réessayez dans un instant.";
  return `Erreur ${status}`;
}

type Options = { method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"; body?: unknown; signal?: AbortSignal };

export async function api<T>(path: string, { method = "GET", body, signal }: Options = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRFToken"] = getCookie("csrftoken") ?? "";
  }
  let res: Response;
  try {
    res = await fetch(`/api/v2${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Connexion impossible. Vérifiez votre réseau.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status), fieldErrors(data));
  return data as T;
}

/** Garantit la présence du cookie CSRF (avant la connexion). */
export function ensureCsrf() {
  return getCookie("csrftoken") ? Promise.resolve() : api("/console/auth/csrf/");
}

/** Envoi multipart (fichiers) : le navigateur fixe lui-même l'en-tête Content-Type. */
export async function apiForm<T>(path: string, form: FormData, method: "POST" | "PATCH" = "POST"): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/v2${path}`, {
      method,
      headers: { Accept: "application/json", "X-CSRFToken": getCookie("csrftoken") ?? "" },
      body: form,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "Connexion impossible. Vérifiez votre réseau.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status), fieldErrors(data));
  return data as T;
}
