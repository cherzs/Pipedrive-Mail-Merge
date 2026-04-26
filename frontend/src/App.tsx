import { useEffect } from "react";
import { NavLink, Route, Routes, useSearchParams } from "react-router-dom";

import { setSession } from "./lib/authStore";
import Analytics from "./pages/Analytics";
import Compose from "./pages/Compose";
import Dashboard from "./pages/Dashboard";
import Settings from "./pages/Settings";

const NAV_LINKS = [
  { to: "/", label: "Dashboard" },
  { to: "/compose", label: "Compose" },
  { to: "/analytics", label: "Analytics" },
  { to: "/settings", label: "Settings" }
];

export default function App() {
  const [searchParams, setSearchParams] = useSearchParams();

  useEffect(() => {
    const accessToken = searchParams.get("access_token");
    const refreshToken = searchParams.get("refresh_token");
    const accessExpiresAt = searchParams.get("access_expires_at");

    if (accessToken && refreshToken && accessExpiresAt) {
      setSession({
        accessToken,
        refreshToken,
        accessExpiresAt,
      });
      searchParams.delete("access_token");
      searchParams.delete("refresh_token");
      searchParams.delete("access_expires_at");
      searchParams.delete("pipedrive_connected");
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  return (
    <div className="min-h-screen bg-gradient-to-b from-brand-50 to-slate-50">
      <header className="sticky top-0 z-50 border-b border-white/20 bg-white/60 backdrop-blur-lg shadow-sm transition-all duration-300">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div>
            <h1 className="text-lg font-bold text-slate-900">PipeMerge</h1>
            <p className="text-xs text-slate-500">Pipedrive Mail Merge via Gmail</p>
          </div>

          <nav className="flex gap-2 rounded-xl bg-slate-100 p-1">
            {NAV_LINKS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium transition-all duration-200 ease-out ${isActive ? "bg-white text-brand-700 shadow-sm scale-105" : "text-slate-600 hover:text-slate-900 hover:bg-slate-200/50 hover:scale-105"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/compose" element={<Compose />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  );
}
