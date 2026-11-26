import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUpRight, CornerDownLeft, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import type { NavModule } from "@/lib/types";
import { cn } from "@/lib/utils";

type Entry = { module: string; label: string; href: string; kind: string };

const normaliser = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

/** Accès rapide (Ctrl/⌘ K) aux pages autorisées. La recherche globale côté serveur (ADM-12) viendra
 *  avec les modules migrés. */
export function CommandPalette({ navigation, open, onOpenChange }: {
  navigation: NavModule[];
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);

  const entries = useMemo<Entry[]>(
    () => navigation.flatMap((m) => m.items.map((i) => ({ module: m.label, label: i.label, href: i.href, kind: i.kind }))),
    [navigation],
  );
  const results = useMemo(() => {
    const n = normaliser(q.trim());
    return n ? entries.filter((e) => normaliser(`${e.module} ${e.label}`).includes(n)) : entries;
  }, [entries, q]);

  useEffect(() => setActive(0), [q, open]);

  const go = (e: Entry) => {
    onOpenChange(false);
    if (e.kind === "spa") navigate(e.href);
    else window.location.assign(e.href);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed top-[12vh] left-1/2 z-50 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 overflow-hidden rounded-(--radius-card) border border-border bg-surface shadow-xl"
        >
          <Dialog.Title className="sr-only">Accès rapide</Dialog.Title>
          <div className="flex items-center gap-2 border-b border-border px-3">
            <Search className="size-4 text-subtle" aria-hidden />
            <input
              autoFocus
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)); }
                if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
                if (e.key === "Enter" && results[active]) go(results[active]);
              }}
              placeholder="Aller à une page…"
              aria-label="Rechercher une page"
              className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-subtle"
            />
          </div>
          <ul role="listbox" className="max-h-80 overflow-y-auto p-1.5">
            {results.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted">Aucune page ne correspond.</li>}
            {results.map((e, i) => (
              <li key={e.href} role="option" aria-selected={i === active}>
                <button
                  type="button"
                  onMouseEnter={() => setActive(i)}
                  onClick={() => go(e)}
                  className={cn("flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm",
                    i === active && "bg-accent")}
                >
                  <span className="flex-1">
                    <span className="text-foreground">{e.label}</span>
                    <span className="ml-2 text-xs text-subtle">{e.module}</span>
                  </span>
                  {e.kind === "spa" ? <CornerDownLeft className="size-3.5 text-subtle" /> : <ArrowUpRight className="size-3.5 text-subtle" />}
                </button>
              </li>
            ))}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
