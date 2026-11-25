import "@fontsource-variable/inter";
import "./index.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Uygulama } from "./Uygulama";

const sorguIstemcisi = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 60_000, refetchOnWindowFocus: true } },
});

const kok = document.getElementById("kok");
if (!kok) throw new Error("Kök öğe bulunamadı.");

createRoot(kok).render(
  <StrictMode>
    <QueryClientProvider client={sorguIstemcisi}>
      <Uygulama />
    </QueryClientProvider>
  </StrictMode>,
);
