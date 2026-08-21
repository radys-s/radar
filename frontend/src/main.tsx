import { StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
import { PreviewApp } from "./dev/PreviewApp";
import "./styles/global.css";

const root = document.getElementById("root");

if (!root) {
  throw new Error("Kořenový element aplikace nebyl nalezen.");
}

/**
 * The dashboard lives behind a login, so `?preview=ui` mounts a visual harness
 * with fixed data instead — the only way to review the layout without
 * credentials. Chosen here rather than inside App so App's hooks always run in
 * the same order, and guarded by DEV so the branch is dropped from production
 * builds along with the harness it references.
 */
function chooseRoot(): ReactNode {
  if (import.meta.env.DEV) {
    const wanted = new URLSearchParams(window.location.search).get("preview");
    if (wanted === "ui") return <PreviewApp />;
  }
  return <App />;
}

createRoot(root).render(
  <StrictMode>
    {chooseRoot()}
  </StrictMode>,
);
