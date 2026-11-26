/** Seuls les chemins internes du portail sont acceptés comme destination (pas de redirection ouverte). */
export function suiteSure(v: string | null) {
  return v && /^\/[a-zA-Z0-9/_\-%.]*$/.test(v) && !v.startsWith("//") && !v.includes("..") ? v : "/espace";
}
