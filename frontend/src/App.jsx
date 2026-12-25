import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowDownToLine,
  ArrowRight,
  BookOpen,
  Check,
  CheckCheck,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Clock3,
  FileImage,
  FileText,
  FlaskConical,
  GraduationCap,
  LayoutDashboard,
  LoaderCircle,
  LogOut,
  Menu,
  MessageSquareText,
  Network,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
  UserRound,
  X,
} from "lucide-react";
import { api, apiBase } from "./api";

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "submissions", label: "Submissions", icon: FileText },
  { id: "upload", label: "New submission", icon: Upload },
  { id: "knowledge", label: "Course knowledge", icon: BookOpen, instructorOnly: true },
];

const FAMILY_LABELS = {
  F1: "Source code and build artifacts",
  F2: "Schematics and simulations",
  F3: "Waveforms and measurements",
  F4: "Geometric and design artifacts",
  F5: "Quantitative records",
  F6: "Photographic evidence",
  report: "Written laboratory report",
};

const PIPELINE = [
  { title: "Submission", detail: "Code · image · report", icon: Upload, color: "blue" },
  { title: "Vision & OCR", detail: "Read every artifact", icon: FileImage, color: "teal" },
  { title: "Structure", detail: "Organize observations", icon: Network, color: "slate" },
  { title: "Knowledge retrieval", detail: "Ground in lab material", icon: BookOpen, color: "green" },
  { title: "Reasoning", detail: "Diagnoses & causes", icon: Sparkles, color: "amber" },
  { title: "Assessment", detail: "Rubric score proposal", icon: GraduationCap, color: "purple" },
  { title: "Feedback", detail: "Hint · explain · fix", icon: MessageSquareText, color: "rose" },
  { title: "Reports", detail: "Student & instructor", icon: Activity, color: "blue" },
];

const DEMO_CREDENTIALS = {
  instructor: { email: "instructor@autolab.local", password: "" },
  student: { email: "student@autolab.local", password: "StudentPass123" },
};

function cx(...values) {
  return values.filter(Boolean).join(" ");
}

function formatDate(value) {
  if (!value) return "Just now";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function initials(value) {
  return (value || "A")
    .split(/[@ ._-]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function ErrorBanner({ message, onDismiss }) {
  if (!message) return null;
  return (
    <div className="alert alert-error" role="alert">
      <CircleAlert size={18} />
      <span>{message}</span>
      {onDismiss && (
        <button className="icon-button alert-close" onClick={onDismiss} aria-label="Dismiss">
          <X size={16} />
        </button>
      )}
    </div>
  );
}

function StatusBadge({ status }) {
  const tone =
    status === "done" ? "success" : status === "failed" ? "danger" : status === "running" ? "active" : "neutral";
  const label = status || "queued";
  return (
    <span className={`status-badge status-${tone}`}>
      {status === "running" ? <LoaderCircle className="spin" size={13} /> : <span className="status-dot" />}
      {label}
    </span>
  );
}

function Login({ onLogin, error, loading }) {
  const [role, setRole] = useState("student");
  const [email, setEmail] = useState(DEMO_CREDENTIALS.student.email);
  const [password, setPassword] = useState(DEMO_CREDENTIALS.student.password);

  function chooseRole(nextRole) {
    setRole(nextRole);
    setEmail(DEMO_CREDENTIALS[nextRole].email);
    setPassword(DEMO_CREDENTIALS[nextRole].password);
  }

  function submit(event) {
    event.preventDefault();
    onLogin(email.trim(), password);
  }

  return (
    <main className="login-page">
      <section className="login-card">
        <div className="brand-mark login-brand"><FlaskConical size={22} /></div>
        <div className="eyebrow">LAB ASSESSMENT WORKSPACE</div>
        <h1>Welcome to AutoLab</h1>
        <p className="muted login-copy">Review lab work with evidence, clear feedback, and human oversight.</p>
        <div className="role-switch" aria-label="Choose demo account">
          <button className={role === "student" ? "selected" : ""} onClick={() => chooseRole("student")}>
            Student
          </button>
          <button className={role === "instructor" ? "selected" : ""} onClick={() => chooseRole("instructor")}>
            Instructor
          </button>
        </div>
        <form className="login-form" onSubmit={submit}>
          <label>
            Email
            <input type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              placeholder={role === "instructor" ? "Use AUTOLAB_TEACHER_PASSWORD from .env" : ""}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          <ErrorBanner message={error} />
          {error && <p className="login-help">{role === "instructor" ? "The instructor password comes from AUTOLAB_TEACHER_PASSWORD in the project’s root .env file." : "Check the student email and password, including capitalization."}</p>}
          <button className="button button-primary button-wide" type="submit" disabled={loading}>
            {loading ? <LoaderCircle className="spin" size={17} /> : <UserRound size={17} />}
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
        <div className="demo-note">
          <Sparkles size={15} />
          {role === "student" ? "Student demo credentials are prefilled. Change them before deployment." : "The instructor password is configured in the backend .env file and is not exposed in the browser."}
        </div>
      </section>
      <div className="login-decoration">
        <div className="decoration-orbit orbit-one" />
        <div className="decoration-orbit orbit-two" />
        <div className="decoration-card"><ShieldCheck size={23} /><span>Human-reviewed<br />assessment</span></div>
      </div>
    </main>
  );
}

function App() {
  const [session, setSession] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("autolab-session") || "null");
    } catch {
      return null;
    }
  });
  const [activePage, setActivePage] = useState("overview");
  const [labs, setLabs] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [report, setReport] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);
  const [apiAvailable, setApiAvailable] = useState(null);
  const [apiMode, setApiMode] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [search, setSearch] = useState("");

  const token = session?.access_token;
  const user = session?.user;
  const isInstructor = user?.role === "instructor";

  const refreshData = useCallback(async () => {
    if (!token) return;
    setIsLoading(true);
    setError("");
    try {
      const [labData, submissionData] = await Promise.all([
        api("/labs", {}, token),
        api("/submissions", {}, token),
      ]);
      setLabs(labData);
      setSubmissions(submissionData);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setIsLoading(false);
    }
  }, [token]);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  useEffect(() => {
    let cancelled = false;
    api("/health")
      .then((health) => {
        if (!cancelled) {
          setApiAvailable(true);
          setApiMode(health.provider === "local" ? " · Local models" : health.demo_mode ? " · Demo mode" : "");
        }
      })
      .catch(() => { if (!cancelled) setApiAvailable(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!token || !submissions.some((item) => item.status === "queued" || item.status === "running")) return undefined;
    const timer = window.setInterval(refreshData, 3000);
    return () => window.clearInterval(timer);
  }, [token, submissions, refreshData]);

  useEffect(() => {
    if (!token || !selectedId) {
      setReport(null);
      return;
    }
    let cancelled = false;
    const path = isInstructor
      ? `/submissions/${selectedId}/report/instructor`
      : `/submissions/${selectedId}/report/student`;
    api(path, {}, token)
      .then((data) => {
        if (!cancelled) {
          setReport(data);
          setError("");
        }
      })
      .catch((requestError) => {
        if (!cancelled) setError(requestError.message);
      });
    return () => {
      cancelled = true;
    };
  }, [token, selectedId, isInstructor, submissions]);

  async function handleLogin(email, password) {
    setAuthLoading(true);
    setError("");
    try {
      const result = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      localStorage.setItem("autolab-session", JSON.stringify(result));
      setSession(result);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setAuthLoading(false);
    }
  }

  function logout() {
    localStorage.removeItem("autolab-session");
    setSession(null);
    setSubmissions([]);
    setLabs([]);
    setSelectedId(null);
    setReport(null);
  }

  async function submitFiles(labId, files) {
    const form = new FormData();
    form.append("lab_id", labId);
    for (const file of files) form.append("files", file);
    const result = await api("/submissions", { method: "POST", body: form }, token);
    await refreshData();
    setSelectedId(result.id);
    setActivePage("submissions");
    setNotice("Submission received. The analysis stages are running.");
    return result;
  }

  async function analyzeSubmission(artifactId) {
    try {
      await api(
        `/submissions/${selectedId}/analyze`,
        {
          method: "POST",
          body: JSON.stringify(artifactId ? { artifact_id: artifactId } : {}),
        },
        token,
      );
      setNotice(artifactId ? "Artifact analysis queued." : "Full submission analysis queued.");
      await refreshData();
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  async function openSubmission(id) {
    setSelectedId(id);
    setActivePage("submissions");
  }

  const visibleSubmissions = useMemo(() => {
    const query = search.toLowerCase().trim();
    if (!query) return submissions;
    return submissions.filter((item) =>
      [item.id, item.lab_code, item.lab_title, item.status, item.student_email]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(query)),
    );
  }, [submissions, search]);

  if (!session) return <Login onLogin={handleLogin} error={error} loading={authLoading} />;

  const navItems = NAV_ITEMS.filter((item) => !item.instructorOnly || isInstructor);
  const currentPage = navItems.some((item) => item.id === activePage) ? activePage : "overview";
  const selectedSubmission = submissions.find((item) => item.id === selectedId);
  const pendingCount = submissions.filter((item) => item.status === "queued" || item.status === "running").length;
  const doneCount = submissions.filter((item) => item.status === "done").length;

  return (
    <div className="app-shell">
      <aside className={cx("sidebar", sidebarOpen && "sidebar-open")}>
        <div className="brand">
          <div className="brand-mark"><FlaskConical size={21} /></div>
          <div><strong>AutoLab</strong><span>Assessment workspace</span></div>
          <button className="icon-button sidebar-close" aria-label="Close menu" onClick={() => setSidebarOpen(false)}><X size={18} /></button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="nav-list">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => { setActivePage(id); setSidebarOpen(false); }}
              className={cx("nav-link", currentPage === id && "nav-link-active")}
            >
              <Icon size={18} strokeWidth={1.8} />
              <span>{label}</span>
              {id === "submissions" && pendingCount > 0 && <span className="nav-count">{pendingCount}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-spacer" />
        <div className="privacy-card">
          <ShieldCheck size={17} />
          <div><strong>Privacy by design</strong><span>Student code is never executed.</span></div>
        </div>
        <div className="sidebar-user">
          <div className="avatar">{initials(user?.email)}</div>
          <div className="sidebar-user-info"><strong>{user?.full_name || user?.email}</strong><span>{user?.role}</span></div>
          <button className="icon-button" onClick={logout} aria-label="Sign out" title="Sign out"><LogOut size={17} /></button>
        </div>
      </aside>
      <div className={cx("sidebar-backdrop", sidebarOpen && "sidebar-backdrop-visible")} onClick={() => setSidebarOpen(false)} />

      <main className="main-area">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div className="breadcrumb"><span>AutoLab</span><ChevronRight size={14} /><strong>{navItems.find((item) => item.id === currentPage)?.label}</strong></div>
          <div className="topbar-actions">
            <span className={cx("api-indicator", apiAvailable === false && "api-offline")}>
              <span /> {apiAvailable === null ? "Checking API" : apiAvailable ? `API connected${apiMode}` : "API unavailable"}
            </span>
            <button className="icon-button" onClick={refreshData} title="Refresh workspace" aria-label="Refresh workspace">
              {isLoading ? <LoaderCircle className="spin" size={18} /> : <RefreshCw size={17} />}
            </button>
            <div className="avatar avatar-small">{initials(user?.email)}</div>
          </div>
        </header>

        <div className="page-content">
          <ErrorBanner message={error} onDismiss={() => setError("")} />
          {notice && <div className="alert alert-success"><CircleCheck size={18} /><span>{notice}</span><button className="icon-button alert-close" onClick={() => setNotice("")} aria-label="Dismiss"><X size={16} /></button></div>}
          {currentPage === "overview" && (
            <Overview
              user={user}
              submissions={submissions}
              labs={labs}
              pendingCount={pendingCount}
              doneCount={doneCount}
              onNavigate={setActivePage}
              onOpen={openSubmission}
            />
          )}
          {currentPage === "submissions" && (
            <SubmissionsPage
              submissions={visibleSubmissions}
              labs={labs}
              search={search}
              setSearch={setSearch}
              isInstructor={isInstructor}
              selectedSubmission={selectedSubmission}
              report={report}
              onOpen={openSubmission}
              onRefresh={refreshData}
              onAnalyze={analyzeSubmission}
              onSubmitReview={async (payload) => {
                try {
                  const result = await api(`/submissions/${selectedId}/review`, {
                    method: "POST",
                    body: JSON.stringify(payload),
                  }, token);
                  setReport(result);
                  setNotice("Instructor review saved.");
                  await refreshData();
                } catch (requestError) {
                  setError(requestError.message);
                }
              }}
            />
          )}
          {currentPage === "upload" && (
            <UploadPage
              labs={labs}
              onSubmit={submitFiles}
              onDone={() => setActivePage("submissions")}
            />
          )}
          {currentPage === "knowledge" && (
            <KnowledgePage
              labs={labs}
              token={token}
              onIngested={(message) => setNotice(message)}
            />
          )}
          <footer className="page-footer">
            <span>AutoLab · Locally-first assessment</span>
            <span>Connected to <code>{apiBase()}</code></span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function PageHeading({ eyebrow, title, description, action }) {
  return (
    <div className="page-heading">
      <div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>
      {action}
    </div>
  );
}

function Overview({ user, submissions, labs, pendingCount, doneCount, onNavigate, onOpen }) {
  const recent = submissions.slice(0, 5);
  return (
    <>
      <PageHeading
        eyebrow={`${new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}`}
        title={`Good ${new Date().getHours() < 12 ? "morning" : "afternoon"}, ${user?.full_name?.split(" ")[0] || "there"}`}
        description={user?.role === "instructor" ? "Your lab review workspace is ready." : "Track your submissions and review feedback."}
        action={<button className="button button-primary" onClick={() => onNavigate("upload")}><Plus size={17} /> New submission</button>}
      />

      <section className="stats-grid">
        <StatCard label="Total submissions" value={submissions.length} icon={FileText} tone="blue" subtext="Across your workspace" />
        <StatCard label="Analysis in progress" value={pendingCount} icon={Clock3} tone="amber" subtext="Pipeline stages running" />
        <StatCard label="Reports ready" value={doneCount} icon={CheckCheck} tone="green" subtext="Completed analyses" />
        <StatCard label="Active lab exercises" value={labs.length} icon={FlaskConical} tone="purple" subtext="Available to submit" />
      </section>

      <section className="panel workflow-panel">
        <div className="section-heading">
          <div><div className="eyebrow">HOW AUTOLAB WORKS</div><h2>From submission to useful feedback</h2></div>
          <span className="live-pill"><span /> Analysis workflow</span>
        </div>
        <div className="workflow-scroll">
          <div className="workflow-track">
            {PIPELINE.map((stage, index) => {
              const Icon = stage.icon;
              return (
                <div className="workflow-group" key={stage.title}>
                  <div className={`workflow-node node-${stage.color}`}>
                    <div className="workflow-icon"><Icon size={19} /></div>
                    <strong>{stage.title}</strong>
                    <span>{stage.detail}</span>
                  </div>
                  {index < PIPELINE.length - 1 && <ArrowRight className="workflow-arrow" size={18} />}
                </div>
              );
            })}
          </div>
        </div>
        <div className="workflow-branches">
          <div className="branch-card branch-knowledge">
            <BookOpen size={17} />
            <div><strong>Course materials → Hybrid retrieval</strong><span>Manuals and notes provide evidence for diagnosis and assessment.</span></div>
            <ArrowDown size={16} />
          </div>
          <div className="branch-card branch-integrity">
            <ShieldAlert size={17} />
            <div><strong>Integrity screening → Human review</strong><span>Similarity signals are advisory flags, never verdicts.</span></div>
            <ArrowRight size={16} />
          </div>
        </div>
      </section>

      <section className="panel recent-panel">
        <div className="section-heading">
          <div><div className="eyebrow">ACTIVITY</div><h2>Recent submissions</h2></div>
          <button className="button button-quiet" onClick={() => onNavigate("submissions")}>View all <ArrowRight size={15} /></button>
        </div>
        {recent.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Lab</th>{user?.role === "instructor" && <th>Student</th>}<th>Status</th><th>Submitted</th><th /></tr></thead>
              <tbody>{recent.map((item) => (
                <tr key={item.id} className="clickable-row" onClick={() => onOpen(item.id)}>
                  <td><div className="table-primary">{item.lab_code || "Lab"} <span>{item.lab_title}</span></div></td>
                  {user?.role === "instructor" && <td>{item.student_email || "Student"}</td>}
                  <td><StatusBadge status={item.status} /></td>
                  <td className="muted">{formatDate(item.created_at)}</td>
                  <td><ChevronRight size={17} className="row-chevron" /></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <EmptyState icon={FileText} title="No submissions yet" detail="Submit a lab artifact to start your first analysis." action={<button className="button button-primary" onClick={() => onNavigate("upload")}><Upload size={16} /> Upload work</button>} />}
      </section>

      <div className="notice-strip"><ShieldCheck size={18} /><span>Grades are proposals for instructor confirmation. Integrity flags are probabilistic and advisory; instructors retain final authority.</span></div>
    </>
  );
}

function StatCard({ label, value, icon: Icon, tone, subtext }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon stat-${tone}`}><Icon size={19} /></div>
      <div className="stat-content"><span>{label}</span><strong>{value}</strong><small>{subtext}</small></div>
      <div className={`stat-accent accent-${tone}`} />
    </div>
  );
}

function SubmissionsPage({ submissions, labs, search, setSearch, isInstructor, selectedSubmission, report, onOpen, onRefresh, onAnalyze, onSubmitReview }) {
  const [view, setView] = useState("list");
  useEffect(() => {
    setView(selectedSubmission ? "detail" : "list");
  }, [selectedSubmission?.id]);

  return (
    <>
      <PageHeading
        eyebrow="SUBMISSION MANAGEMENT"
        title={view === "detail" ? "Submission report" : "Submissions"}
        description={view === "detail" ? "Evidence-grounded analysis and feedback for this lab submission." : "Review the status and results of your lab work."}
        action={view === "detail" ? <button className="button button-secondary" onClick={() => setView("list")}><ArrowRight className="back-arrow" size={16} /> All submissions</button> : <button className="button button-secondary" onClick={onRefresh}><RefreshCw size={16} /> Refresh</button>}
      />
      {view === "detail" && selectedSubmission ? (
        <ReportView submission={selectedSubmission} report={report} labs={labs} isInstructor={isInstructor} onAnalyze={onAnalyze} onSubmitReview={onSubmitReview} />
      ) : (
        <section className="panel">
          <div className="list-toolbar">
            <div className="search-box"><Search size={17} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search labs, status, or student…" /></div>
            <span className="muted">{submissions.length} result{submissions.length === 1 ? "" : "s"}</span>
          </div>
          {submissions.length ? (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Lab exercise</th>{isInstructor && <th>Student</th>}<th>Status</th><th>Created</th><th>Submission ID</th><th /></tr></thead>
                <tbody>{submissions.map((item) => (
                  <tr key={item.id} className="clickable-row" onClick={() => { onOpen(item.id); setView("detail"); }}>
                    <td><div className="table-primary">{item.lab_code || "Lab"}<span>{item.lab_title}</span></div></td>
                    {isInstructor && <td>{item.student_email || "Student"}</td>}
                    <td><StatusBadge status={item.status} /></td>
                    <td className="muted">{formatDate(item.created_at)}</td>
                    <td><code className="id-code">{item.id.slice(0, 8)}…</code></td>
                    <td><ChevronRight size={17} className="row-chevron" /></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <EmptyState icon={Search} title="No matching submissions" detail="Try another search or submit your lab work." />}
        </section>
      )}
    </>
  );
}

function ReportView({ submission, report, labs, isInstructor, onAnalyze, onSubmitReview }) {
  const [overrides, setOverrides] = useState({});
  const [comment, setComment] = useState("");
  const [feedbackDraft, setFeedbackDraft] = useState({ hint: "", explanation: "", solution: "" });
  const [releasedLevel, setReleasedLevel] = useState("none");
  const [saving, setSaving] = useState(false);
  const [analyzing, setAnalyzing] = useState("");
  const lab = labs.find((item) => item.id === submission.lab_id);
  const scores = report?.scores || [];
  const total = scores.reduce((sum, score) => sum + Number(overrides[score.criterion_id] ?? score.marks), 0);
  const maxTotal = scores.reduce((sum, score) => sum + Number(score.max_marks), 0);
  const gradeReleased = report?.grade_status === "released";
  const scoreRevision = scores.map((score) => score.id).join(":");

  useEffect(() => {
    if (!report?.feedback) return;
    setFeedbackDraft({
      hint: report.feedback.hint || "",
      explanation: report.feedback.explanation || "",
      solution: report.feedback.solution || "",
    });
  }, [report?.feedback?.hint, report?.feedback?.explanation, report?.feedback?.solution]);

  useEffect(() => {
    setOverrides({});
  }, [scoreRevision]);

  useEffect(() => {
    setReleasedLevel("none");
  }, [report?.feedback?.released_level]);

  async function saveReview(approved) {
    setSaving(true);
    await onSubmitReview({
      approved,
      comment,
      released_level: releasedLevel === "none" ? null : releasedLevel,
      scores: Object.entries(overrides).map(([criterion_id, marks]) => ({ criterion_id, marks: Number(marks) })),
      ...(approved ? { feedback: feedbackDraft } : {}),
    });
    setSaving(false);
  }

  async function analyze(artifactId = "") {
    setAnalyzing(artifactId || "all");
    await onAnalyze(artifactId || null);
    setAnalyzing("");
  }

  const analysisBusy = saving || Boolean(analyzing) || submission.status === "queued" || submission.status === "running";

  return (
    <div className="report-layout">
      <div className="report-main">
        <section className="panel report-summary">
          <div className="report-title-row">
            <div className="report-file-icon"><FileText size={21} /></div>
            <div className="report-heading-copy"><div className="eyebrow">{lab?.code || "LAB SUBMISSION"}</div><h2>{lab?.title || "Lab submission"}</h2><span className="muted">{formatDate(submission.created_at)} · {submission.id}</span></div>
            <StatusBadge status={submission.status} />
          </div>
          {submission.demo_label && <div className="demo-banner"><Sparkles size={15} /> {submission.demo_label} · Practice results, not research findings</div>}
          {submission.failed_modules?.length > 0 && (
            <details className="module-warning">
              <summary><CircleAlert size={16} /> Some pipeline modules need attention ({submission.failed_modules.length})</summary>
              <ul>{submission.failed_modules.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>
            </details>
          )}
        </section>

        {report ? (
          <>
            <section className="panel">
              <div className="section-heading">
                <div><div className="eyebrow">VISION & OCR</div><h2>Structured artifacts</h2><p>Analysis runs after upload. Re-run all artifacts or select one to analyze.</p></div>
                {isInstructor && <button className="button button-secondary" disabled={analysisBusy || !report.artifacts?.length} onClick={() => analyze()}>{analyzing === "all" ? <LoaderCircle className="spin" size={15} /> : <Sparkles size={15} />} Analyze all</button>}
              </div>
              {report.artifacts?.length ? <div className="artifact-list">{report.artifacts.map((artifact) => {
                let representation = {};
                try { representation = JSON.parse(artifact.representation || "{}"); } catch { representation = {}; }
                return (
                  <div className="artifact-row" key={artifact.id}>
                    <details className="artifact-item">
                      <summary><FileText size={17} /><strong>{artifact.original_name}</strong><span className="muted">Artifact representation</span><ChevronDown size={16} /></summary>
                      <pre className="json-preview">{JSON.stringify(representation, null, 2)}</pre>
                    </details>
                    {isInstructor && <button className="button button-secondary" disabled={analysisBusy} onClick={() => analyze(artifact.id)}>{analyzing === artifact.id ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />} Analyze</button>}
                  </div>
                );
              })}</div> : <p className="muted">No artifacts were attached to this submission.</p>}
            </section>

            <section className="panel">
              <div className="section-heading"><div><div className="eyebrow">REASONING & EVIDENCE</div><h2>Diagnosis</h2></div><span className="count-chip">{report.diagnoses?.length || 0} findings</span></div>
              {report.diagnoses?.length ? <div className="diagnosis-list">{report.diagnoses.map((diagnosis) => (
                <article className="diagnosis-card" key={diagnosis.id}>
                  <div className="diagnosis-top"><span className="diagnosis-symbol"><Activity size={16} /></span><strong>{diagnosis.error_type.replaceAll("_", " ")}</strong><span className="confidence-chip">{Math.round(diagnosis.confidence * 100)}% confidence</span></div>
                  <p className="diagnosis-location">{diagnosis.location}</p>
                  <div className="diagnosis-copy"><strong>Root cause</strong><p>{diagnosis.root_cause}</p></div>
                  <div className="diagnosis-copy"><strong>Suggested correction</strong><p>{diagnosis.correction}</p></div>
                  {diagnosis.evidence?.length > 0 && <div className="evidence-block"><strong><BookOpen size={14} /> Supporting evidence</strong>{diagnosis.evidence.map((evidence) => <blockquote key={evidence.id}><p>“{evidence.excerpt}”</p><cite>{evidence.source}{evidence.page_or_region ? ` · ${evidence.page_or_region}` : ""}</cite></blockquote>)}</div>}
                </article>
              ))}</div> : <div className="empty-inline"><CircleCheck size={18} /><span>No supported faults were identified by the current analysis.</span></div>}
            </section>

            <section className="panel">
              <div className="section-heading">
                <div><div className="eyebrow">RUBRIC ASSESSMENT</div><h2>{isInstructor ? "Proposed grade" : gradeReleased ? "Instructor-approved grade" : "Grade awaiting instructor review"}</h2></div>
                <div className="grade-total">
                  <strong>{!isInstructor && !gradeReleased ? "—" : total.toFixed(1)}</strong>
                  <span>{!isInstructor && !gradeReleased ? "pending" : `/ ${maxTotal.toFixed(1)}`}</span>
                </div>
              </div>
              <div className="rubric-list">{scores.map((score) => (
                <div className="rubric-row" key={score.id}>
                  <div className="rubric-description"><strong>{score.name}</strong><span>{score.reason}</span><small>{Math.round(score.confidence * 100)}% confidence {score.needs_review && <em>· needs instructor review</em>}</small></div>
                  <div className="rubric-score">{isInstructor ? <input type="number" min="0" max={score.max_marks} step="0.5" value={overrides[score.criterion_id] ?? score.marks} onChange={(event) => setOverrides({ ...overrides, [score.criterion_id]: event.target.value })} /> : <strong>{Number(score.marks).toFixed(1)}</strong>}<span>/ {Number(score.max_marks).toFixed(1)}</span></div>
                </div>
              ))}</div>
              {!isInstructor && !gradeReleased && <p className="grade-disclaimer"><CircleAlert size={15} /> Your rubric marks will appear after your instructor approves and releases the grade.</p>}
              {!isInstructor && gradeReleased && <p className="grade-disclaimer"><ShieldCheck size={15} /> This grade was reviewed and released by your instructor.</p>}
            </section>

            <section className="panel">
              <div className="section-heading"><div><div className="eyebrow">STAGED FEEDBACK</div><h2>Learning feedback</h2></div>{isInstructor && <span className="count-chip">AI-assisted draft</span>}</div>
              <FeedbackStages feedback={report.feedback} />
              {!isInstructor && <div className="feedback-draft-note">AI-assisted learning feedback; your instructor controls which stages are shared.</div>}
              {isInstructor && <div className="feedback-editors">
                {[
                  ["hint", "Hint draft"],
                  ["explanation", "Explanation draft"],
                  ["solution", "Next-step draft"],
                ].map(([key, label]) => (
                  <label key={key}>
                    <span>{label}</span>
                    <textarea
                      rows={2}
                      value={feedbackDraft[key]}
                      onChange={(event) => setFeedbackDraft({ ...feedbackDraft, [key]: event.target.value })}
                    />
                  </label>
                ))}
                <p>Edits are sent to the student only when you approve the grade.</p>
              </div>}
              {isInstructor && <div className="feedback-draft-note">Review the draft, select a release level, then approve to send the grade and selected feedback to the student.</div>}
            </section>

            {isInstructor && <section className="panel integrity-panel">
              <div className="integrity-banner"><ShieldAlert size={20} /><div><strong>Integrity flags are advisory</strong><span>They are not verdicts or accusations. Review supporting matches before taking any action.</span></div></div>
              {report.integrity_flags?.length ? report.integrity_flags.map((flag) => (
                <div className="integrity-row" key={flag.id}>
                  <div className="flag-score">
                    {Math.round((flag.kind === "repetition" || flag.kind === "ai_generated" ? flag.similarity : flag.likelihood) * 100)}
                    <small>{flag.kind === "repetition" || flag.kind === "ai_generated" ? "/100" : "%"}</small>
                  </div>
                  <div>
                    <strong>{flag.kind === "repetition" || flag.kind === "ai_generated" ? "Repetitive-text signal" : "Copied-work similarity signal"}</strong>
                    <span>{flag.note}</span>
                    <small>{flag.kind === "repetition" || flag.kind === "ai_generated" ? "Heuristic score, not an authorship probability." : `Source: ${flag.candidate_source} · similarity ${Math.round(flag.similarity * 100)}%`}</small>
                  </div>
                </div>
              )) : <div className="empty-inline"><ShieldCheck size={18} /><span>No integrity flags are currently recorded.</span></div>}
            </section>}
          </>
        ) : <div className="panel loading-panel"><LoaderCircle className="spin" size={22} /><span>Loading report…</span></div>}
      </div>

      <aside className="report-aside">
        <section className="panel stage-panel">
          <div className="eyebrow">ANALYSIS PIPELINE</div><h3>Processing stages</h3>
          <div className="stage-list">
            {PIPELINE.slice(0, 7).map((stage, index) => {
              const Icon = stage.icon;
              const completed = submission.status === "done";
              const active = submission.status === "running" && index === 2;
              return <div className={cx("stage-item", completed && "stage-complete", active && "stage-active")} key={stage.title}><span className="stage-marker">{completed ? <Check size={13} /> : active ? <LoaderCircle className="spin" size={13} /> : index + 1}</span><Icon size={15} /><span>{stage.title}</span></div>;
            })}
          </div>
          <p className="stage-note">Analysis is best-effort and may continue when an optional tool is unavailable.</p>
        </section>
        <section className="panel feedback-policy">
          <div className="eyebrow">FEEDBACK POLICY</div><h3>Release level</h3>
          <p>Staged feedback can be released independently; the grade stays hidden until you approve it.</p>
          {isInstructor ? (
            <>
              <div className={`release-pill ${gradeReleased ? "" : "release-pending"}`}>
                <ShieldCheck size={15} /> {gradeReleased ? "Grade released" : "Grade awaiting approval"}
              </div>
              <select value={releasedLevel} onChange={(event) => setReleasedLevel(event.target.value)}>
                <option value="none">Keep current level</option><option value="hint">Hint</option><option value="explanation">Explanation</option><option value="solution">Solution</option>
              </select>
              <textarea value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Instructor review comment…" rows={3} />
              <button className="button button-primary button-wide" disabled={saving || !report} onClick={() => saveReview(true)}>{saving ? <LoaderCircle className="spin" size={16} /> : <CheckCheck size={16} />} Approve & release grade</button>
              <button className="button button-secondary button-wide" disabled={saving || !report} onClick={() => saveReview(false)}>Save as needs review</button>
            </>
          ) : <div className="release-pill"><ShieldCheck size={15} /> Current: {report?.feedback?.released_level || "hint"}</div>}
        </section>
      </aside>
    </div>
  );
}

function FeedbackStages({ feedback }) {
  const [expanded, setExpanded] = useState("hint");
  const stages = [
    { id: "hint", title: "Hint", text: feedback?.hint },
    { id: "explanation", title: "Explanation", text: feedback?.explanation },
    { id: "solution", title: "Solution", text: feedback?.solution },
  ];
  const allowed = new Set(["hint", "explanation", "solution"]);
  if (feedback?.released_level) {
    const maxIndex = stages.findIndex((stage) => stage.id === feedback.released_level);
    stages.forEach((stage, index) => { if (maxIndex < index) allowed.delete(stage.id); });
  }
  return (
    <div className="feedback-stages">{stages.map((stage, index) => {
      const unlocked = allowed.has(stage.id);
      return (
        <div className={cx("feedback-stage", !unlocked && "feedback-locked", expanded === stage.id && unlocked && "feedback-expanded")} key={stage.id}>
          <button className="feedback-stage-toggle" onClick={() => unlocked && setExpanded(expanded === stage.id ? "" : stage.id)} disabled={!unlocked}>
            <span className={`feedback-number feedback-${stage.id}`}>{unlocked ? index + 1 : <ShieldCheck size={14} />}</span><strong>{stage.title}</strong>
            {!unlocked && <span className="muted">Not yet released</span>}
            {unlocked && <ChevronDown size={16} className={expanded === stage.id ? "rotate" : ""} />}
          </button>
          {expanded === stage.id && unlocked && <p className="feedback-text">{stage.text || "No feedback has been generated at this stage."}</p>}
        </div>
      );
    })}</div>
  );
}

function UploadPage({ labs, onSubmit, onDone }) {
  const [labId, setLabId] = useState("");
  const [files, setFiles] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const allowed = ".png,.jpg,.jpeg,.webp,.gif,.pdf,.docx,.txt,.md,.py,.m,.log,.csv,.json,.ino,.sql,.v,.pkt";

  function addFiles(incoming) {
    setFiles((current) => {
      const known = new Set(current.map((file) => `${file.name}-${file.size}`));
      return [...current, ...Array.from(incoming).filter((file) => !known.has(`${file.name}-${file.size}`))];
    });
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    if (!labId || files.length === 0) {
      setError("Choose a lab and attach at least one artifact.");
      return;
    }
    setBusy(true);
    try {
      await onSubmit(labId, files);
      setDone(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  if (done) return <div className="upload-success panel"><div className="success-mark"><CircleCheck size={28} /></div><div className="eyebrow">UPLOAD COMPLETE</div><h2>Your work is in the pipeline</h2><p>Vision, retrieval, diagnosis, assessment, and feedback will appear in your report as they complete.</p><div className="success-actions"><button className="button button-primary" onClick={onDone}>View submission <ArrowRight size={16} /></button><button className="button button-secondary" onClick={() => { setFiles([]); setLabId(""); setDone(false); }}>Submit another</button></div></div>;

  return (
    <>
      <PageHeading eyebrow="MULTIMODAL INTAKE" title="New submission" description="Upload the artifacts for your lab. Source code is read as text and never executed." />
      <form className="upload-layout" onSubmit={submit}>
        <div className="upload-main">
          <section className="panel upload-panel">
            <div className="section-heading"><div><div className="eyebrow">STEP 01</div><h2>Select a lab exercise</h2></div></div>
            <label className="field-label" htmlFor="lab-select">Course lab</label>
            <select id="lab-select" className="select-control" value={labId} onChange={(event) => setLabId(event.target.value)} required>
              <option value="">Choose the lab for this submission</option>
              {labs.map((lab) => <option value={lab.id} key={lab.id}>{lab.code} · {lab.artifact_family} — {lab.title}</option>)}
            </select>
            {labId && <div className="lab-context"><BookOpen size={17} /><span>Primary family {labs.find((lab) => lab.id === labId)?.artifact_family}: {FAMILY_LABELS[labs.find((lab) => lab.id === labId)?.artifact_family] || "Lab artifacts"} · {labs.find((lab) => lab.id === labId)?.criteria?.length || 0} rubric criteria · course notes are retrieved automatically</span></div>}
          </section>
          <section className="panel upload-panel">
            <div className="section-heading"><div><div className="eyebrow">STEP 02</div><h2>Attach submission artifacts</h2><p>Upload related images, code, logs, and reports together.</p></div></div>
            <label className={cx("dropzone", dragging && "dropzone-active")} onDragOver={(event) => { event.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={(event) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files); }}>
              <input type="file" accept={allowed} multiple onChange={(event) => { addFiles(event.target.files); event.target.value = ""; }} />
              <div className="dropzone-icon"><Upload size={23} /></div>
              <strong>Drop files here or <span>browse</span></strong>
              <small>PDF/DOCX reports, simulation images, CSV data, and code · 10 MB per file</small>
              <span className="dropzone-types"><FileImage size={14} /> Images <FileText size={14} /> Documents <Network size={14} /> Code & data</span>
            </label>
            {files.length > 0 && <div className="selected-files"><div className="file-list-heading"><strong>{files.length} selected file{files.length === 1 ? "" : "s"}</strong><button type="button" className="text-button" onClick={() => setFiles([])}>Remove all</button></div>
              {files.map((file, index) => <div className="selected-file" key={`${file.name}-${file.size}`}><div className="file-type-icon">{file.type.startsWith("image/") ? <FileImage size={17} /> : <FileText size={17} />}</div><div className="selected-file-info"><strong>{file.name}</strong><span>{(file.size / 1024).toFixed(file.size > 1024 * 1024 ? 0 : 1)} {file.size > 1024 * 1024 ? "MB" : "KB"}</span></div><button type="button" className="icon-button" onClick={() => setFiles((current) => current.filter((_, fileIndex) => fileIndex !== index))} aria-label={`Remove ${file.name}`}><X size={16} /></button></div>)}
            </div>}
          </section>
          <ErrorBanner message={error} />
          <button type="submit" className="button button-primary upload-submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={17} /> : <Upload size={17} />}{busy ? "Uploading…" : "Submit for analysis"}<ArrowRight size={16} /></button>
        </div>
        <aside className="upload-aside">
          <section className="panel what-happens">
            <div className="eyebrow">AFTER SUBMITTING</div><h3>Your review pipeline</h3>
            {PIPELINE.slice(1, 7).map((stage, index) => { const Icon = stage.icon; return <div className="upload-stage" key={stage.title}><span>{index + 1}</span><Icon size={15} /><div><strong>{stage.title}</strong><small>{stage.detail}</small></div></div>; })}
            <div className="upload-stage stage-last"><span><Check size={13} /></span><Activity size={15} /><div><strong>Student & instructor reports</strong><small>Evidence, proposed scores, and feedback</small></div></div>
          </section>
          <div className="notice-card"><ShieldCheck size={18} /><div><strong>Your work stays private</strong><span>Local-first processing. Student programs are not run. External APIs are opt-in.</span></div></div>
        </aside>
      </form>
    </>
  );
}

function KnowledgePage({ labs, token, onIngested }) {
  const [labId, setLabId] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ingest(event) {
    event.preventDefault();
    setError("");
    if (!labId) {
      setError("Choose the lab that this course manual belongs to.");
      return;
    }
    if (!file) {
      setError("Choose a PDF, DOCX, Markdown, or text file to add.");
      return;
    }
    if (file.size > 200 * 1024 * 1024) {
      setError("Course files must be 200 MB or smaller.");
      return;
    }
    const form = new FormData();
    form.append("lab_id", labId);
    form.append("file", file);
    setBusy(true);
    try {
      const result = await api("/knowledge/ingest", { method: "POST", body: form }, token);
      onIngested(`Added ${result.chunks} searchable chunks from ${result.source}.`);
      setFile(null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeading eyebrow="HYBRID KNOWLEDGE RETRIEVAL" title="Course knowledge" description="Add lab manuals and course notes. Retrieved chunks ground diagnosis and feedback in course material." />
      <div className="knowledge-layout">
        <form className="panel knowledge-form" onSubmit={ingest}>
          <div className="section-heading"><div><div className="eyebrow">ADD SOURCE</div><h2>Index course material</h2><p>Upload Markdown, text, PDF, or DOCX manuals.</p></div><BookOpen className="section-icon" size={22} /></div>
          <label className="field-label" htmlFor="knowledge-lab">Lab exercise</label>
          <select id="knowledge-lab" className="select-control" value={labId} onChange={(event) => { setLabId(event.target.value); setError(""); }}><option value="">Required — choose the lab this manual supports</option>{labs.map((lab) => <option value={lab.id} key={lab.id}>{lab.code} · {lab.artifact_family} — {lab.title}</option>)}</select>
          <small className="muted">Select the matching course before adding its manual.</small>
          <label className="field-label" htmlFor="knowledge-file">Manual or notes file</label>
          <input id="knowledge-file" className="file-control" type="file" accept=".md,.txt,.pdf,.docx,text/markdown,text/plain,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={(event) => { setFile(event.target.files?.[0] || null); setError(""); }} />
          <small className="muted">Maximum file size: 200 MB. Scanned PDFs must be OCR/searchable.</small>
          {file && <div className="file-selected-note"><FileText size={16} /> {file.name}</div>}
          <ErrorBanner message={error} />
          <button className="button button-primary" type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <ArrowDownToLine size={16} />}{busy ? "Indexing…" : "Add to knowledge base"}</button>
        </form>
        <section className="panel knowledge-info">
          <div className="knowledge-graphic"><div className="knowledge-graphic-icon"><BookOpen size={25} /></div><ArrowDown size={18} /><div className="knowledge-graphic-rag"><Sparkles size={18} /> Hybrid retrieval</div></div>
          <h3>Course-grounded analysis</h3>
          <p>Lab manuals and notes are split into searchable sections and used as references during reasoning. Evidence citations are shown in diagnosis reports.</p>
          <div className="knowledge-points"><span><Check size={14} /> Source and section metadata retained</span><span><Check size={14} /> Existing source can be replaced by re-upload</span><span><Check size={14} /> Only supported evidence is presented</span></div>
        </section>
      </div>
    </>
  );
}

function EmptyState({ icon: Icon, title, detail, action }) {
  return <div className="empty-state"><div className="empty-icon"><Icon size={21} /></div><strong>{title}</strong><p>{detail}</p>{action}</div>;
}

export default App;
