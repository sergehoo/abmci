import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";

/** État d'une liste serveur dans l'URL (partageable, conservé au retour arrière) :
 *  recherche (avec délai), filtres, tri, page, taille de page. */
export function useListParams(defaults: { ordering: string; pageSize?: number }) {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("q") ?? "");

  // La recherche n'interroge le serveur qu'après une courte pause de frappe
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== search.trim()) update({ q: search.trim() || null, page: null });
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  function update(changes: Record<string, string | number | null>) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(changes)) {
          if (v === null || v === "") next.delete(k);
          else next.set(k, String(v));
        }
        return next;
      },
      { replace: true },
    );
  }

  const query = useMemo(() => {
    const q = new URLSearchParams(params);
    if (!q.get("ordering")) q.set("ordering", defaults.ordering);
    if (!q.get("page_size") && defaults.pageSize) q.set("page_size", String(defaults.pageSize));
    return q;
  }, [params, defaults.ordering, defaults.pageSize]);

  return {
    params,
    query,
    search,
    setSearch,
    get: (k: string) => params.get(k) ?? "",
    setFilter: (k: string, v: string | null) => update({ [k]: v, page: null }),
    ordering: query.get("ordering")!,
    setOrdering: (o: string) => update({ ordering: o, page: null }),
    page: Number(params.get("page") ?? 1),
    setPage: (p: number) => update({ page: p > 1 ? p : null }),
    pageSize: Number(query.get("page_size") ?? 25),
    setPageSize: (s: number) => {
      try {
        localStorage.setItem("console.pageSize", String(s));
      } catch {
        /* préférence non conservée */
      }
      update({ page_size: s, page: null });
    },
    reset: () => setParams(new URLSearchParams(), { replace: true }),
  };
}

export function preferredPageSize() {
  try {
    const v = Number(localStorage.getItem("console.pageSize"));
    return [10, 25, 50, 100].includes(v) ? v : 25;
  } catch {
    return 25;
  }
}
