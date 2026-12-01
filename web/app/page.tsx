"use client";

import { useCallback, useEffect, useState } from "react";
import AuthForm from "@/components/AuthForm";
import Dashboard from "@/components/Dashboard";
import { getToken } from "@/lib/api";

export default function Home() {
  const [ready, setReady] = useState(false);
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    setLoggedIn(!!getToken());
    setReady(true);
  }, []);

  const handleLogout = useCallback(() => setLoggedIn(false), []);

  if (!ready) return null;
  return loggedIn ? (
    <Dashboard onLogout={handleLogout} />
  ) : (
    <AuthForm onLoggedIn={() => setLoggedIn(true)} />
  );
}