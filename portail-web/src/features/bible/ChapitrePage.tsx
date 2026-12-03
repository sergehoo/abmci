import { useQuery } from "@tanstack/react-query";
import { BookmarkPlus, ChevronLeft, ChevronRight, Columns2, Copy, Highlighter, Link2, Minus, NotebookPen, Plus, Search, Share2, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { partager, urlAbsolue } from "@/lib/partage";
import { useMembre, usePublic, useTitre } from "@/lib/queries";
import type { LivreBible } from "@/lib/types";
import {
  COULEURS,
  type Chapitre2,
  type Comparaison,
  type Reference,
  memoriserTaille,
  nouvelId,
  tailleLue,
  useEditions,
  useEtatPerso,
  useSynchroniser,
} from "./bible2";
import { CarteBibliqueEditeur } from "@/features/partage/CarteBibliqueEditeur";
import { copierTexte, plages } from "@/features/partage/partage";
import { cheminChapitre, memoriser } from "./lecture";

/** Actions sur un verset : copier, partager, références croisées ; pour les membres : surligner, favori, note. */
function ActionsVerset({
  c,
  numero,
  connecte,
  surlignage,
  favori,
  onFermer,
  onCarte,
}: {
  c: Chapitre2;
  numero: number;
  connecte: boolean;
  onCarte: () => void;
  surlignage?: { uuid: string; couleur: string };
  favori?: { uuid: string };
  onFermer: () => void;
}) {
  const notifier = useToast();
  const sync = useSynchroniser();
  const [note, setNote] = useState("");
  const [refsOuvertes, setRefsOuvertes] = useState(false);
  const verset = c.versets.find((v) => v.numero === numero)!;
  const reference = `${c.nom} ${c.chapitre}:${numero}`;
  const refs = useQuery({
    queryKey: ["bible2", "refs", c.version, c.livre, c.chapitre, numero],
    queryFn: () => api<{ source: string; references: Reference[] }>(`/bible/references/?version=${c.version}&livre=${c.livre}&chapitre=${c.chapitre}&verset=${numero}`),
    enabled: refsOuvertes,
  });
  const maintenant = () => new Date().toISOString();
  const base = { version: c.version, livre: c.livre, chapitre: c.chapitre, verset: numero };
  const surligner = (couleur: string | null) =>
    sync.mutate(
      { surlignages: [{ ...base, uuid: surlignage?.uuid ?? nouvelId(), modifie_le: maintenant(), couleur: couleur ?? "jaune", supprime: couleur === null }] },
      { onSuccess: () => notifier(couleur ? "Verset surligné" : "Surlignage retiré") },
    );
  return (
    <div role="dialog" aria-label={`Actions sur ${reference}`} className="sticky bottom-4 z-20 space-y-3 rounded-2xl border border-border bg-surface p-4 shadow-xl">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-foreground">{reference}</p>
        <Button variant="ghost" size="icon" aria-label="Fermer" onClick={onFermer}>
          <X />
        </Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          onClick={async () => {
            const ok = await copierTexte(`« ${verset.texte.trim()} » ${reference} (${c.version})`);
            notifier(ok ? "Verset copié" : "Copie impossible dans ce navigateur.");
          }}
        >
          <Copy /> Copier
        </Button>
        <Button
          variant="outline"
          onClick={async () => {
            if (connecte) return onCarte(); // carte biblique puis panneau de partage universel
            const url = urlAbsolue(`/portail${cheminChapitre({ version: c.version, livre: c.nom, chapitre: c.chapitre })}#v${numero}`);
            if ((await partager({ titre: reference, texte: `« ${verset.texte.trim()} » ${reference}`, url })) === "copie") notifier("Lien copié");
          }}
        >
          <Share2 /> Partager
        </Button>
        <Button variant="outline" aria-expanded={refsOuvertes} onClick={() => setRefsOuvertes((o) => !o)}>
          <Link2 /> Références croisées
        </Button>
      </div>
      {connecte ? (
        <div className="space-y-2 border-t border-border pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <Highlighter className="size-4 text-muted" aria-hidden />
            {Object.entries(COULEURS).map(([nom, fond]) => (
              <button
                key={nom}
                type="button"
                aria-label={`Surligner en ${nom}`}
                aria-pressed={surlignage?.couleur === nom}
                className="size-8 rounded-full border border-border aria-pressed:ring-2 aria-pressed:ring-primary"
                style={{ background: fond }}
                onClick={() => surligner(nom)}
              />
            ))}
            {surlignage && (
              <Button variant="ghost" size="sm" onClick={() => surligner(null)}>
                Retirer
              </Button>
            )}
            <Button
              variant={favori ? "subtle" : "outline"}
              size="sm"
              onClick={() =>
                sync.mutate(
                  { favoris: [{ ...base, uuid: favori?.uuid ?? nouvelId(), modifie_le: maintenant(), supprime: !!favori }] },
                  { onSuccess: () => notifier(favori ? "Retiré des favoris" : "Ajouté aux favoris") },
                )
              }
            >
              <BookmarkPlus /> {favori ? "Favori" : "Ajouter aux favoris"}
            </Button>
          </div>
          <div className="flex gap-2">
            <input
              aria-label="Note privée"
              placeholder="Note privée sur ce verset…"
              className="h-10 flex-1 rounded-lg border border-border bg-surface px-3 text-sm"
              value={note}
              maxLength={2000}
              onChange={(e) => setNote(e.target.value)}
            />
            <Button
              disabled={!note.trim()}
              onClick={() =>
                sync.mutate(
                  { notes: [{ ...base, uuid: nouvelId(), modifie_le: maintenant(), texte: note.trim(), supprime: false }] },
                  {
                    onSuccess: () => {
                      setNote("");
                      notifier("Note enregistrée (visible par vous seul)");
                    },
                  },
                )
              }
            >
              <NotebookPen /> Noter
            </Button>
          </div>
        </div>
      ) : (
        <p className="border-t border-border pt-3 text-sm text-muted">
          <Link to="/connexion" className="font-medium text-primary hover:underline">
            Connectez-vous
          </Link>{" "}
          pour surligner, noter et retrouver vos favoris sur tous vos appareils.
        </p>
      )}
      {refsOuvertes && (
        <div className="max-h-64 space-y-2 overflow-y-auto border-t border-border pt-3 text-sm">
          {refs.data?.references.length ? (
            <>
              {refs.data.references.map((r, i) => (
                <Link
                  key={i}
                  to={`${cheminChapitre({ version: c.version, livre: r.nom, chapitre: r.chapitre })}#v${r.verset}`}
                  onClick={onFermer}
                  className="block rounded-lg px-2 py-1.5 hover:bg-surface-muted"
                >
                  <span className="font-medium text-primary">
                    {r.nom} {r.chapitre}:{r.verset}
                    {r.verset_fin ? `-${r.verset_fin}` : ""}
                  </span>{" "}
                  <span className="text-muted">{r.texte.slice(0, 140)}</span>
                </Link>
              ))}
              <p className="text-xs text-subtle">Source : {refs.data.source}</p>
            </>
          ) : (
            <p className="text-muted">{refs.isPending ? "Recherche…" : "Aucune référence croisée."}</p>
          )}
        </div>
      )}
    </div>
  );
}

export default function ChapitrePage() {
  const { version = "", livre = "", chapitre: brut = "" } = useParams();
  const chapitre = Number(brut);
  const navigate = useNavigate();
  const editions = useEditions();
  const livres = usePublic<LivreBible[]>(["bible", "livres", version], `/bible/${encodeURIComponent(version)}/livres/`);
  const requete = useQuery({
    queryKey: ["bible2", version, livre, chapitre],
    queryFn: ({ signal }) => api<Chapitre2>(`/bible/${encodeURIComponent(version)}/${encodeURIComponent(livre)}/${chapitre}/`, { signal }),
  });
  const [comparer, setComparer] = useState("");
  const comparaison = useQuery({
    queryKey: ["bible2", "comparer", version, comparer, livre, chapitre],
    queryFn: () => api<Comparaison>(`/bible/comparer/?versions=${version},${comparer}&livre=${encodeURIComponent(livre)}&chapitre=${chapitre}`),
    enabled: !!comparer,
  });
  const membre = useMembre();
  const notifier = useToast();
  const connecte = !!membre.data;
  const perso = useEtatPerso(connecte);
  const [taille, setTaille] = useState(tailleLue);
  // Versets choisis (un clic ajoute ou retire) : actions d'un verset, ou carte biblique de plusieurs versets
  const [selection, setSelection] = useState<number[]>([]);
  const [carte, setCarte] = useState(false);
  const basculer = (n: number) => setSelection((s) => (s.includes(n) ? s.filter((x) => x !== n) : [...s, n]));
  const titre = requete.data ? `${requete.data.nom} ${chapitre} (${version})` : `${livre} ${chapitre} (${version})`;
  useTitre(titre);
  useEffect(() => {
    if (requete.data) memoriser({ version, livre, chapitre });
    if (requete.data && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: "center" });
  }, [requete.data, version, livre, chapitre]);
  useEffect(() => setSelection([]), [version, livre, chapitre]);
  const marques = useMemo(() => {
    const code = requete.data?.livre;
    const dans = <T extends { livre: string; chapitre: number; version: string; supprime: boolean }>(l?: T[]) =>
      (l ?? []).filter((x) => !x.supprime && x.livre === code && x.chapitre === chapitre && (!x.version || x.version === version));
    return {
      surlignages: new Map(dans(perso.data?.surlignages).map((s) => [s.verset, s])),
      favoris: new Map(dans(perso.data?.favoris).map((f) => [f.verset, f])),
      notes: dans(perso.data?.notes),
    };
  }, [perso.data, requete.data, chapitre, version]);
  const nbChapitres = livres.data?.find((l) => l.livre === livre)?.chapitres ?? 0;
  const changerTaille = (t: number) => {
    const n = Math.min(28, Math.max(14, t));
    setTaille(n);
    memoriserTaille(n);
  };
  const autres = (editions.data ?? []).filter((e) => e.disponible && e.code !== version);

  return (
    <article className="mx-auto max-w-4xl space-y-6">
      <nav aria-label="Fil d'Ariane" className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
        <span>
          <Link to="/bible" className="hover:underline">
            Bible
          </Link>{" "}
          / <span className="text-foreground">{requete.data?.nom ?? livre}</span>
        </span>
        <Link to={`/bible/recherche?version=${version}`} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
          <Search className="size-4" aria-hidden /> Rechercher
        </Link>
      </nav>
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Version" value={version} onChange={(e) => navigate(cheminChapitre({ version: e.target.value, livre, chapitre }))}>
          {(editions.data ?? [{ code: version, nom: version, disponible: true } as never]).filter((e) => e.disponible).map((e) => (
            <option key={e.code} value={e.code}>
              {e.code} — {e.nom}
            </option>
          ))}
        </Select>
        <Select aria-label="Livre" value={livre} onChange={(e) => navigate(cheminChapitre({ version, livre: e.target.value, chapitre: 1 }))}>
          {(livres.data ?? [{ livre, chapitres: chapitre }]).map((l) => (
            <option key={l.livre} value={l.livre}>
              {l.livre}
            </option>
          ))}
        </Select>
        <Select aria-label="Chapitre" value={String(chapitre)} onChange={(e) => navigate(cheminChapitre({ version, livre, chapitre: Number(e.target.value) }))}>
          {Array.from({ length: Math.max(nbChapitres, chapitre) }, (_, i) => (
            <option key={i} value={i + 1}>
              {i + 1}
            </option>
          ))}
        </Select>
        <span className="flex items-center gap-1">
          <Columns2 className="size-4 text-muted" aria-hidden />
          <Select aria-label="Comparer avec" value={comparer} onChange={(e) => setComparer(e.target.value)}>
            <option value="">Comparer avec…</option>
            {autres.map((e) => (
              <option key={e.code} value={e.code}>
                {e.code} — {e.nom}
              </option>
            ))}
          </Select>
        </span>
        <span className="ml-auto flex items-center gap-1" role="group" aria-label="Taille du texte">
          <Button variant="ghost" size="icon" aria-label="Réduire le texte" onClick={() => changerTaille(taille - 2)}>
            <Minus />
          </Button>
          <span className="w-8 text-center text-sm text-muted">{taille}</span>
          <Button variant="ghost" size="icon" aria-label="Agrandir le texte" onClick={() => changerTaille(taille + 2)}>
            <Plus />
          </Button>
        </span>
      </div>
      <Etat requete={requete} lignes={8}>
        {(c) => (
          <>
            <h1 className="text-3xl font-bold text-foreground">
              {c.nom} {c.chapitre}
            </h1>
            {comparer && comparaison.data ? (
              <div className="overflow-x-auto">
                <table className="w-full border-separate border-spacing-y-2" style={{ fontSize: taille }}>
                  <thead className="text-left text-sm text-muted">
                    <tr>
                      {comparaison.data.versions.map((v) => (
                        <th key={v.code} className="w-1/2 px-2 font-semibold">
                          {v.nom}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {comparaison.data.lignes.map((l) => (
                      <tr key={l.verset} id={`v${l.verset}`} className="align-top">
                        {comparaison.data.versions.map((v) => (
                          <td key={v.code} className="rounded-lg bg-surface px-2 py-1.5 leading-relaxed">
                            {l.textes[v.code]?.numero && <sup className="mr-1 text-xs font-semibold text-primary">{l.textes[v.code].numero}</sup>}
                            {l.textes[v.code]?.texte || <span className="text-sm text-subtle">—</span>}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="text-xs text-subtle">Versets alignés malgré les différences de numérotation entre éditions.</p>
              </div>
            ) : (
              <div className="space-y-1 leading-relaxed text-foreground" style={{ fontSize: taille }}>
                {c.versets.map((v) => {
                  const s = marques.surlignages.get(v.numero);
                  const notes = marques.notes.filter((n) => n.verset === v.numero);
                  return (
                    <p
                      key={v.numero}
                      id={`v${v.numero}`}
                      className={`scroll-mt-24 cursor-pointer rounded-lg px-1 py-0.5 target:bg-accent ${selection.includes(v.numero) ? "ring-2 ring-primary/50" : ""}`}
                      style={s ? { background: COULEURS[s.couleur] } : undefined}
                      onClick={() => basculer(v.numero)}
                      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && basculer(v.numero)}
                      tabIndex={0}
                      aria-pressed={selection.includes(v.numero)}
                      aria-label={`Verset ${v.numero}`}
                    >
                      <sup className="mr-1 text-xs font-semibold text-primary">{v.numero}</sup>
                      {v.texte}
                      {marques.favoris.has(v.numero) && <BookmarkPlus className="ml-1 inline size-4 text-primary" aria-label="Favori" />}
                      {notes.map((n) => (
                        <span key={n.uuid} className="mt-1 block rounded-md bg-surface-muted px-2 py-1 text-sm text-muted">
                          <NotebookPen className="mr-1 inline size-3.5" aria-hidden />
                          {n.texte}
                        </span>
                      ))}
                    </p>
                  );
                })}
              </div>
            )}
            {selection.length === 1 && !comparer && (
              <ActionsVerset
                c={c}
                numero={selection[0]}
                connecte={connecte}
                surlignage={marques.surlignages.get(selection[0])}
                favori={marques.favoris.get(selection[0])}
                onFermer={() => setSelection([])}
                onCarte={() => setCarte(true)}
              />
            )}
            {selection.length > 1 && !comparer && (
              <div role="region" aria-label="Versets choisis" className="sticky bottom-4 z-20 flex flex-wrap items-center gap-2 rounded-2xl border border-border bg-surface p-3 shadow-xl">
                <p className="flex-1 font-semibold text-foreground">{selection.length} versets · {c.nom} {c.chapitre}:{plages(selection)}</p>
                <Button variant="outline" onClick={async () => {
                  const choisis = c.versets.filter((v) => selection.includes(v.numero));
                  const ok = await copierTexte(`« ${choisis.map((v) => v.texte.trim()).join(" ")} » ${c.nom} ${c.chapitre}:${plages(selection)} (${c.version})`);
                  notifier(ok ? "Versets copiés" : "Copie impossible dans ce navigateur.");
                  if (ok) setSelection([]);
                }}><Copy /> Copier</Button>
                {connecte && <Button onClick={() => setCarte(true)}><Share2 /> Partager</Button>}
                <Button variant="ghost" size="icon" aria-label="Annuler la sélection" onClick={() => setSelection([])}><X /></Button>
              </div>
            )}
            {carte && selection.length > 0 && (
              <CarteBibliqueEditeur
                version={c.version}
                versionNom={(editions.data ?? []).find((e) => e.code === c.version)?.nom ?? c.version}
                livre={c.livre}
                nomLivre={c.nom}
                chapitre={c.chapitre}
                versets={c.versets.filter((v) => selection.includes(v.numero))}
                lienChapitre={urlAbsolue(`/portail${cheminChapitre({ version: c.version, livre: c.nom, chapitre: c.chapitre })}#v${Math.min(...selection)}`)}
                onFermer={() => { setCarte(false); setSelection([]); }}
              />
            )}
            <nav aria-label="Chapitres" className="flex items-center justify-between gap-3 border-t border-border pt-4">
              {c.precedent ? (
                <Link to={cheminChapitre({ version, livre: c.precedent.nom_fr, chapitre: c.precedent.chapitre })} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                  <ChevronLeft className="size-4" aria-hidden /> {c.precedent.nom} {c.precedent.chapitre}
                </Link>
              ) : (
                <span />
              )}
              {c.suivant && (
                <Link to={cheminChapitre({ version, livre: c.suivant.nom_fr, chapitre: c.suivant.chapitre })} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                  {c.suivant.nom} {c.suivant.chapitre} <ChevronRight className="size-4" aria-hidden />
                </Link>
              )}
            </nav>
          </>
        )}
      </Etat>
      <Partage titre={titre} chemin={cheminChapitre({ version, livre, chapitre })} />
    </article>
  );
}
