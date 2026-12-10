import { useEffect } from "react";
import { ShieldAlert, PanelLeftClose, PanelLeftOpen, LogOut, X } from "lucide-react";
import ComputeModeBadge from "./ComputeModeBadge";
import StatusBadge from "./StatusBadge";

/**
 * Collapsible navigation rail. Desktop: full (264 px) or icon rail (80 px),
 * toggled by the button or Ctrl/Cmd+B and remembered per browser. Small
 * screens: an off-canvas drawer with a backdrop; Esc closes it.
 */
export default function Sidebar({
  groups,
  activeTab,
  onNavigate,
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onCloseMobile,
  unresolvedCount,
  health,
  wsConnected,
  role,
  onSignOut,
}) {
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (event) => event.key === "Escape" && onCloseMobile();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen, onCloseMobile]);

  return (
    <>
      <div
        className={`sx-backdrop ${mobileOpen ? "is-open" : ""}`}
        onClick={onCloseMobile}
        aria-hidden="true"
      />
      <aside
        id="primary-navigation"
        className={`sx-sidebar ${collapsed ? "is-collapsed" : ""} ${mobileOpen ? "is-mobile-open" : ""}`}
        aria-label="Primary"
      >
        <div className="sx-brand">
          <div className="sx-logo">
            <ShieldAlert size={21} />
          </div>
          <div className="sx-brand-text sx-label">
            <strong>SENTINEL</strong>
            <small>Wildlife command center</small>
          </div>
          <button
            className="sx-icon-button sx-collapse"
            onClick={onToggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            aria-controls="primary-navigation"
            title={`${collapsed ? "Expand" : "Collapse"} sidebar (Ctrl+B)`}
          >
            {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
          <button
            className="sx-icon-button sx-mobile-close"
            onClick={onCloseMobile}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="sx-nav" aria-label="Main navigation">
          {groups.map((group) => (
            <div className="sx-group" key={group.title}>
              <div className="sx-group-title sx-label">{group.title}</div>
              {group.items.map((item) => {
                const active = activeTab === item.id;
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    className={`sx-item ${active ? "is-active" : ""}`}
                    aria-current={active ? "page" : undefined}
                    aria-label={item.label}
                    data-tip={item.label}
                    onClick={() => onNavigate(item.id)}
                  >
                    <span className="sx-item-icon">
                      <Icon size={18} />
                      {item.id === "alert" && unresolvedCount > 0 && collapsed && (
                        <i className="sx-dot" aria-hidden="true" />
                      )}
                    </span>
                    <span className="sx-label sx-item-label">{item.label}</span>
                    {item.id === "alert" && unresolvedCount > 0 && (
                      <span className="sx-count sx-label" aria-label={`${unresolvedCount} unresolved`}>
                        {unresolvedCount > 99 ? "99+" : unresolvedCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sx-footer">
          <div className="sx-label sx-footer-panel">
            <ComputeModeBadge
              variant="panel"
              mode={health?.compute_mode}
              reason={health?.compute_mode_reason}
            />
            <div className="sx-status-row">
              <StatusBadge
                status={wsConnected ? "CONNECTED" : "OFFLINE"}
                label={wsConnected ? "Telemetry live" : "Stream offline"}
              />
              <span className="role-chip" title="Your access level">
                {role}
              </span>
            </div>
          </div>
          <span
            className={`sx-live-dot ${wsConnected ? "is-on" : ""}`}
            title={wsConnected ? "Telemetry live" : "Stream offline"}
            aria-hidden="true"
          />
          {onSignOut && (
            <button className="sx-item sx-signout" onClick={onSignOut} data-tip="Sign out" aria-label="Sign out">
              <span className="sx-item-icon">
                <LogOut size={17} />
              </span>
              <span className="sx-label sx-item-label">Sign out</span>
            </button>
          )}
        </div>
      </aside>
    </>
  );
}
