"use client";

import { useCallback, useEffect, useState } from "react";
import AuthForm from "@/components/AuthForm";
import Dashboard from "@/components/Dashboard";
import { restoreSession, setAuthLostHandler } from "@/lib/api";

export default function Home() {
  const [ready, setReady] = useState(false);
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    let alive = true;
    // if the session cookie is still valid, go straight to the dashboard
    setAuthLostHandler(() => setLoggedIn(false));
    restoreSession().then((ok) => {
      if (!alive) return;
      setLoggedIn(ok);
      setReady(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  const handleLogout = useCallback(() => setLoggedIn(false), []);

  if (!ready) return null;
  return loggedIn ? (
    <Dashboard onLogout={handleLogout} />
  ) : (
    <AuthForm onLoggedIn={() => setLoggedIn(true)} />
  );
}