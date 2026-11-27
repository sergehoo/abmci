import { useMutation } from "@tanstack/react-query";
import { KeyRound, MailCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/primitives";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";

/** Demande du lien de réinitialisation (même parcours que l'application ; réponse identique que le compte existe ou non). */
export default function MotDePasseOubliePage() {
  useTitre("Mot de passe oublié");
  const [email, setEmail] = useState("");
  const demande = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api<{ detail: string }>("/portail/auth/mot-de-passe-oublie/", { method: "POST", body: { email } });
    },
  });

  return (
    <div className="mx-auto max-w-sm space-y-6 py-6">
      <header className="space-y-1 text-center">
        <h1 className="text-2xl font-bold text-foreground">Mot de passe oublié</h1>
        <p className="text-sm text-muted">Recevez par e-mail un lien pour choisir un nouveau mot de passe.</p>
      </header>
      {demande.isSuccess ? (
        <div role="status" className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-6 text-center">
          <MailCheck className="mx-auto size-10 text-primary" aria-hidden />
          <p className="text-sm text-foreground">{demande.data.detail}</p>
          <p className="text-xs text-muted">Pensez à vérifier les courriers indésirables. Le lien est valable 3 jours.</p>
          <Button asChild className="w-full">
            <Link to="/connexion">Retour à la connexion</Link>
          </Button>
        </div>
      ) : (
        <form
          className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-6"
          onSubmit={(e) => {
            e.preventDefault();
            demande.mutate();
          }}
        >
          <div className="space-y-1.5">
            <Label htmlFor="email">E-mail du compte</Label>
            <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          {demande.isError && (
            <p role="alert" className="text-sm text-danger">
              {(demande.error as Error).message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={demande.isPending}>
            <KeyRound /> Envoyer le lien
          </Button>
          <p className="text-center text-sm">
            <Link to="/connexion" className="font-medium text-primary hover:underline">
              Retour à la connexion
            </Link>
          </p>
        </form>
      )}
    </div>
  );
}
