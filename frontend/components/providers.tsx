"use client";
import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {Tooltip} from "radix-ui";
import type {ReactNode} from "react";
import {createContext, useContext, useEffect, useState} from "react";
import {Toaster} from "sonner";
import {ApiError} from "@/lib/api";

export type ThemeChoice = "light" | "dark" | "system";
const ThemeContext = createContext<{theme: ThemeChoice; resolved: "light" | "dark"; setTheme: (t: ThemeChoice) => void}>({
  theme: "system", resolved: "light", setTheme: () => {},
});
export const useTheme = () => useContext(ThemeContext);

function readTheme(): ThemeChoice {
  try {
    const value = localStorage.getItem("opssentinel-theme");
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

export function Providers({children}: {children: ReactNode}) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000, refetchOnWindowFocus: true,
        retry: (count, error) => !(error instanceof ApiError && [401, 403, 404].includes(error.status)) && count < 2,
      },
    },
  }));
  const [theme, setThemeState] = useState<ThemeChoice>("system");
  const [systemDark, setSystemDark] = useState(false);
  useEffect(() => {
    setThemeState(readTheme());
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    setSystemDark(media.matches);
    const listener = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    media.addEventListener("change", listener);
    return () => media.removeEventListener("change", listener);
  }, []);
  const resolved = theme === "system" ? (systemDark ? "dark" : "light") : theme;
  useEffect(() => {
    document.documentElement.classList.toggle("dark", resolved === "dark");
  }, [resolved]);
  const setTheme = (value: ThemeChoice) => {
    setThemeState(value);
    try {
      localStorage.setItem("opssentinel-theme", value);
    } catch {
      /* storage unavailable: preference lasts for this session only */
    }
  };
  return (
    <ThemeContext.Provider value={{theme, resolved, setTheme}}>
      <QueryClientProvider client={client}>
        <Tooltip.Provider>
          {children}
          <Toaster position="bottom-right" theme={resolved} richColors closeButton />
        </Tooltip.Provider>
      </QueryClientProvider>
    </ThemeContext.Provider>
  );
}
