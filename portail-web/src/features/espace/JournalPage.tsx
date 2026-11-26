import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Search, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Card, Input, Label } from "@/components/ui/primitives";
import { EmptyState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { api, ApiError, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { NoteJournal, Paginated } from "@/lib/types";
import { cn, formatDateTime } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "./EspaceLayout";

const BASE = "/portail/journal";

async function ecrire<T>(chemin: string, method: "POST" | "PATCH" | "DELETE", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

function Editeur({ note, fermer }: { note: Partial<NoteJournal>; fermer: () => void }) {
  const qc = useQueryClient();
  const notifier = useToast();
  const [f, setF] = useState({ titre: note.titre ?? "", texte: note.texte ?? "", references: note.references ?? "" });
  const [erreur, setErreur] = useState<string | null>(null);
  const enregistrer = useMutation({
    mutationFn: () => (note.id ? ecrire(`${BASE}/${note.id}/`, "PATCH", f) : ecrire(`${BASE}/`, "POST", f)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["journal"] });
      notifier("Note enregistrée");
      fermer();
    },
    onError: (e) => setErreur(e instanceof ApiError ? Object.values(e.fields)[0] ?? e.message : (e as Error).message),
  });
  return (
    <form aria-label={note.id ? "Modifier la note" : "Nouvelle note"} className="space-y-3 rounded-(--radius-card) border border-border bg-surface p-4" onSubmit={(e) => { e.preventDefault(); enregistrer.mutate(); }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1"><Label htmlFor="j-titre">Titre (facultatif)</Label><Input id="j-titre" maxLength={160} value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} /></div>
        <div className="space-y-1"><Label htmlFor="j-ref">Références bibliques</Label><Input id="j-ref" maxLength={300} placeholder="Psaume 23 ; Jean 15:5" value={f.references} onChange={(e) => setF({ ...f, references: e.target.value })} /></div>
      </div>
      <div className="space-y-1">
        <Label htmlFor="j-texte">Méditation, prière, ce que Dieu vous dit…</Label>
        <textarea id="j-texte" required rows={6} maxLength={20000} value={f.texte} onChange={(e) => setF({ ...f, texte: e.target.value })}
          className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-foreground" />
      </div>
      {erreur && <p role="alert" className="text-sm text-danger">{erreur}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={enregistrer.isPending || !f.texte.trim()}>Enregistrer</Button>
        <Button type="button" variant="ghost" onClick={fermer}>Annuler</Button>
      </div>
    </form>
  );
}

export default function JournalPage() {
  useTitre("Journal spirituel");
  const ouvert = useEspaceOuvert("journal");
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [saisie, setSaisie] = useState("");
  const [favoris, setFavoris] = useState(false);
  const [edition, setEdition] = useState<Partial<NoteJournal> | null>(null);
  const params = new URLSearchParams({ ...(q ? { q } : {}), ...(favoris ? { favoris: "1" } : {}) });
  const notes = useQuery({ queryKey: ["journal", params.toString()], queryFn: () => api<Paginated<NoteJournal>>(`${BASE}/?${params}`), enabled: ouvert });
  const basculer = useMutation({
    mutationFn: (n: NoteJournal) => ecrire(`${BASE}/${n.id}/`, "PATCH", { favori: !n.favori }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["journal"] }),
  });
  const supprimer = useMutation({
    mutationFn: (n: NoteJournal) => ecrire(`${BASE}/${n.id}/`, "DELETE"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["journal"] }),
  });
  if (!ouvert) return <EspaceFerme titre="Le journal spirituel n'est pas encore ouvert">Il sera disponible ici dès son ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <p className="rounded-lg bg-accent px-4 py-2 text-sm text-primary">Votre journal est strictement privé : ni les pasteurs ni l'administration n'y ont accès.</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setEdition({})}>Nouvelle note</Button>
        <form role="search" className="flex flex-1 gap-2 sm:max-w-xs" onSubmit={(e) => { e.preventDefault(); setQ(saisie.trim()); }}>
          <Input aria-label="Rechercher dans mon journal" placeholder="Rechercher…" value={saisie} onChange={(e) => setSaisie(e.target.value)} />
          <Button type="submit" variant="outline" size="icon" aria-label="Rechercher"><Search /></Button>
        </form>
        <Button variant={favoris ? "subtle" : "ghost"} aria-pressed={favoris} onClick={() => setFavoris(!favoris)}><Star /> Favoris</Button>
        <span className="ml-auto flex gap-1">
          <Button variant="ghost" size="sm" asChild><a href={`/api/v2${BASE}/export/?export=texte`} download><Download /> Texte</a></Button>
          <Button variant="ghost" size="sm" asChild><a href={`/api/v2${BASE}/export/?export=json`} download><Download /> JSON</a></Button>
        </span>
      </div>
      {edition && <Editeur note={edition} fermer={() => setEdition(null)} />}
      <Etat requete={notes} lignes={3}>
        {(d) => d.results.length ? (
          <ul className="space-y-3">
            {d.results.map((n) => (
              <li key={n.id}>
                <Card className="space-y-2 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-semibold text-foreground">{n.titre || "Sans titre"}</h2>
                    <span className="text-xs text-subtle">{formatDateTime(n.created_at)}</span>
                    <span className="ml-auto flex gap-1">
                      <Button variant="ghost" size="icon" aria-pressed={n.favori} aria-label={n.favori ? "Retirer des favoris" : "Ajouter aux favoris"} onClick={() => basculer.mutate(n)}>
                        <Star className={cn(n.favori && "fill-current text-gold-500")} />
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setEdition(n)}>Modifier</Button>
                      <Button variant="ghost" size="icon" aria-label="Supprimer la note" onClick={() => supprimer.mutate(n)}><Trash2 /></Button>
                    </span>
                  </div>
                  {n.references && <p className="text-sm font-medium text-primary">{n.references}</p>}
                  <p className="whitespace-pre-line text-sm text-foreground">{n.texte}</p>
                </Card>
              </li>
            ))}
          </ul>
        ) : <EmptyState title={q || favoris ? "Aucune note trouvée" : "Votre journal est vide"}>Notez vos méditations, vos prières et ce que Dieu vous dit.</EmptyState>}
      </Etat>
    </div>
  );
}
