import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Loader2, Save, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm, type UseFormRegister } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router";
import type { Page } from "@/components/data/DataTable";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { useReferentiels } from "@/lib/queries";
import type { FideleFiche, FideleLigne, Ref } from "@/lib/types";
import { z } from "@/lib/zod";

const optionnel = z.string().trim().optional();
const schema = z.object({
  first_name: z.string().trim().min(1, "Le prénom est obligatoire."),
  last_name: z.string().trim().min(1, "Le nom est obligatoire."),
  email: z.union([z.literal(""), z.string().trim().email("Adresse e-mail invalide.")]).optional(),
  eglise: optionnel,
  sexe: optionnel,
  situation_matrimoniale: optionnel,
  birthdate: optionnel,
  phone: optionnel,
  nationalite: optionnel,
  signe: optionnel,
  nbr_enfants: z.string().trim().regex(/^\d{0,2}$/, "Nombre invalide.").optional(),
  eglise_origine: optionnel,
  date_entree: optionnel,
  date_bapteme: optionnel,
  type_bapteme: optionnel,
  lieu_bapteme: optionnel,
  profession: optionnel,
  entreprise: optionnel,
  membre: optionnel,
  type_membre: optionnel,
  departement: optionnel,
  fonction: optionnel,
});
type Valeurs = z.infer<typeof schema>;
type Lien = "conjoint" | "pere" | "mere";

const NOMBRES = new Set(["eglise", "membre", "type_membre", "departement", "fonction", "nbr_enfants"]);

/** Valeurs du formulaire → charge utile API (vide → null, identifiants → nombres). */
function versApi(v: Valeurs, liens: Record<Lien, Ref | null>, creation: boolean) {
  const out: Record<string, unknown> = {};
  for (const [k, val] of Object.entries(v)) {
    if (!creation && (k === "email" || k === "eglise")) continue;
    if (val === undefined) continue;
    out[k] = val === "" ? null : NOMBRES.has(k) ? Number(val) : val;
  }
  if (creation && out.eglise === null) delete out.eglise;
  for (const k of ["conjoint", "pere", "mere"] as Lien[]) out[k] = liens[k]?.id ?? null;
  return out;
}

function depuisFiche(f: FideleFiche): Valeurs {
  const s = (x: unknown) => (x === null || x === undefined ? "" : String(x));
  return {
    first_name: f.first_name, last_name: f.last_name, email: f.email, eglise: s(f.eglise?.id), sexe: s(f.sexe),
    situation_matrimoniale: s(f.situation_matrimoniale), birthdate: s(f.birthdate), phone: s(f.phone),
    nationalite: s(f.nationalite), signe: s(f.signe), nbr_enfants: s(f.nbr_enfants), eglise_origine: s(f.eglise_origine),
    date_entree: s(f.date_entree), date_bapteme: s(f.date_bapteme), type_bapteme: s(f.type_bapteme), lieu_bapteme: s(f.lieu_bapteme),
    profession: s(f.profession), entreprise: s(f.entreprise), membre: s(f.membre ?? 0), type_membre: s(f.type_membre?.id),
    departement: s(f.departement?.id), fonction: s(f.fonction?.id),
  };
}

/** Choix d'un fidèle du périmètre (lien familial) par recherche serveur. */
function FidelePicker({ label, value, onChange, exclure }: { label: string; value: Ref | null; onChange: (r: Ref | null) => void; exclure?: number }) {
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
    <Field label={label} hint="Tapez au moins 2 lettres">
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

function Choix({ name, label, options, register, error, vide = "—" }: {
  name: keyof Valeurs; label: string; options: { id: string | number; name: string }[];
  register: UseFormRegister<Valeurs>; error?: string; vide?: string;
}) {
  return (
    <Field label={label} error={error}>
      {(p) => (
        <Select {...p} className="h-10 w-full" {...register(name)}>
          <option value="">{vide}</option>
          {options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </Select>
      )}
    </Field>
  );
}

export function FideleFormPage() {
  const params = useParams();
  const id = params.id ? Number(params.id) : null;
  const creation = id === null;
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const { data: session } = useSession();
  const ref = useReferentiels();
  const fiche = useQuery({ queryKey: ["fidele", id], queryFn: () => api<FideleFiche>(`/console/fideles/${id}/`), enabled: !creation });
  const [liens, setLiens] = useState<Record<Lien, Ref | null>>({ conjoint: null, pere: null, mere: null });
  const [erreur, setErreur] = useState<string | null>(null);

  const { register, handleSubmit, reset, setError, setValue, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: { membre: "0" },
  });
  const e = formState.errors;

  useEffect(() => {
    if (fiche.data) {
      reset(depuisFiche(fiche.data));
      setLiens({ conjoint: fiche.data.conjoint, pere: fiche.data.pere, mere: fiche.data.mere });
    }
  }, [fiche.data, reset]);

  // Une seule assemblée dans le périmètre : présélectionnée à la création
  useEffect(() => {
    if (creation && ref.data?.eglises_perimetre.length === 1) setValue("eglise", String(ref.data.eglises_perimetre[0].id));
  }, [creation, ref.data, setValue]);

  const envoyer = handleSubmit(async (v) => {
    setErreur(null);
    if (creation && !v.email) {
      setError("email", { message: "L'e-mail est obligatoire (il servira à activer le compte)." });
      return;
    }
    try {
      const r = await api<FideleFiche>(creation ? "/console/fideles/" : `/console/fideles/${id}/`, {
        method: creation ? "POST" : "PATCH",
        body: versApi(v, liens, creation),
      });
      qc.invalidateQueries({ queryKey: ["fideles"] });
      qc.setQueryData(["fidele", r.id], r);
      toast.success(creation ? `${r.nom} a été ajouté(e) au référentiel.` : "Fiche enregistrée.");
      navigate(`/fideles/${r.id}`);
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) {
        for (const [champ, msg] of Object.entries(err.fields)) {
          if (champ in schema.shape) setError(champ as keyof Valeurs, { message: msg });
          else setErreur(msg);
        }
      } else setErreur((err as Error).message);
    }
  });

  if (!creation && fiche.isPending) return <div className="mx-auto max-w-4xl"><Skeleton className="h-96" /></div>;
  if (!creation && fiche.isError) return <div className="mx-auto max-w-lg py-10"><ErrorState message={fiche.error.message} /></div>;
  if (!creation && fiche.data && !fiche.data.droits.update) {
    return <div className="mx-auto max-w-lg py-10"><ErrorState message="Vous n'avez pas le droit de modifier cette fiche." /></div>;
  }
  const r = ref.data;

  return (
    <form onSubmit={envoyer} noValidate className="mx-auto max-w-4xl space-y-5">
      <Link to={creation ? "/fideles" : `/fideles/${id}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground">
        <ArrowLeft className="size-4" /> {creation ? "Fidèles" : "Retour à la fiche"}
      </Link>
      <h1 className="text-xl font-semibold tracking-tight">{creation ? "Ajouter un fidèle" : `Modifier — ${fiche.data?.nom}`}</h1>

      <Card>
        <CardHeader><CardTitle>Identité et compte</CardTitle></CardHeader>
        <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
          <Field label="Prénom" required error={e.first_name?.message}>{(p) => <Input {...p} {...register("first_name")} />}</Field>
          <Field label="Nom" required error={e.last_name?.message}>{(p) => <Input {...p} {...register("last_name")} />}</Field>
          <Field label="E-mail" required={creation} error={e.email?.message}
            hint={creation ? "Le fidèle activera son compte avec « mot de passe oublié »." : "L'e-mail de connexion ne se modifie pas ici."}>
            {(p) => <Input {...p} type="email" disabled={!creation} {...register("email")} />}
          </Field>
          <Field label="Téléphone" error={e.phone?.message} hint="Ex. +225 07 07 07 07 07">{(p) => <Input {...p} type="tel" {...register("phone")} />}</Field>
          <Choix name="sexe" label="Sexe" options={r?.sexes ?? []} register={register} error={e.sexe?.message} />
          <Field label="Date de naissance" error={e.birthdate?.message}>{(p) => <Input {...p} type="date" {...register("birthdate")} />}</Field>
          <Choix name="situation_matrimoniale" label="Situation matrimoniale" options={r?.situations ?? []} register={register} />
          <Field label="Nombre d'enfants" error={e.nbr_enfants?.message}>{(p) => <Input {...p} type="number" min={0} {...register("nbr_enfants")} />}</Field>
          <Field label="Nationalité" error={e.nationalite?.message}>{(p) => <Input {...p} {...register("nationalite")} />}</Field>
          <Field label="Signe particulier" error={e.signe?.message}>{(p) => <Textarea {...p} rows={2} {...register("signe")} />}</Field>
        </div>
      </Card>

      <Card>
        <CardHeader><CardTitle>Vie d'église</CardTitle></CardHeader>
        <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
          {creation ? (
            <Choix name="eglise" label="Assemblée" options={r?.eglises_perimetre ?? []} register={register} error={e.eglise?.message}
              vide={session?.national ? "Sans assemblée" : "Choisir…"} />
          ) : (
            <Field label="Assemblée" hint="Pour changer d'assemblée, utilisez « Transférer » depuis la fiche.">
              {(p) => <Input {...p} value={fiche.data?.eglise?.name ?? "Sans assemblée"} disabled readOnly />}
            </Field>
          )}
          <Choix name="membre" label="Statut" options={(r?.membres ?? []).map((m) => ({ id: String(m.id), name: m.name }))} register={register} vide="—" />
          <Choix name="type_membre" label="Type de membre" options={r?.types_membre ?? []} register={register} />
          <Field label="Date d'entrée">{(p) => <Input {...p} type="date" {...register("date_entree")} />}</Field>
          <Choix name="departement" label="Département" options={r?.departements ?? []} register={register} />
          <Choix name="fonction" label="Fonction" options={r?.fonctions ?? []} register={register} />
          <Field label="Église d'origine">{(p) => <Input {...p} {...register("eglise_origine")} />}</Field>
        </div>
      </Card>

      <Card>
        <CardHeader><CardTitle>Baptême, famille, profession</CardTitle></CardHeader>
        <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
          <Choix name="type_bapteme" label="Type de baptême" options={r?.baptemes ?? []} register={register} />
          <Field label="Date de baptême">{(p) => <Input {...p} type="date" {...register("date_bapteme")} />}</Field>
          <Field label="Lieu de baptême">{(p) => <Input {...p} {...register("lieu_bapteme")} />}</Field>
          <FidelePicker label="Conjoint(e)" value={liens.conjoint} exclure={id ?? undefined} onChange={(v) => setLiens((l) => ({ ...l, conjoint: v }))} />
          <FidelePicker label="Père" value={liens.pere} exclure={id ?? undefined} onChange={(v) => setLiens((l) => ({ ...l, pere: v }))} />
          <FidelePicker label="Mère" value={liens.mere} exclure={id ?? undefined} onChange={(v) => setLiens((l) => ({ ...l, mere: v }))} />
          <Field label="Profession">{(p) => <Input {...p} {...register("profession")} />}</Field>
          <Field label="Entreprise">{(p) => <Input {...p} {...register("entreprise")} />}</Field>
        </div>
      </Card>

      {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
      <div className="sticky bottom-0 -mx-4 flex justify-end gap-2 border-t border-border bg-background/95 px-4 py-3 backdrop-blur sm:mx-0 sm:rounded-lg sm:border">
        <Button variant="outline" asChild><Link to={creation ? "/fideles" : `/fideles/${id}`}>Annuler</Link></Button>
        <Button type="submit" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? <Loader2 className="animate-spin" /> : <Save />}
          {creation ? "Créer la fiche" : "Enregistrer"}
        </Button>
      </div>
    </form>
  );
}
