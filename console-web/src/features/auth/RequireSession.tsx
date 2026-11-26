import { Loader2 } from "lucide-react";
import { Navigate, Outlet, useLocation } from "react-router";
import { ErrorState } from "@/components/ui/states";
import { useSession } from "./session";

export function RequireSession() {
  const session = useSession();
  const location = useLocation();

  if (session.isPending) {
    return (
      <div className="grid h-full place-items-center" aria-busy="true">
        <Loader2 className="size-6 animate-spin text-subtle" aria-label="Chargement" />
      </div>
    );
  }
  if (session.isError) {
    return (
      <div className="mx-auto max-w-lg p-6">
        <ErrorState message={session.error.message} onRetry={() => session.refetch()} />
      </div>
    );
  }
  if (!session.data) return <Navigate to="/connexion" replace state={{ from: location.pathname + location.search }} />;
  return <Outlet />;
}
