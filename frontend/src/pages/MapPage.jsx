import { useState, useEffect, useCallback } from "react";
import GlassButton from "../components/GlassButton";
import { MapPin, Flame, Crosshair, WifiOff, Loader2 } from "lucide-react";
import {
  MapContainer,
  TileLayer,
  LayersControl,
  Marker,
  Popup,
  Circle,
  CircleMarker,
  Rectangle,
  Polyline,
  Tooltip,
  useMapEvents,
} from "react-leaflet";
import {
  SEVERITY_COLORS,
  absoluteTime,
  cameraName,
  prettyLabel,
  severityColor,
} from "../utils/display";
import MapRecenter from "../components/MapRecenter";
import { API_BASE, apiFetch, responseError } from "../api/client";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerRetina from "leaflet/dist/images/marker-icon-2x.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";

// Bundlers rename Leaflet's default marker images; point Leaflet at them.
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerRetina,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

// Every base layer below is free to use without an API key. Attribution is
// required by each provider and is shown in the corner control.
const BASE_LAYERS = [
  {
    name: "Dark (OpenStreetMap)",
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    className: "tiles-dark",
    maxZoom: 19,
  },
  {
    name: "Street (OpenStreetMap)",
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  },
  {
    name: "Satellite (Esri World Imagery)",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution:
      "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community",
    maxZoom: 19,
  },
  {
    name: "Terrain (OpenTopoMap)",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution:
      'Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, SRTM | Style &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
    subdomains: "abc",
    maxZoom: 17,
  },
];

const PRIORITY_COLORS = {
  CRITICAL: "#ef4444",
  ELEVATED: "#f97316",
  MODERATE: "#f59e0b",
  LOW: "#4ade80",
};

function ClickToLocate({ active, onPick }) {
  useMapEvents({
    click(event) {
      if (active) onPick(event.latlng);
    },
  });
  return null;
}

export default function MapPage({
  alerts,
  geofenceRadius,
  location,
  locationStatus,
  rangerHQ,
  requestLocation,
  cameras = [],
}) {
  const fieldNodes = cameras.filter(
    (camera) =>
      Number.isFinite(camera.location?.lat) &&
      Number.isFinite(camera.location?.lng),
  );
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [heatmapCells, setHeatmapCells] = useState([]);
  const [tileHealth, setTileHealth] = useState({ loaded: 0, failed: 0 });
  const [locating, setLocating] = useState(false);
  const [jitterMs, setJitterMs] = useState(1);
  const [solution, setSolution] = useState(null);
  const [solving, setSolving] = useState(false);
  const [locateError, setLocateError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadHeatmap() {
      try {
        const res = await apiFetch(`${API_BASE}/heatmap`);
        if (res.ok) {
          const data = await res.json();
          if (active) {
            setHeatmapCells(data.cells || (Array.isArray(data) ? data : []));
          }
        }
      } catch (err) {
        console.warn("Failed to load risk heatmap layer:", err);
      }
    }
    loadHeatmap();
    const interval = setInterval(loadHeatmap, 20000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  const tileEvents = {
    tileload: () => setTileHealth((h) => ({ ...h, loaded: h.loaded + 1 })),
    tileerror: () => setTileHealth((h) => ({ ...h, failed: h.failed + 1 })),
  };
  const tilesOffline = tileHealth.failed >= 4 && tileHealth.loaded === 0;

  const solve = useCallback(
    async (latlng) => {
      setSolving(true);
      setLocateError("");
      try {
        const response = await apiFetch(`${API_BASE}/localize/simulate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            latitude: latlng.lat,
            longitude: latlng.lng,
            jitter_ms: jitterMs,
            bounds_m: 2500,
          }),
        });
        if (!response.ok)
          throw new Error(await responseError(response, "Localization failed"));
        setSolution(await response.json());
      } catch (error) {
        setLocateError(error.message);
      } finally {
        setSolving(false);
      }
    },
    [jitterMs],
  );

  const activeCells = heatmapCells.filter(
    (c) => (c.incident_count || 0) > 0 || c.priority_level !== "LOW",
  );

  return (
    <div className="map-page">
      <div className="glass-panel map-toolbar">
        <div>
          <div className="map-toolbar-title">Reserve Intelligence Map</div>
          <div className="map-toolbar-sub">
            {locationStatus} ·{" "}
            {activeCells.length > 0
              ? `${activeCells.length} elevated patrol cells of ${heatmapCells.length}`
              : `${heatmapCells.length} patrol cells, none elevated`}
            {" · "}no API key needed
          </div>
        </div>

        <div className="map-toolbar-actions">
          <GlassButton
            active={showHeatmap}
            onClick={() => setShowHeatmap(!showHeatmap)}
            icon={<Flame size={14} color="#f97316" />}
          >
            {showHeatmap ? "Hide heatmap" : "Show heatmap"}
          </GlassButton>
          <GlassButton
            active={locating}
            onClick={() => {
              setLocating(!locating);
              if (locating) setSolution(null);
            }}
            icon={<Crosshair size={14} color="#38bdf8" />}
          >
            {locating ? "Exit triangulation" : "Acoustic triangulation"}
          </GlassButton>
          <GlassButton onClick={requestLocation} icon={<MapPin size={14} />}>
            Use my location
          </GlassButton>
        </div>
      </div>

      {locating && (
        <div className="glass-panel locate-bar" role="region" aria-label="Acoustic triangulation">
          <p>
            <Crosshair size={14} /> Click anywhere on the map to fire a
            simulated gunshot. The field nodes&apos; arrival times (plus clock
            jitter) feed the bounded TDOA solver from the manuscript.
          </p>
          <label>
            Clock jitter
            <select value={jitterMs} onChange={(e) => setJitterMs(Number(e.target.value))}>
              <option value={0.1}>0.1 ms (GPS-disciplined)</option>
              <option value={1}>1 ms</option>
              <option value={5}>5 ms</option>
              <option value={10}>10 ms (unsynchronized)</option>
            </select>
          </label>
          {solving && <span className="muted"><Loader2 size={14} className="spin" /> Solving…</span>}
          {locateError && <span className="inline-error">{locateError}</span>}
          {solution && (
            <dl className="locate-stats">
              <div><dt>Error</dt><dd>{solution.error_m} m</dd></div>
              <div><dt>95% radius</dt><dd>{solution.uncertainty_radius_m} m</dd></div>
              <div><dt>GDOP</dt><dd>{solution.gdop ?? "—"}</dd></div>
              <div><dt>Solver</dt><dd>{solution.solver}</dd></div>
            </dl>
          )}
        </div>
      )}

      <div className={`glass-panel map-shell ${locating ? "is-locating" : ""}`}>
        {tilesOffline && (
          <div className="map-offline" role="status">
            <WifiOff size={14} /> Map tiles are unreachable (offline?). Incidents
            and sensors still plot on the coordinate grid.
          </div>
        )}
        <MapContainer
          className="sentinel-map"
          center={[location.lat, location.lng]}
          zoom={15}
          minZoom={3}
          maxZoom={19}
          scrollWheelZoom={true}
          style={{ height: "100%", width: "100%", borderRadius: 14 }}
        >
          <LayersControl position="topright">
            {BASE_LAYERS.map((layer, index) => (
              <LayersControl.BaseLayer
                key={layer.name}
                name={layer.name}
                checked={index === 0}
              >
                <TileLayer
                  url={layer.url}
                  attribution={layer.attribution}
                  className={layer.className}
                  subdomains={layer.subdomains || "abc"}
                  maxZoom={layer.maxZoom}
                  maxNativeZoom={layer.maxZoom}
                  crossOrigin={true}
                  eventHandlers={tileEvents}
                />
              </LayersControl.BaseLayer>
            ))}
          </LayersControl>

          <MapRecenter position={[location.lat, location.lng]} />
          <ClickToLocate active={locating} onPick={solve} />

          <Marker position={[location.lat, location.lng]}>
            <Popup>
              <strong>Sentinel Control Position</strong>
              <br />
              Lat: {location.lat.toFixed(5)}
              <br />
              Lng: {location.lng.toFixed(5)}
            </Popup>
          </Marker>

          <Circle
            center={[rangerHQ.lat, rangerHQ.lng]}
            radius={geofenceRadius}
            interactive={false}
            pathOptions={{
              color: "#ef4444",
              fillColor: "#ef4444",
              fillOpacity: 0.06,
              weight: 2,
              dashArray: "6 6",
            }}
          />

          {showHeatmap &&
            !locating &&
            heatmapCells.map((cell) => {
              const color = PRIORITY_COLORS[cell.priority_level] || "#4ade80";
              const quiet = cell.priority_level === "LOW" && !cell.incident_count;
              return (
                <Rectangle
                  key={`cell-${cell.cell_id}`}
                  bounds={[
                    [cell.lat_min, cell.lon_min],
                    [cell.lat_max, cell.lon_max],
                  ]}
                  pathOptions={{
                    color,
                    fillColor: color,
                    fillOpacity: quiet
                      ? 0.015
                      : Math.max(0.12, Math.min(0.45, (cell.risk_score || 0) * 0.45)),
                    weight: quiet ? 0.4 : 1.2,
                    opacity: quiet ? 0.35 : 0.9,
                  }}
                >
                  <Popup>
                    <div style={{ fontSize: 12, lineHeight: 1.45 }}>
                      <strong style={{ fontSize: 13 }}>Grid sector {cell.cell_id}</strong>
                      <br />
                      Risk score: <strong>{Number(cell.risk_score || 0).toFixed(2)}</strong>
                      <br />
                      Priority:{" "}
                      <span style={{ color, fontWeight: 700 }}>{cell.priority_level}</span>
                      <br />
                      Incidents: {cell.incident_count || 0}
                      {cell.primary_threat_type && cell.primary_threat_type !== "None" && (
                        <>
                          <br />
                          Primary threat: <strong>{cell.primary_threat_type}</strong>
                        </>
                      )}
                    </div>
                  </Popup>
                </Rectangle>
              );
            })}

          {fieldNodes.map((camera) => (
            <CircleMarker
              key={`node-${camera.id}`}
              center={[camera.location.lat, camera.location.lng]}
              radius={7}
              pathOptions={{
                color: camera.status === "ONLINE" ? "#4ade80" : "#94a3b8",
                weight: 2,
                fillColor: "#0b130f",
                fillOpacity: 1,
              }}
            >
              <Tooltip direction="top" offset={[0, -6]} permanent>
                {camera.name || camera.id}
                {solution?.nodes && (() => {
                  const n = solution.nodes.find((x) => x.id === camera.id);
                  return n ? ` · +${n.arrival_offset_ms} ms` : "";
                })()}
              </Tooltip>
            </CircleMarker>
          ))}

          {solution && (
            <>
              <Circle
                interactive={false}
                center={[solution.estimated_latitude, solution.estimated_longitude]}
                radius={Math.max(solution.uncertainty_radius_m, 3)}
                pathOptions={{ color: "#38bdf8", fillColor: "#38bdf8", fillOpacity: 0.15, weight: 1.5 }}
              />
              <Polyline
                positions={[
                  [solution.truth.lat, solution.truth.lng],
                  [solution.estimated_latitude, solution.estimated_longitude],
                ]}
                pathOptions={{ color: "#fbbf24", weight: 2, dashArray: "4 4" }}
              />
              {solution.nodes.map((n) => (
                <Polyline
                  key={`ray-${n.id}`}
                  positions={[
                    [n.lat, n.lng],
                    [solution.estimated_latitude, solution.estimated_longitude],
                  ]}
                  pathOptions={{ color: "#38bdf8", weight: 1, opacity: 0.45 }}
                />
              ))}
              <CircleMarker
                center={[solution.truth.lat, solution.truth.lng]}
                radius={6}
                pathOptions={{ color: "#fbbf24", fillColor: "#fbbf24", fillOpacity: 1 }}
              >
                <Tooltip direction="bottom">Simulated gunshot (truth)</Tooltip>
              </CircleMarker>
              <CircleMarker
                center={[solution.estimated_latitude, solution.estimated_longitude]}
                radius={6}
                pathOptions={{ color: "#0b130f", fillColor: "#38bdf8", fillOpacity: 1, weight: 2 }}
              >
                <Tooltip direction="top" permanent>
                  Estimate · {solution.error_m} m off
                </Tooltip>
              </CircleMarker>
            </>
          )}

          {alerts.map((alert) => {
            const lat = alert.location?.lat ?? alert.latitude;
            const lng = alert.location?.lng ?? alert.longitude;
            if (
              !Number.isFinite(lat) ||
              !Number.isFinite(lng) ||
              Math.abs(lat) > 90 ||
              Math.abs(lng) > 180
            )
              return null;

            const color = alert.resolved ? "#94a3b8" : severityColor(alert.threat_level);

            return (
              <CircleMarker
                key={`map-${alert.id}`}
                center={[lat, lng]}
                radius={alert.threat_level === "CRITICAL" ? 9 : 7}
                className={!alert.resolved && alert.threat_level === "CRITICAL" ? "marker-pulse" : ""}
                pathOptions={{
                  color: "#0b130f",
                  weight: 2,
                  fillColor: color,
                  fillOpacity: alert.resolved ? 0.45 : 0.95,
                }}
              >
                <Popup>
                  <strong>{cameraName(alert.camera_id, cameras)}</strong>
                  <br />
                  <span style={{ color, fontWeight: 800 }}>
                    {alert.resolved ? "RESOLVED" : alert.threat_level || "MONITORED"}
                  </span>
                  {" · "}
                  {(alert.detections || []).map((d) => prettyLabel(d.label)).join(", ")}
                  <br />
                  {absoluteTime(alert.timestamp)}
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
        <div className="map-legend" aria-label="Map legend">
          {["CRITICAL", "HIGH", "MEDIUM", "MONITORED"].map((level) => (
            <span key={level}>
              <i style={{ background: SEVERITY_COLORS[level] }} />
              {level.charAt(0) + level.slice(1).toLowerCase()}
            </span>
          ))}
          <span>
            <i style={{ background: "#94a3b8" }} />
            Resolved
          </span>
          <span>
            <i className="legend-ring" />
            Sensor node
          </span>
          <span>
            <i className="legend-zone" />
            Core geofence
          </span>
          {solution && (
            <span>
              <i style={{ background: "#38bdf8" }} />
              TDOA estimate
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
