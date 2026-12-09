import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ImagePlus, Loader2, Save, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams } from "react-router";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, apiForm, ApiError } from "@/lib/api";
import { useReferentiels } from "@/lib/queries";
import type { EvenementDetail } from "@/lib/types";
import { depuisSaisieLocale, versSaisieLocale } from "@/lib/utils";
import { z } from "@/lib/zod";
import { useTypesEvenement } from "./EvenementsPage";

const JOURS = [["MO", "Lun"], ["TU", "Mar"], ["WE", "Mer"], ["TH", "Jeu"], ["FR", "Ven"], ["SA", "Sam"], ["SU", "Dim"]] as const;

const schema = z
  .object({
    titre: z.string().trim().min(2, "Le titre est obligatoire."),
    eglise: z.string(),
    type: z.string(),
    lieu: z.string().trim().min(2, "Le lieu est obligatoire."),
    description: z.string(),
    date_debut: z.string().min(1, "Date de début obligatoire."),
    date_fin: z.string().min(1, "Date de fin obligatoire."),
    is_recurrent: z.boolean(),
    public: z.boolean(),
    frequence: z.string(),
    end_recurrence: z.string(),
  })
  .refine((v) => !v.date_debut || !v.date_fin || new Date(v.date_fin) >= new Date(v.date_debut), { message: "La fin doit suivre le début.", path: ["date_fin"] })
  .refine((v) => !v.is_recurrent || v.frequence, { message: "Choisissez la fréquence.", path: ["frequence"] });
type Valeurs = z.infer<typeof schema>;

export function EvenementFormPage() {
  const params = useParams();
  const id = params.id ? Number(params.id) : null;
  const creation = id === null;
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const { data: session } = useSession();
  const ref = useReferentiels();
  const types = useTypesEvenement();
  const ev = useQuery({ queryKey: ["evenement", id], queryFn: () => api<EvenementDetail>(`/console/evenements/${id}/`), enabled: !creation });
  const [jours, setJours] = useState<Set<string>>(new Set());
  const [erreur, setErreur] = useState<string | null>(null);
  // Bannière : envoyée après l'enregistrement de l'événement (point d'accès dédié, image réencodée côté serveur)
  const [banniere, setBanniere] = useState<File | null>(null);
  const [retirerBanniere, setRetirerBanniere] = useState(false);
  const [inviter, setInviter] = useState(false);
  const [apercu, setApercu] = useState<string | null>(null);
  useEffect(() => {
    if (!banniere) { setApercu(null); return; }
    const url = URL.createObjectURL(banniere);
    setApercu(url);
    return () => URL.revokeObjectURL(url);
  }, [banniere]);
  const choisirBanniere = (f: File | null) => {
    if (f && f.size > 8 * 1024 * 1024) { setErreur("Bannière limitée à 8 Mo."); return; }
    if (f && !["image/jpeg", "image/png", "image/webp"].includes(f.type)) { setErreur("Bannière : JPEG, PNG ou WebP."); return; }
    setErreur(null);
    setBanniere(f);
    if (f) setRetirerBanniere(false);
  };
  const banniereAffichee = apercu ?? (retirerBanniere ? null : ev.data?.banner ?? null);
  const { register, handleSubmit, reset, watch, setError, setValue, formState } = useForm<Valeurs>({
    resolver: zodResolver(schema),
    defaultValues: { is_recurrent: false, public: false, frequence: "", eglise: "", type: "", description: "", end_recurrence: "" },
  });
  const e = formState.errors;
  const recurrent = watch("is_recurrent");
  const frequence = watch("frequence");

  useEffect(() => {
    if (ev.data) {
      const [freq, j] = (ev.data.recurrence_rule ?? "").split(":");
      reset({
        titre: ev.data.titre, eglise: ev.data.eglise ? String(ev.data.eglise.id) : "", type: ev.data.type ? String(ev.data.type.id) : "",
        lieu: ev.data.lieu, description: ev.data.description, date_debut: versSaisieLocale(ev.data.date_debut),
        date_fin: versSaisieLocale(ev.data.date_fin), is_recurrent: ev.data.is_recurrent, public: ev.data.public, frequence: freq ?? "",
        end_recurrence: versSaisieLocale(ev.data.end_recurrence),
      });
      setJours(new Set((j ?? "").split(",").filter(Boolean)));
    }
  }, [ev.data, reset]);
  useEffect(() => {
    if (creation && ref.data?.eglises_perimetre.length === 1) setValue("eglise", String(ref.data.eglises_perimetre[0].id));
  }, [creation, ref.data, setValue]);

  const envoyer = handleSubmit(async (v) => {
    setErreur(null);
    const regle = v.is_recurrent ? (v.frequence === "WEEKLY" && jours.size ? `WEEKLY:${[...jours].join(",")}` : v.frequence) : null;
    const body: Record<string, unknown> = {
      titre: v.titre, type: v.type ? Number(v.type) : null, lieu: v.lieu, description: v.description,
      date_debut: depuisSaisieLocale(v.date_debut), date_fin: depuisSaisieLocale(v.date_fin), is_recurrent: v.is_recurrent,
      recurrence_rule: regle, end_recurrence: v.is_recurrent ? depuisSaisieLocale(v.end_recurrence) : null,
      public: v.public,
    };
    if (creation) body.eglise = v.eglise ? Number(v.eglise) : null;
    try {
      let r = await api<EvenementDetail>(creation ? "/console/evenements/" : `/console/evenements/${id}/`, { method: creation ? "POST" : "PATCH", body });
      try {
        if (banniere) {
          const form = new FormData();
          form.append("banner", banniere);
          r = await apiForm<EvenementDetail>(`/console/evenements/${r.id}/banniere/`, form);
        } else if (retirerBanniere && r.banner) {
          r = await api<EvenementDetail>(`/console/evenements/${r.id}/banniere/`, { method: "DELETE" });
        }
      } catch (errBanniere) {
        toast.error(`Événement enregistré, mais la bannière n'a pas pu l'être : ${(errBanniere as Error).message}`);
      }
      qc.invalidateQueries({ queryKey: ["evenements"] });
      qc.invalidateQueries({ queryKey: ["evenements-calendrier"] });
      qc.setQueryData(["evenement", r.id], r);
      toast.success(creation ? (r.is_recurrent ? "Événement créé : les dates de la série sont générées." : "Événement créé.") : "Événement enregistré.");
      navigate(inviter ? `/evenements/${r.id}?onglet=invitations` : `/evenements/${r.id}`);
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) {
        for (const [champ, msg] of Object.entries(err.fields)) {
          const cible = champ === "recurrence_rule" ? "frequence" : champ;
          if (cible in schema.shape || cible === "frequence") setError(cible as keyof Valeurs, { message: msg });
          else setErreur(msg);
        }
      } else setErreur((err as Error).message);
    }
  });

  if (!creation && ev.isPending) return <div className="mx-auto max-w-3xl"><Skeleton className="h-96" /></div>;
  if (!creation && ev.isError) return <div className="mx-auto max-w-lg py-10"><ErrorState message={ev.error.message} /></div>;
  if (!creation && ev.data && !ev.data.droits.update) return <div className="mx-auto max-w-lg py-10"><ErrorState message="Vous n'avez pas le droit de modifier cet événement." /></div>;

  return (
    <form onSubmit={envoyer} noValidate className="mx-auto max-w-3xl space-y-5">
      <Link to={creation ? "/evenements" : `/evenements/${id}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground"><ArrowLeft className="size-4" /> {creation ? "Agenda" : "Retour à l'événement"}</Link>
      <h1 className="text-xl font-semibold tracking-tight">{creation ? "Nouvel événement" : `Modifier — ${ev.data?.titre}`}</h1>
      <Card>
        <CardHeader><CardTitle>Informations</CardTitle></CardHeader>
        <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
          <Field label="Titre" required error={e.titre?.message} className="sm:col-span-2">{(p) => <Input {...p} {...register("titre")} />}</Field>
          {creation ? (
            <Field label="Assemblée" error={e.eglise?.message}>
              {(p) => (
                <Select {...p} className="h-10 w-full" {...register("eglise")}>
                  <option value="">{session?.national ? "Toutes les assemblées (national)" : "Choisir…"}</option>
                  {ref.data?.eglises_perimetre.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                </Select>
              )}
            </Field>
          ) : (
            <Field label="Assemblée">{(p) => <Input {...p} value={ev.data?.eglise?.name ?? "Toutes les assemblées"} disabled readOnly />}</Field>
          )}
          <Field label="Type">
            {(p) => (
              <Select {...p} className="h-10 w-full" {...register("type")}>
                <option value="">—</option>
                {types.data?.types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Lieu" required error={e.lieu?.message} className="sm:col-span-2">{(p) => <Input {...p} {...register("lieu")} />}</Field>
          <Field label="Début" required error={e.date_debut?.message}>{(p) => <Input {...p} type="datetime-local" {...register("date_debut")} />}</Field>
          <Field label="Fin" required error={e.date_fin?.message}>{(p) => <Input {...p} type="datetime-local" {...register("date_fin")} />}</Field>
          <Field label="Description" className="sm:col-span-2">{(p) => <Textarea {...p} rows={4} {...register("description")} />}</Field>
        </div>
      </Card>
      <Card>
        <CardHeader><CardTitle>Bannière</CardTitle></CardHeader>
        <div className="space-y-3 px-5 pb-5">
          {banniereAffichee ? (
            <img src={banniereAffichee} alt="Aperçu de la bannière" className="aspect-[1420/560] w-full rounded-lg border border-border object-cover" />
          ) : (
            <div className="grid aspect-[1420/560] w-full place-items-center rounded-lg border border-dashed border-border text-sm text-muted">Aucune bannière</div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" asChild>
              <label className="cursor-pointer">
                <ImagePlus /> {banniereAffichee ? "Remplacer l'image" : "Choisir une image"}
                <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Bannière de l'événement"
                  onChange={(x) => { choisirBanniere(x.target.files?.[0] ?? null); x.target.value = ""; }} />
              </label>
            </Button>
            {banniereAffichee && (
              <Button type="button" variant="ghost" onClick={() => { setBanniere(null); setRetirerBanniere(!!ev.data?.banner); }}><Trash2 /> Retirer</Button>
            )}
            {banniere && <span className="text-xs text-subtle">{banniere.name} — enregistrée avec l'événement</span>}
          </div>
          <p className="text-xs text-subtle">JPEG, PNG ou WebP, 8 Mo au plus. Format paysage conseillé (environ 1420 × 560) : l'image est affichée recadrée dans l'application et sur le portail.{!creation && ev.data?.is_recurrent ? " Sur l'événement d'origine d'une série, les dates qui partageaient la bannière suivent." : ""}</p>
        </div>
      </Card>
      <Card>
        <CardHeader><CardTitle>Portail public</CardTitle></CardHeader>
        <div className="space-y-1 px-5 pb-5">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4 accent-(--primary)" {...register("public")} />
            Publier sur le portail public
          </label>
          <p className="text-xs text-subtle">
            Visible sans compte et partageable (titre, dates, lieu, description, bannière). Pour une série, publier l'événement d'origine publie toutes ses dates.
          </p>
        </div>
      </Card>
      <Card>
        <CardHeader><CardTitle>Invitations et mobilisation</CardTitle></CardHeader>
        <div className="space-y-1 px-5 pb-5">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4 accent-(--primary)" checked={inviter} onChange={(e) => setInviter(e.target.checked)} />
            Préparer les invitations après l'enregistrement
          </label>
          <p className="text-xs text-subtle">
            Membres (groupes, départements, assemblées, toute la communauté) et invités externes par e-mail, message et verset, rappels automatiques, suivi des réponses et des présences.
          </p>
        </div>
      </Card>
      <Card>
        <CardHeader><CardTitle>Répétition</CardTitle></CardHeader>
        <div className="space-y-4 px-5 pb-5">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4 accent-(--primary)" {...register("is_recurrent")} disabled={!creation && ev.data?.is_recurrent} />
            Événement récurrent {!creation && ev.data?.is_recurrent && <span className="text-xs text-subtle">(série déjà générée)</span>}
          </label>
          {recurrent && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Fréquence" required error={e.frequence?.message}>
                {(p) => (
                  <Select {...p} className="h-10 w-full" {...register("frequence")}>
                    <option value="">Choisir…</option>
                    {types.data?.regles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </Select>
                )}
              </Field>
              <Field label="Jusqu'au" error={e.end_recurrence?.message} hint="Par défaut : un an (deux ans au plus)">{(p) => <Input {...p} type="datetime-local" {...register("end_recurrence")} />}</Field>
              {frequence === "WEEKLY" && (
                <fieldset className="sm:col-span-2">
                  <legend className="mb-1.5 text-sm font-medium">Jours</legend>
                  <div className="flex flex-wrap gap-1.5">
                    {JOURS.map(([code, label]) => (
                      <button key={code} type="button" aria-pressed={jours.has(code)}
                        onClick={() => setJours((s) => { const n = new Set(s); if (n.has(code)) n.delete(code); else n.add(code); return n; })}
                        className={`rounded-lg border px-3 py-1.5 text-sm ${jours.has(code) ? "border-primary bg-accent text-primary" : "border-border text-muted"}`}>{label}</button>
                    ))}
                  </div>
                  <p className="mt-1 text-xs text-subtle">Sans jour choisi : le jour de la date de début.</p>
                </fieldset>
              )}
            </div>
          )}
        </div>
      </Card>
      {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
      <div className="flex justify-end gap-2">
        <Button variant="outline" asChild><Link to={creation ? "/evenements" : `/evenements/${id}`}>Annuler</Link></Button>
        <Button type="submit" disabled={formState.isSubmitting}>{formState.isSubmitting ? <Loader2 className="animate-spin" /> : <Save />}{creation ? "Créer" : "Enregistrer"}</Button>
      </div>
    </form>
  );
}
