import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { api, getStoredSession, type AuthUser } from "./services/api";
import { Layout } from "./components/layout/Layout";
import { Home } from "./pages/Home";
import { Dashboard } from "./pages/Dashboard";
import { QueryExecution } from "./pages/QueryExecution";
import { Results } from "./pages/Results";
import { History } from "./pages/History";
import { KnowledgeGraph } from "./pages/KnowledgeGraph";
import { AgentConfig } from "./pages/AgentConfig";
import { Login } from "./pages/Login";
import { Signup } from "./pages/Signup";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const stored = getStoredSession();
    if (!stored) {
      setLoading(false);
      return;
    }

    api.getMe()
      .then((verifiedUser) => {
        if (active) setUser(verifiedUser);
      })
      .catch(() => {
        if (active) setUser(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="h-screen w-full flex items-center justify-center bg-[#0d0e10] text-[#c9a84c] font-mono text-sm tracking-widest">
        VERIFYING CREDENTIALS...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public pages */}
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />

        {/* Protected dashboard at /app */}
        <Route path="/app" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
          <Route index element={<Dashboard />} />
          <Route path="query/:id" element={<QueryExecution />} />
          <Route path="results/:id" element={<Results />} />
          <Route path="history" element={<History />} />
          <Route path="graph" element={<KnowledgeGraph />} />
          <Route path="settings" element={<AgentConfig />} />
        </Route>

        {/* Convenience & catch-all redirects */}
        <Route path="/dashboard" element={<Navigate to="/app" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
