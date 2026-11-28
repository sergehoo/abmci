import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Hand, LogOut, MessageCircle, Mic, MicOff, Monitor, PhoneOff, Projector, ShieldOff, UserPlus, Video, VideoOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router";
import { Room, RoomEvent, Track, type Participant, type RemoteTrack } from "livekit-client";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge, Card, Input } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { AccesSalle, Salon } from "@/lib/types";
import { cn, formatDateTime, formatHeure } from "@/lib/utils";
import { EspaceFerme, useEspaceOuvert } from "@/features/espace/EspaceLayout";
import { LiveBiblePanel } from "./LiveBiblePanel";

const REACTIONS = ["🙏", "🙌", "❤️", "🔥", "Amen"];
type Message = { auteur: string; texte: string; verset?: boolean; moi?: boolean };

async function ecrire<T>(chemin: string, method: "POST" | "DELETE" | "PATCH", body?: unknown) {
  await ensureCsrf();
  return api<T>(chemin, { method, body });
}

const uid = (identite: string) => (identite.startsWith("u") ? Number(identite.slice(1)) : null);
const role = (p: Participant) => { try { return (JSON.parse(p.metadata || "{}").role as string) ?? "participant"; } catch { return "participant"; } };

/** Salle intégrée : micro et caméra coupés à l'entrée, activés seulement par l'utilisateur ; aucun enregistrement. */
function Salle({ salon, acces, onQuitter }: { salon: Salon; acces: AccesSalle; onQuitter: () => void }) {
  const notifier = useToast();
  const [room] = useState(() => new Room({ adaptiveStream: true, dynacast: true }));
  const [, rafraichir] = useState(0);
  const [etat, setEtat] = useState("Connexion…");
  const [messages, setMessages] = useState<Message[]>([]);
  const [bulles, setBulles] = useState<{ id: number; texte: string }[]>([]);
  const [saisie, setSaisie] = useState("");
  const [main, setMain] = useState(false);
  const audio = useRef<HTMLDivElement>(null);
  const majs = () => rafraichir((n) => n + 1);

  useEffect(() => {
    let actif = true;
    const bulle = (texte: string) => {
      const id = Date.now() + Math.random();
      setBulles((b) => [...b, { id, texte }]);
      setTimeout(() => setBulles((b) => b.filter((x) => x.id !== id)), 3000);
    };
    room
      .on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
        if (track.kind === Track.Kind.Audio && audio.current) audio.current.appendChild(track.attach());
        majs();
      })
      .on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => { track.detach().forEach((el) => el.remove()); majs(); })
      .on(RoomEvent.DataReceived, (payload: Uint8Array, p?: Participant, _k?: unknown, topic?: string) => {
        const texte = new TextDecoder().decode(payload);
        const auteur = p?.name || "Participant";
        if (topic === "reaction") bulle(`${texte} ${auteur}`);
        else if (topic === "chat" || topic === "verset") setMessages((m) => [...m, { auteur, texte, verset: topic === "verset" }]);
      })
      .on(RoomEvent.Disconnected, () => setEtat("Déconnecté"))
      .on(RoomEvent.ParticipantConnected, majs).on(RoomEvent.ParticipantDisconnected, majs)
      .on(RoomEvent.ActiveSpeakersChanged, majs).on(RoomEvent.TrackMuted, majs).on(RoomEvent.TrackUnmuted, majs)
      .on(RoomEvent.LocalTrackPublished, majs).on(RoomEvent.LocalTrackUnpublished, majs)
      .on(RoomEvent.ParticipantAttributesChanged, majs).on(RoomEvent.ParticipantPermissionsChanged, majs);
    room.connect(acces.url, acces.jeton, { autoSubscribe: true })
      .then(async () => {
        if (!actif) return;
        await room.startAudio().catch(() => undefined); // geste utilisateur : le bouton « Rejoindre »
        setEtat("Connecté");
        majs();
      })
      .catch((e: Error) => setEtat(`Connexion impossible : ${e.message}`));
    return () => { actif = false; room.disconnect(); };
  }, [room, acces]);

  const lp = room.localParticipant;
  const peut = (source: string) => {
    const p = lp?.permissions;
    if (!p) return acces.sources.includes(source);
    const noms = (p.canPublishSources ?? []).map((s) => String(s).toLowerCase());
    return p.canPublish && (noms.length === 0 || noms.some((n) => n.includes(source === "microphone" ? "micro" : source)));
  };
  const basculer = async (f: () => Promise<unknown>) => { try { await f(); } catch (e) { notifier(`Périphérique indisponible : ${(e as Error).message}`); } majs(); };
  const publier = async (topic: string, texte: string) => {
    await lp.publishData(new TextEncoder().encode(texte), { reliable: true, topic });
    if (topic === "reaction") setBulles((b) => [...b, { id: Date.now(), texte: `${texte} Vous` }]);
    else setMessages((m) => [...m, { auteur: "Vous", texte, verset: topic === "verset", moi: true }]);
  };
  const moderer = async (action: string, cible?: number) => {
    try { await ecrire(`/portail/salons-priere/${salon.id}/moderation/`, "POST", { action, cible }); notifier("Action effectuée."); }
    catch (e) { notifier((e as Error).message); }
  };
  const participants: Participant[] = [lp, ...room.remoteParticipants.values()].filter(Boolean);
  const animateur = acces.role !== "participant";
  const videos = participants.flatMap((p) => [...p.videoTrackPublications.values()].filter((t) => t.track && !t.isMuted).map((t) => ({ p, t: t.track! })));

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_minmax(0,420px)]">
      <Card className="relative space-y-3 p-4">
        <p className="text-xs text-subtle"><span className={cn("mr-1 inline-block size-2 rounded-full", etat === "Connecté" ? "bg-success" : "bg-danger")} />{etat} · {participants.length} présent(s) · aucun enregistrement</p>
        <div ref={audio} hidden />
        {videos.length > 0 && (
          <div className="flex gap-2 overflow-x-auto">
            {videos.map(({ p, t }) => <VideoTuile key={t.sid} nom={p.name || "Participant"} piste={t} />)}
          </div>
        )}
        <ul aria-label="Participants" className="grid grid-cols-3 gap-3 sm:grid-cols-4">
          {participants.map((p) => (
            <li key={p.identity} className="flex flex-col items-center gap-1 text-center text-sm">
              <span className={cn("relative grid size-14 place-items-center rounded-full bg-accent text-lg font-semibold ring-4 transition", p.isSpeaking ? "ring-success" : "ring-transparent")}>
                {(p.name || "?").slice(0, 1).toUpperCase()}
                {p.attributes?.main === "1" && <span className="absolute -right-1 -top-1" aria-label="main levée">✋</span>}
                <span className="absolute -bottom-1 -right-1 rounded-full bg-background p-0.5">{p.isMicrophoneEnabled ? <Mic className="size-3.5 text-success" /> : <MicOff className="size-3.5 text-subtle" />}</span>
              </span>
              <span className="max-w-full truncate">{p === lp ? "Vous" : p.name}</span>
              {role(p) !== "participant" && <span className="text-[10px] text-subtle">{role(p) === "organisateur" ? "Organisateur" : "Co-organisateur"}</span>}
              {animateur && p !== lp && uid(p.identity) && (
                <select aria-label={`Modérer ${p.name}`} className="h-7 max-w-full rounded border border-border bg-background text-xs" value="" onChange={(e) => e.target.value && moderer(e.target.value, uid(p.identity)!)}>
                  <option value="">Modérer…</option>
                  <option value="couper_micro">Couper le micro</option>
                  {salon.video && <option value="couper_camera">Couper la caméra</option>}
                  <option value="donner_parole">Donner la parole</option>
                  <option value="retirer_parole">Retirer la parole</option>
                  {acces.role === "organisateur" && <option value="promouvoir">Nommer co-organisateur</option>}
                  <option value="retirer">Retirer du salon</option>
                  <option value="exclure">Exclure</option>
                </select>
              )}
            </li>
          ))}
        </ul>
        <div className="absolute bottom-20 right-4 flex flex-col items-end gap-1">{bulles.map((b) => <span key={b.id} className="rounded-full bg-foreground/80 px-3 py-1 text-sm text-background">{b.texte}</span>)}</div>
        <div className="flex flex-wrap items-center justify-center gap-2 border-t border-border pt-3">
          <Button aria-pressed={lp?.isMicrophoneEnabled} disabled={!peut("microphone")} onClick={() => basculer(() => lp.setMicrophoneEnabled(!lp.isMicrophoneEnabled))}>
            {lp?.isMicrophoneEnabled ? <Mic /> : <MicOff />} {lp?.isMicrophoneEnabled ? "Couper mon micro" : "Activer mon micro"}
          </Button>
          {salon.video && <Button variant="outline" disabled={!peut("camera")} onClick={() => basculer(() => lp.setCameraEnabled(!lp.isCameraEnabled))}>
            {lp?.isCameraEnabled ? <Video /> : <VideoOff />} Caméra</Button>}
          {salon.partage_ecran && animateur && <Button variant="outline" onClick={() => basculer(() => lp.setScreenShareEnabled(!lp.isScreenShareEnabled))}><Monitor /> Écran</Button>}
          <Button variant="outline" aria-pressed={main} onClick={async () => { await lp.setAttributes({ main: main ? "0" : "1" }); setMain(!main); }}><Hand /> {main ? "Baisser la main" : "Lever la main"}</Button>
          {REACTIONS.map((r) => <Button key={r} size="sm" variant="ghost" aria-label={`Réagir ${r}`} onClick={() => publier("reaction", r)}>{r}</Button>)}
          {animateur && <Button variant="outline" onClick={async () => {
            const { url } = await ecrire<{ url: string }>(`/portail/salons-priere/${salon.id}/projection/`, "POST");
            await navigator.clipboard?.writeText(url); notifier("Lien de projection copié (valable 6 h).");
          }}><Projector /> Projection</Button>}
          {animateur && <Button variant="outline" className="text-danger" onClick={async () => { await moderer("terminer"); room.disconnect(); onQuitter(); }}><ShieldOff /> Terminer</Button>}
          <Button variant="outline" className="text-danger" onClick={() => { room.disconnect(); onQuitter(); }}><PhoneOff /> Quitter</Button>
        </div>
        {acces.discussion && (
          <div className="space-y-2 border-t border-border pt-3">
            <p className="flex items-center gap-1 text-sm font-medium"><MessageCircle className="size-4" aria-hidden /> Discussion (non conservée)</p>
            <ul aria-label="Discussion" className="max-h-48 space-y-1 overflow-y-auto text-sm">
              {messages.map((m, i) => <li key={i} className={cn("rounded px-2 py-1", m.verset ? "bg-accent/50" : m.moi ? "bg-primary/10" : "bg-surface-muted")}><strong>{m.auteur}</strong> : {m.texte}</li>)}
            </ul>
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (saisie.trim()) { publier("chat", saisie.trim()); setSaisie(""); } }}>
              <Input aria-label="Message" maxLength={500} value={saisie} onChange={(e) => setSaisie(e.target.value)} placeholder="Message…" />
              <Button type="submit">Envoyer</Button>
            </form>
          </div>
        )}
      </Card>
      <Card className="h-[70vh] p-4">
        <LiveBiblePanel salon={salon.id} onPartager={(t) => publier("verset", t)}
          participants={[...room.remoteParticipants.values()].map((p) => ({ uid: uid(p.identity) ?? 0, nom: p.name || "Participant" })).filter((p) => p.uid)} />
      </Card>
    </div>
  );
}

function VideoTuile({ nom, piste }: { nom: string; piste: Track }) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    piste.attach(ref.current);
    return () => { piste.detach(); };
  }, [piste]);
  return <figure className="relative w-56 shrink-0 overflow-hidden rounded-lg bg-black"><video ref={ref} autoPlay playsInline muted className="aspect-video w-full" /><figcaption className="absolute bottom-1 left-2 text-xs text-white">{nom}</figcaption></figure>;
}

export default function SalonPage() {
  const { id } = useParams();
  const ouvert = useEspaceOuvert("salons_priere");
  const qc = useQueryClient();
  const notifier = useToast();
  const salon = useQuery({ queryKey: ["salon", id], queryFn: () => api<Salon>(`/portail/salons-priere/${id}/`), enabled: ouvert });
  useTitre(salon.data?.titre ?? "Salon de prière");
  const [acces, setAcces] = useState<AccesSalle | null>(null);
  const [emails, setEmails] = useState("");
  const rafraichir = () => qc.invalidateQueries({ queryKey: ["salon", id] });
  const entrer = useMutation({
    mutationFn: () => ecrire<AccesSalle>(`/portail/salons-priere/${id}/jeton/`, "POST"),
    onSuccess: setAcces,
    onError: (e) => notifier((e as Error).message),
  });
  const action = useMutation({
    mutationFn: ({ chemin, method = "POST", body }: { chemin: string; method?: "POST" | "DELETE"; body?: unknown }) => ecrire(`/portail/salons-priere/${id}/${chemin}`, method, body),
    onSuccess: () => rafraichir(),
    onError: (e) => notifier((e as Error).message),
  });
  if (!ouvert) return <EspaceFerme titre="Les salons de prière ne sont pas encore ouverts">Ils seront disponibles ici dès leur ouverture.</EspaceFerme>;
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <Etat requete={salon} lignes={3}>
        {(s) => acces ? <Salle salon={s} acces={acces} onQuitter={() => { setAcces(null); rafraichir(); }} /> : (
          <Card className="space-y-3 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-semibold">{s.titre}</h1>
              {s.statut === "en_direct" && <Badge className="bg-danger/15 text-danger">En direct</Badge>}
              {s.mon_statut === "invite" && <Badge>Invitation</Badge>}
            </div>
            <p className="text-sm text-muted">{formatDateTime(s.debut)} – {formatHeure(s.fin)}{s.organisateur ? ` · organisé par ${s.organisateur}` : ""}</p>
            {s.sujets && <p className="whitespace-pre-line rounded-lg bg-surface-muted px-3 py-2 text-sm">{s.sujets}</p>}
            <div className="flex flex-wrap gap-2">
              {s.mode === "integre" && (s.salle_ouverte || s.animateur) && <Button onClick={() => entrer.mutate()} disabled={entrer.isPending}><Mic /> Rejoindre la salle</Button>}
              {s.mode !== "integre" && s.lien && <Button asChild><a href={s.lien} target="_blank" rel="noopener noreferrer"><Mic /> Rejoindre le salon</a></Button>}
              {s.mon_statut === "invite" && <>
                <Button variant="subtle" onClick={() => action.mutate({ chemin: "reponse/", body: { accepter: true } })}>Accepter</Button>
                <Button variant="ghost" onClick={() => action.mutate({ chemin: "reponse/", body: { accepter: false } })}>Décliner</Button>
              </>}
              {!s.animateur && s.mon_statut !== "invite" && (s.inscrit
                ? <Button variant="ghost" onClick={() => action.mutate({ chemin: "inscription/", method: "DELETE" })}><LogOut /> Me désinscrire</Button>
                : <Button variant="subtle" onClick={() => action.mutate({ chemin: "inscription/" })}>Je participe</Button>)}
              {s.animateur && <Button variant="ghost" className="text-danger" onClick={() => action.mutate({ chemin: "", method: "DELETE" })}>Annuler le salon</Button>}
            </div>
            <p className="text-xs text-subtle">{s.mode === "integre" ? "Salle audio intégrée (vidéo facultative), ouverte 15 minutes avant le début. Micro et caméra restent coupés tant que vous ne les activez pas. Aucun enregistrement." : "Lien externe communiqué aux inscrits 15 minutes avant le début."}</p>
            {s.animateur && (
              <div className="space-y-2 border-t border-border pt-3">
                <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); action.mutate({ chemin: "inviter/", body: { emails: emails.split(/[\s,;]+/).filter((x) => x.includes("@")) } }); setEmails(""); }}>
                  <Input aria-label="Inviter par e-mail" value={emails} onChange={(e) => setEmails(e.target.value)} placeholder="Adresses e-mail (virgules)" />
                  <Button type="submit" variant="outline"><UserPlus /> Inviter</Button>
                </form>
                <ul className="text-sm">{(s.participants ?? []).map((p) => <li key={p.id}>{p.nom} · <span className="text-subtle">{{ invite: "invité", accepte: "a accepté", decline: "a décliné", inscrit: "inscrit" }[p.statut] ?? p.statut}{p.exclu ? " · exclu" : ""}</span></li>)}</ul>
              </div>
            )}
          </Card>
        )}
      </Etat>
    </div>
  );
}
