/// <reference types="vite/client" />

import { cloneElement, useEffect, useId, useRef, useState, type FormEvent, type ReactElement, type RefObject } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Inbox, X } from "lucide-react";
import { z } from "zod";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import type { Campus } from "@/types/api";

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid institutional email."),
  password: z.string().min(1, "Enter your password."),
});

const registerSchema = z.object({
  email: loginSchema.shape.email,
  password: z.string().min(8, "Use at least 8 characters.").max(128),
  display_name: z.string().trim().min(2, "Enter your display name.").max(80),
  handle: z.string().min(3, "Use at least 3 characters.").max(48)
    .regex(/^[a-zA-Z0-9._]+$/, "Use only letters, numbers, dots, and underscores."),
  campus_slug: z.string().min(1, "Choose your campus."),
  birth_date: z.string().min(1, "Enter your date of birth."),
  age_confirmed_18_plus: z.boolean().refine(Boolean, "Confirm that you are 18 or older and a current student."),
  department: z.string().trim().min(2, "Enter your department.").max(80),
  graduation_year: z.coerce.number().int().min(2024).max(2035),
  gender: z.enum(["woman", "man", "non_binary", "prefer_not_to_say"]),
});

export type AuthMode = "login" | "register" | "verify" | "requestReset" | "reset";
type Tokens = { access_token: string; refresh_token: string };
type OutboxMessage = { id: string; subject: string; code: string };
const development = import.meta.env.DEV || import.meta.env.MODE === "playwright";
const headings = {
  login: "Welcome back.",
  register: "Join AfterClass.",
  verify: "Verify your campus email.",
  requestReset: "Find your account.",
  reset: "Reset your password.",
};

function Field({ label, error, children }: {
  label: string;
  error?: string;
  children: ReactElement<{ id?: string; "aria-invalid"?: boolean; "aria-describedby"?: string }>;
}) {
  const id = useId();
  return (
    <div className="landing-field">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, {
        id, "aria-invalid": Boolean(error), "aria-describedby": error ? `${id}-error` : undefined,
      })}
      {error && <small id={`${id}-error`} className="landing-error">{error}</small>}
    </div>
  );
}

export function LandingAuthDialog({ dialogRef, mode, setMode }: {
  dialogRef: RefObject<HTMLDialogElement | null>;
  mode: AuthMode;
  setMode: (mode: AuthMode) => void;
}) {
  const navigate = useNavigate();
  const setTokens = useAuthStore((state) => state.setTokens);
  const title = useRef<HTMLHeadingElement>(null);
  const busy = useRef(false);
  const codeInput = useRef<HTMLInputElement>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [showOutbox, setShowOutbox] = useState(false);
  const [notice, setNotice] = useState("");

  const loginForm = useForm<z.infer<typeof loginSchema>>({
    resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" },
  });
  const registration = useForm<z.input<typeof registerSchema>, unknown, z.output<typeof registerSchema>>({
    resolver: zodResolver(registerSchema),
    defaultValues: { campus_slug: "srm-ktr", age_confirmed_18_plus: false, gender: "prefer_not_to_say" },
  });
  const { register, formState: { errors } } = registration;
  const campuses = useQuery({
    queryKey: ["campuses"],
    queryFn: () => apiFetch<Campus[]>("/api/v1/campuses"),
    enabled: mode === "register",
  });
  const normalizedEmail = email.trim().toLowerCase();
  const outbox = useQuery({
    queryKey: ["dev-outbox", normalizedEmail],
    queryFn: () => apiFetch<OutboxMessage[]>(`/api/v1/auth/dev-outbox?email=${encodeURIComponent(normalizedEmail)}`),
    enabled: development && showOutbox && Boolean(normalizedEmail),
    gcTime: 0,
    retry: false,
  });

  const outboxMessages = outbox.data?.filter((message) =>
    message.subject.includes("Password Reset") === (mode === "reset")
  ) ?? [];

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, [dialogRef]);

  useEffect(() => {
    if (dialogRef.current?.open) {
      title.current?.focus();
      dialogRef.current.scrollTop = 0;
    }
  }, [dialogRef, mode]);

  function changeMode(next: AuthMode) {
    setError("");
    setNotice("");
    setShowOutbox(false);
    setCode("");
    setMode(next);
  }

  async function submit(work: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      await work();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Try again in a moment.");
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  function post<T>(endpoint: string, body?: object) {
    return apiFetch<T>(`/api/v1/auth/${endpoint}`, {
      method: "POST", body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  function enter(tokens: Tokens) {
    dialogRef.current?.close();
    setTokens(tokens.access_token, tokens.refresh_token);
    navigate("/discover");
  }

  function handleCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit(async () => {
      if (mode === "requestReset") {
        await post("forgot-password", { email: normalizedEmail });
        changeMode("reset");
      } else if (mode === "verify") {
        enter(await post<Tokens>("verify", { email: normalizedEmail, code }));
      } else {
        await post("reset-password", { email: normalizedEmail, code, new_password: data.get("newPassword") });
        loginForm.reset({ email: normalizedEmail, password: "" });
        changeMode("login");
        setNotice("Password updated. Sign in with your new password.");
      }
    });
  }

  return (
    <dialog
      ref={dialogRef}
      className="landing-auth"
      aria-labelledby="auth-title"
      onCancel={(event) => { if (busy.current) event.preventDefault(); }}
      onClose={() => {
        setError("");
        setNotice("");
        setShowOutbox(false);
        setCode("");
        loginForm.resetField("password");
        registration.resetField("password");
      }}
    >
      <div className="landing-auth-top">
        <h2 id="auth-title" ref={title} tabIndex={-1}>{headings[mode]}</h2>
        <button type="button" className="landing-theme" aria-label="Close account form" disabled={pending} onClick={() => dialogRef.current?.close()}>
          <X size={20} aria-hidden="true" />
        </button>
      </div>

      {error && <p className="landing-alert landing-error" role="alert">{error}</p>}
      {notice && <p className="landing-alert" role="status">{notice}</p>}

      {mode === "login" && (
        <>
          <form className="landing-form" noValidate onSubmit={loginForm.handleSubmit((values) => submit(async () => enter(await post<Tokens>("login", values))))}>
            <Field label="Institutional email" error={loginForm.formState.errors.email?.message}>
              <input type="email" autoComplete="username" placeholder="you@campus.example" {...loginForm.register("email")} />
            </Field>
            <Field label="Password" error={loginForm.formState.errors.password?.message}>
              <input type="password" autoComplete="current-password" {...loginForm.register("password")} />
            </Field>
            <button type="button" className="landing-inline" disabled={pending} onClick={() => {
              setEmail(loginForm.getValues("email"));
              changeMode("requestReset");
            }}>Forgot password?</button>
            <button type="submit" className="landing-button ac-primary" disabled={pending}>Sign in to AfterClass</button>
          </form>
          <div className="landing-auth-links">
            <button type="button" className="landing-inline" disabled={pending} onClick={() => changeMode("register")}>Create an account</button>
            <button type="button" className="landing-inline" disabled={pending} onClick={() => {
              setEmail(loginForm.getValues("email"));
              changeMode("verify");
            }}>Already have a code?</button>
          </div>
          {development && (
            <div className="landing-demo">
              <p>Fictional accounts for local testing</p>
              <div className="landing-form-grid">
                <button type="button" className="landing-button landing-secondary" disabled={pending} onClick={() => void submit(async () => enter(await post<Tokens>("dev-demo/aarav.cse")))}>Aarav Sharma (Admin)</button>
                <button type="button" className="landing-button landing-secondary" disabled={pending} onClick={() => void submit(async () => enter(await post<Tokens>("dev-demo/ananya.ece")))}>Ananya Iyer</button>
              </div>
            </div>
          )}
        </>
      )}

      {mode === "register" && (
        <>
          <p className="landing-form-intro">For current university students aged 18 and above.</p>
          {campuses.isError && (
            <p className="landing-alert" role="alert">
              Campus list unavailable. <button className="landing-inline" type="button" onClick={() => void campuses.refetch()}>Retry</button>
            </p>
          )}
          <form className="landing-form" noValidate onSubmit={registration.handleSubmit((values) => submit(async () => {
            await post("register", values);
            setEmail(values.email);
            changeMode("verify");
          }))}>
            <Field label="Campus" error={errors.campus_slug?.message}>
              <select disabled={campuses.isPending || campuses.isError} {...register("campus_slug")}>
                <option value="" disabled>{campuses.isPending ? "Loading campuses…" : "Choose your campus"}</option>
                {campuses.data?.map((campus) => <option key={campus.slug} value={campus.slug}>{campus.short_name} · @{campus.email_domain}</option>)}
              </select>
            </Field>
            <Field label="Institutional email" error={errors.email?.message}>
              <input type="email" autoComplete="email" placeholder="you@campus.example" {...register("email")} />
            </Field>
            <div className="landing-form-grid">
              <Field label="Display name" error={errors.display_name?.message}><input autoComplete="nickname" {...register("display_name")} /></Field>
              <Field label="Campus handle" error={errors.handle?.message}><input autoCapitalize="none" spellCheck={false} {...register("handle")} /></Field>
            </div>
            <div className="landing-form-grid">
              <Field label="Department" error={errors.department?.message}><input {...register("department")} /></Field>
              <Field label="Graduation year" error={errors.graduation_year?.message}><input type="number" inputMode="numeric" min={2024} max={2035} {...register("graduation_year")} /></Field>
            </div>
            <div className="landing-form-grid">
              <Field label="Date of birth" error={errors.birth_date?.message}><input type="date" autoComplete="bday" {...register("birth_date")} /></Field>
              <Field label="Gender" error={errors.gender?.message}>
                <select {...register("gender")}>
                  <option value="prefer_not_to_say">Prefer not to say</option>
                  <option value="woman">Woman</option>
                  <option value="man">Man</option>
                  <option value="non_binary">Non-binary</option>
                </select>
              </Field>
            </div>
            <Field label="Password (8+ characters)" error={errors.password?.message}>
              <input type="password" autoComplete="new-password" {...register("password")} />
            </Field>
            <label className="landing-age-check">
              <input type="checkbox" {...register("age_confirmed_18_plus")} />
              <span>I confirm I’m 18 or older and a current university student.</span>
            </label>
            {errors.age_confirmed_18_plus && <p className="landing-error" role="alert">{errors.age_confirmed_18_plus.message}</p>}
            <button type="submit" className="landing-button ac-primary" disabled={pending || !campuses.data?.length}>Continue to verification</button>
          </form>
          <button type="button" className="landing-inline landing-auth-switch" disabled={pending} onClick={() => changeMode("login")}>Already a member? Sign in</button>
        </>
      )}

      {(mode === "verify" || mode === "requestReset" || mode === "reset") && (
        <>
          <p className="landing-form-intro">
            {mode === "requestReset"
              ? "Enter your campus email to request a reset code."
              : "This local version writes codes to a simulated outbox. No email is sent."}
          </p>
          <form className="landing-form" onSubmit={handleCode}>
            <Field label="Institutional email">
              <input type="email" autoComplete="email" value={email} onChange={(event) => {
                setEmail(event.target.value);
                setShowOutbox(false);
              }} required />
            </Field>
            {mode !== "requestReset" && (
              <Field label="Six-digit code">
                <input ref={codeInput} autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(event) => setCode(event.target.value)} required />
              </Field>
            )}
            {mode === "reset" && (
              <Field label="New password">
                <input name="newPassword" type="password" autoComplete="new-password" minLength={8} maxLength={128} required />
              </Field>
            )}
            <button className="landing-button ac-primary" type="submit" disabled={pending}>
              {mode === "verify" ? "Verify and enter AfterClass" : mode === "reset" ? "Save new password" : "Request reset code"}
            </button>
          </form>
          <div className="landing-auth-links">
            <button type="button" className="landing-inline" disabled={pending} onClick={() => changeMode("login")}>Back to sign in</button>
            {development && mode !== "requestReset" && (
              <button type="button" className="landing-inline" aria-expanded={showOutbox} disabled={pending || !normalizedEmail} onClick={() => setShowOutbox((visible) => !visible)}>
                <Inbox size={16} aria-hidden="true" /> {showOutbox ? "Hide local outbox" : "Open local outbox"}
              </button>
            )}
          </div>
          {development && showOutbox && (
            <div className="landing-outbox" aria-label="Local email outbox">
              {outbox.isPending && <p role="status">Loading local messages…</p>}
              {outbox.isError && <p role="alert">Local outbox unavailable.</p>}
              {outbox.isSuccess && outboxMessages.length === 0 && <p>No local messages for this address.</p>}
              {outboxMessages.map((message) => (
                <div key={message.id}>
                  <span>{message.subject}</span>
                  <button type="button" className="landing-inline" onClick={() => {
                    setCode(message.code);
                    setShowOutbox(false);
                    codeInput.current?.focus();
                  }}>Use this code</button>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </dialog>
  );
}
