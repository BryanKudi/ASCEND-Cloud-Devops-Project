import { useEffect, useState } from "react";
import { groupJobs, groupStatus, LABELS, parseUtc, timeAgo, type Job } from "./jobs";

function initials(name: string) {
  const parts = name.split(/[\s._-]+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : name.slice(0, 2);
  return (letters || "?").toUpperCase();
}

type Props = {
  username: string;
  jobs: Job[];
  selectedId: string | null;
  view: "jobs" | "recipes";
  demoMode: boolean;
  open: boolean;
  onSelect: (id: string | null) => void;
  onOpenRecipes: () => void;
  onRefresh: () => void;
  onLogout: () => void;
};

export default function Sidebar({ username, jobs, selectedId, view, demoMode, open, onSelect, onOpenRecipes, onRefresh, onLogout }: Props) {
  const [menuOpen, setMenuOpen] = useState(false);

  // Close the user menu on any click outside it.
  useEffect(() => {
    if (!menuOpen) return;
    const close = () => setMenuOpen(false);
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [menuOpen]);

  return (
    <aside className={`sidebar${open ? " open" : ""}`}>
      <div className="sidebar-head">
        <span className="logo">ASCEND</span>
        <span className="sidebar-caption">Media workspace</span>
      </div>

      {!demoMode && (
        <button className={`side-item new${view === "jobs" && selectedId === null ? " active" : ""}`} aria-current={view === "jobs" && selectedId === null ? "page" : undefined} onClick={() => onSelect(null)}>
          <span className="side-icon" aria-hidden="true">+</span>
          New job
        </button>
      )}

      <button className={`side-item${view === "recipes" ? " active" : ""}`} aria-current={view === "recipes" ? "page" : undefined} onClick={onOpenRecipes}>
        <span className="side-icon" aria-hidden="true"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.4"><path d="M3 3h5v5H3zM12 12h5v5h-5zM8 5h6v7M5 8v7h7" /></svg></span>
        Workflow recipes
      </button>

      {!demoMode && (
        <>
          <div className="side-label">
            <span>Recent jobs</span>
            <button className="link" onClick={onRefresh} title="Refresh" aria-label="Refresh jobs">↻</button>
          </div>

          <nav className="side-list" aria-label="Recent jobs">
            {jobs.length === 0 ? (
              <p className="muted side-empty">Your submitted jobs will appear here.</p>
            ) : (
              groupJobs(jobs).map((group) => (
                <button
                  key={group.id}
                  className={`side-item${group.id === selectedId ? " active" : ""}`}
                  onClick={() => onSelect(group.id)}
                  title={`${group.name} · ${groupStatus(group.jobs)} · ${parseUtc(group.created_at).toLocaleString()}`}
                >
                  <span className={`dot ${groupStatus(group.jobs)}`} />
                  <span className="side-text">
                    <span className="side-name">{group.name}</span>
                    <span className="side-meta muted">
                      {group.batch
                        ? `${group.jobs.filter((job) => job.status === "done").length}/${group.jobs.length} completed${group.jobs.some((job) => job.status === "failed") ? " · errors" : ""}`
                        : LABELS[group.jobs[0].job_type] ?? group.jobs[0].job_type} · {timeAgo(parseUtc(group.created_at))}
                    </span>
                  </span>
                </button>
              ))
            )}
          </nav>
        </>
      )}

      <div className="user">
        {!demoMode && menuOpen && (
          <div className="user-menu">
            <button className="side-item" onClick={onLogout}>
              Log out
            </button>
          </div>
        )}
        <button
          className="side-item"
          aria-expanded={!demoMode && menuOpen}
          disabled={demoMode}
          onClick={(e) => {
            // Keep this click from reaching the document listener that closes the menu.
            e.stopPropagation();
            setMenuOpen(!menuOpen);
          }}
        >
          <span className="avatar">
            {initials(username)}
          </span>
          <span className="side-name">{username}</span>
        </button>
      </div>
    </aside>
  );
}
