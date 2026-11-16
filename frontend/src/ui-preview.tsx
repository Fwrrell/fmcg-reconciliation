import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import UiPreviewPage from "./pages/system/UiPreviewPage";

// Dev harness only: mirror runtime errors into the DOM so a headless dump can read them.
const report = (message: string) => {
  const el = document.getElementById("dev-errors");
  if (el) el.textContent = `${el.textContent ?? ""}${message}\n`;
};
window.addEventListener("error", (event) => report(`error: ${event.message}`));
window.addEventListener("unhandledrejection", (event) => report(`rejection: ${String(event.reason)}`));
const originalError = console.error;
console.error = (...args: unknown[]) => {
  originalError(...args);
  report(`console.error: ${args.map(String).join(" ")}`);
};

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <UiPreviewPage />
  </StrictMode>
);

// Dev harness only: assert the token layer resolves, so a no-op class can't pass review.
setTimeout(() => {
  const root = getComputedStyle(document.documentElement);
  const probe = document.createElement("div");
  probe.className = "bg-surface shadow-[var(--shadow-card)]";
  document.body.appendChild(probe);
  const computed = getComputedStyle(probe);
  const checks: [string, boolean][] = [
    ["shadow-card token", root.getPropertyValue("--shadow-card").trim().length > 0],
    ["ink-12 token", root.getPropertyValue("--ink-12").trim().length > 0],
    ["surface token", root.getPropertyValue("--surface").trim().length > 0],
    ["bg-surface resolves", computed.backgroundColor !== "rgba(0, 0, 0, 0)"],
    ["shadow-card resolves", computed.boxShadow !== "none"],
    ["body on ground", getComputedStyle(document.body).backgroundColor !== "rgba(0, 0, 0, 0)"],
  ];
  probe.remove();
  const failed = checks.filter(([, ok]) => !ok).map(([name]) => name);
  report(`tokens: ${checks.length - failed.length}/${checks.length} resolved${failed.length ? `, failed: ${failed.join(", ")}` : ""}`);
  document.documentElement.dataset.tokens = failed.length === 0 ? "ok" : `fail:${failed.join("|")}`;
}, 300);
