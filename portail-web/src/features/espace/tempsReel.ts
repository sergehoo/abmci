import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Evenement = { type: string; message?: { conversation: number }; conversation?: number };

/** Réception instantanée de la messagerie : WebSocket authentifié par un ticket de session (60 s),
 *  reconnexion progressive ; tant qu'il n'est pas connecté, les écrans se rafraîchissent périodiquement. */
export function useMessagerieTempsReel(actif: boolean) {
  const qc = useQueryClient();
  const [connecte, setConnecte] = useState(false);

  useEffect(() => {
    if (!actif || typeof WebSocket === "undefined") return;
    let ws: WebSocket | null = null;
    let arret = false;
    let essais = 0;
    let minuteur: ReturnType<typeof setTimeout> | undefined;

    const replanifier = () => {
      setConnecte(false);
      if (arret) return;
      essais = Math.min(essais + 1, 6);
      minuteur = setTimeout(connecter, 2000 * 2 ** essais); // 4 s … 2 min
    };
    const connecter = async () => {
      try {
        const { ticket } = await api<{ ticket: string }>("/portail/messagerie/ticket/");
        if (arret) return;
        ws = new WebSocket(`${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws/messagerie/`);
        ws.onopen = () => ws?.send(JSON.stringify({ type: "auth", ticket }));
        ws.onmessage = (e) => {
          const d = JSON.parse(String(e.data)) as Evenement;
          if (d.type === "pret") {
            essais = 0;
            setConnecte(true);
            return;
          }
          const conversation = d.message?.conversation ?? d.conversation;
          qc.invalidateQueries({ queryKey: ["conversations"] });
          if (conversation) qc.invalidateQueries({ queryKey: ["messages", conversation] });
        };
        ws.onclose = replanifier;
      } catch {
        replanifier();
      }
    };
    connecter();
    const ping = setInterval(() => {
      if (ws?.readyState === WebSocket.OPEN) ws.send('{"type":"ping"}');
    }, 30_000);
    return () => {
      arret = true;
      clearTimeout(minuteur);
      clearInterval(ping);
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
    };
  }, [actif, qc]);

  return connecte;
}
