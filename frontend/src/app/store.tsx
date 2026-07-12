import { createContext, useContext, useState, useCallback, ReactNode } from "react";

interface AppState {
  sidebarOpen: boolean;
  theme: "light" | "dark";
}

interface AppContextType {
  state: AppState;
  toggleSidebar: () => void;
  setTheme: (theme: "light" | "dark") => void;
}

const AppContext = createContext<AppContextType | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState>({
    sidebarOpen: false,
    theme: "light",
  });

  const toggleSidebar = useCallback(() => {
    setState((prev) => ({ ...prev, sidebarOpen: !prev.sidebarOpen }));
  }, []);

  const setTheme = useCallback((theme: "light" | "dark") => {
    setState((prev) => ({ ...prev, theme }));
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, []);

  return (
    <AppContext.Provider value={{ state, toggleSidebar, setTheme }}>
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used within <AppProvider>");
  return ctx;
}
