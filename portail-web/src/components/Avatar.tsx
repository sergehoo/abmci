import { cn, initiales } from "@/lib/utils";

/** Photo du membre, ou ses initiales (aucune image par défaut). */
export function Avatar({ nom, photo, className }: { nom: string; photo?: string | null; className?: string }) {
  return photo ? (
    <img src={photo} alt="" className={cn("size-10 shrink-0 rounded-full object-cover", className)} />
  ) : (
    <span aria-hidden className={cn("grid size-10 shrink-0 place-items-center rounded-full bg-accent text-sm font-semibold text-primary", className)}>
      {initiales(nom)}
    </span>
  );
}
