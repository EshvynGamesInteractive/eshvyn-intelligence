import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { post } from "@/lib/api";
import { Button, Card, Field, Input } from "@/components/ui";

function AuthFrame({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-full items-center justify-center bg-app p-6">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <img src="/favicon.svg" className="h-9 w-9" alt="" />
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

export function Login() {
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
