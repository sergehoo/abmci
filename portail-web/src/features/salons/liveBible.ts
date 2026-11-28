import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { EtatLiveBible, PositionBible } from "@/lib/types";

export type NoteCarnet = NonNullable<EtatLiveBible["carnet"]>[number];

/** Live Bible du salon : WebSocket authentifié par un ticket de session (ou un lien de projection), état versionné,
 *  instantané à chaque (re)connexion. Les permissions sont vérifiées par le serveur. */
export function useLiveBible(salon: number, { projection, actif = true }: { projection?: string; actif?: boolean } = {}) {
  const [etat, setEtat] = useState<EtatLiveBible | null>(null);
  const [connecte, setConnecte] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  const [demandePar, setDemandePar] = useState<string | null>(null);
  const [exclu, setExclu] = useState(false);
  const ws = useRef<WebSocket | null>(null);
  const moi = useRef<EtatLiveBible["moi"] | undefined>(undefined);
  const dernierV = useRef(0);

  useEffect(() => {
    if (!actif || typeof WebSocket === "undefined") return;
    let arret = false;
    let essais = 0;
    let minuteur: ReturnType<typeof setTimeout> | undefined;
    const reessayer = () => {
      setConnecte(false);
      if (arret) return;
      essais = Math.min(essais + 1, 5);
      minuteur = setTimeout(connecter, 500 * 2 ** (essais - 1) + Math.random() * 400); // 0,5 s … 8 s, dispersés
    };
    const connecter = async () => {
      try {
        const auth = projection ? { projection } : { ticket: (await api<{ ticket: string }>("/portail/salons-priere/ticket/")).ticket };
        if (arret) return;
        const s = new WebSocket(`${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws/salons/${salon}/bible/`);
        ws.current = s;
        s.onopen = () => s.send(JSON.stringify({ type: "auth", ...auth }));
        s.onmessage = (e) => {
          const m = JSON.parse(String(e.data));
          if (m.type === "etat") {
            essais = 0;
            setConnecte(true);
            if (m.moi) moi.current = m.moi;
            // pilotage diffusé en « delta » : une version manquante → instantané complet
            if (!("lecteur" in m) && dernierV.current > 0 && m.v > dernierV.current + 1) s.send(JSON.stringify({ type: "synchroniser" }));
            dernierV.current = Math.max(dernierV.current, m.v ?? 0);
            setEtat((avant) => {
              if (avant && m.v < avant.v && !m.moi) return avant; // événement périmé
              const suivant = { ...(avant ?? {}), ...m, moi: m.moi ?? avant?.moi ?? moi.current } as EtatLiveBible;
              if (suivant.moi) suivant.moi = { ...suivant.moi, peut_piloter: suivant.moi.uid != null && suivant.lecteur === suivant.moi.uid };
              return suivant;
            });
            if (!m.demande || m.demande.cible !== moi.current?.uid) setDemandePar(null);
          } else if (m.type === "demande_lecture") {
            setDemandePar(m.par);
          } else if (m.type === "carnet") {
            setEtat((avant) => (avant ? { ...avant, carnet: [...(avant.carnet ?? []), m.note] } : avant));
          } else if (m.type === "erreur") {
            setErreur(m.message);
          } else if (m.type === "exclu") {
            setExclu(true);
            arret = true;
          }
        };
        s.onclose = () => reessayer();
      } catch {
        reessayer();
      }
    };
    connecter();
    return () => {
      arret = true;
      clearTimeout(minuteur);
      ws.current?.close();
    };
  }, [salon, projection, actif]);

  const envoyer = useCallback((m: Record<string, unknown>) => {
    setErreur(null);
    ws.current?.readyState === 1 && ws.current.send(JSON.stringify(m));
  }, []);

  return {
    etat, connecte, erreur, exclu, demandePar,
    naviguer: (position: PositionBible) => envoyer({ type: "naviguer", position }),
    surligner: (versets: number[]) => envoyer({ type: "surligner", versets }),
    defiler: (verset: number) => envoyer({ type: "defiler", verset }),
    comparer: (versions: string[]) => envoyer({ type: "comparer", versions }),
    audio: (etat: "lecture" | "pause", verset: number | null, vitesse = 1) => envoyer({ type: "audio", audio: { etat, verset, vitesse } }),
    confier: (cible: number) => envoyer({ type: "confier", cible }),
    reprendre: () => envoyer({ type: "reprendre" }),
    repondre: (accepter: boolean) => { setDemandePar(null); envoyer({ type: accepter ? "accepter_lecture" : "refuser_lecture" }); },
    proposer: (position: PositionBible, note = "") => envoyer({ type: "proposer", position, note }),
    retenir: (id: string) => envoyer({ type: "retenir", id }),
    ecarter: (id: string) => envoyer({ type: "ecarter", id }),
    noter: (texte: string, position?: PositionBible | null) => envoyer({ type: "carnet", texte, position }),
    synchroniser: () => envoyer({ type: "synchroniser" }),
  };
}

/** Position dans une édition donnée (numérotations différentes) */
export function dans(p: PositionBible, edition: string): [number, number] | null {
  if (edition === p.version) return [p.chapitre, p.verset];
  const r = p.references?.[edition];
  return r ? [r[0], r[1]] : null;
}
