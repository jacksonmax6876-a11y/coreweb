"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

const HISTORY_KEY = "propulse.navigation-history";

function readNavigationHistory(): string[] {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(HISTORY_KEY) || "[]");
    return Array.isArray(value)
      ? value.filter((path): path is string => typeof path === "string" && path.startsWith("/") && !path.startsWith("//"))
      : [];
  } catch {
    return [];
  }
}

export default function GoBackButton() {
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    const history = readNavigationHistory();
    if (history.at(-1) !== pathname) {
      history.push(pathname);
      sessionStorage.setItem(HISTORY_KEY, JSON.stringify(history.slice(-30)));
    }
  }, [pathname]);

  if (pathname === "/") return null;

  function goBack() {
    const history = readNavigationHistory();
    if (history.at(-1) === pathname) history.pop();
    const previousPath = history.pop();
    sessionStorage.setItem(HISTORY_KEY, JSON.stringify(history));
    router.push(previousPath || "/");
  }

  return (
    <button className="site-back-button" type="button" onClick={goBack}>
      <span aria-hidden="true">←</span> Go back
    </button>
  );
}
