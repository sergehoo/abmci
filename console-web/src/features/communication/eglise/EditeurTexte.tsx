import {
  BookOpen,
  Bold,
  Heading2,
  Heading3,
  ImagePlus,
  Italic,
  Link2,
  List,
  ListOrdered,
  Quote,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { BlocsRendu } from "./BlocsRendu";
import type { Apercu, Media } from "./types";

const LIVRES = [
  "Genèse", "Exode", "Lévitique", "Nombres", "Deutéronome", "Josué", "Juges", "Ruth", "1 Samuel", "2 Samuel", "1 Rois",
  "2 Rois", "1 Chroniques", "2 Chroniques", "Esdras", "Néhémie", "Esther", "Job", "Psaumes", "Proverbes", "Ecclésiaste",
  "Cantique des cantiques", "Ésaïe", "Jérémie", "Lamentations", "Ézéchiel", "Daniel", "Osée", "Joël", "Amos", "Abdias",
  "Jonas", "Michée", "Nahum", "Habacuc", "Sophonie", "Aggée", "Zacharie", "Malachie", "Matthieu", "Marc", "Luc", "Jean",
  "Actes", "Romains", "1 Corinthiens", "2 Corinthiens", "Galates", "Éphésiens", "Philippiens", "Colossiens",
  "1 Thessaloniciens", "2 Thessaloniciens", "1 Timothée", "2 Timothée", "Tite", "Philémon", "Hébreux", "Jacques", "1 Pierre",
  "2 Pierre", "1 Jean", "2 Jean", "3 Jean", "Jude", "Apocalypse",
];

/** Éditeur de texte enrichi : barre d'outils (syntaxe restreinte, jamais de HTML) et aperçu fidèle calculé par le
 *  serveur (mêmes blocs que l'application et le portail). */
export function EditeurTexte({
  id,
  valeur,
  onChange,
  medias,
  desactive,
  lignes = 12,
  apercuUrl = "/console/eglise/apercu/",
}: {
  id?: string;
  valeur: string;
  onChange: (v: string) => void;
  medias: Media[];
  desactive?: boolean;
  lignes?: number;
  apercuUrl?: string;
}) {
  const zone = useRef<HTMLTextAreaElement>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [panneau, setPanneau] = useState<"" | "ref" | "lien" | "media">("");
  const [ref, setRef] = useState({ livre: "Jean", chapitre: "3", verset: "16", fin: "" });
  const [lien, setLien] = useState({ texte: "", url: "https://" });

  useEffect(() => {
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      api<Apercu>(apercuUrl, { method: "POST", body: { texte: valeur }, signal: ctrl.signal })
        .then(setApercu)
        .catch(() => undefined);
    }, 400);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [valeur, apercuUrl]);

  /** Encadre la sélection (gras…) ou préfixe les lignes sélectionnées (listes, titres). */
  const appliquer = (avant: string, apres = "", parLigne = false) => {
    const el = zone.current;
    if (!el) return;
    const { selectionStart: d, selectionEnd: f } = el;
    const selection = valeur.slice(d, f);
    let insertion: string;
    if (parLigne) {
      const debutLigne = valeur.lastIndexOf("\n", d - 1) + 1;
      const bloc = valeur.slice(debutLigne, f) || "";
      insertion = (bloc || "texte")
        .split("\n")
        .map((l, i) => (avant === "1. " ? `${i + 1}. ` : avant) + l.replace(/^(#{2,3} |[-•] |\d+\. |> )/, ""))
        .join("\n");
      onChange(valeur.slice(0, debutLigne) + insertion + valeur.slice(f));
    } else {
      insertion = avant + (selection || "texte") + apres;
      onChange(valeur.slice(0, d) + insertion + valeur.slice(f));
    }
    requestAnimationFrame(() => el.focus());
  };

  const inserer = (texte: string) => {
    const el = zone.current;
    const pos = el?.selectionStart ?? valeur.length;
    onChange(valeur.slice(0, pos) + texte + valeur.slice(pos));
    setPanneau("");
  };

  const outils = [
    { label: "Intertitre", icone: Heading2, action: () => appliquer("## ", "", true) },
    { label: "Sous-intertitre", icone: Heading3, action: () => appliquer("### ", "", true) },
    { label: "Gras", icone: Bold, action: () => appliquer("**", "**") },
    { label: "Italique", icone: Italic, action: () => appliquer("*", "*") },
    { label: "Liste à puces", icone: List, action: () => appliquer("- ", "", true) },
    { label: "Liste numérotée", icone: ListOrdered, action: () => appliquer("1. ", "", true) },
    { label: "Citation", icone: Quote, action: () => appliquer("> ", "", true) },
    { label: "Lien", icone: Link2, action: () => setPanneau(panneau === "lien" ? "" : "lien") },
    { label: "Référence biblique", icone: BookOpen, action: () => setPanneau(panneau === "ref" ? "" : "ref") },
    { label: "Image ou vidéo de la galerie", icone: ImagePlus, action: () => setPanneau(panneau === "media" ? "" : "media") },
  ];

  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="space-y-2">
        <div role="toolbar" aria-label="Mise en forme" className="flex flex-wrap gap-1 rounded-lg border border-border bg-surface-muted p-1">
          {outils.map((o) => (
            <Button key={o.label} type="button" variant="ghost" size="icon" title={o.label} aria-label={o.label} disabled={desactive} onClick={o.action}>
              <o.icone />
            </Button>
          ))}
        </div>
        {panneau === "ref" && (
          <div className="flex flex-wrap items-end gap-2 rounded-lg border border-border p-2 text-sm">
            <Select aria-label="Livre" value={ref.livre} onChange={(e) => setRef({ ...ref, livre: e.target.value })}>
              {LIVRES.map((l) => (
                <option key={l}>{l}</option>
              ))}
            </Select>
            <Input aria-label="Chapitre" className="w-20" inputMode="numeric" value={ref.chapitre} onChange={(e) => setRef({ ...ref, chapitre: e.target.value.replace(/\D/g, "") })} />
            <span>:</span>
            <Input aria-label="Verset" className="w-20" inputMode="numeric" value={ref.verset} onChange={(e) => setRef({ ...ref, verset: e.target.value.replace(/\D/g, "") })} />
            <span>–</span>
            <Input aria-label="Jusqu'au verset (facultatif)" className="w-20" inputMode="numeric" value={ref.fin} onChange={(e) => setRef({ ...ref, fin: e.target.value.replace(/\D/g, "") })} />
            <Button type="button" size="sm" disabled={!ref.chapitre || !ref.verset} onClick={() => inserer(`${ref.livre} ${ref.chapitre}:${ref.verset}${ref.fin ? `-${ref.fin}` : ""}`)}>
              Insérer
            </Button>
          </div>
        )}
        {panneau === "lien" && (
          <div className="flex flex-wrap items-end gap-2 rounded-lg border border-border p-2 text-sm">
            <Input aria-label="Texte du lien" placeholder="Texte du lien" value={lien.texte} onChange={(e) => setLien({ ...lien, texte: e.target.value })} />
            <Input aria-label="Adresse" placeholder="https://abmci.com/…" value={lien.url} onChange={(e) => setLien({ ...lien, url: e.target.value })} />
            <Button type="button" size="sm" disabled={!lien.texte.trim() || !/^(https:\/\/|mailto:|tel:)/.test(lien.url)} onClick={() => inserer(`[${lien.texte.trim()}](${lien.url.trim()})`)}>
              Insérer
            </Button>
            <p className="w-full text-xs text-subtle">Seuls les sites officiels (abmci.com, YouTube, Facebook…), les e-mails et les numéros de téléphone sont conservés.</p>
          </div>
        )}
        {panneau === "media" && (
          <div className="max-h-52 space-y-1 overflow-y-auto rounded-lg border border-border p-2 text-sm">
            {medias.length ? (
              medias.map((m) => (
                <button
                  type="button"
                  key={m.id}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left hover:bg-surface-muted"
                  onClick={() => inserer(`\n\n![${m.legende || m.titre}](media:${m.id})\n\n`)}
                >
                  {m.image ? <img src={m.image} alt="" className="size-8 rounded object-cover" /> : <span className="size-8 rounded bg-surface-muted" />}
                  <span className="flex-1 truncate">{m.titre || m.legende || `Média ${m.id}`}</span>
                  <span className="text-xs text-subtle">{m.type === "video" ? "Vidéo" : "Image"}</span>
                </button>
              ))
            ) : (
              <p className="text-subtle">Ajoutez d'abord des images ou vidéos dans l'onglet Médias.</p>
            )}
          </div>
        )}
        <Textarea id={id} ref={zone} rows={lignes} value={valeur} disabled={desactive} onChange={(e) => onChange(e.target.value)} className="font-mono text-[13px]" />
        <p className="text-xs text-subtle">
          « ## » intertitre · « - » liste · « &gt; » citation · **gras** · *italique* · les références (Jean 3:16) deviennent des liens vers la Bible.
        </p>
      </div>
      <div className="rounded-lg border border-border bg-surface p-3" aria-live="polite">
        <p className="mb-2 flex items-center justify-between text-xs font-medium tracking-wide text-subtle uppercase">
          Aperçu
          {apercu?.nettoye && (
            <span className="flex items-center gap-1 normal-case text-warning">
              <ShieldCheck className="size-3.5" aria-hidden /> Contenu nettoyé à l'enregistrement
            </span>
          )}
        </p>
        {apercu ? <BlocsRendu blocs={apercu.blocs} /> : <p className="text-sm text-subtle">Aperçu en cours…</p>}
        {!!apercu?.references.length && (
          <p className="mt-3 border-t border-border pt-2 text-xs text-muted">
            {apercu.references.length} référence{apercu.references.length > 1 ? "s" : ""} biblique{apercu.references.length > 1 ? "s" : ""} détectée
            {apercu.references.length > 1 ? "s" : ""}.
          </p>
        )}
      </div>
    </div>
  );
}
