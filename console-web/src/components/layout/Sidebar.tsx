import * as Tooltip from "@radix-ui/react-tooltip";
import { ArrowUpRight, ChevronDown, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useState } from "react";
import { NavLink, useLocation } from "react-router";
import type { NavItem, NavModule } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ModuleIcon } from "./icons";

const itemClass = "flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm text-muted hover:bg-surface-muted hover:text-foreground";

/** Lien d'entrée : route React, ou page de l'ancien back-office (navigation complète, coexistence). */
function EntryLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  if (item.kind === "spa") {
    return (
      <NavLink
        to={item.href}
        end={item.href === "/" || item.href.endsWith("/nouveau") || item.href.endsWith("/corbeille") || item.href === "/evenements"}
        onClick={onNavigate}
        className={({ isActive }) => cn(itemClass, isActive && "bg-accent font-medium text-primary")}
      >
        {item.label}
      </NavLink>
    );
  }
  return (
    <a href={item.href} className={itemClass} title="Ouvre l'interface actuelle (en cours de migration)">
      <span className="flex-1 truncate">{item.label}</span>
      <ArrowUpRight className="size-3.5 shrink-0 text-subtle" aria-label="ancienne interface" />
    </a>
  );
}

function firstHref(module: NavModule) {
  return module.items[0];
}

export function Sidebar({
  navigation,
  collapsed,
  onToggle,
  onNavigate,
}: {
  navigation: NavModule[];
  collapsed: boolean;
  onToggle?: () => void;
  onNavigate?: () => void;
}) {
  const location = useLocation();
  const actif = (href: string) => (href === "/" ? location.pathname === "/" : location.pathname.startsWith(href));
  const activeModule = navigation.find((m) => m.items.some((i) => i.kind === "spa" && actif(i.href)));
  const [open, setOpen] = useState<Record<string, boolean>>(() => (activeModule ? { [activeModule.code]: true } : {}));

  return (
    <nav aria-label="Navigation principale" className="flex h-full flex-col">
      <div className={cn("flex h-14 items-center gap-2.5 border-b border-border px-3", collapsed && "justify-center px-0")}>
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white shadow-sm shadow-black/20">
          <img src="/console/icons/favicon-64.png" alt="" className="size-7" />
        </span>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <p className="truncate text-sm font-semibold">Alliance Connect</p>
            <p className="truncate text-xs text-subtle">Administration</p>
          </div>
        )}
      </div>

      <Tooltip.Provider delayDuration={150}>
        <ul className="flex-1 space-y-0.5 overflow-y-auto p-2">
          {navigation.map((m) => {
            const single = m.items.length === 1 && m.items[0].kind === "spa";
            if (collapsed) {
              const target = firstHref(m);
              const inner = <ModuleIcon name={m.icon} className="size-5" />;
              return (
                <li key={m.code}>
                  <Tooltip.Root>
                    <Tooltip.Trigger asChild>
                      {target.kind === "spa" ? (
                        <NavLink
                          to={target.href}
                          end
                          aria-label={m.label}
                          className={({ isActive }) =>
                            cn("mx-auto grid size-10 place-items-center rounded-lg text-muted hover:bg-surface-muted",
                              isActive && "bg-accent text-primary")
                          }
                        >
                          {inner}
                        </NavLink>
                      ) : (
                        <a href={target.href} aria-label={m.label}
                          className="mx-auto grid size-10 place-items-center rounded-lg text-muted hover:bg-surface-muted">
                          {inner}
                        </a>
                      )}
                    </Tooltip.Trigger>
                    <Tooltip.Portal>
                      <Tooltip.Content side="right" sideOffset={8}
                        className="z-50 rounded-md bg-foreground px-2 py-1 text-xs text-background">
                        {m.label}
                      </Tooltip.Content>
                    </Tooltip.Portal>
                  </Tooltip.Root>
                </li>
              );
            }
            if (single) {
              return (
                <li key={m.code}>
                  <NavLink
                    to={m.items[0].href}
                    end
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn("flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium text-foreground hover:bg-surface-muted",
                        isActive && "bg-accent text-primary")
                    }
                  >
                    <ModuleIcon name={m.icon} className="size-4.5" />
                    {m.label}
                  </NavLink>
                </li>
              );
            }
            const expanded = !!open[m.code];
            return (
              <li key={m.code}>
                <button
                  type="button"
                  aria-expanded={expanded}
                  onClick={() => setOpen((o) => ({ ...o, [m.code]: !o[m.code] }))}
                  className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium text-foreground hover:bg-surface-muted"
                >
                  <ModuleIcon name={m.icon} className="size-4.5" />
                  <span className="flex-1 text-left">{m.label}</span>
                  <ChevronDown className={cn("size-4 text-subtle transition-transform", expanded && "rotate-180")} />
                </button>
                {expanded && (
                  <ul className="mt-0.5 mb-1 ml-4 space-y-0.5 border-l border-border pl-2.5">
                    {m.items.map((i) => (
                      <li key={i.href}>
                        <EntryLink item={i} onNavigate={onNavigate} />
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      </Tooltip.Provider>

      {onToggle && (
        <div className="border-t border-border p-2">
          <button
            type="button"
            onClick={onToggle}
            className={cn(itemClass, "w-full", collapsed && "justify-center")}
            aria-label={collapsed ? "Déplier le menu" : "Replier le menu"}
          >
            {collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
            {!collapsed && "Replier le menu"}
          </button>
        </div>
      )}
    </nav>
  );
}
