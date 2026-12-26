// The first file that runs. It puts the app into the empty <div id="root"> in index.html.

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
// The letters come with the app instead of from Google, so no visitor's address goes there.
import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-devanagari/wdth.css";
import "./styles/base.css";
import "./styles/app.css";
import "./styles/call.css";
import "./styles/landing.css";
import "./styles/settings.css";
import "./styles/connections.css";
import "./styles/platforms.css";
import "./styles/flow.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html must contain an element with the id 'root'");

// StrictMode starts every component twice while developing, to expose missing clean-up.
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
