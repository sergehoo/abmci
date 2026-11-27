import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Download, RefreshCw, ScanLine, Ticket } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Switch } from "@/components/ui/field";
import { Badge, Card, CardHeader, CardTitle, Input, Select, Skeleton } from "@/components/ui/primitives";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/features/auth/session";
import { api, ApiError } from "@/lib/api";
import { can } from "@/lib/permissions";
import { cn, depuisSaisieLocale, formatDateTime, formatMoney } from "@/lib/utils";

type EvenementLigne = { id: number; code: string; titre: string; debut: string; lieu: string; public: boolean; eglise: { name: string } | null; categories: number; vendus: number };
type Categorie = { id: number; nom: string; prix: number; devise: string; quota: number; max_par_commande: number; vente_debut: string | null; vente_fin: string | null; active: boolean; vendus: number; reserves: number; utilises: number; restantes: number; recette: number };
type Detail = {
  evenement: { id: number; titre: string; debut: string; lieu: string; public: boolean; eglise: string | null };
  categories: Categorie[]; totaux: { quota: number; vendus: number; utilises: number; recette: number; encaisse: number; rembourse: number };
  commandes: Record<string, number>; droits: { update: boolean; export: boolean; rembourser: boolean };
};
type CommandeConsole = { id: number; reference: string; statut: string; statut_label: string; acheteur: { nom: string; email: string }; montant: number; devise: string; created_at: string; billets: { code: string; categorie: string; statut_label: string }[] };
type Scan = { resultat: string; message: string; ok: boolean; categorie?: string; titulaire?: string; code?: string; scanne_le?: string };
type Controle = { entres: number; attendus: number; derniers: { resultat: string; date: string; controleur: string; code: string | null; categorie: string | null }[] };

declare global {
  interface Window { BarcodeDetector?: new (o: { formats: string[] }) => { detect: (s: CanvasImageSource) => Promise<{ rawValue: string }[]> } }
}

function NouvelleCategorie({ evenement }: { evenement: number }) {
  const qc = useQueryClient();
  const toast = useToast();
  const vide = { nom: "", prix: "0", quota: "100", max_par_commande: "10", vente_debut: "", vente_fin: "" };
  const [f, setF] = useState(vide);
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const creer = async () => {
    setErreurs({});
    try {
      await api(`/console/billetterie/evenements/${evenement}/`, { method: "POST", body: {
        nom: f.nom, prix: Number(f.prix), quota: Number(f.quota), max_par_commande: Number(f.max_par_commande),
        vente_debut: f.vente_debut ? depuisSaisieLocale(f.vente_debut) : null, vente_fin: f.vente_fin ? depuisSaisieLocale(f.vente_fin) : null } });
      setF(vide);
      qc.invalidateQueries({ queryKey: ["billetterie", evenement] });
      toast.success("Catégorie créée.");
    } catch (e) {
      setErreurs(e instanceof ApiError && Object.keys(e.fields).length ? e.fields : { detail: (e as Error).message });
    }
  };
  const t = (k: keyof typeof f) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <div className="grid gap-3 rounded-lg bg-surface-muted p-3 sm:grid-cols-6">
      <Field label="Catégorie" error={erreurs.nom} className="sm:col-span-2">{(p) => <Input {...p} placeholder="Standard, VIP…" {...t("nom")} />}</Field>
      <Field label="Prix (0 = gratuit)" error={erreurs.prix}>{(p) => <Input {...p} type="number" min={0} {...t("prix")} />}</Field>
      <Field label="Quota" error={erreurs.quota}>{(p) => <Input {...p} type="number" min={1} {...t("quota")} />}</Field>
      <Field label="Max / commande">{(p) => <Input {...p} type="number" min={1} max={50} {...t("max_par_commande")} />}</Field>
      <div className="flex items-end"><Button onClick={creer} disabled={!f.nom.trim()}>Ajouter</Button></div>
      <Field label="Ouverture des ventes" className="sm:col-span-3">{(p) => <Input {...p} type="datetime-local" {...t("vente_debut")} />}</Field>
      <Field label="Fin des ventes" error={erreurs.vente_fin} className="sm:col-span-3">{(p) => <Input {...p} type="datetime-local" {...t("vente_fin")} />}</Field>
      {erreurs.detail && <p role="alert" className="text-sm text-danger sm:col-span-6">{erreurs.detail}</p>}
    </div>
  );
}

function ControleAcces({ evenement }: { evenement: number }) {
  const qc = useQueryClient();
  const [saisie, setSaisie] = useState("");
  const [manuel, setManuel] = useState(false);
  const [dernier, setDernier] = useState<Scan | null>(null);
  const [camera, setCamera] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const stats = useQuery({ queryKey: ["controle", evenement], queryFn: () => api<Controle>(`/console/billetterie/evenements/${evenement}/controle/`), refetchInterval: 15000 });
  const controler = async (texte: string, estManuel = manuel) => {
    if (!texte.trim()) return;
    try {
      setDernier(await api<Scan>(`/console/billetterie/evenements/${evenement}/controle/`, { method: "POST", body: { qr: texte.trim(), manuel: estManuel } }));
    } catch (e) {
      setDernier({ resultat: "erreur", message: (e as Error).message, ok: false });
    }
    setSaisie("");
    qc.invalidateQueries({ queryKey: ["controle", evenement] });
  };
  useEffect(() => {
    if (!camera || !window.BarcodeDetector) return;
    let actif = true;
    let flux: MediaStream | null = null;
    let precedent = "";
    const detecteur = new window.BarcodeDetector({ formats: ["qr_code"] });
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(async (s) => {
      flux = s;
      if (!video.current) return;
      video.current.srcObject = s;
      await video.current.play();
      while (actif && video.current) {
        const codes = await detecteur.detect(video.current).catch(() => []);
        const valeur = codes[0]?.rawValue;
        if (valeur && valeur !== precedent) {
          precedent = valeur;
          await controler(valeur, false);
        }
        await new Promise((r) => setTimeout(r, 400));
      }
    }).catch(() => setCamera(false));
    return () => { actif = false; flux?.getTracks().forEach((t) => t.stop()); };
  }, [camera, evenement]);
  return (
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><ScanLine className="size-4" /> Contrôle à l'entrée</CardTitle>
        {stats.data && <Badge>{stats.data.entres} / {stats.data.attendus} entrés</Badge>}</CardHeader>
      <div className="space-y-3 px-5 pb-5 text-sm">
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); controler(saisie); }}>
          <Field label={manuel ? "Code du billet" : "QR code (lecteur ou collage)"} className="min-w-64 flex-1">{(p) => <Input {...p} autoFocus value={saisie} onChange={(e) => setSaisie(e.target.value)} placeholder={manuel ? "ex. K7M2Q9X4PA" : "Scannez le billet…"} />}</Field>
          <span className="flex items-center gap-2 pb-2"><Switch checked={manuel} onChange={setManuel} label="Saisie manuelle du code" /> Code</span>
          <Button type="submit">Valider</Button>
          {typeof window !== "undefined" && window.BarcodeDetector && <Button type="button" variant="outline" onClick={() => setCamera(!camera)}><Camera /> {camera ? "Arrêter" : "Caméra"}</Button>}
        </form>
        {camera && <video ref={video} className="mx-auto max-h-64 rounded-lg" muted playsInline />}
        {dernier && (
          <div role="status" className={cn("rounded-lg p-4 text-base font-semibold", dernier.ok ? "bg-success/15 text-success" : "bg-danger/10 text-danger")}>
            {dernier.message}{dernier.titulaire ? ` — ${dernier.titulaire} (${dernier.categorie})` : ""}
            {dernier.resultat === "deja_utilise" && dernier.scanne_le && <span className="block text-sm font-normal">Premier passage : {formatDateTime(dernier.scanne_le)}</span>}
          </div>
        )}
        {stats.data && stats.data.derniers.length > 0 && (
          <ul className="divide-y divide-border text-xs">
            {stats.data.derniers.map((s, i) => <li key={i} className="flex gap-2 py-1"><span className="w-32 text-subtle">{formatDateTime(s.date)}</span><span className="flex-1">{s.code ?? "—"} {s.categorie ? `· ${s.categorie}` : ""}</span><Badge className={cn(s.resultat.endsWith("valide") && !s.resultat.includes("in") ? "bg-success/15 text-success" : "bg-danger/10 text-danger")}>{s.resultat.replace("manuel:", "manuel · ")}</Badge><span className="text-subtle">{s.controleur}</span></li>)}
          </ul>
        )}
      </div>
    </Card>
  );
}

function Commandes({ evenement, droits }: { evenement: number; droits: Detail["droits"] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [statut, setStatut] = useState("");
  const [q, setQ] = useState("");
  const liste = useQuery({ queryKey: ["billetterie", evenement, "commandes", statut, q], queryFn: () => api<{ count: number; results: CommandeConsole[] }>(`/console/billetterie/evenements/${evenement}/commandes/?statut=${statut}&q=${encodeURIComponent(q)}`) });
  const rembourser = async (c: CommandeConsole) => {
    if (!window.confirm(`Rembourser ${formatMoney(c.montant, c.devise)} à ${c.acheteur.nom} ? Les billets seront annulés.`)) return;
    try {
      await api(`/console/billetterie/commandes/${c.id}/rembourser/`, { method: "POST" });
      toast.success("Remboursement effectué.");
      qc.invalidateQueries({ queryKey: ["billetterie", evenement] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Card>
      <CardHeader><CardTitle>Commandes</CardTitle>
        <div className="flex flex-wrap gap-2">
          <Select aria-label="Statut des commandes" value={statut} onChange={(e) => setStatut(e.target.value)}>
            <option value="">Toutes</option><option value="payee">Payées</option><option value="confirmee">Gratuites</option><option value="en_attente">En attente</option>
            <option value="a_rembourser">À rembourser</option><option value="remboursee">Remboursées</option><option value="expiree">Expirées</option><option value="echouee">Échouées</option>
          </Select>
          <Input aria-label="Rechercher une commande" placeholder="Référence, nom, code billet" value={q} onChange={(e) => setQ(e.target.value)} className="w-52" />
          {droits.export && <Button variant="outline" asChild><a href={`/api/v2/console/billetterie/evenements/${evenement}/commandes/?export=csv`} download><Download /> Participants</a></Button>}
        </div>
      </CardHeader>
      {liste.isPending ? <Skeleton className="m-5 h-16" /> : liste.data?.results.length ? (
        <ul className="divide-y divide-border text-sm">
          {liste.data.results.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-2">
              <span className="min-w-0 flex-1"><span className="block font-medium">{c.acheteur.nom} <span className="font-mono text-xs text-subtle">{c.reference}</span></span>
                <span className="block text-xs text-subtle">{formatDateTime(c.created_at)} · {c.billets.map((b) => `${b.categorie} (${b.statut_label})`).join(", ")}</span></span>
              <span>{c.montant ? formatMoney(c.montant, c.devise) : "Gratuit"}</span>
              <Badge className={cn(c.statut === "a_rembourser" && "bg-danger/10 text-danger")}>{c.statut_label}</Badge>
              {droits.rembourser && ["payee", "a_rembourser"].includes(c.statut) && <Button size="sm" variant="outline" onClick={() => rembourser(c)}>Rembourser</Button>}
            </li>
          ))}
        </ul>
      ) : <EmptyState title="Aucune commande" />}
    </Card>
  );
}

export function BilletteriePage() {
  const session = useSession().data ?? undefined;
  const toast = useToast();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [choisi, setChoisi] = useState<number | null>(null);
  const evenements = useQuery({ queryKey: ["billetterie", "evenements", q], queryFn: () => api<{ results: EvenementLigne[] }>(`/console/billetterie/evenements/?q=${encodeURIComponent(q)}`) });
  const detail = useQuery({ queryKey: ["billetterie", choisi], enabled: choisi !== null, queryFn: () => api<Detail>(`/console/billetterie/evenements/${choisi}/`) });
  const rapprocher = async () => {
    try {
      const r = await api<{ verifiees: number; payees: number; expirees: number; a_rembourser: number }>("/console/billetterie/rapprochement/", { method: "POST" });
      toast.success(`Rapprochement : ${r.verifiees} vérifiée(s), ${r.payees} confirmée(s), ${r.expirees} expirée(s), ${r.a_rembourser} à rembourser.`);
      qc.invalidateQueries({ queryKey: ["billetterie"] });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const d = detail.data;
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><Ticket className="size-5 text-primary" /> Billetterie</h1>
          <p className="text-sm text-muted">Billets gratuits ou payants (Paystack), quotas, ventes, remboursements et contrôle d'accès par QR signé.</p>
        </div>
        {can(session, "finances.update") && <Button variant="outline" onClick={rapprocher}><RefreshCw /> Rapprochement Paystack</Button>}
      </div>
      <div className="grid gap-5 lg:grid-cols-[18rem_1fr]">
        <Card className="h-fit">
          <div className="p-3"><Input aria-label="Rechercher un événement" placeholder="Rechercher un événement" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          {evenements.isPending ? <Skeleton className="m-3 h-24" /> : evenements.isError ? <ErrorState message={evenements.error.message} /> : evenements.data.results.length ? (
            <ul className="max-h-[32rem] divide-y divide-border overflow-y-auto">
              {evenements.data.results.map((e) => (
                <li key={e.id}><button type="button" onClick={() => setChoisi(e.id)} aria-current={choisi === e.id}
                  className={cn("w-full px-4 py-2 text-left text-sm hover:bg-surface-muted", choisi === e.id && "bg-primary/10")}>
                  <span className="block font-medium">{e.titre}</span>
                  <span className="block text-xs text-subtle">{formatDateTime(e.debut)} · {e.categories ? `${e.vendus} billet(s)` : "sans billetterie"}</span>
                </button></li>
              ))}
            </ul>
          ) : <EmptyState title="Aucun événement à venir" />}
        </Card>
        <div className="space-y-5">
          {choisi === null ? <EmptyState title="Choisissez un événement">Créez ses catégories de billets, suivez les ventes et contrôlez les entrées.</EmptyState>
            : detail.isPending ? <Skeleton className="h-48" /> : detail.isError ? <ErrorState message={detail.error.message} /> : d && (
            <>
              <Card>
                <CardHeader><CardTitle>{d.evenement.titre}</CardTitle><span className="text-xs text-subtle">{formatDateTime(d.evenement.debut)} · {d.evenement.lieu}{d.evenement.public ? " · publié sur le portail" : ""}</span></CardHeader>
                <div className="grid grid-cols-2 gap-3 px-5 pb-4 text-sm sm:grid-cols-4">
                  <div><span className="block text-xs text-subtle">Billets émis</span><strong>{d.totaux.vendus} / {d.totaux.quota}</strong></div>
                  <div><span className="block text-xs text-subtle">Entrées</span><strong>{d.totaux.utilises}</strong></div>
                  <div><span className="block text-xs text-subtle">Encaissé</span><strong>{formatMoney(d.totaux.encaisse, d.categories[0]?.devise ?? "XOF")}</strong></div>
                  <div><span className="block text-xs text-subtle">À rembourser</span><strong className={cn(d.commandes.a_rembourser && "text-danger")}>{d.commandes.a_rembourser ?? 0}</strong></div>
                </div>
                {d.categories.length > 0 && (
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-subtle"><tr><th className="px-5 py-1">Catégorie</th><th>Tarif</th><th>Émis</th><th>Réservés</th><th>Restantes</th><th>Ventes</th></tr></thead>
                    <tbody className="divide-y divide-border">
                      {d.categories.map((c) => (
                        <tr key={c.id} className={cn(!c.active && "opacity-60")}>
                          <td className="px-5 py-2 font-medium">{c.nom}</td><td>{c.prix ? formatMoney(c.prix, c.devise) : "Gratuit"}</td>
                          <td>{c.vendus} / {c.quota}</td><td>{c.reserves}</td><td>{c.restantes}</td>
                          <td className="text-xs text-subtle">{c.vente_debut ? formatDateTime(c.vente_debut) : "ouverte"} → {c.vente_fin ? formatDateTime(c.vente_fin) : "début de l'événement"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {d.droits.update && <div className="p-5"><NouvelleCategorie evenement={d.evenement.id} /></div>}
              </Card>
              {d.droits.update && d.categories.length > 0 && <ControleAcces evenement={d.evenement.id} />}
              <Commandes evenement={d.evenement.id} droits={d.droits} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
