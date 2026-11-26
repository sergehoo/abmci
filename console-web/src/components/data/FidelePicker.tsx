import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { FideleLigne, Ref } from "@/lib/types";
import type { Page } from "./DataTable";

/** Choix d'un fidèle du périmètre (lien familial) par recherche serveur. */
export function FidelePicker({ label, value, onChange, exclure, required }: { label: string; value: Ref | null; onChange: (r: Ref | null) => void; exclure?: number; required?: boolean }) {
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);
  const res = useQuery({
    queryKey: ["fideles-picker", debounced],
    queryFn: () => api<Page<FideleLigne>>(`/console/fideles/?q=${encodeURIComponent(debounced)}&page_size=8`),
    enabled: debounced.length >= 2,
  });
  if (value) {
    return (
      <div className="space-y-1.5">
        <span className="text-sm font-medium">{label}</span>
        <div className="flex h-10 items-center justify-between rounded-lg border border-border px-3 text-sm">
          {value.name}
          <button type="button" aria-label={`Retirer ${label.toLowerCase()}`} onClick={() => onChange(null)} className="text-subtle hover:text-foreground">
            <X className="size-4" />
          </button>
        </div>
      </div>
    );
  }
  return (
    <Field label={label} required={required} hint="Tapez au moins 2 lettres">
      {(p) => (
        <div className="relative">
          <Input {...p} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un fidèle…" autoComplete="off" />
          {debounced.length >= 2 && res.data && (
            <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border border-border bg-surface p-1 shadow-lg">
              {res.data.results.filter((f) => f.id !== exclure).length === 0 && <li className="px-3 py-2 text-sm text-muted">Aucun résultat</li>}
              {res.data.results.filter((f) => f.id !== exclure).map((f) => (
                <li key={f.id}>
                  <button type="button" className="w-full rounded-md px-3 py-1.5 text-left text-sm hover:bg-surface-muted"
                    onClick={() => { onChange({ id: f.id, name: f.nom }); setQ(""); }}>
                    {f.nom} <span className="text-xs text-subtle">{f.eglise?.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Field>
  );
}

