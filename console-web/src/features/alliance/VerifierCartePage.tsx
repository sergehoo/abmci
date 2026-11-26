import { CheckCircle2, ScanLine, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { Card } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { VerificationCarte } from "@/lib/types";
import { formatDate } from "@/lib/utils";

/** Contrôle d'une carte Alliance ID : lecteur de QR (douchette) ou contenu collé. Rien n'est conservé ici. */
export function VerifierCartePage() {
  const [contenu, setContenu] = useState("");
  const [resultat, setResultat] = useState<VerificationCarte | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [encours, setEncours] = useState(false);
  const champ = useRef<HTMLTextAreaElement>(null);

  const verifier = async () => {
    if (!contenu.trim()) return;
    setEncours(true);
    setErreur(null);
    try {
      setResultat(await api<VerificationCarte>("/console/alliance-id/verifier/", { method: "POST", body: { qr: contenu.trim() } }));
    } catch (e) {
      setErreur((e as Error).message);
    } finally {
      setEncours(false);
      setContenu("");
      champ.current?.focus(); // prêt pour la carte suivante
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight"><ScanLine className="size-5 text-primary" /> Vérifier une carte Alliance ID</h1>
        <p className="text-sm text-muted">Scannez le QR code de la carte affichée dans l'application (lecteur USB) ou collez son contenu.</p>
      </div>
      <Card className="p-5">
        <form onSubmit={(e) => { e.preventDefault(); verifier(); }} className="space-y-3">
          <Field label="Contenu du QR code" hint="Commence par « ALC1: »">
            {(p) => (
              <Textarea {...p} ref={champ} autoFocus rows={3} value={contenu} onChange={(e) => setContenu(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); verifier(); } }} />
            )}
          </Field>
          <Button type="submit" disabled={encours || !contenu.trim()}>Vérifier</Button>
        </form>
      </Card>
      {erreur && <p role="alert" className="rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger">{erreur}</p>}
      {resultat && (
        <Card role="status" className={resultat.valide ? "border-success" : "border-danger"}>
          <div className="flex items-start gap-4 p-5">
            {resultat.valide ? <CheckCircle2 className="size-8 shrink-0 text-success" aria-hidden /> : <XCircle className="size-8 shrink-0 text-danger" aria-hidden />}
            <div className="min-w-0 flex-1">
              <p className="text-lg font-semibold">{resultat.valide ? "Carte valide" : "Carte non valide"}</p>
              {resultat.motif && <p className="text-sm text-danger">{resultat.motif}</p>}
              {resultat.nom && (
                <div className="mt-3 flex items-center gap-3">
                  {resultat.photo ? <img src={resultat.photo} alt="" className="size-14 rounded-xl object-cover" /> : null}
                  <div className="text-sm">
                    <p className="font-medium">{resultat.nom}</p>
                    <p className="text-muted">{resultat.numero} · {resultat.eglise?.name ?? "Sans assemblée"}</p>
                    <p className="text-muted">{resultat.statut_membre}{resultat.membre_depuis ? ` · depuis le ${formatDate(resultat.membre_depuis)}` : ""}</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
