"use client";

import { useEffect } from "react";

export default function PwaRegistration() {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    void navigator.serviceWorker.register("/service-worker.js").catch((error: unknown) => {
      console.error("Could not register the Propulse service worker.", error);
    });
  }, []);

  return null;
}
