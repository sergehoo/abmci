import { useMutation } from "@tanstack/react-query";
import { MailCheck, UserPlus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, Navigate, useSearchParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/primitives";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useMembre, usePublic, useTitre } from "@/lib/queries";
import type { Assemblee } from "@/lib/types";
import { suiteSure } from "./suite";

type Champs = {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  birthdate: string;
  eglise: string;
  password1: string;
  password2: string;
};

const VIDE: Champs = { first_name: "", last_name: "", email: "", phone: "", birthdate: "", eglise: "", password1: "", password2: "" };

/** Création du compte Alliance Connect depuis le web : mêmes règles et même compte que l'application. */
export default function InscriptionPage() {
  useTitre("Créer un compte");
  const membre = useMembre();
  const [params] = useSearchParams();
  const suite = suiteSure(params.get("suite"));
  const connexion = suite === "/espace" ? "/connexion" : `/connexion?suite=${encodeURIComponent(suite)}`;
  const assemblees = usePublic<Assemblee[]>(["assemblees", ""], "/assemblees/?");
  const [champs, setChamps] = useState<Champs>(VIDE);
  const inscription = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      const { eglise, phone, ...reste } = champs;
      return api<{ detail: string }>("/portail/auth/inscription/", {
        method: "POST",
        body: { ...reste, ...(phone ? { phone } : {}), ...(eglise ? { eglise: Number(eglise) } : {}) },
      });
    },
  });
  const erreurs = inscription.error instanceof ApiError ? inscription.error.fields : {};
  const maj = (cle: keyof Champs) => (e: { target: { value: string } }) => setChamps((c) => ({ ...c, [cle]: e.target.value }));

  if (membre.data) return <Navigate to={suite} replace />;
  if (inscription.isSuccess)
    return (
      <div className="mx-auto max-w-sm space-y-4 py-10 text-center">
        <MailCheck className="mx-auto size-12 text-primary" aria-hidden />
        <h1 className="text-2xl font-bold text-foreground">Vérifiez votre boîte e-mail</h1>
        <p className="text-sm text-muted">{inscription.data.detail}</p>
        <Button asChild className="w-full">
          <Link to={connexion}>Aller à la connexion</Link>
        </Button>
      </div>
    );

  const generale = inscription.isError && Object.keys(erreurs).length === 0 ? (inscription.error as Error).message : erreurs.non_field_errors;
  return (
    <div className="mx-auto max-w-md space-y-6 py-6">
      <header className="space-y-1 text-center">
        <h1 className="text-2xl font-bold text-foreground">Créer un compte</h1>
        <p className="text-sm text-muted">Un seul compte pour le portail et l'application Alliance Connect.</p>
      </header>
      <form
        className="space-y-4 rounded-(--radius-card) border border-border bg-surface p-6"
        onSubmit={(e) => {
          e.preventDefault();
          inscription.mutate();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Champ id="prenom" label="Prénom" erreur={erreurs.first_name}>
            <Input id="prenom" autoComplete="given-name" required maxLength={50} value={champs.first_name} onChange={maj("first_name")} aria-invalid={!!erreurs.first_name} />
          </Champ>
          <Champ id="nom" label="Nom" erreur={erreurs.last_name}>
            <Input id="nom" autoComplete="family-name" required maxLength={150} value={champs.last_name} onChange={maj("last_name")} aria-invalid={!!erreurs.last_name} />
          </Champ>
        </div>
        <Champ id="email" label="E-mail" erreur={erreurs.email}>
          <Input id="email" type="email" autoComplete="email" required value={champs.email} onChange={maj("email")} aria-invalid={!!erreurs.email} />
        </Champ>
        <div className="grid gap-4 sm:grid-cols-2">
          <Champ id="naissance" label="Date de naissance" erreur={erreurs.birthdate}>
            <Input id="naissance" type="date" autoComplete="bday" required value={champs.birthdate} onChange={maj("birthdate")} aria-invalid={!!erreurs.birthdate} />
          </Champ>
          <Champ id="tel" label="Téléphone (facultatif)" erreur={erreurs.phone}>
            <Input id="tel" type="tel" autoComplete="tel" placeholder="07 00 00 00 00" value={champs.phone} onChange={maj("phone")} aria-invalid={!!erreurs.phone} />
          </Champ>
        </div>
        <Champ id="eglise" label="Mon assemblée (facultatif)" erreur={erreurs.eglise}>
          <Select id="eglise" className="h-10 w-full" value={champs.eglise} onChange={maj("eglise")}>
            <option value="">Je ne sais pas encore</option>
            {(assemblees.data ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.nom}
                {a.ville ? ` — ${a.ville}` : ""}
              </option>
            ))}
          </Select>
        </Champ>
        <Champ id="mdp1" label="Mot de passe" erreur={erreurs.password1}>
          <Input id="mdp1" type="password" autoComplete="new-password" required minLength={8} value={champs.password1} onChange={maj("password1")} aria-invalid={!!erreurs.password1} />
        </Champ>
        <Champ id="mdp2" label="Confirmer le mot de passe" erreur={erreurs.password2}>
          <Input id="mdp2" type="password" autoComplete="new-password" required minLength={8} value={champs.password2} onChange={maj("password2")} aria-invalid={!!erreurs.password2} />
        </Champ>
        {generale && (
          <p role="alert" className="text-sm text-danger">
            {generale}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={inscription.isPending}>
          <UserPlus /> Créer mon compte
        </Button>
        <p className="text-center text-sm text-muted">
          Déjà inscrit ?{" "}
          <Link to={connexion} className="font-medium text-primary hover:underline">
            Se connecter
          </Link>
        </p>
      </form>
    </div>
  );
}

function Champ({ id, label, erreur, children }: { id: string; label: string; erreur?: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {erreur && <p className="text-xs text-danger">{erreur}</p>}
    </div>
  );
}
