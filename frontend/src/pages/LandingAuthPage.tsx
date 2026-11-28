import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  EyeOff,
  Heart,
  Inbox,
  Lock,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { Campus } from "@/types/api";

const loginSchema = z.object({
  email: z.string().email("Enter a valid institutional email"),
  password: z.string().min(6, "Password required"),
});

const registerSchema = z.object({
  email: z.string().email("Enter your campus email"),
  password: z.string().min(8, "Minimum 8 characters"),
  display_name: z.string().min(2, "Enter your name"),
  handle: z
    .string()
    .min(3, "At least 3 characters")
    .regex(/^[a-zA-Z0-9._]+$/, "Letters, numbers, dots, underscores only"),
  campus_slug: z.string().min(1),
  birth_date: z.string().min(1, "Birth date required"),
  age_confirmed_18_plus: z.literal(true, {
    errorMap: () => ({ message: "You must confirm you are 18 or older" }),
  }),
  department: z.string().min(2),
  graduation_year: z.coerce.number().min(2024).max(2035),
  gender: z.enum(["woman", "man", "non_binary", "prefer_not_to_say"]),
});

type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;

export function LandingAuthPage() {
  const navigate = useNavigate();
  const setTokens = useAuthStore((s) => s.setTokens);
  const pushToast = useAuthStore((s) => s.pushToast);

  const [tab, setTab] = useState<"login" | "register" | "verify">("login");
  const [verifyEmail, setVerifyEmail] = useState("");
  const [verifyCode, setVerifyCode] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showOutbox, setShowOutbox] = useState(false);

  const { data: campuses = [] } = useQuery({
    queryKey: ["campuses"],
    queryFn: () => apiFetch<Campus[]>("/api/v1/campuses"),
  });

  const { data: outboxEmails = [], refetch: refetchOutbox } = useQuery({
    queryKey: ["dev-outbox"],
    queryFn: () => apiFetch<any[]>("/api/v1/auth/dev-outbox"),
    enabled: showOutbox,
  });

  const loginForm = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const registerForm = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      email: "",
      password: "",
      display_name: "",
      handle: "",
      campus_slug: "srm-ktr",
      birth_date: "2005-05-15",
      age_confirmed_18_plus: true,
      department: "Computer Science & Engineering",
      graduation_year: 2027,
      gender: "prefer_not_to_say",
    },
  });

  const doLogin = async (email: string, password: string) => {
    setErrorMsg(null);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/api/v1/auth/login",
        {
          method: "POST",
          body: JSON.stringify({ email, password }),
        }
      );
      setTokens(res.access_token, res.refresh_token);
      navigate("/discover");
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const onRegister = async (values: RegisterValues) => {
    setErrorMsg(null);
    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(values),
      });
      setVerifyEmail(values.email);
      setTab("verify");
      pushToast({
        title: "Verification code sent!",
        body: "Open the Local Outbox below to copy your 6-digit code.",
        tone: "success",
      });
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const onVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      const res = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/api/v1/auth/verify",
        {
          method: "POST",
          body: JSON.stringify({ email: verifyEmail, code: verifyCode }),
        }
      );
      setTokens(res.access_token, res.refresh_token);
      pushToast({ title: "Campus email verified!", tone: "success" });
      navigate("/discover");
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  return (
    <div className="min-h-screen bg-[#0b0d12] text-zinc-100">
      <div className="mx-auto grid min-h-screen max-w-6xl grid-cols-1 gap-10 px-6 py-10 lg:grid-cols-12 lg:items-center">
        {/* Left Hero */}
        <div className="lg:col-span-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-rose-500/30 bg-rose-500/10 px-3.5 py-1 text-xs font-semibold text-rose-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            SRM Kattankulathur · Verified 18+ Campus Network
          </div>

          <div className="mt-6 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-rose-500 to-purple-600 shadow-xl shadow-rose-500/25">
              <Heart className="h-6 w-6 fill-white text-white" />
            </div>
            <div>
              <h1 className="text-4xl font-extrabold tracking-tight text-white sm:text-5xl">
                AfterClass
              </h1>
              <p className="text-sm font-medium text-rose-300">
                Something more than attendance.
              </p>
            </div>
          </div>

          <p className="mt-6 max-w-xl text-base leading-relaxed text-zinc-400">
            A privacy-first dating, Secret Crush, and campus hangout platform built exclusively
            for verified college students. Zero ads. Zero artificial paywalls. Real connections
            from Java Green to Tech Park.
          </p>

          <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {[
              {
                icon: Sparkles,
                title: "Secret Crush Reveal",
                desc: "Add up to 5 campus @handles privately. Only revealed if mutual.",
              },
              {
                icon: EyeOff,
                title: "Incognito Discovery",
                desc: "Stay invisible in the deck — only people you like can see you.",
              },
              {
                icon: Users,
                title: "Campus Hangouts",
                desc: "Find filter coffee buddies, badminton partners, or hackathon teams.",
              },
              {
                icon: Lock,
                title: "Privacy & Safety First",
                desc: "EXIF-stripped photos, Argon2id auth, instant block & moderation.",
              },
            ].map((f) => (
              <div
                key={f.title}
                className="rounded-2xl border border-white/10 bg-zinc-900/60 p-4"
              >
                <f.icon className="h-5 w-5 text-rose-400" />
                <h3 className="mt-2 text-sm font-semibold text-zinc-100">{f.title}</h3>
                <p className="mt-1 text-xs text-zinc-400">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Right Auth Card */}
        <div className="lg:col-span-6">
          <div className="rounded-3xl border border-white/10 bg-zinc-900/80 p-6 shadow-2xl backdrop-blur-xl sm:p-8">
            <div className="flex gap-2 rounded-2xl bg-zinc-950 p-1">
              {(["login", "register", "verify"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => {
                    setTab(t);
                    setErrorMsg(null);
                  }}
                  className={`flex-1 rounded-xl py-2 text-xs font-semibold capitalize transition ${
                    tab === t
                      ? "bg-zinc-800 text-white shadow"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  {t === "login" ? "Sign In" : t === "register" ? "Join Campus" : "Verify Email"}
                </button>
              ))}
            </div>

            {errorMsg && (
              <div className="mt-4 rounded-xl border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
                {errorMsg}
              </div>
            )}

            {tab === "login" && (
              <form
                onSubmit={loginForm.handleSubmit((v) => doLogin(v.email, v.password))}
                className="mt-5 space-y-4"
              >
                <div>
                  <label className="text-xs font-medium text-zinc-300">Institutional Email</label>
                  <input
                    type="email"
                    placeholder="you@srmist.edu.in"
                    {...loginForm.register("email")}
                    className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3.5 py-2.5 text-sm text-white outline-none focus:border-rose-500"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-zinc-300">Password</label>
                  <input
                    type="password"
                    placeholder="••••••••"
                    {...loginForm.register("password")}
                    className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3.5 py-2.5 text-sm text-white outline-none focus:border-rose-500"
                  />
                </div>
                <div className="flex items-center justify-between">
                  <button
                    type="button"
                    onClick={async () => {
                      const emailVal = loginForm.getValues("email");
                      if (!emailVal) {
                        setErrorMsg("Enter your institutional email above first, then click Forgot Password.");
                        return;
                      }
                      await apiFetch("/api/v1/auth/forgot-password", {
                        method: "POST",
                        body: JSON.stringify({ email: emailVal }),
                      });
                      setShowOutbox(true);
                      refetchOutbox();
                      pushToast({
                        title: "Reset code sent to Local Outbox",
                        body: "Use the 6-digit code in the outbox to reset your password.",
                        tone: "success",
                      });
                    }}
                    className="text-xs text-rose-400 hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-gradient-to-r from-rose-600 to-purple-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-500/20 transition hover:opacity-95"
                >
                  Sign In to AfterClass
                </button>

                <div className="border-t border-white/10 pt-4">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                    Fictional Local Demo Accounts (SRM KTR)
                  </p>
                  <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <button
                      type="button"
                      onClick={() => doLogin("aarav.cse@srmist.edu.in", "AfterClass@2026")}
                      className="rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-left text-xs transition hover:border-rose-500/40"
                    >
                      <span className="block font-semibold text-zinc-100">Aarav Sharma (Admin)</span>
                      <span className="text-[11px] text-zinc-400">aarav.cse@srmist.edu.in</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => doLogin("ananya.ece@srmist.edu.in", "AfterClass@2026")}
                      className="rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-left text-xs transition hover:border-rose-500/40"
                    >
                      <span className="block font-semibold text-zinc-100">Ananya Iyer</span>
                      <span className="text-[11px] text-zinc-400">ananya.ece@srmist.edu.in</span>
                    </button>
                  </div>
                </div>
              </form>
            )}

            {tab === "register" && (
              <form
                onSubmit={registerForm.handleSubmit(onRegister)}
                className="mt-5 space-y-3"
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Campus</label>
                    <select
                      {...registerForm.register("campus_slug")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    >
                      {campuses.map((c) => (
                        <option key={c.slug} value={c.slug}>
                          {c.short_name} (@{c.email_domain})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Campus Handle</label>
                    <input
                      placeholder="riya.cse"
                      {...registerForm.register("handle")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Display Name</label>
                    <input
                      placeholder="Riya Kapoor"
                      {...registerForm.register("display_name")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Institutional Email</label>
                    <input
                      type="email"
                      placeholder="riya@srmist.edu.in"
                      {...registerForm.register("email")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Department</label>
                    <input
                      {...registerForm.register("department")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Grad Year</label>
                    <input
                      type="number"
                      {...registerForm.register("graduation_year")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Birth Date (18+)</label>
                    <input
                      type="date"
                      {...registerForm.register("birth_date")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Gender</label>
                    <select
                      {...registerForm.register("gender")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    >
                      <option value="woman">Woman</option>
                      <option value="man">Man</option>
                      <option value="non_binary">Non-binary</option>
                      <option value="prefer_not_to_say">Prefer not to say</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-300">Password (8+ chars)</label>
                    <input
                      type="password"
                      {...registerForm.register("password")}
                      className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-zinc-300">
                  <input
                    type="checkbox"
                    {...registerForm.register("age_confirmed_18_plus")}
                    className="h-4 w-4 rounded accent-rose-500"
                  />
                  I confirm I am 18 years of age or older and a current student.
                </label>

                <button
                  type="submit"
                  className="w-full rounded-xl bg-gradient-to-r from-rose-600 to-purple-600 py-2.5 text-sm font-semibold text-white"
                >
                  Create Verified Account
                </button>
              </form>
            )}

            {tab === "verify" && (
              <form onSubmit={onVerify} className="mt-5 space-y-4">
                <div>
                  <label className="text-xs font-medium text-zinc-300">Institutional Email</label>
                  <input
                    type="email"
                    required
                    value={verifyEmail}
                    onChange={(e) => setVerifyEmail(e.target.value)}
                    placeholder="you@srmist.edu.in"
                    className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3.5 py-2.5 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-zinc-300">6-Digit Verification Code</label>
                  <input
                    required
                    value={verifyCode}
                    onChange={(e) => setVerifyCode(e.target.value)}
                    placeholder="123456"
                    className="mt-1 w-full rounded-xl border border-white/10 bg-zinc-950 px-3.5 py-2.5 text-sm tracking-widest text-white"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-semibold text-white hover:bg-emerald-500"
                >
                  Verify & Enter AfterClass
                </button>
              </form>
            )}

            <div className="mt-5 flex items-center justify-between border-t border-white/10 pt-4 text-xs text-zinc-400">
              <span>Local Dev Mode · No external SMTP</span>
              <button
                type="button"
                onClick={() => {
                  setShowOutbox(true);
                  refetchOutbox();
                }}
                className="inline-flex items-center gap-1.5 font-medium text-rose-400 hover:text-rose-300"
              >
                <Inbox className="h-3.5 w-3.5" />
                Open Local Email Outbox
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Local Dev Outbox Modal */}
      {showOutbox && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-3xl border border-white/10 bg-zinc-900 p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Inbox className="h-5 w-5 text-rose-400" />
                <h3 className="text-base font-semibold text-white">Local Email Outbox</h3>
              </div>
              <button onClick={() => setShowOutbox(false)} className="text-zinc-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="mt-1 text-xs text-zinc-400">
              Stored locally in <code>storage/email_outbox/</code> for offline testing.
            </p>
            <div className="mt-4 max-h-80 space-y-2.5 overflow-y-auto">
              {outboxEmails.length === 0 ? (
                <p className="py-8 text-center text-xs text-zinc-500">No verification emails yet.</p>
              ) : (
                outboxEmails.map((m) => (
                  <div
                    key={m.id}
                    className="rounded-2xl border border-white/10 bg-zinc-950 p-3.5 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-zinc-100">{m.to}</span>
                      <span className="rounded-lg bg-emerald-500/20 px-2 py-0.5 font-mono font-bold text-emerald-300">
                        {m.code}
                      </span>
                    </div>
                    <p className="mt-1 text-zinc-400">{m.subject}</p>
                    <button
                      type="button"
                      onClick={() => {
                        setVerifyEmail(m.to);
                        setVerifyCode(m.code);
                        setTab("verify");
                        setShowOutbox(false);
                      }}
                      className="mt-2 text-rose-400 hover:underline"
                    >
                      Auto-fill in Verify tab
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
