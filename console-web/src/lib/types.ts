export type NavItem = { label: string; kind: "spa" | "legacy" | "admin"; href: string };
export type NavModule = { code: string; label: string; icon: string; items: NavItem[] };
export type Assemblee = { id: number; name: string };

export type Session = {
  user: { id: number; name: string; email: string; initials: string; is_superuser: boolean };
  legacy_access: boolean;
  /** « module.action » → « all » (toutes les assemblées) ou liste d'identifiants d'assemblées */
  permissions: Record<string, "all" | number[]>;
  national: boolean;
  eglises: Assemblee[];
  flags: Record<string, boolean>;
  navigation: NavModule[];
  legacy_backoffice_url: string;
};

export type Kpi = {
  code: string;
  label: string;
  value: number;
  unit?: string;
  previous?: number;
  hint?: string;
  href?: string | null;
};

export type Courbe = { code: string; label: string; values: number[] };

export type Alerte = { level: "critical" | "warning"; message: string; href?: string | null };

export type Activite = {
  type: string;
  label: string;
  detail: string;
  context?: string | null;
  date: string;
  href?: string | null;
};

export type DashboardData = {
  filters: {
    periode: number;
    periodes: number[];
    eglise: number | null;
    departement: number | null;
    eglises: Assemblee[];
    departements: Assemblee[];
  };
  kpis: Kpi[];
  series: { mois: string[]; courbes: Courbe[] };
  alerts: Alerte[];
  activities: Activite[];
};
