import { BookOpen, Maximize2, Mic, MicOff, PhoneOff, Users } from "lucide-react";
import { useLocation, useNavigate } from "react-router";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import { chrono, useSalleOptionnelle } from "./salle";

/** Mini-lecteur persistant : la séance continue pendant la navigation dans le portail. */
export function MiniSalle() {
  const s = useSalleOptionnelle();
  const { pathname } = useLocation();
  const naviguer = useNavigate();
  const notifier = useToast();
  if (!s?.room || !s.salon || s.etat === "deconnecte" || pathname === `/espace/salons/${s.salon.id}`) return null;
  const lp = s.room.localParticipant;
  const micro = !!lp?.isMicrophoneEnabled;
  const parle = s.participants.find((p) => p.isSpeaking && p.isMicrophoneEnabled);
  const passage = s.lb.etat?.position;
  const ouvrir = () => naviguer(`/espace/salons/${s.salon!.id}`);
  return (
    <div className="dark">
      <div aria-hidden className="h-20" />{/* rien du portail n'est masqué par le mini-lecteur */}
      <div role="region" aria-label="Séance en cours" className="fixed inset-x-3 bottom-3 z-40 flex items-center gap-2 rounded-full border border-white/10 bg-[#141722]/95 py-1.5 pl-2 pr-1.5 text-white shadow-2xl backdrop-blur sm:inset-x-auto sm:right-4 sm:w-[420px]">
        <button type="button" onClick={ouvrir} className="flex min-w-0 flex-1 items-center gap-2.5 text-left" aria-label="Revenir à la salle">
          <span className="relative grid size-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-600">
            <span className={cn("absolute inset-0 rounded-full", parle && "bg-emerald-400/50 animate-[salle-halo_1.3s_ease-out_infinite]")} />
            <Users className="relative size-4" aria-hidden />
          </span>
          <span className="min-w-0">
            <span className="flex items-center gap-1.5 text-sm font-semibold"><span className="size-1.5 shrink-0 rounded-full bg-red-500 animate-[salle-direct_1.6s_ease-in-out_infinite]" /><span className="truncate">{s.salon.titre}</span></span>
            <span className="block truncate text-[11px] text-white/70">
              <span className="font-mono tabular-nums">{chrono(s.debut ? Date.now() - s.debut : 0)}</span> · {s.participants.length} participant(s)
              {s.etat === "reconnexion" ? " · reconnexion…" : parle ? ` · ${parle === lp ? "Vous parlez" : `${parle.name} parle`}` : ""}
              {passage && <> · <BookOpen className="inline size-3" aria-hidden /> {passage.livre} {passage.chapitre}</>}
            </span>
          </span>
        </button>
        <button type="button" aria-label={micro ? "Couper mon micro" : "Activer mon micro"} aria-pressed={micro} disabled={!s.peut("microphone")}
          onClick={async () => { const m = await s.basculerMicro(); if (m) notifier(m); }}
          className={cn("grid size-9 shrink-0 place-items-center rounded-full disabled:opacity-40", micro ? "bg-indigo-500" : "bg-white/10 text-red-400")}>
          {micro ? <Mic className="size-4" /> : <MicOff className="size-4" />}
        </button>
        <button type="button" aria-label="Agrandir la salle" onClick={ouvrir} className="grid size-9 shrink-0 place-items-center rounded-full bg-white/10"><Maximize2 className="size-4" /></button>
        <button type="button" aria-label="Quitter la salle" onClick={() => s.quitter()} className="grid size-9 shrink-0 place-items-center rounded-full bg-red-600"><PhoneOff className="size-4" /></button>
      </div>
    </div>
  );
}
