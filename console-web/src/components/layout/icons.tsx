import {
  BarChart3,
  Briefcase,
  Building2,
  CalendarDays,
  Circle,
  GraduationCap,
  HandHeart,
  HeartHandshake,
  LayoutDashboard,
  Library,
  Megaphone,
  MessagesSquare,
  Settings,
  Sparkles,
  Sun,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";

// Icônes des modules renvoyés par le serveur (nom lucide) — liste fermée, repli neutre
const ICONS: Record<string, LucideIcon> = {
  "layout-dashboard": LayoutDashboard,
  building: Building2,
  "bar-chart": BarChart3,
  "messages-square": MessagesSquare,
  users: Users,
  "heart-handshake": HeartHandshake,
  "calendar-days": CalendarDays,
  "graduation-cap": GraduationCap,
  wallet: Wallet,
  megaphone: Megaphone,
  library: Library,
  "hand-heart": HandHeart,
  briefcase: Briefcase,
  settings: Settings,
  sparkles: Sparkles,
  sun: Sun,
};

export function ModuleIcon({ name, className }: { name: string; className?: string }) {
  const Icon = ICONS[name] ?? Circle;
  return <Icon className={className} aria-hidden />;
}
