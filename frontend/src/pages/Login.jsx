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
  Moon,
  ShieldCheck,
  Sun,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { fetchDemoAccounts } from "../services/api";

const INDUSTRY_OPTIONS = [
  { value: "personal", label: "Personal" },
  { value: "corporate", label: "Industrial / Corporate" },
  { value: "ecommerce", label: "E-Commerce" },
  { value: "healthcare", label: "Healthcare" },
  { value: "other", label: "Other" },
];

const TIMEZONE_OPTIONS = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "Europe/London",
  "Asia/Singapore",
];

export default function Login() {
  const { isAuthenticated, loading, user, login, register } = useAuth();
  const { isDark, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from || "/";

  const [mode, setMode] = useState("login");
  const [demoAccounts, setDemoAccounts] = useState([]);
  const [showPassword, setShowPassword] = useState(false);
  const [showHelpNote, setShowHelpNote] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const [loginForm, setLoginForm] = useState({
    email: "",
    password: "",
    remember_me: true,
  });

  const [registerForm, setRegisterForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm_password: "",
    industry: "personal",
    timezone: "Asia/Kolkata",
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
    const defaultDest = user?.role === "administrator" ? "/admin" : "/";
    return <Navigate to={redirectTo === "/" ? defaultDest : redirectTo} replace />;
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
      const res = await login({
        email,
        password: loginForm.password,
        remember_me: loginForm.remember_me,
      });
      const dest =
        res?.user?.role === "administrator"
          ? "/admin"
          : redirectTo.startsWith("/admin")
          ? "/"
          : redirectTo;
      navigate(dest, { replace: true });
    } catch (err) {
      setError(err.message || "Unable to sign in. Please check your credentials.");
    } finally {
      setSubmitting(false);
    }
  }

  function handlePrefillDemoEmail(account) {
    setError("");
    setLoginForm((prev) => ({
      ...prev,
      email: account.email,
      password: "",
    }));
  }

  async function handleRegisterSubmit(e) {
    e.preventDefault();
    setError("");
    if (registerForm.full_name.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (!registerForm.email.trim().includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (registerForm.password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (registerForm.password !== registerForm.confirm_password) {
      setError("Password and confirm password do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await register({
        full_name: registerForm.full_name.trim(),
        email: registerForm.email.trim().toLowerCase(),
        password: registerForm.password,
        confirm_password: registerForm.confirm_password,
        industry: registerForm.industry,
        timezone: registerForm.timezone,
        remember_me: true,
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message || "Could not create your MailPilot account.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col lg:flex-row">
      {/* Left Deep Navy brand panel */}
      <aside className="lg:w-[48%] bg-[#101B2D] border-b lg:border-b-0 lg:border-r border-[#1E2F4A] px-8 py-10 lg:px-12 lg:py-14 flex flex-col justify-between text-[#F7F8FA]">
        <div>
          <div className="flex items-center gap-3">
            <span className="h-10 w-10 rounded-xl bg-[#20B8C0] text-[#101B2D] flex items-center justify-center shadow-sm">
              <Mail className="h-5 w-5" />
            </span>
            <div>
              <p className="font-semibold tracking-tight text-lg text-[#F7F8FA] leading-none">
                MailPilot <span className="text-[#20B8C0] text-sm">AI</span>
              </p>
              <p className="text-xs text-slate-300 mt-1">Smart Email Triage &amp; Action Board</p>
            </div>
          </div>

          <div className="mt-10 max-w-md">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#182740] border border-[#20B8C0]/40 px-3 py-1 text-xs font-medium text-[#20B8C0]">
              <ShieldCheck className="h-3.5 w-3.5" />
              Role-Based Workspace Access
            </span>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#F7F8FA] leading-snug">
              Intelligent email triage built for modern support operations.
            </h1>
            <p className="mt-3 text-sm text-slate-300 leading-relaxed">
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
              <div key={item} className="flex items-start gap-2.5 text-sm text-slate-200">
                <CheckCircle2 className="h-4 w-4 text-[#20B8C0] mt-0.5 shrink-0" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-white/10 text-xs text-slate-300">
          Create a personal MailPilot account or sign into a demo workspace to classify
          emails, connect Gmail OAuth, and manage support SLA deadlines.
        </div>
      </aside>

      {/* Right auth workspace card */}
      <main className="relative flex-1 flex items-center justify-center px-6 py-10 lg:px-12 bg-canvas">
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
          className="absolute top-4 right-4 inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-[#20B8C0] transition-colors shadow-sm"
        >
          {isDark ? (
            <>
              <Sun className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>Light Mode</span>
            </>
          ) : (
            <>
              <Moon className="h-3.5 w-3.5 text-ink-muted" />
              <span>Dark Mode</span>
            </>
          )}
        </button>
        <div className="w-full max-w-lg space-y-6">
          <div className="me-card rounded-2xl p-6 sm:p-8">
            {/* Mode Switcher */}
            <div className="inline-flex rounded-xl bg-surface-muted p-1 border border-line w-full">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
                className={`flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                  mode === "login"
                    ? "bg-surface text-ink shadow-sm border border-[#20B8C0]/40"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Sign In to Workspace
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError("");
                }}
                className={`flex-1 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                  mode === "register"
                    ? "bg-surface text-ink shadow-sm border border-[#20B8C0]/40"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Create Account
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
                      placeholder="you@company.com"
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
                    className="text-ice hover:text-[#20B8C0] hover:underline font-medium"
                  >
                    Forgot password?
                  </button>
                </div>

                {showHelpNote && (
                  <div className="rounded-xl border border-line bg-canvas px-3.5 py-2.5 text-xs text-ink-muted">
                    Local workspaces do not send reset emails. Contact your Workspace
                    Administrator to update your credentials, or sign in with one of the
                    demo accounts below.
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl me-primary-glow text-white px-4 py-2.5 text-sm font-medium transition-all disabled:opacity-60"
                >
                  <span>{submitting ? "Signing in..." : "Sign In"}</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </form>
            ) : (
              <form onSubmit={handleRegisterSubmit} className="mt-6 space-y-4">
                <div>
                  <label
                    htmlFor="reg-fullname"
                    className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                  >
                    Full Name
                  </label>
                  <input
                    id="reg-fullname"
                    type="text"
                    value={registerForm.full_name}
                    onChange={(e) =>
                      setRegisterForm((prev) => ({
                        ...prev,
                        full_name: e.target.value,
                      }))
                    }
                    placeholder="e.g. Hana Joseph"
                    className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    required
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="reg-industry"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Industry Focus
                    </label>
                    <select
                      id="reg-industry"
                      value={registerForm.industry}
                      onChange={(e) =>
                        setRegisterForm((prev) => ({ ...prev, industry: e.target.value }))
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
                      htmlFor="reg-timezone"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Timezone
                    </label>
                    <select
                      id="reg-timezone"
                      value={registerForm.timezone}
                      onChange={(e) =>
                        setRegisterForm((prev) => ({ ...prev, timezone: e.target.value }))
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
                </div>

                <div>
                  <label
                    htmlFor="reg-email"
                    className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                  >
                    Email Address
                  </label>
                  <input
                    id="reg-email"
                    type="email"
                    value={registerForm.email}
                    onChange={(e) =>
                      setRegisterForm((prev) => ({ ...prev, email: e.target.value }))
                    }
                    placeholder="you@example.com"
                    className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                    required
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="reg-password"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Password
                    </label>
                    <div className="relative">
                      <input
                        id="reg-password"
                        type={showPassword ? "text" : "password"}
                        value={registerForm.password}
                        onChange={(e) =>
                          setRegisterForm((prev) => ({
                            ...prev,
                            password: e.target.value,
                          }))
                        }
                        placeholder="Min 6 characters"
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

                  <div>
                    <label
                      htmlFor="reg-confirm-password"
                      className="block text-xs font-medium uppercase tracking-wide text-ink-muted mb-1"
                    >
                      Confirm Password
                    </label>
                    <input
                      id="reg-confirm-password"
                      type={showPassword ? "text" : "password"}
                      value={registerForm.confirm_password}
                      onChange={(e) =>
                        setRegisterForm((prev) => ({
                          ...prev,
                          confirm_password: e.target.value,
                        }))
                      }
                      placeholder="Re-enter password"
                      className="w-full rounded-xl border border-line bg-canvas px-3.5 py-2 text-sm text-ink focus:outline-none focus:border-forest"
                      required
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl me-primary-glow text-white px-4 py-2.5 text-sm font-medium transition-all disabled:opacity-60"
                >
                  <Building2 className="h-4 w-4" />
                  <span>
                    {submitting ? "Creating account..." : "Create Personal Account"}
                  </span>
                </button>
              </form>
            )}
          </div>

          {/* Industry Demo Directory (passwords stored securely on local backend only, never in frontend JS) */}
          {mode === "login" && demoAccounts.length > 0 && (
            <div className="me-card rounded-2xl p-5">
              <div className="flex items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-sm font-semibold text-ink">
                    Demo Workspace Accounts
                  </h2>
                  <p className="text-xs text-ink-muted">
                    Click an industry workspace below to prefill its email, then enter its local demo password.
                  </p>
                </div>
                <span className="rounded-full bg-sage border border-[#20B8C0]/35 px-2.5 py-0.5 text-[11px] font-medium text-ice">
                  4 Workspaces
                </span>
              </div>
              <div className="grid grid-cols-1 gap-2">
                {demoAccounts.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={submitting}
                    onClick={() => handlePrefillDemoEmail(acc)}
                    className="w-full text-left rounded-xl border border-line bg-canvas hover:border-[#20B8C0]/60 hover:bg-sage/60 px-3.5 py-2.5 transition-all flex items-center justify-between gap-3 disabled:opacity-60"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-semibold text-ink">
                          {acc.label}
                        </span>
                        <span className="text-[11px] font-mono text-ink-muted">
                          {acc.email}
                        </span>
                      </div>
                      <p className="text-xs text-ink-muted mt-0.5 truncate">
                        {acc.description}
                      </p>
                    </div>
                    <span className="text-xs font-semibold text-ice shrink-0">
                      Use email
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
