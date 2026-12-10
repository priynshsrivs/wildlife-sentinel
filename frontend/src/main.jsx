import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import AuthGate from "./components/AuthGate.jsx";
import "@fontsource-variable/inter";
import "./index.css";
import "./App.css";
import "./styles/refresh.css";
import "./styles/glass.css";
createRoot(document.getElementById("root")).render(
  <AuthGate>{(role, signOut) => <App role={role} onSignOut={signOut} />}</AuthGate>,
);
