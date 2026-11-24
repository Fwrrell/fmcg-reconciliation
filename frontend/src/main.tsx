import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./index.css";
import AppRouter from "@/app/router";
import { Providers } from "@/app/providers";
import { ErrorBoundary } from "@/components/common/ErrorBoundary";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <Providers>
        <BrowserRouter>
          <AppRouter />
        </BrowserRouter>
      </Providers>
    </ErrorBoundary>
  </StrictMode>
);
