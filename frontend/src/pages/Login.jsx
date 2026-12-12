import { useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { fetchDemoAccounts } from "../services/api";

const DEMO_PASSWORDS = {
  administrator: "Admin@123",
  manager: "Manager@123",
  support_agent: "Agent@123",
};

const FALLBACK_DEMO_ACCOUNTS = [
  {
    role: "administrator",
    label: "Workspace Admin",
    email: "admin@mailpilot.demo",
    description: "Full access: settings, team, org switcher, and ticket operations.",
  },
  {
    role: "manager",
    label: "Operations Manager",
    email: "manager@mailpilot.demo",
    description: "Manage assignments, monitor escalations, and review analytics.",
  },
  {
    role: "support_agent",
    label: "Support Agent",
    email: "agent@mailpilot.demo",
    description: "Process inbox, draft replies, update status, and resolve tickets.",
  },
];

const INDUSTRY_OPTIONS = [
  { value: "ecommerce", label: "E-Commerce & Retail" },
  { value: "healthcare", label: "Healthcare Administration" },
  { value: "education", label: "Education & Campus" },
  { value: "it", label: "IT & Software SaaS" },
  { value: "corporate", label: "Corporate & General Business" },
  { value: "custom", label: "Custom Organization" },
];

const TIMEZONE_OPTIONS = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "Europe/London",
  "Asia/Singapore",
];

const SIZE_OPTIONS = ["1-10", "11-50", "51-200", "200+"];

export default function Login() {
  const { isAuthenticated, loading, login, onboard } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from || "/";

  const [mode, setMode] = useState("login");
  const [demoAccounts, setDemoAccounts] = useState(FALLBACK_DEMO_ACCOUNTS);
  const [showPassword, setShowPassword] = useState(false);
  const [showHelpNote, setShowHelpNote] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const [loginForm, setLoginForm] = useState({
    email: "",
    password: "",
    remember_me: true,
  });

  const [onboardForm, setOnboardForm] = useState({
    organization_name: "",
    industry: "ecommerce",
    org_type: "Customer Support Operations",
    timezone: "Asia/Kolkata",
    size: "11-50",
    full_name: "",
    email: "",
    password: "",
  });

  useEffect(() => {
    let active = true;
    fetchDemoAccounts()
      .then((rows) => {
        if (active && Array.isArray(rows) && rows.length > 0) {
          setDemoAccounts(rows);
        }
      })
      .catch(() => {
        // Keep documented fallback list cleanly when API is offline.
      });
    return () => {
      active = false;
    };
  }, []);

  if (!loading && isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  async function handleLoginSubmit(e) {
    e.preventDefault();
    setError("");
    const email = loginForm.email.trim();
    if (!email || !email.includes("@")) {
      setError("Please enter a valid work email address.");
      return;
    }
    if (loginForm.password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setSubmitting(true);
    try {
      await login({
        email,
        password: loginForm.password,
        remember_me: loginForm.remember_me,
      });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(err.message || "Unable to sign in. Please check your credentials.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDemoSignIn(account) {
    setError("");
    const password = DEMO_PASSWORDS[account.role] || "";
    setLoginForm({ email: account.email, password, remember_me: true });
    setSubmitting(true);
    try {
      await login({ email: account.email, password, remember_me: true });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(err.message || "Demo sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleOnboardSubmit(e) {
    e.preventDefault();
    setError("");
    if (onboardForm.organization_name.trim().length < 2) {
      setError("Organization name must be at least 2 characters.");
      return;
    }
    if (onboardForm.full_name.trim().length < 2) {
      setError("Please enter the administrator's full name.");
      return;
    }
    if (!onboardForm.email.trim().includes("@")) {
      setError("Please enter a valid administrator email address.");
      return;
    }
    if (onboardForm.password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setSubmitting(true);
    try {
      await onboard({
        ...onboardForm,
        organization_name: onboardForm.organization_name.trim(),
        org_type: onboardForm.org_type.trim() || "Support Operations",
        full_name: onboardForm.full_name.trim(),
        email: onboardForm.email.trim().toLowerCase(),
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message || "Could not create organization workspace.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col lg:flex-row">
      {/* Left editorial context rail */}
      <aside className="lg:w-[44%] bg-nav border-b lg:border-b-0 lg:border-r border-electric/20 px-8 py-10 lg:px-12 lg:py-14 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <span className="h-10 w-10 rounded-xl bg-royal border border-neon/40 text-ink flex items-center justify-center shadow-[0_0_18px_rgba(22,139,255,0.35)]">
              <Mail className="h-5 w-5" />
            </span>
            <div>
              <p className="font-semibold tracking-tight text-lg text-ink leading-none">
                MailPilot
              </p>
              <p className="text-xs text-ice mt-1">AI Email Command Centre</p>
            </div>
          </div>

          <div className="mt-10 max-w-md">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-royal/20 border border-electric/35 px-3 py-1 text-xs font-medium text-ice">
              <ShieldCheck className="h-3.5 w-3.5 text-neon" />
              Role-Based Workspace Access
            </span>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink leading-snug">
              Midnight-grade triage &amp; command workflows for support teams.
            </h1>
            <p className="mt-3 text-sm text-ink-muted leading-relaxed">
              Sign into your MailPilot organization workspace to triage incoming customer
              emails, manage SLA deadlines, coordinate team handoffs, and monitor emerging
              incident clusters.
            </p>
          </div>

          <div className="mt-8 space-y-3 max-w-md">
            {[
              "Offline rule-based classification, urgency scoring, and safe entity extraction",
              "Cross-customer isolation, thread merging, and strict duplicate protection",
              "Role-enforced access for Administrators, Managers, and Support Agents",
            ].map((item) => (
              <div key={item} className="flex items-start gap-2.5 text-sm text-ink">
                <CheckCircle2 className="h-4 w-4 text-neon mt-0.5 shrink-0" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-electric/15 text-xs text-ink-muted">
          MailPilot uses local workspace accounts — no external Gmail or Outlook OAuth
          required.
        </div>
      </aside>

      {/* Right auth workspace card */}
      <main className="flex-1 flex items-center justify-center px-6 py-10 lg:px-12">
        <div className="w-full max-w-lg space-y-6">
          <div className="me-card rounded-2xl p-6 sm:p-8">
            {/* Mode Switcher */}
            <div className="inline-flex rounded-xl bg-nav p-1 border border-line w-full">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
                className={`flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                  mode === "login"
                    ? "me-selected text-ink"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Sign In to Workspace
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("onboard");
                  setError("");
                }}
                className={`flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                  mode === "onboard"
                    ? "me-selected text-ink"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Create Organization
              </button>
            </div>

            {error && (
              <div
                role="alert"
                className="mt-5 flex items-start gap-2.5 rounded-xl border border-terracotta/30 bg-terracotta-soft px-4 py-3 text-sm text-terracotta-ink"
              >
                <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {mode === "login" ? (
              <form onSubmit={handleLoginSubmit} className="mt-6 space-y-4">
                <div>
                  <label
                    htmlFor="login-email"
                    className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1.5"
                  >
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="h-4 w-4 text-ink-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      id="login-email"
                      type="email"
                      autoComplete="email"
                      value={loginForm.email}
                      onChange={(e) =>
                        setLoginForm((prev) => ({ ...prev, email: e.target.value }))
                      }
                      placeholder="admin@mailpilot.demo"
                      className="w-full rounded-xl border border-line bg-canvas pl-10 pr-4 py-2.5 text-sm text-ink placeholder:text-ink-muted/70 focus:outline-none focus:border-forest"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="login-password"
                    className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1.5"
                  >
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="h-4 w-4 text-ink-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      id="login-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      value={loginForm.password}
                      onChange={(e) =>
                        setLoginForm((prev) => ({ ...prev, password: e.target.value }))
                      }
                      placeholder="Enter your password"
                      className="w-full rounded-xl border border-line bg-canvas pl-10 pr-11 py-2.5 text-sm text-ink placeholder:text-ink-muted/70 focus:outline-none focus:border-forest"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-muted hover:text-ink p-1"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between text-xs pt-1">
                  <label className="inline-flex items-center gap-2 text-ink cursor-pointer">
                    <input
                      type="checkbox"
                      checked={loginForm.remember_me}
                      onChange={(e) =>
                        setLoginForm((prev) => ({
                          ...prev,
                          remember_me: e.target.checked,
                        }))
                      }
                      className="h-4 w-4 rounded border-line accent-forest"
                    />
                    Remember session on this browser
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowHelpNote((prev) => !prev)}
                    className="text-ice hover:text-neon hover:underline font-medium"
                  >
                    Forgot password?
                  </button>
                </div>

                {showHelpNote && (
                  <div className="rounded-xl border border-line bg-nav px-3.5 py-2.5 text-xs text-ink-muted">
                    Local workspaces do not send reset emails. Contact your Workspace
                    Administrator to update your credentials, or sign in with one of the
                    demo accounts below.
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-royal hover:bg-electric me-primary-glow text-ink px-4 py-2.5 text-sm font-medium transition-all disabled:opacity-60"
                >
                  <span>{submitting ? "Signing in..." : "Sign In"}</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>
            ) : (
              <form onSubmit={handleOnboardSubmit} className="mt-6 space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div className="sm:col-span-2">
                    <label
                      htmlFor="org-name"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Organization Name
                    </label>
                    <input
                      id="org-name"
                      type="text"
                      value={onboardForm.organization_name}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({
                          ...prev,
                          organization_name: e.target.value,
                        }))
                      }
                      placeholder="e.g. Horizon Health Desk"
                      className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                      required
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="org-industry"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Industry Profile
                    </label>
                    <select
                      id="org-industry"
                      value={onboardForm.industry}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, industry: e.target.value }))
                      }
                      className="w-full rounded-xl border border-line bg-canvas px-3 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    >
                      {INDUSTRY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="org-type"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Organization Type
                    </label>
                    <input
                      id="org-type"
                      type="text"
                      value={onboardForm.org_type}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, org_type: e.target.value }))
                      }
                      placeholder="Customer Support"
                      className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="org-timezone"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Default Timezone
                    </label>
                    <select
                      id="org-timezone"
                      value={onboardForm.timezone}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, timezone: e.target.value }))
                      }
                      className="w-full rounded-xl border border-line bg-canvas px-3 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    >
                      {TIMEZONE_OPTIONS.map((tz) => (
                        <option key={tz} value={tz}>
                          {tz}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="org-size"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Team Size
                    </label>
                    <select
                      id="org-size"
                      value={onboardForm.size}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, size: e.target.value }))
                      }
                      className="w-full rounded-xl border border-line bg-canvas px-3 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    >
                      {SIZE_OPTIONS.map((s) => (
                        <option key={s} value={s}>
                          {s} people
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="pt-2 border-t border-line space-y-3">
                  <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
                    Administrator Account
                  </p>
                  <div>
                    <input
                      type="text"
                      value={onboardForm.full_name}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, full_name: e.target.value }))
                      }
                      placeholder="Administrator Full Name"
                      className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                      required
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <input
                      type="email"
                      value={onboardForm.email}
                      onChange={(e) =>
                        setOnboardForm((prev) => ({ ...prev, email: e.target.value }))
                      }
                      placeholder="admin@organization.org"
                      className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                      required
                    />
                    <div className="relative">
                      <input
                        type={showPassword ? "text" : "password"}
                        value={onboardForm.password}
                        onChange={(e) =>
                          setOnboardForm((prev) => ({
                            ...prev,
                            password: e.target.value,
                          }))
                        }
                        placeholder="Password (min 6 chars)"
                        className="w-full rounded-xl border border-line bg-canvas pl-3.5 pr-10 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                        required
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-ink-muted hover:text-ink p-1"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" />
                        ) : (
                          <Eye className="h-4 w-4" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-royal hover:bg-electric me-primary-glow text-ink px-4 py-2.5 text-sm font-medium transition-all disabled:opacity-60"
                >
                  <Building2 className="h-4 w-4" />
                  <span>
                    {submitting ? "Creating workspace..." : "Create & Enter Workspace"}
                  </span>
                </button>
              </form>
            )}
          </div>

          {/* Demo accounts bar for fast hackathon & role testing */}
          {mode === "login" && (
            <div className="me-card rounded-2xl p-5">
              <div className="flex items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    Quick Demo Workspace Logins
                  </h2>
                  <p className="text-xs text-ink-muted">
                    One-click sign in with pre-seeded roles for MailPilot Demo Ops.
                  </p>
                </div>
                <span className="rounded-full bg-royal/20 border border-electric/35 px-2.5 py-0.5 text-[11px] font-medium text-ice">
                  Demo Ready
                </span>
              </div>
              <div className="grid grid-cols-1 gap-2">
                {demoAccounts.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={submitting}
                    onClick={() => handleDemoSignIn(acc)}
                    className="w-full text-left rounded-xl border border-line bg-nav hover:border-electric/55 hover:bg-surface-muted/60 px-3.5 py-2.5 transition-all flex items-center justify-between gap-3 disabled:opacity-60"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-ink">
                          {acc.label}
                        </span>
                        <span className="text-[11px] font-mono text-ink-muted">
                          {acc.email} / {DEMO_PASSWORDS[acc.role]}
                        </span>
                      </div>
                      <p className="text-xs text-ink-muted mt-0.5 truncate">
                        {acc.description}
                      </p>
                    </div>
                    <span className="text-xs font-medium text-ice shrink-0">
                      Sign in
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
