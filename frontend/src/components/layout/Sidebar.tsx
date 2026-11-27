import { Activity, History, LogOut, Settings, Network } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { api, getStoredSession } from "@/services/api";
import aegisLogo from "@/assets/aegis_logo.png";

export function Sidebar() {
  const location = useLocation();
  const navigate = useNavigate();
  const session = getStoredSession();

  const links = [
    { name: "Operation Center", href: "/app", icon: Activity, exact: true },
    { name: "Knowledge Graph", href: "/app/graph", icon: Network },
    { name: "Threat Logs", href: "/app/history", icon: History },
    { name: "Swarm Config", href: "/app/settings", icon: Settings },
  ];

  const handleLogout = async () => {
    await api.logout();
    navigate("/login");
  };

  return (
    <aside className="hidden w-64 shrink-0 flex-col border-r border-border/70 bg-card/70 backdrop-blur-xl md:flex">
      <div className="flex h-20 items-center border-b border-border/60 px-6 gap-3">
        <img
          src={aegisLogo}
          alt="AEGIS"
          className="h-9 w-9 object-contain"
          style={{
            borderRadius: "8px",
            border: "1px solid rgba(201,168,76,0.3)",
            boxShadow: "0 0 10px rgba(201,168,76,0.15)",
          }}
        />
        <div>
          <h1 className="text-lg font-bold tracking-tight">AEGIS</h1>
          <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">Intelligence OS</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 p-4">
        {links.map((link) => {
          const Icon = link.icon;
          const isActive = link.exact
            ? location.pathname === link.href || location.pathname.startsWith("/app/query") || location.pathname.startsWith("/app/results")
            : location.pathname === link.href || location.pathname.startsWith(link.href + "/");

          return (
            <Link
              key={link.name}
              to={link.href}
              className={cn(
                "group flex items-center rounded-xl px-3 py-3 text-sm font-semibold transition-all duration-200",
                isActive
                  ? "bg-accent text-accent-foreground shadow-sm"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              )}
            >
              <Icon className="mr-3 h-[18px] w-[18px] transition-transform group-hover:scale-105" />
              {link.name}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-border/60 p-4 space-y-3">
        <div className="rounded-xl border border-border/60 bg-secondary/50 p-3.5 space-y-1">
          <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted-foreground">Authenticated Operative</p>
          <p className="text-xs font-semibold text-foreground truncate">{session?.user?.full_name || session?.user?.email}</p>
          <div className="flex items-center text-xs font-semibold text-emerald-600 dark:text-emerald-400 pt-1">
            <div className="mr-2 h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
            Agents Online
          </div>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-2 rounded-xl border border-border/70 px-3 py-2 text-xs font-semibold text-muted-foreground hover:bg-destructive/10 hover:text-destructive hover:border-destructive/30 transition-colors"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </aside>
  );
}
