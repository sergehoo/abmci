import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, LogIn } from "lucide-react";
import { useForm } from "react-hook-form";
import { Navigate, useLocation } from "react-router";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/primitives";
import { useLogin, useSession } from "./session";

// CSP stricte (aucun eval) : zod sans compilation à la volée, sinon il sonde Function("") et le navigateur
// journalise une violation de sécurité
z.config({ jitless: true });

const schema = z.object({
  email: z.string().trim().min(1, "Saisissez votre e-mail ou identifiant."),
  password: z.string().min(1, "Saisissez votre mot de passe."),
});
type Values = z.infer<typeof schema>;

export function LoginPage() {
  const session = useSession();
  const login = useLogin();
  const location = useLocation();
  const next = (location.state as { from?: string } | null)?.from ?? "/";
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  if (session.data) return <Navigate to={next} replace />;

  return (
    <main className="grid min-h-full place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <img src="/console/icons/icon-192.png" alt="" className="size-14" />
          <div>
            <h1 className="text-xl font-semibold">Administration Alliance Connect</h1>
            <p className="mt-1 text-sm text-muted">Espace réservé aux responsables autorisés</p>
          </div>
        </div>
        <form
          noValidate
          onSubmit={handleSubmit((v) => login.mutate(v))}
          className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-6"
        >
          <div className="space-y-1.5">
            <Label htmlFor="email">E-mail ou identifiant</Label>
            <Input
              id="email"
              type="text"
              autoComplete="username"
              autoFocus
              aria-invalid={!!formState.errors.email}
              aria-describedby={formState.errors.email ? "email-err" : undefined}
              {...register("email")}
            />
            {formState.errors.email && (
              <p id="email-err" className="text-xs text-danger">
                {formState.errors.email.message}
              </p>
            )}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="password">Mot de passe</Label>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              aria-invalid={!!formState.errors.password}
              aria-describedby={formState.errors.password ? "password-err" : undefined}
              {...register("password")}
            />
            {formState.errors.password && (
              <p id="password-err" className="text-xs text-danger">
                {formState.errors.password.message}
              </p>
            )}
          </div>
          {login.error && (
            <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">
              {login.error.message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={login.isPending}>
            {login.isPending ? <Loader2 className="animate-spin" /> : <LogIn />}
            Se connecter
          </Button>
          <p className="text-center text-xs text-subtle">
            <a className="underline-offset-2 hover:underline" href="/accounts/password/reset/">
              Mot de passe oublié ?
            </a>
          </p>
        </form>
      </div>
    </main>
  );
}
