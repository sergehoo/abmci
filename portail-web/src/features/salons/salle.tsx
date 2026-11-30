import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Participant, RemoteTrack, RemoteTrackPublication, Room } from "livekit-client";
import { api, ensureCsrf } from "@/lib/api";
import type { AccesSalle, Salon } from "@/lib/types";
import { useLiveBible } from "./liveBible";

/** Séance en cours d'un salon de prière (INN-12) : la connexion LiveKit vit au niveau du portail pour qu'on puisse
 *  naviguer ailleurs (mini-lecteur) sans quitter la séance. Micro et caméra : activés seulement par l'utilisateur. */
export type EtatSalle = "connexion" | "connecte" | "reconnexion" | "deconnecte";
export type ModeAffichage = "galerie" | "intervenant" | "conference";
export type Message = { auteur: string; texte: string; verset?: boolean; moi?: boolean; photo?: string;
  /** Partage universel diffusé par le serveur (carte d'un verset, d'une prédication…) */
  carte?: import("@/features/partage/partage").CarteContenu };
export type Reaction = { id: number; texte: string; auteur: string };
export type Qualite = "excellent" | "good" | "poor" | "lost" | "unknown";

// Sources LiveKit (TrackSource du protocole) : valeurs numériques ou noms selon la version du SDK
const SOURCES: Record<string, string> = { "1": "camera", "2": "microphone", "3": "screen_share", "4": "screen_share_audio" };
export function peutPublier(p: { canPublish?: boolean; canPublishSources?: unknown[] } | undefined, source: string, parDefaut: string[]) {
  if (!p) return parDefaut.includes(source);
  const noms = (p.canPublishSources ?? []).map((s) => SOURCES[String(s)] ?? String(s).toLowerCase());
  return !!p.canPublish && (noms.length === 0 || noms.includes(source));
}

export const uid = (identite: string) => (identite.startsWith("u") ? Number(identite.slice(1)) : null);
function meta(p: Participant): { role?: string; photo?: string } {
  try { return JSON.parse(p.metadata || "{}"); } catch { return {}; }
}
export const roleDe = (p: Participant) => meta(p).role ?? "participant";
export const photoDe = (p: Participant) => meta(p).photo || undefined;

type Valeur = {
  room: Room | null; salon: Salon | null; acces: AccesSalle | null; etat: EtatSalle; erreur: string | null;
  debut: number | null; mode: ModeAffichage; bibleOuverte: boolean; economie: boolean; sombre: boolean; mainLevee: boolean;
  messages: Message[]; nonLus: number; reactions: Reaction[]; version: number; bloquees: number;
  participants: Participant[]; intervenant: Participant | null; qualite: Qualite; lb: ReturnType<typeof useLiveBible>;
  rejoindre: (salon: Salon, acces: AccesSalle) => Promise<void>;
  quitter: (terminer?: boolean) => Promise<void>;
  basculerMicro: () => Promise<string | null>; basculerCamera: () => Promise<string | null>; basculerEcran: () => Promise<string | null>;
  leverMain: () => Promise<void>; reagir: (r: string) => Promise<void>; envoyer: (t: string, verset?: boolean) => Promise<void>;
  lireMessages: () => void; changerMode: (m: ModeAffichage) => void; basculerBible: (v?: boolean) => void;
  basculerEconomie: () => void; basculerAmbiance: () => void; peut: (source: string) => boolean;
  moderer: (action: string, cible?: number) => Promise<void>;
};

const Contexte = createContext<Valeur | null>(null);

// Séance active (lue hors React : mise à jour du portail et chargement des pages ne doivent jamais la couper)
let seanceEnCours = false;
export const seanceActive = () => seanceEnCours;

export function useSalle() {
  const v = useContext(Contexte);
  if (!v) throw new Error("useSalle hors de SalleProvider");
  return v;
}

/** Variante tolérante (composants affichés aussi hors du fournisseur, par ex. en test) */
export function useSalleOptionnelle() {
  return useContext(Contexte);
}

export function SalleProvider({ children }: { children: ReactNode }) {
  const [room, setRoom] = useState<Room | null>(null);
  const [salon, setSalon] = useState<Salon | null>(null);
  const [acces, setAcces] = useState<AccesSalle | null>(null);
  const [etat, setEtat] = useState<EtatSalle>("deconnecte");
  const [erreur, setErreur] = useState<string | null>(null);
  const [debut, setDebut] = useState<number | null>(null);
  const [mode, setMode] = useState<ModeAffichage>("galerie");
  const [bibleOuverte, setBible] = useState(false);
  const [economie, setEconomie] = useState(false);
  const [sombre, setSombre] = useState(true);
  const [mainLevee, setMain] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [nonLus, setNonLus] = useState(0);
  const [reactions, setReactions] = useState<Reaction[]>([]);
  const [version, setVersion] = useState(0);
  const idReaction = useRef(0);
  // Confidentialité : micro et caméra coupés à chaque entrée ; seule une bascule volontaire change l'intention,
  // et toute publication locale non voulue (reconnexion, effet de bord) est coupée aussitôt.
  const voulu = useRef({ microphone: false, camera: false });
  const [bloquees, setBloquees] = useState(0);
  const economieRef = useRef(false);
  const majs = useCallback(() => setVersion((v) => v + 1), []);
  // Live Bible du salon : reste connectée pendant toute la séance (mini-lecteur compris)
  const lb = useLiveBible(salon?.id ?? 0, { actif: !!room && !!salon });

  useEffect(() => { seanceEnCours = !!room && etat !== "deconnecte"; }, [room, etat]);

  // chronomètre et réactions temporaires
  useEffect(() => {
    if (!room) return;
    const t = setInterval(majs, 1000);
    return () => clearInterval(t);
  }, [room, majs]);

  const bulle = useCallback((texte: string, auteur: string) => {
    const id = ++idReaction.current;
    setReactions((r) => [...r, { id, texte, auteur }]);
    setTimeout(() => setReactions((r) => r.filter((x) => x.id !== id)), 3500);
  }, []);

  const quitter = useCallback(async (terminer = false) => {
    if (terminer && salon) {
      try { await ensureCsrf(); await api(`/portail/salons-priere/${salon.id}/moderation/`, { method: "POST", body: { action: "terminer" } }); } catch { /* déjà terminée */ }
    }
    room?.disconnect();
    setRoom(null);
    setEtat("deconnecte");
    setDebut(null);
  }, [room, salon]);

  const verifier = useCallback((r: Room, source?: string) => {
    if ((source === "microphone" && !voulu.current.microphone) || (source === "camera" && !voulu.current.camera)) {
      setBloquees((n) => n + 1);
      console.warn(`Salle : activation non volontaire (${source}) bloquée`);
      (source === "microphone" ? r.localParticipant.setMicrophoneEnabled(false) : r.localParticipant.setCameraEnabled(false)).catch(() => undefined);
    }
  }, []);

  const rejoindre = useCallback(async (s: Salon, a: AccesSalle) => {
    if (room && salon?.id === s.id && etat !== "deconnecte") return;
    room?.disconnect();
    // SDK chargé à la demande : il ne pèse pas sur les autres pages du portail
    const { Room, RoomEvent, Track } = await import("livekit-client");
    const r = new Room({ adaptiveStream: true, dynacast: true });
    voulu.current = { microphone: false, camera: false };
    setSalon(s); setAcces(a); setEtat("connexion"); setErreur(null); setMessages([]); setNonLus(0); setMain(false); setBible(false);
    const audio = document.getElementById("salle-audio") ?? Object.assign(document.body.appendChild(document.createElement("div")), { id: "salle-audio", hidden: true });
    r.on(RoomEvent.TrackSubscribed, (track: RemoteTrack, pub: RemoteTrackPublication) => {
      if (track.kind === Track.Kind.Audio) audio.appendChild(track.attach());
      if (track.kind === Track.Kind.Video && economieRef.current && pub.source === "camera") pub.setEnabled(false); // l'écran partagé reste reçu
      majs();
    })
      .on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => { track.detach().forEach((el) => el.remove()); majs(); })
      .on(RoomEvent.DataReceived, (payload: Uint8Array, p?: Participant, _k?: unknown, topic?: string) => {
        const texte = new TextDecoder().decode(payload);
        const auteur = p?.name || "Participant";
        if (topic === "reaction") bulle(texte, auteur);
        else if (topic === "partage") {
          // Diffusé par le serveur (aucun participant émetteur) : {de, commentaire, carte}
          try {
            const d = JSON.parse(texte) as { de?: string; commentaire?: string; carte?: import("@/features/partage/partage").CarteContenu };
            if (d.carte) {
              setMessages((m) => [...m, { auteur: d.de ?? "Un participant", texte: d.commentaire ?? "", carte: d.carte }]);
              setNonLus((n) => n + 1);
            }
          } catch {
            /* charge illisible : ignorée */
          }
        } else if (topic === "chat" || topic === "verset") {
          setMessages((m) => [...m, { auteur, texte, verset: topic === "verset", photo: p ? photoDe(p) : undefined }]);
          setNonLus((n) => n + 1);
        }
      })
      .on(RoomEvent.LocalTrackPublished, (pub: { source?: string }) => verifier(r, pub.source))
      .on(RoomEvent.TrackUnmuted, (pub: { source?: string }, p?: Participant) => { if (p === r.localParticipant) verifier(r, pub.source); })
      // Qualité réseau publiée dans les attributs : lue par la supervision de la console (LiveKit ne la connaît que côté client)
      .on(RoomEvent.ConnectionQualityChanged, (q: string, p?: Participant) => {
        if (p === r.localParticipant && p.attributes?.q !== q) void r.localParticipant.setAttributes({ q }).catch(() => undefined);
      })
      .on(RoomEvent.Reconnecting, () => setEtat("reconnexion"))
      .on(RoomEvent.SignalReconnecting, () => setEtat("reconnexion"))
      .on(RoomEvent.Reconnected, () => setEtat("connecte"))
      .on(RoomEvent.Disconnected, (raison?: unknown) => {
        setEtat("deconnecte");
        setErreur(String(raison) === "4" ? "Vous avez été retiré du salon." : null);
      });
    for (const ev of [RoomEvent.ParticipantConnected, RoomEvent.ParticipantDisconnected, RoomEvent.ActiveSpeakersChanged, RoomEvent.TrackMuted,
      RoomEvent.TrackUnmuted, RoomEvent.LocalTrackPublished, RoomEvent.LocalTrackUnpublished, RoomEvent.ParticipantAttributesChanged,
      RoomEvent.ParticipantPermissionsChanged, RoomEvent.ConnectionQualityChanged, RoomEvent.ParticipantMetadataChanged]) r.on(ev, majs);
    setRoom(r);
    try {
      await r.connect(a.url, a.jeton, { autoSubscribe: true });
      await r.startAudio().catch(() => undefined); // geste utilisateur : le bouton « Rejoindre »
      if (r.localParticipant.isMicrophoneEnabled) verifier(r, "microphone");
      if (r.localParticipant.isCameraEnabled) verifier(r, "camera");
      setDebut(Date.now());
      setEtat("connecte");
    } catch (e) {
      setErreur(`Connexion impossible : ${(e as Error).message}`);
      setEtat("deconnecte");
    }
  }, [room, salon, etat, majs, bulle, verifier]);

  const lp = room?.localParticipant;
  const basculer = useCallback(async (f: () => Promise<unknown>) => {
    try { await f(); majs(); return null; } catch (e) { return `Périphérique indisponible : ${(e as Error).message}`; }
  }, [majs]);

  const participants = useMemo(() => {
    if (!room) return [];
    const liste: Participant[] = [room.localParticipant, ...room.remoteParticipants.values()];
    const rang = (p: Participant) => ({ organisateur: 0, moderateur: 1 }[roleDe(p)] ?? 2);
    return liste.sort((x, y) => rang(x) - rang(y) || (x.name ?? "").localeCompare(y.name ?? ""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room, version]);

  const valeur: Valeur = {
    room, salon, acces, etat, erreur, debut, mode, bibleOuverte, economie, sombre, mainLevee, messages, nonLus, reactions, version, bloquees,
    participants,
    intervenant: room ? (room.activeSpeakers?.find((p) => p.isSpeaking) ?? participants[0] ?? null) : null,
    qualite: ((lp?.connectionQuality as string | undefined) ?? "unknown") as Qualite, lb,
    rejoindre, quitter,
    basculerMicro: () => { const v = !lp!.isMicrophoneEnabled; voulu.current.microphone = v; return basculer(() => lp!.setMicrophoneEnabled(v)); },
    basculerCamera: () => { const v = !lp!.isCameraEnabled; voulu.current.camera = v; return basculer(() => lp!.setCameraEnabled(v)); },
    basculerEcran: () => basculer(() => lp!.setScreenShareEnabled(!lp!.isScreenShareEnabled)),
    leverMain: async () => { const v = !mainLevee; setMain(v); await lp?.setAttributes({ main: v ? "1" : "0" }); },
    reagir: async (t) => { bulle(t, "Vous"); await lp?.publishData(new TextEncoder().encode(t), { reliable: true, topic: "reaction" }); },
    envoyer: async (t, verset = false) => {
      setMessages((m) => [...m, { auteur: "Vous", texte: t, verset, moi: true }]);
      await lp?.publishData(new TextEncoder().encode(t), { reliable: true, topic: verset ? "verset" : "chat" });
    },
    lireMessages: () => setNonLus(0),
    changerMode: setMode,
    basculerBible: (v) => setBible((b) => v ?? !b),
    basculerEconomie: () => {
      const v = !economieRef.current;
      economieRef.current = v;
      setEconomie(v);
      room?.remoteParticipants.forEach((p) => p.videoTrackPublications.forEach((pub) => { if (pub.source === "camera") pub.setEnabled(!v); }));
    },
    basculerAmbiance: () => setSombre((s) => !s),
    peut: (source) => peutPublier(lp?.permissions, source, acces?.sources ?? []),
    moderer: async (action, cible) => {
      if (!salon) return;
      await ensureCsrf();
      await api(`/portail/salons-priere/${salon.id}/moderation/`, { method: "POST", body: { action, cible } });
    },
  };
  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>;
}

export function chrono(ms: number) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  const n = (v: number) => String(v).padStart(2, "0");
  return h ? `${h}:${n(m)}:${n(x)}` : `${n(m)}:${n(x)}`;
}
