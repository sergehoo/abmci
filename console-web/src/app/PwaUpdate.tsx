import { RefreshCw, X } from "lucide-react";
import { useRegisterSW } from "virtual:pwa-register/react";
import { Button } from "@/components/ui/button";

/** Nouvelle version de la console disponible : l'utilisateur choisit quand recharger (aucune perte de saisie). */
export function PwaUpdate() {
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, registration) {
      if (registration) setInterval(() => registration.update(), 60 * 60_000);
    },
  });
  if (!needRefresh) return null;
  return (
    <div role="status" className="fixed right-4 bottom-4 z-50 flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm shadow-lg">
      Une nouvelle version de l'administration est disponible.
      <Button size="sm" onClick={() => updateServiceWorker(true)}>
        <RefreshCw /> Mettre à jour
      </Button>
      <Button size="icon" variant="ghost" aria-label="Plus tard" onClick={() => setNeedRefresh(false)}>
        <X />
      </Button>
    </div>
  );
}
