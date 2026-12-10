import { mergeAlert } from "./utils/alerts";
import { lazy, Suspense } from "react";
import DashboardPage from "./pages/DashboardPage";
const CameraPage = lazy(() => import("./pages/CameraPage"));
const MonitoringPage = lazy(() => import("./pages/MonitoringPage"));
const AlertsPage = lazy(() => import("./pages/AlertsPage"));
const MapPage = lazy(() => import("./pages/MapPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));
const CamerasPage = lazy(() => import("./pages/CamerasPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
import ClearLogsDialog from "./components/ClearLogsDialog";
import IncidentDialog from "./components/IncidentDialog";
import ComputeModeBadge from "./components/ComputeModeBadge";
import Sidebar from "./components/Sidebar";
import { useScrollReveal, useScrollProgress } from "./hooks/useScrollReveal";

import LandingExperience from "./pages/LandingExperience";

import GlassButton from "./components/GlassButton";
import GlobalStyles from "./components/GlobalStyles";
import { DEFAULT_LOCATION, COLORS } from "./constants/theme";
import {
  API_BASE,
  HEALTH_URL,
  apiFetch,
  openAlertSocket,
  responseError,
} from "./api/client";

import { useState, useEffect, useRef, useCallback, useMemo } from "react";

import tigerImage from "./assets/tiger.webp";
import poachersImage from "./assets/poachers.webp";
import vehicleImage from "./assets/vehicle.webp";
import trespasserImage from "./assets/trespasser.webp";

// Illustrative detection imagery
import poachingBg from "./assets/poaching-bg.webp";
import trespasserBg from "./assets/trespasser-bg.webp";


import { motion, AnimatePresence } from "framer-motion";

import {
  LayoutDashboard,
  Camera as CameraIcon,
  TriangleAlert,
  Map as MapIcon,
  BarChart3,
  Video,
  Settings as SettingsIcon,
  RefreshCw,
  Trash2,
  Server,
  Menu,
} from "lucide-react";


/* =========================================================
CONFIGURATION
========================================================= */

/* =========================================================
ANIMATIONS
========================================================= */

/* =========================================================
GLOBAL CSS
========================================================= */

export default function App({ role = "viewer", onSignOut }) {
  const canOperate = ["operator", "admin"].includes(role);
  const canAdmin = role === "admin";
  const [viewMode, setViewMode] = useState("landing");

  const [activeTab, setActiveTab] = useState("dashboard");
  const [activeSlide, setActiveSlide] = useState(0);
  const [direction, setDirection] = useState(1);

  const [mobileMenu, setMobileMenu] = useState(false);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem("sentinel.sidebar.collapsed") === "1";
    } catch {
      return false;
    }
  });
  const [fusionKey, setFusionKey] = useState(0);
  const [deliveryMs, setDeliveryMs] = useState(null);
  const mainRef = useRef(null);
  const scrollProgress = useScrollProgress();

  const [alerts, setAlerts] = useState([]);

  const [stats, setStats] = useState({
    total_events: 0,
    critical_intrusions: 0,
    high_threats: 0,
    wildlife_sightings: 0,
    active_camera_nodes: 0,
  });

  const [analytics, setAnalytics] = useState(null);
  const [health, setHealth] = useState(null);
  // null means the backend offers no /api/suspicion endpoint (yet).
  const [suspicionNodes, setSuspicionNodes] = useState(null);

  const [cameras, setCameras] = useState([]);

  const [alertFilter, setAlertFilter] = useState("ALL");

  const [cameraSubTab, setCameraSubTab] = useState("webcam");

  const [monitoringTab, setMonitoringTab] = useState("multi");

  const [isWebcamStreaming, setIsWebcamStreaming] = useState(false);

  const [webcamDetection, setWebcamDetection] = useState(null);

  const [uploadDetection, setUploadDetection] = useState(null);
  const [audioDetection, setAudioDetection] = useState(null);

  const [wsConnected, setWsConnected] = useState(false);

  const [backendOnline, setBackendOnline] = useState(false);

  const [uploading, setUploading] = useState(false);

  const [analyzingUpload, setAnalyzingUpload] = useState(false);

  const [confThreshold, setConfThreshold] = useState(0.45);

  const [geofenceRadius, setGeofenceRadius] = useState(800);

  const [discordConfigured, setDiscordConfigured] = useState(false);
  const [availableStreams, setAvailableStreams] = useState([]);
  const [rangerHQ, setRangerHQ] = useState(DEFAULT_LOCATION);

  const [dashboardImage, setDashboardImage] = useState(null);

  const [remoteStreams, setRemoteStreams] = useState({
    COMPUTER_2: false,
    COMPUTER_3: false,
  });

  const [location, setLocation] = useState(DEFAULT_LOCATION);

  const [locationStatus, setLocationStatus] = useState("Reserve Center");

  const [selectedAlert, setSelectedAlert] = useState(null);

  const [refreshing, setRefreshing] = useState(false);
  const [clearLogsOpen, setClearLogsOpen] = useState(false);
  const [clearingLogs, setClearingLogs] = useState(false);
  const [clearLogsError, setClearLogsError] = useState("");

  const [toast, setToast] = useState(null);

  const webcamRef = useRef(null);
  const inferenceBusy = useRef(false);
  const alertRevision = useRef(0);
  const fetchRevision = useRef(0);
  const toastTimer = useRef(null);
  const [uploadError, setUploadError] = useState("");
  useEffect(() => () => clearTimeout(toastTimer.current), []);
  useEffect(
    () => () => {
      if (dashboardImage) URL.revokeObjectURL(dashboardImage);
    },
    [dashboardImage],
  );

  const imageInputRef = useRef(null);
  const videoInputRef = useRef(null);
  const audioInputRef = useRef(null);
  const slides = [
    {
      title: "ANIMAL",
      subtitle: "WILDLIFE DETECTED",
      description: "AI identifies and tracks wildlife movement in real time.",
      image: tigerImage,
      backgroundImage: tigerImage,
      imageAlt: "Tiger detected by Sentinel",
      imagePosition: "center center",
      accent: "#4ade80",
    },
    {
      title: "POACHING",
      subtitle: "THREAT DETECTED",
      description: "Suspicious activity detected inside a protected zone.",
      image: poachersImage,
      backgroundImage: poachingBg,
      imageAlt: "Poaching threat detected by Sentinel",
      imagePosition: "center center",
      accent: "#ef4444",
    },
    {
      title: "VEHICLE",
      subtitle: "UNAUTHORIZED VEHICLE",
      description: "Vehicle movement detected near a restricted boundary.",
      image: vehicleImage,
      backgroundImage: vehicleImage,
      imageAlt: "Unauthorized vehicle detected by Sentinel",
      imagePosition: "center center",
      accent: "#38bdf8",
    },
    {
      title: "TRESPASSER",
      subtitle: "HUMAN INTRUSION",
      description: "Human presence detected inside the reserve.",
      image: trespasserImage,
      backgroundImage: trespasserBg,
      imageAlt: "Human intrusion detected by Sentinel",
      imagePosition: "center center",
      accent: "#f59e0b",
    },
  ];

  /* =====================================================
TOAST
===================================================== */

  const showToast = useCallback((message, type = "info") => {
    setToast({
      message,
      type,
    });

    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => {
      setToast(null);
    }, 3200);
  }, []);

  /* =====================================================
FETCH ALL BACKEND DATA
===================================================== */

  /*
   * Optional telemetry: compute mode from /health and per-node suspicion from
   * /api/suspicion. Older backends lack these, so failures only hide the data.
   */
  const loadOptionalTelemetry = useCallback(async () => {
    const [healthRes, suspicionRes] = await Promise.allSettled([
      apiFetch(HEALTH_URL),
      apiFetch(`${API_BASE}/suspicion`),
    ]);
    if (healthRes.status === "fulfilled" && healthRes.value.ok) {
      try {
        setHealth(await healthRes.value.json());
      } catch {
        setHealth(null);
      }
    } else setHealth(null);
    if (suspicionRes.status === "fulfilled" && suspicionRes.value.ok) {
      try {
        const data = await suspicionRes.value.json();
        setSuspicionNodes(Array.isArray(data) ? data : null);
      } catch {
        setSuspicionNodes(null);
      }
    } else setSuspicionNodes(null);
  }, []);

  const fetchAllData = useCallback(
    async (silent = false) => {
      const requestRevision = ++fetchRevision.current;
      const startingAlerts = alertRevision.current;
      if (!silent) {
        setRefreshing(true);
      }

      try {
        const responses = await Promise.allSettled([
          apiFetch(`${API_BASE}/alerts`),
          apiFetch(`${API_BASE}/stats`),
          apiFetch(`${API_BASE}/analytics`),
          apiFetch(`${API_BASE}/cameras`),
          apiFetch(`${API_BASE}/settings`),
        ]);

        if (requestRevision !== fetchRevision.current) return;
        const [alertsRes, statsRes, analyticsRes, camerasRes, settingsRes] =
          responses;
        loadOptionalTelemetry();

        let successfulResponses = 0;

        if (alertsRes.status === "fulfilled" && alertsRes.value.ok) {
          const data = await alertsRes.value.json();

          if (startingAlerts === alertRevision.current && Array.isArray(data))
            setAlerts(data);

          successfulResponses += 1;
        }

        if (statsRes.status === "fulfilled" && statsRes.value.ok) {
          const data = await statsRes.value.json();

          setStats((prev) => ({
            ...prev,
            ...data,
          }));

          successfulResponses += 1;
        }

        if (analyticsRes.status === "fulfilled" && analyticsRes.value.ok) {
          const data = await analyticsRes.value.json();

          setAnalytics(data);

          successfulResponses += 1;
        }

        if (camerasRes.status === "fulfilled" && camerasRes.value.ok) {
          const data = await camerasRes.value.json();

          setCameras(data);

          successfulResponses += 1;
        }

        if (settingsRes.status === "fulfilled" && settingsRes.value.ok) {
          const settings = await settingsRes.value.json();
          setRemoteStreams(settings.remote_streams || {});
          setAvailableStreams(settings.available_streams || []);
          setDiscordConfigured(settings.discord_webhook_configured);
          setRangerHQ(settings.ranger_hq);

          if (settings.confidence_threshold !== undefined) {
            setConfThreshold(Number(settings.confidence_threshold));
          }

          if (settings.geofence_core_radius_m !== undefined) {
            setGeofenceRadius(Number(settings.geofence_core_radius_m));
          }

          /*
           * Don't automatically pull the Discord
           * webhook back into the browser.
           * The backend should keep that secret.
           */

          successfulResponses += 1;
        }

        /*
         * All five main API endpoints need to work
         * before the dashboard reports the backend
         * as fully online.
         */
        const backendHealthy = successfulResponses === 5;

        setBackendOnline(backendHealthy);

        if (!silent) {
          if (backendHealthy) {
            showToast("Telemetry synchronized", "success");
          } else {
            showToast(
              `${successfulResponses}/5 backend services available`,
              "warning",
            );
          }
        }
      } catch (error) {
        console.error("Data fetch error:", error);

        setBackendOnline(false);

        if (!silent) {
          showToast("Backend connection failed", "danger");
        }
      } finally {
        if (requestRevision === fetchRevision.current) {
          setRefreshing(false);
        }
      }
    },
    [showToast, loadOptionalTelemetry],
  );

  /* =====================================================
INITIAL DATA + WEBSOCKET
===================================================== */
  useEffect(() => {
    const initialFetch = setTimeout(() => fetchAllData(true), 0);

    let socket = null;
    let reconnectTimer = null;
    let stopped = false;

    const connectWebSocket = async () => {
      if (stopped) {
        return;
      }

      try {
        socket = await openAlertSocket();
        if (stopped) {
          socket.close();
          return;
        }

        socket.onopen = () => {
          setWsConnected(true);
          // WebSocket delivery is not a durable log: reconcile from the
          // persisted incidents after every (re)connect so nothing sent
          // while disconnected is missed.
          fetchAllData(true);
        };

        socket.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data);
            const receivedAt = performance.now();
            // Acknowledge only after React has applied and painted the
            // update (two animation frames), so the ACK means "displayed"
            // rather than merely "received by the socket".
            const acknowledge = () => {
              if (!message.event_id) return;
              requestAnimationFrame(() =>
                requestAnimationFrame(() => {
                  setDeliveryMs(Math.round(performance.now() - receivedAt));
                  if (socket.readyState === 1)
                    socket.send(
                      JSON.stringify({ type: "ACK", event_id: message.event_id }),
                    );
                }),
              );
            };
            if (message.type === "CLEAR_ALERTS") {
              alertRevision.current++;
              setAlerts([]);
              acknowledge();
            }

            if (["NEW_ALERT", "UPDATE_ALERT"].includes(message.type)) {
              const incomingAlert =
                message.payload || message.data || message.alert || null;

              if (!incomingAlert) {
                acknowledge();
                return;
              }

              alertRevision.current++;
              setAlerts((prev) => mergeAlert(prev, incomingAlert));
              acknowledge();
              if (incomingAlert.resolved)
                showToast("Incident resolved", "success");
              else if (message.type === "NEW_ALERT")
                showToast(
                  "New event received",
                  ["HIGH", "CRITICAL"].includes(incomingAlert.threat_level)
                    ? "danger"
                    : "info",
                );
            }
          } catch (error) {
            console.error("[WS] Invalid message:", error);
          }
        };

        socket.onerror = (error) => {
          console.error("[WS] Connection error:", error);

          setWsConnected(false);
        };

        socket.onclose = () => {
          setWsConnected(false);

          /*
           * Automatically reconnect after
           * backend restart/network failure.
           */
          if (!stopped) {
            reconnectTimer = setTimeout(connectWebSocket, 3000);
          }
        };
      } catch (error) {
        console.error("[WS] Unable to connect:", error);

        setWsConnected(false);

        if (!stopped) {
          reconnectTimer = setTimeout(connectWebSocket, 3000);
        }
      }
    };

    connectWebSocket();
    const reconcile = setInterval(() => fetchAllData(true), 30000);

    return () => {
      clearTimeout(initialFetch);
      clearInterval(reconcile);
      stopped = true;

      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
      }

      if (socket) {
        try {
          socket.close();
        } catch {
          // Ignore cleanup error.
        }
      }
    };
  }, [fetchAllData, showToast]);

  /* =====================================================
BROWSER GEOLOCATION
===================================================== */

  const requestLocation = () => {
    if (!navigator.geolocation) {
      showToast("Geolocation is not supported", "danger");
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        const coords = {
          lat: position.coords.latitude,
          lng: position.coords.longitude,
        };

        setLocation(coords);
        setLocationStatus("Current Device Location");

        showToast("Location updated", "success");
      },
      () => {
        showToast("Location permission denied", "danger");
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
      },
    );
  };

  /* =====================================================
WEBCAM AI CAPTURE
===================================================== */

  const captureAndDetect = useCallback(async () => {
    if (!webcamRef.current || !isWebcamStreaming || inferenceBusy.current) {
      return;
    }

    const imageSrc = webcamRef.current.getScreenshot();

    if (!imageSrc) return;
    inferenceBusy.current = true;

    try {
      const response = await apiFetch(imageSrc);

      const blob = await response.blob();

      const formData = new FormData();

      formData.append("image", blob, "webcam_frame.jpg");

      formData.append("camera_id", "LAPTOP_WEBCAM_EDGE");
      formData.append("high_detail", "false");

      formData.append("latitude", location.lat);

      formData.append("longitude", location.lng);

      const detectionResponse = await apiFetch(`${API_BASE}/detect`, {
        method: "POST",
        body: formData,
      });

      if (detectionResponse.ok) {
        const result = await detectionResponse.json();

        setWebcamDetection(result);
        if (result.fusion) setFusionKey((k) => k + 1);
      } else {
        throw new Error("Inference unavailable");
      }
    } catch (error) {
      console.error("Webcam detection failed:", error);
      setWebcamDetection({ threat_level: "UNAVAILABLE", detections: [] });
    } finally {
      inferenceBusy.current = false;
    }
  }, [isWebcamStreaming, location]);

  useEffect(() => {
    if (!isWebcamStreaming) return;

    const interval = setInterval(captureAndDetect, 1400);

    return () => clearInterval(interval);
  }, [isWebcamStreaming, captureAndDetect]);

  /* =====================================================
FILE INGESTION
===================================================== */

  const handleFileUpload = async (event, type = "image") => {
    if (type === "audio") setAudioDetection(null);
    const file = event.target.files?.[0];

    if (!file || uploading || !canOperate) return;
    const maxBytes = { image: 10, audio: 20, video: 100 }[type] * 1024 * 1024;
    if (file.size === 0 || file.size > maxBytes) {
      const message =
        file.size === 0
          ? "The selected file is empty."
          : `${type} exceeds the ${maxBytes / 1024 / 1024} MB upload limit.`;
      setUploadError(message);
      showToast(message, "danger");
      event.target.value = "";
      return;
    }
    setUploadError("");

    if (type === "image") {
      setDashboardImage(URL.createObjectURL(file));

      setUploadDetection(null);
    }

    const formData = new FormData();

    formData.append(type, file);
    if (type === "image") formData.append("high_detail", "true");

    const cameraId =
      type === "video"
        ? "CAM_VIDEO_CCTV"
        : type === "audio"
          ? "ACOUSTIC_EDGE_SENSOR_01"
          : "CAM_MANUAL_FEED";

    formData.append("camera_id", cameraId);

    formData.append("latitude", location.lat);

    formData.append("longitude", location.lng);

    setUploading(true);

    try {
      const endpoint =
        type === "video"
          ? `${API_BASE}/detect/video`
          : type === "audio"
            ? `${API_BASE}/detect/audio`
            : `${API_BASE}/detect`;

      const response = await apiFetch(endpoint, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(await responseError(response, "Upload failed"));
      }

      if (type === "image") {
        const result = await response.json();

        setUploadDetection({
          ...result,
          critical: ["HIGH", "CRITICAL"].includes(result.threat_level),
        });
      }
      if (type === "audio") setAudioDetection(await response.json());

      await fetchAllData(true);

      showToast(`${type.toUpperCase()} ingestion complete`, "success");
    } catch (error) {
      console.error(error);

      setUploadError(error.message || `Unable to process ${type}`);
      showToast(error.message || `Unable to process ${type}`, "danger");
    } finally {
      setUploading(false);

      event.target.value = null;
    }
  };

  /* =====================================================
LOCAL DEMO DETECTION
Useful if backend isn't running.
===================================================== */

  const runDemoDetection = () => {
    setAnalyzingUpload(true);
    setUploadDetection(null);

    setTimeout(() => {
      const scenarios = [
        {
          label: "Human Intruder",
          confidence: 0.96,
          threat_level: "CRITICAL",
          critical: true,
          type: "human",
        },
        {
          label: "Asian Elephant",
          confidence: 0.92,
          threat_level: "MONITORED",
          critical: false,
          type: "animal",
        },
        {
          label: "Spotted Deer",
          confidence: 0.88,
          threat_level: "MONITORED",
          critical: false,
          type: "animal",
        },
      ];

      const result = scenarios[Math.floor(Math.random() * scenarios.length)];

      const detection = {
        ...result,
        label: `DEMO: ${result.label}`,
        mode: "DEMO",
        box: {
          top: 20,
          left: 25,
          width: 35,
          height: 45,
        },
      };

      setUploadDetection(detection);

      showToast("DEMO MODE: simulated preview only", "warning");
      setAnalyzingUpload(false);
    }, 1200);
  };

  /* =====================================================
ALERT MANAGEMENT
===================================================== */

  const handleResolveAlert = async (id) => {
    if (!canOperate) return false;
    try {
      const response = await apiFetch(
        `${API_BASE}/alerts/${encodeURIComponent(id)}/resolve`,
        {
          method: "POST",
        },
      );

      if (!response.ok) {
        throw new Error("Could not resolve alert");
      }

      alertRevision.current++;
      setAlerts((prev) =>
        prev.map((alert) =>
          alert.id === id ? { ...alert, resolved: true } : alert,
        ),
      );
      await fetchAllData(true);
      showToast("Incident resolved", "success");
      return true;
    } catch {
      showToast("Server update failed; alert was not resolved.", "danger");
      return false;
    }
  };

  const handleClearAlerts = async () => {
    if (!canOperate || clearingLogs) return;
    setClearingLogs(true);
    setClearLogsError("");
    try {
      const response = await apiFetch(`${API_BASE}/alerts/clear`, {
        method: "DELETE",
        timeoutMs: 10000,
      });

      if (!response.ok) {
        throw new Error(
          await responseError(response, "Could not clear security log"),
        );
      }

      alertRevision.current++;
      setAlerts([]);
      setSelectedAlert(null);
      setClearLogsOpen(false);

      await fetchAllData(true);

      showToast("Security log cleared", "success");
    } catch (error) {
      setClearLogsError(
        error.name === "TimeoutError"
          ? "The server took too long to respond. Refresh the log to check its status, then try again."
          : error.message ||
              "Could not reach the server. Check the backend and try again.",
      );
    } finally {
      setClearingLogs(false);
    }
  };

  /* =====================================================
SETTINGS
===================================================== */

  const handleSettingsUpdate = async (updates) => {
    if (!canAdmin) return false;
    try {
      const response = await apiFetch(`${API_BASE}/settings`, {
        method: "POST",

        headers: {
          "Content-Type": "application/json",
        },

        body: JSON.stringify(updates),
      });

      if (!response.ok) {
        const errorText = await response.text();

        throw new Error(
          `Settings update failed (${response.status}): ${errorText}`,
        );
      }

      await fetchAllData(true);

      showToast("Settings saved", "success");

      return true;
    } catch (error) {
      console.error("Settings update error:", error);
      await fetchAllData(true);
      showToast("Could not save settings; reloaded saved values", "danger");

      return false;
    }
  };

  /* =====================================================
FILTERED ALERTS
===================================================== */

  const filteredAlerts = useMemo(() => {
    return alerts.filter((alert) => {
      if (alertFilter === "ALL") {
        return true;
      }

      return alert.threat_level === alertFilter;
    });
  }, [alerts, alertFilter]);

  /* =====================================================
ANALYTICS FALLBACK DATA
===================================================== */

  const hourlyData = analytics?.hourly_trend || [];
  const speciesData = Object.entries(analytics?.species_distribution || {}).map(
    ([name, value]) => ({ name, value }),
  );
  const modalityData = Object.entries(
    analytics?.modality_distribution || {},
  ).map(([name, value]) => ({ name, value }));

  /* =====================================================
NAVIGATION
===================================================== */

  const navGroups = [
    {
      title: "Monitor",
      items: [
        { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
        { id: "monitoring", label: "Live Monitoring", icon: Video },
        { id: "map", label: "Reserve Map", icon: MapIcon },
      ],
    },
    {
      title: "Respond",
      items: [
        { id: "alert", label: "Threat Alerts", icon: TriangleAlert },
        { id: "camera", label: "Camera Hub", icon: CameraIcon },
      ],
    },
    {
      title: "Insights",
      items: [
        { id: "analytics", label: "Analytics", icon: BarChart3 },
        { id: "cameras", label: "Camera Network", icon: Server },
      ],
    },
    {
      title: "System",
      items: [{ id: "settings", label: "Settings", icon: SettingsIcon }],
    },
  ];
  const navigation = navGroups.flatMap((group) => group.items);

  const currentTitle =
    navigation.find((item) => item.id === activeTab)?.label || "Dashboard";
  const pageDescriptions = {
    dashboard: "Live overview of incidents, sensors and response across the reserve",
    camera: "Run the detector on the webcam, or analyze an image, video or audio clip",
    monitoring: "Watch the camera feeds assigned to each edge node",
    alert: "Review, explain and resolve incidents, and record ranger feedback",
    map: "Incidents, risk grid and the protected core zone on the reserve map",
    analytics: "Activity patterns, species and sensing modalities over time",
    cameras: "Health and throughput of every registered sensor node",
    settings: "Detection threshold, geofence and alert delivery",
  };
  const unresolvedCount = alerts.filter((alert) => !alert.resolved).length;

  useEffect(() => {
    try {
      localStorage.setItem("sentinel.sidebar.collapsed", collapsed ? "1" : "0");
    } catch {
      /* storage unavailable (private mode): keep the in-memory choice */
    }
  }, [collapsed]);

  useEffect(() => {
    const onKey = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "b") {
        const tag = event.target?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA" || event.target?.isContentEditable) return;
        event.preventDefault();
        setCollapsed((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [activeTab, viewMode]);

  useScrollReveal(mainRef, [activeTab, viewMode]);

  const navigate = (tab, subTab) => {
    setActiveTab(tab);
    if (subTab) setCameraSubTab(subTab);
    setMobileMenu(false);
  };

  /* =====================================================
LANDING
===================================================== */

  if (viewMode === "landing") {
    return (
      <LandingExperience
        onEnter={() => setViewMode("dashboard")}
        stats={stats}
        analytics={analytics}
      />
    );
  }

  /* =====================================================
MAIN DASHBOARD
===================================================== */

  return (
    <>
      <GlobalStyles />
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <div
        className={`sentinel-app sx-shell ${collapsed ? "sx-collapsed" : ""}`}
      >
        <div className="sx-aurora" aria-hidden="true">
          <i />
          <i />
          <i />
        </div>
        <div
          className="sx-progress"
          style={{ transform: `scaleX(${scrollProgress})` }}
          aria-hidden="true"
        />
        <Sidebar
          groups={navGroups}
          activeTab={activeTab}
          onNavigate={navigate}
          collapsed={collapsed}
          onToggleCollapsed={() => setCollapsed((value) => !value)}
          mobileOpen={mobileMenu}
          onCloseMobile={() => setMobileMenu(false)}
          unresolvedCount={unresolvedCount}
          health={health}
          wsConnected={wsConnected}
          role={role}
          onSignOut={onSignOut}
        />

        {/* =================================================
        MAIN
    ================================================= */}

        <main id="main-content" className="sx-main" ref={mainRef}>

          {/* Header */}
          <header className="workspace-header sx-header">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 13,
              }}
            >
              <button
                className="mobile-menu-toggle"
                aria-label={mobileMenu ? "Close navigation" : "Open navigation"}
                aria-expanded={mobileMenu}
                aria-controls="primary-navigation"
                onClick={() => setMobileMenu(!mobileMenu)}
              >
                <Menu size={18} />
              </button>

              <div>
                <div className="workspace-breadcrumb">
                  WILDLIFE SENTINEL <span>/</span> COMMAND CENTER
                </div>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 9,
                  }}
                >
                  <h1
                    style={{
                      margin: 0,
                      fontSize: "clamp(22px,3vw,28px)",
                      fontWeight: 800,
                      letterSpacing: "-.025em",
                    }}
                  >
                    {currentTitle}
                  </h1>
                </div>

                <p
                  style={{
                    margin: "4px 0 0",
                    color: COLORS.muted,
                    fontSize: 12,
                  }}
                >
                  {pageDescriptions[activeTab]}
                </p>
              </div>
            </div>

            <div
              className="header-actions"
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
              }}
            >
              <ComputeModeBadge
                mode={health?.compute_mode}
                reason={health?.compute_mode_reason}
              />
              {deliveryMs != null && (
                <span
                  className="glass-panel header-stream header-latency"
                  title="Time from WebSocket receipt to the update being painted (manuscript O4)"
                >
                  RENDER {deliveryMs} ms
                </span>
              )}
              <span
                className="glass-panel header-stream"
                style={{
                  padding: "8px 12px",
                  display: "flex",
                  alignItems: "center",
                  gap: 7,
                  fontSize: 10,
                  color: wsConnected ? "#4ade80" : "#f87171",
                }}
              >
                <span
                  className="status-dot"
                  style={{
                    background: wsConnected ? "#4ade80" : "#ef4444",
                  }}
                />
                {wsConnected ? "TELEMETRY LIVE" : "STREAM OFFLINE"}
              </span>

              <GlassButton
                aria-label="Refresh telemetry"
                title="Refresh telemetry"
                onClick={() => fetchAllData()}
                disabled={refreshing}
                icon={
                  <RefreshCw
                    size={15}
                    style={{
                      animation: refreshing
                        ? "spin 1s linear infinite"
                        : undefined,
                    }}
                  />
                }
              />

              <GlassButton
                disabled={!canOperate || clearingLogs}
                aria-label="Clear all alerts"
                title={
                  canOperate
                    ? "Clear all security logs"
                    : "Sign in as an operator or admin to clear logs"
                }
                danger
                onClick={() => {
                  setClearLogsError("");
                  setClearLogsOpen(true);
                }}
                icon={<Trash2 size={15} />}
              />
            </div>
          </header>

          {/* Page content */}
          <Suspense fallback={<div className="page-loading" role="status">Loading view…</div>}>
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{
                opacity: 0,
                y: 10,
              }}
              animate={{
                opacity: 1,
                y: 0,
              }}
              exit={{
                opacity: 0,
                y: -8,
              }}
              transition={{
                duration: 0.25,
              }}
              style={{
                position: "relative",
                zIndex: 2,
              }}
            >
              {/* =================================================
              DASHBOARD
          ================================================= */}

              {activeTab === "dashboard" && (
                <DashboardPage
                  backendOnline={backendOnline}
                  wsConnected={wsConnected}
                  onNavigate={navigate}
                  activeSlide={activeSlide}
                  alerts={alerts}
                  direction={direction}
                  setActiveSlide={setActiveSlide}
                  setDirection={setDirection}
                  setSelectedAlert={setSelectedAlert}
                  slides={slides}
                  stats={stats}
                  cameras={cameras}
                  suspicionNodes={suspicionNodes}
                />
              )}

              {/* =================================================
              CAMERA HUB
          ================================================= */}

              {activeTab === "camera" && (
                <CameraPage
                  canOperate={canOperate}
                  uploadError={uploadError}
                  analyzingUpload={analyzingUpload}
                  audioInputRef={audioInputRef}
                  audioDetection={audioDetection}
                  backendOnline={backendOnline}
                  cameraSubTab={cameraSubTab}
                  dashboardImage={dashboardImage}
                  handleFileUpload={handleFileUpload}
                  imageInputRef={imageInputRef}
                  isWebcamStreaming={isWebcamStreaming}
                  runDemoDetection={runDemoDetection}
                  setCameraSubTab={setCameraSubTab}
                  setIsWebcamStreaming={setIsWebcamStreaming}
                  uploadDetection={uploadDetection}
                  uploading={uploading}
                  videoInputRef={videoInputRef}
                  webcamDetection={webcamDetection}
                  webcamRef={webcamRef}
                  location={location}
                  fusionKey={fusionKey}
                  onAudioResult={() => setFusionKey((k) => k + 1)}
                />
              )}

              {/* =================================================
              LIVE MONITORING
          ================================================= */}

              {activeTab === "monitoring" && (
                <MonitoringPage
                  canAdmin={canAdmin}
                  availableStreams={availableStreams}
                  handleSettingsUpdate={handleSettingsUpdate}
                  monitoringTab={monitoringTab}
                  remoteStreams={remoteStreams}
                  setMonitoringTab={setMonitoringTab}
                />
              )}

              {/* =================================================
              ALERTS
          ================================================= */}

              {activeTab === "alert" && (
                <AlertsPage
                  canOperate={canOperate}
                  alertFilter={alertFilter}
                  filteredAlerts={filteredAlerts}
                  handleResolveAlert={handleResolveAlert}
                  setAlertFilter={setAlertFilter}
                  alerts={alerts}
                  cameras={cameras}
                />
              )}

              {/* =================================================
              MAP
          ================================================= */}

              {activeTab === "map" && (
                <>
                  <MapPage
                    alerts={alerts}
                    cameras={cameras}
                    geofenceRadius={geofenceRadius}
                    location={location}
                    locationStatus={locationStatus}
                    rangerHQ={rangerHQ}
                    requestLocation={requestLocation}
                  />
                </>
              )}

              {/* =================================================
              ANALYTICS
          ================================================= */}

              {activeTab === "analytics" && (
                <>
                  <AnalyticsPage
                    analytics={analytics}
                    hourlyData={hourlyData}
                    modalityData={modalityData}
                    speciesData={speciesData}
                    stats={stats}
                  />
                </>
              )}

              {/* =================================================
              CAMERA NETWORK
          ================================================= */}

              {activeTab === "cameras" && (
                <CamerasPage
                  cameras={cameras}
                  geofenceRadius={geofenceRadius}
                  stats={stats}
                />
              )}


              {/* =================================================
              SETTINGS
          ================================================= */}

              {activeTab === "settings" && (
                <SettingsPage
                  canAdmin={canAdmin}
                  confThreshold={confThreshold}
                  discordConfigured={discordConfigured}
                  geofenceRadius={geofenceRadius}
                  handleSettingsUpdate={handleSettingsUpdate}
                  setConfThreshold={setConfThreshold}
                  setGeofenceRadius={setGeofenceRadius}
                />
              )}
            </motion.div>
          </AnimatePresence>
          </Suspense>
        </main>
      </div>

      {/* =====================================================
      SELECTED ALERT MODAL
  ===================================================== */}

      <AnimatePresence>
        {selectedAlert && (
          <IncidentDialog
            alert={selectedAlert}
            cameras={cameras}
            canOperate={canOperate}
            onClose={() => setSelectedAlert(null)}
            onResolve={handleResolveAlert}
          />
        )}
      </AnimatePresence>

      {clearLogsOpen && (
        <ClearLogsDialog
          busy={clearingLogs}
          error={clearLogsError}
          onCancel={() => setClearLogsOpen(false)}
          onConfirm={handleClearAlerts}
        />
      )}

      {/* =====================================================
      TOAST
  ===================================================== */}

      <AnimatePresence>
        {toast && (
          <motion.div
            role="status"
            aria-live="polite"
            className="sentinel-toast"
            initial={{
              opacity: 0,
              y: 20,
              x: 20,
            }}
            animate={{
              opacity: 1,
              y: 0,
              x: 0,
            }}
            exit={{
              opacity: 0,
              y: 20,
            }}
            style={{
              position: "fixed",
              right: 20,
              bottom: 20,
              zIndex: 2000,
              padding: "13px 17px",
              borderRadius: 14,
              background: "rgba(7,16,11,.72)",
              backdropFilter: "blur(16px) saturate(140%)",
              WebkitBackdropFilter: "blur(16px) saturate(140%)",
              border: `1px solid ${
                toast.type === "danger"
                  ? "rgba(239,68,68,.3)"
                  : toast.type === "warning"
                    ? "rgba(251,191,36,.3)"
                    : "rgba(74,222,128,.2)"
              }`,
              color:
                toast.type === "danger"
                  ? "#f87171"
                  : toast.type === "warning"
                    ? "#fbbf24"
                    : "#4ade80",
              fontSize: 12,
              fontWeight: 700,
              boxShadow: "0 15px 45px rgba(0,0,0,.35)",
            }}
          >
            {toast.message}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
