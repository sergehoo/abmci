import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { routes } from "@/app/routes";
import type { Membre } from "@/lib/types";
import { mockApi, renderRoutes } from "./utils";

// SDK LiveKit simulé : aucune connexion réseau, on vérifie les appels (micro jamais activé sans geste)
const lk = vi.hoisted(() => ({ connect: vi.fn(), micro: vi.fn(), attributs: vi.fn(), donnees: vi.fn(), deconnexion: vi.fn(),
  room: null as null | { emettre: (ev: string, ...a: unknown[]) => void } }));
vi.mock("livekit-client", () => {
  class Room {
    localParticipant = {
      identity: "u7", name: "Awa", metadata: JSON.stringify({ role: "organisateur" }), attributes: {}, isSpeaking: false,
      isMicrophoneEnabled: false, isCameraEnabled: false, isScreenShareEnabled: false,
      permissions: { canPublish: true, canPublishSources: [] }, videoTrackPublications: new Map(),
      setMicrophoneEnabled: async (v: boolean) => { lk.micro(v); this.localParticipant.isMicrophoneEnabled = v; },
      setCameraEnabled: async () => undefined, setScreenShareEnabled: async () => undefined,
      setAttributes: async (a: Record<string, string>) => lk.attributs(a),
      publishData: async (d: Uint8Array, o: { topic: string }) => lk.donnees(new TextDecoder().decode(d), o.topic),
    };
    remoteParticipants = new Map([["u8", { identity: "u8", name: "Bintou", metadata: "{}", attributes: { main: "1" }, isSpeaking: true, isMicrophoneEnabled: true, videoTrackPublications: new Map() }]]);
    gestionnaires: Record<string, ((...a: unknown[]) => void)[]> = {};
    constructor() { lk.room = this; }
    on(ev: string, f: (...a: unknown[]) => void) { (this.gestionnaires[ev] ??= []).push(f); return this; }
    emettre(ev: string, ...a: unknown[]) { (this.gestionnaires[ev] ?? []).forEach((f) => f(...a)); }
    async connect(url: string, jeton: string) { lk.connect(url, jeton); }
    async startAudio() { return undefined; }
    disconnect() { lk.deconnexion(); }
  }
  return { Room, RoomEvent: new Proxy({}, { get: (_t, p) => String(p) }), Track: { Kind: { Audio: "audio", Video: "video" } } };
});

class FauxWebSocket {
  static instances: FauxWebSocket[] = [];
  readyState = 1;
  envoyes: Record<string, unknown>[] = [];
  onopen?: () => void;
  onmessage?: (e: { data: string }) => void;
  onclose?: () => void;
  constructor(public url: string) { FauxWebSocket.instances.push(this); setTimeout(() => this.onopen?.(), 0); }
  send(d: string) { this.envoyes.push(JSON.parse(d)); }
  close() { this.readyState = 3; }
  recevoir(m: unknown) { act(() => this.onmessage?.({ data: JSON.stringify(m) })); }
}

const membre: Membre = {
  id: 7, prenom: "Awa", nom: "Koné", email: "awa@ex.ci", eglise: { id: 3, nom: "ABMCI Cocody" },
  espaces: { fil: false, prieres: false, messagerie: false, dons: true, entraide: true, parcours: true, journal: true, salons_priere: true },
};
const salon = {
  id: 9, titre: "Intercession du soir", sujets: "La paix", debut: "2026-12-01T19:00:00Z", fin: "2026-12-01T20:00:00Z", eglise: null,
  visibilite: "prive", moderateurs: [], inscrits: 2, inscrit: true, en_cours: true, lien: null, ouverture: "2026-12-01T18:45:00Z",
  mode: "integre", statut: "en_direct", organisateur: "Awa Koné", animateur: true, video: false, partage_ecran: false, discussion: true,
  parole_libre: true, capacite: 100, mon_statut: "inscrit", salle_ouverte: true, participants: [],
};
type Appel = { url: string; init?: RequestInit };

function connecte(reponses: Record<string, unknown>, appels: Appel[] = []) {
  document.cookie = "csrftoken=jeton";
  return mockApi((url, init) => {
    appels.push({ url, init });
    if (url.endsWith("/portail/session/")) return { body: { membre } };
    const methode = init?.method ?? "GET";
    for (const [cle, body] of Object.entries(reponses)) {
      const [verbe, fin] = cle.includes(" ") ? cle.split(" ") : ["GET", cle];
      if (verbe === methode && url.includes(fin)) return { status: methode === "POST" ? 201 : 200, body };
    }
    return undefined;
  });
}

describe("INN-12 — Salon de prière 2.0 (portail)", () => {
  beforeEach(() => { FauxWebSocket.instances = []; vi.stubGlobal("WebSocket", FauxWebSocket); Object.values(lk).forEach((f) => typeof f === "function" && f.mockClear()); });
  afterEach(() => vi.unstubAllGlobals());

  it("organiser un salon immédiat sur invitation", async () => {
    const appels: Appel[] = [];
    connecte({ "POST /portail/salons-priere/": salon, "/portail/salons-priere/9/": salon, "/portail/salons-priere/": [] }, appels);
    renderRoutes(routes, "/espace/salons");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /organiser un salon/i }));
    await user.type(screen.getByLabelText("Titre"), "Intercession du soir");
    await user.type(screen.getByLabelText(/inviter/i), "b@x.ci, c@y.ci");
    await user.click(screen.getByRole("button", { name: "Ouvrir le salon" }));
    await waitFor(() => {
      const envoi = appels.find((a) => a.init?.method === "POST" && a.url.endsWith("/portail/salons-priere/"));
      expect(JSON.parse(envoi!.init!.body as string)).toMatchObject({ titre: "Intercession du soir", debut: null, visibilite: "prive", invites: ["b@x.ci", "c@y.ci"] });
    });
    expect(await screen.findByRole("button", { name: /rejoindre la salle/i })).toBeInTheDocument();
  });

  it("salle : jeton serveur, micro activé seulement par l'utilisateur, modération, Live Bible", async () => {
    const appels: Appel[] = [];
    connecte({
      "POST /portail/salons-priere/9/jeton/": { url: "wss://salons.test", jeton: "jeton-court", salle: "salon-x", identite: "u7", role: "organisateur", sources: ["microphone"], discussion: true, enregistrement: false },
      "POST /portail/salons-priere/9/moderation/": { action: "couper_micro", cible: 8 },
      "/portail/salons-priere/ticket/": { ticket: "t", validite: 60 },
      "/portail/salons-priere/9/": salon,
      "/bible/versions/": [{ code: "LSG", nom: "Louis Segond", langue: "fr", disponible: true }],
      "/bible/LSG/livres/": [{ code: "JHN", nom: "Jean", chapitres: 21 }],
      "/bible/LSG/JHN/3/": { version: "LSG", langue: "fr", livre: "JHN", nom: "Jean", chapitre: 3, versets: [{ numero: 16, texte: "Car Dieu a tant aimé le monde" }], precedent: null, suivant: null },
      "/bible/KJV/JHN/3/": { version: "KJV", langue: "en", livre: "JHN", nom: "John", chapitre: 3, versets: [{ numero: 16, texte: "For God so loved the world" }], precedent: null, suivant: null },
    }, appels);
    renderRoutes(routes, "/espace/salons/9");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /rejoindre la salle/i }));
    await waitFor(() => expect(lk.connect).toHaveBeenCalledWith("wss://salons.test", "jeton-court"));
    expect(lk.micro).not.toHaveBeenCalled(); // micro coupé à l'entrée
    // confidentialité : une publication du micro sans geste volontaire est coupée aussitôt
    act(() => lk.room!.emettre("LocalTrackPublished", { source: "microphone" }));
    expect(lk.micro).toHaveBeenLastCalledWith(false);
    lk.micro.mockClear();
    await user.click(await screen.findByRole("button", { name: /activer mon micro/i }));
    expect(lk.micro).toHaveBeenCalledWith(true);
    act(() => lk.room!.emettre("LocalTrackPublished", { source: "microphone" })); // publication voulue : conservée
    expect(lk.micro).not.toHaveBeenCalledWith(false);
    // interface immersive : grille avec photo/initiales, intervenant actif signalé par LiveKit, panneau de modération
    expect(screen.getByRole("region", { name: /salle : intercession du soir/i })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Bintou, parle, main levée" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Participants (2)" }));
    await user.click(screen.getByRole("button", { name: "Modérer Bintou" }));
    await user.click(screen.getByRole("menuitem", { name: "Couper le micro" }));
    await waitFor(() => expect(appels.some((a) => a.url.endsWith("/9/moderation/") && JSON.parse(a.init!.body as string).cible === 8)).toBe(true));
    await user.click(screen.getByRole("button", { name: /lever la main/i }));
    expect(lk.attributs).toHaveBeenCalledWith({ main: "1" });
    await user.click(screen.getByRole("button", { name: "Réagir" }));
    await user.click(screen.getByRole("menuitem", { name: "Réagir 🙏" }));
    expect(lk.donnees).toHaveBeenCalledWith("🙏", "reaction");
    // Live Bible : authentification par ticket, passage du lecteur, demande de lecture
    await waitFor(() => expect(FauxWebSocket.instances[0]?.envoyes[0]).toEqual({ type: "auth", ticket: "t" }));
    const ws = FauxWebSocket.instances[0];
    ws.recevoir({ type: "etat", v: 1, organisateur: 5, lecteur: 5, lecteur_nom: "Pasteur", demande: null, surlignes: [16], comparer: [], defilement: 16,
      propositions: [], position: { version: "LSG", livre: "JHN", chapitre: 3, verset: 16, references: { LSG: [3, 16] } }, moi: { uid: 7, lecture_seule: false, animateur: true, peut_piloter: false } });
    expect(await screen.findByText("Car Dieu a tant aimé le monde")).toBeInTheDocument();
    expect(screen.getByText("Lecteur : Pasteur")).toBeInTheDocument();
    // comparaison multiversion choisie par le lecteur (delta) : le verset KJV s'affiche sous le verset LSG
    ws.recevoir({ type: "etat", v: 2, comparer: ["KJV"] });
    expect(await screen.findByText("For God so loved the world")).toBeInTheDocument();
    ws.recevoir({ type: "demande_lecture", cible: 7, par: "Pasteur" });
    await user.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Accepter" }));
    expect(ws.envoyes.at(-1)).toEqual({ type: "accepter_lecture" });
    // réduire : la séance continue dans le mini-lecteur, puis quitter
    await user.click(screen.getByRole("button", { name: "Réduire (la séance continue)" }));
    const mini = await screen.findByRole("region", { name: "Séance en cours" });
    expect(lk.deconnexion).not.toHaveBeenCalled();
    await user.click(within(mini).getByRole("button", { name: "Quitter la salle" }));
    expect(lk.deconnexion).toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole("region", { name: "Séance en cours" })).not.toBeInTheDocument());
  });
});
