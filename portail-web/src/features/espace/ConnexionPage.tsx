import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LogIn } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { LiensApplication } from "@/app/Layout";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/primitives";
import { api, ensureCsrf } from "@/lib/api";
import { useMembre, useTitre } from "@/lib/queries";
import type { Membre } from "@/lib/types";
import { suiteSure } from "./suite";


export default function ConnexionPage() {
  useTitre("Connexion");
  const [params] = useSearchParams();
  const suite = suiteSure(params.get("suite"));
  const navigate = useNavigate();
  const qc = useQueryClient();
  const membre = useMembre();
  const [email, setEmail] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const connexion = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<{ membre: Membre }>("/portail/auth/connexion/", { method: "POST", body: { email, password: motDePasse } });
    },
    onSuccess: (r) => {
      qc.setQueryData(["membre"], r.membre);
      navigate(suite, { replace: true });
    },
  });

  if (membre.data) return <Navigate to={suite} replace />;
  return (
    <div className="mx-auto max-w-sm space-y-6 py-6">
      <header className="space-y-1 text-center">
        <h1 className="text-2xl font-bold text-foreground">Mon espace</h1>
        <p className="text-sm text-muted">Connectez-vous avec le compte de l'application Alliance Connect.</p>
      </header>
      <form
        className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-6"
        onSubmit={(e) => {
          e.preventDefault();
          connexion.mutate();
        }}
      >
        <div className="space-y-1.5">
          <Label htmlFor="email">E-mail</Label>
          <Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="mdp">Mot de passe</Label>
          <Input id="mdp" type="password" autoComplete="current-password" required value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)} />
        </div>
        {connexion.isError && (
          <p role="alert" className="text-sm text-danger">
            {(connexion.error as Error).message}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={connexion.isPending}>
          <LogIn /> Se connecter
        </Button>
        <p className="text-center text-sm">
          <Link to="/mot-de-passe-oublie" className="font-medium text-primary hover:underline">
            Mot de passe oublié ?
          </Link>
        </p>
      </form>
      <p className="text-center text-sm text-muted">
        Pas encore de compte ?{" "}
        <Link to={`/inscription${suite !== "/espace" ? `?suite=${encodeURIComponent(suite)}` : ""}`} className="font-medium text-primary hover:underline">
          Créer un compte
        </Link>
      </p>
      <div className="flex justify-center">
        <LiensApplication titre="Disponible aussi dans l'application" />
      </div>
    </div>
  );
}
