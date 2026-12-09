import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { post } from "@/lib/api";
import { firebaseEnabled } from "@/lib/firebase";
import { Button, Card, Field, Input } from "@/components/ui";

function AuthFrame({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-full items-center justify-center bg-app p-6">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <img src={`${import.meta.env.BASE_URL}favicon.svg`} className="h-9 w-9" alt="" />
          <div>
            <div className="font-semibold">Eshvyn Intelligence</div>
            <div className="text-xs text-muted">App & game market intelligence</div>
          </div>
        </div>
        <Card className="p-5">
          <h1 className="mb-4 text-base font-semibold">{title}</h1>
          {children}
        </Card>
      </div>
    </div>
  );
}

const FB_ERRORS: Record<string, string> = {
  "auth/invalid-credential": "Wrong email or password.",
  "auth/wrong-password": "Wrong email or password.",
  "auth/user-not-found": "No account with that email. Create one first.",
  "auth/email-already-in-use": "That email already has an account. Sign in instead.",
  "auth/weak-password": "Use at least 10 characters.",
  "auth/popup-closed-by-user": "The Google window was closed before signing in.",
  "auth/popup-blocked": "Your browser blocked the Google window. Allow pop-ups for this site and try again.",
  "auth/unauthorized-domain": "This website's domain is not authorized in Firebase (Authentication → Settings → Authorized domains).",
  "auth/too-many-requests": "Too many attempts. Wait a few minutes and try again.",
  "auth/network-request-failed": "Network error. Check your connection.",
};
const fbMessage = (x: any) => FB_ERRORS[x?.code] || x?.message || "Something went wrong.";

function GoogleIcon() {
  return <svg viewBox="0 0 48 48" className="h-4 w-4" aria-hidden><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>;
}

function FirebaseLogin({ initial = "signin" }: { initial?: "signin" | "signup" | "reset" }) {
  const { user, firebaseUser, denied, login, logout, signInGoogle, signUpEmail, resetPassword, resendVerification } = useAuth();
  const [mode, setMode] = useState(initial);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const run = (fn: () => Promise<void>, ok = "") => async () => {
    setBusy(true); setErr(""); setInfo("");
    try { await fn(); if (ok) setInfo(ok); } catch (x) { setErr(fbMessage(x)); } finally { setBusy(false); }
  };
  if (firebaseUser && denied) {
    const unverified = !firebaseUser.emailVerified;
    return (
      <AuthFrame title={unverified ? "Verify your email" : "Access not approved yet"}>
        <p className="text-sm" role="alert">{unverified ? `We sent a verification link to ${firebaseUser.email}. Open it, then sign in again.` : denied}</p>
        {info && <p className="mt-2 text-sm text-emerald-500">{info}</p>}
        {err && <p className="mt-2 text-sm text-red-500">{err}</p>}
        <div className="mt-4 flex gap-2">
          {unverified && <Button disabled={busy} onClick={run(resendVerification, "Verification email sent again.")}>Resend link</Button>}
          <Button variant="ghost" onClick={() => logout()}>Use another account</Button>
        </div>
      </AuthFrame>
    );
  }
  const title = mode === "signup" ? "Create your account" : mode === "reset" ? "Reset password" : "Sign in";
  return (
    <AuthFrame title={title}>
      {mode !== "reset" && <>
        <Button className="w-full justify-center gap-2" disabled={busy} onClick={run(signInGoogle)}><GoogleIcon />Continue with Google</Button>
        <div className="my-4 flex items-center gap-3 text-xs text-muted"><span className="h-px flex-1 bg-current opacity-20" />or with email<span className="h-px flex-1 bg-current opacity-20" /></div>
      </>}
      <form className="space-y-3" onSubmit={(e) => {
        e.preventDefault();
        if (mode === "signin") run(() => login(email, password))();
        else if (mode === "signup") run(() => signUpEmail(email, password))();
        else run(() => resetPassword(email), "If that email has an account, a reset link is on its way.")();
      }}>
        <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        {mode !== "reset" && <Field label={mode === "signup" ? "Password (min 10 characters)" : "Password"}>
          <Input type="password" minLength={mode === "signup" ? 10 : undefined} autoComplete={mode === "signup" ? "new-password" : "current-password"} required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>}
        {err && <p className="text-sm text-red-500" role="alert">{err}</p>}
        {info && <p className="text-sm text-emerald-500" role="status">{info}</p>}
        <Button variant="primary" className="w-full" disabled={busy}>{busy ? "Please wait…" : mode === "signup" ? "Create account" : mode === "reset" ? "Send reset link" : "Sign in"}</Button>
      </form>
      <div className="mt-4 flex justify-between text-xs">
        {mode === "signin" ? <button className="text-brand-700 hover:underline" onClick={() => setMode("signup")}>Create account</button>
          : <button className="text-brand-700 hover:underline" onClick={() => setMode("signin")}>Back to sign in</button>}
        {mode === "signin" && <button className="text-brand-700 hover:underline" onClick={() => setMode("reset")}>Forgot password?</button>}
      </div>
      <p className="mt-4 text-xs text-muted">Sign in with Google or create an account with email verification to open your personal workspace.</p>
    </AuthFrame>
  );
}

export function Login() {
  if (firebaseEnabled) return <FirebaseLogin />;
  return <PasswordLogin />;
}

function PasswordLogin() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  return (
    <AuthFrame title="Sign in">
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setErr("");
        try { await login(email, password); nav("/"); } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
      }}>
        <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
        <Button variant="primary" className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
      <div className="mt-4 flex justify-between text-xs">
        <Link to="/register" className="text-brand-700 hover:underline">Create account</Link>
        <Link to="/forgot-password" className="text-brand-700 hover:underline">Forgot password?</Link>
      </div>
    </AuthFrame>
  );
}

export function Register() {
  if (firebaseEnabled) return <FirebaseLogin initial="signup" />;
  return <PasswordRegister />;
}

function PasswordRegister() {
  const { user, register } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ name: "", email: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  return (
    <AuthFrame title="Create your account">
      <p className="mb-3 text-xs text-muted">The first account becomes the owner of the Eshvyn Games workspace.</p>
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setErr("");
        try { await register(f.email, f.password, f.name); nav("/"); } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
      }}>
        <Field label="Name"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Email"><Input type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Password (min 10 characters)"><Input type="password" minLength={10} required autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
        {err && <p className="text-sm text-red-600" role="alert">{err}</p>}
        <Button variant="primary" className="w-full" disabled={busy}>{busy ? "Creating…" : "Create account"}</Button>
      </form>
      <div className="mt-4 text-xs"><Link to="/login" className="text-brand-700 hover:underline">Already have an account? Sign in</Link></div>
    </AuthFrame>
  );
}

export function ForgotPassword() {
  if (firebaseEnabled) return <FirebaseLogin initial="reset" />;
  return <PasswordForgot />;
}

function PasswordForgot() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState(false);
  return (
    <AuthFrame title="Reset password">
      {done ? (
        <p className="text-sm">If the account exists, a reset link was issued. In this internal build the link is written to the API server log (no email server is configured yet).</p>
      ) : (
        <form className="space-y-3" onSubmit={async (e) => { e.preventDefault(); await post("/auth/password-reset/request", { email }); setDone(true); }}>
          <Field label="Email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Button variant="primary" className="w-full">Send reset link</Button>
        </form>
      )}
      <div className="mt-4 text-xs"><Link to="/login" className="text-brand-700 hover:underline">Back to sign in</Link></div>
    </AuthFrame>
  );
}

export function ResetPassword() {
  const [sp] = useSearchParams();
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState("");
  return (
    <AuthFrame title="Choose a new password">
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault();
        try { await post("/auth/password-reset/confirm", { token: sp.get("token"), password: pw }); setMsg("Password updated. You can sign in now."); }
        catch (x: any) { setMsg(x.message); }
      }}>
        <Field label="New password"><Input type="password" minLength={10} required value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <Button variant="primary" className="w-full">Update password</Button>
        {msg && <p className="text-sm">{msg}</p>}
      </form>
      <div className="mt-4 text-xs"><Link to="/login" className="text-brand-700 hover:underline">Sign in</Link></div>
    </AuthFrame>
  );
}
