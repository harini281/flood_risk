import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource-variable/montserrat";
import "leaflet/dist/leaflet.css";
import "./index.css";
import "./theme.css";
import App from "./App";
import { UnitsProvider } from "./units";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <UnitsProvider>
      <App />
    </UnitsProvider>
  </StrictMode>,
);
