import { Toaster } from "sonner";
import { AppProvider } from "@/app/store";
import { AppRoutes } from "@/app/routes";

export default function App() {
  return (
    <AppProvider>
      <AppRoutes />
      <Toaster
        position="top-right"
        richColors
        closeButton
        toastOptions={{
          duration: 3000,
        }}
      />
    </AppProvider>
  );
}
