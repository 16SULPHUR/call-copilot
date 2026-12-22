// The first file that runs. It puts the app into the empty <div id="root"> in index.html.

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import "./styles.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html must contain an element with the id 'root'");

// StrictMode starts every component twice while developing, to expose missing clean-up.
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
