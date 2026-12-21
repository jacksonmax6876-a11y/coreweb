"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AuthPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [nextPath, setNextPath] = useState("/");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [whatsappPhone, setWhatsappPhone] = useState("");
  const [referralCode, setReferralCode] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("mode") === "register") setMode("register");
    if (params.get("ref")) setReferralCode(params.get("ref") || "");
    const destination = params.get("next");
    if (destination?.startsWith("/") && !destination.startsWith("//")) setNextPath(destination);
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setPending(true);
    try {
      const registering = mode === "register";
      const response = await fetch(`${API}/api/auth/${registering ? "register" : "login"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(registering
          ? {
            full_name: fullName,
            email,
            password,
            account_type: "agent",
            whatsapp_phone: whatsappPhone,
            referral_code: referralCode || null,
          }
          : { email, password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Please check your details and try again.");
      window.localStorage.setItem("propulse.auth", JSON.stringify(data));
      const destination = nextPath !== "/" ? nextPath : data.user.role === "admin" ? "/admin" : "/agent/dashboard";
      window.location.assign(destination);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Something went wrong. Please try again.");
    } finally {
      setPending(false);
    }
  }

  function switchMode(nextMode: "login" | "register") {
    setMode(nextMode);
    setError("");
  }

  return (
    <main className="auth-page">
      <nav className="nav"><div className="nav-inner container"><Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link><div className="nav-actions"><Link className="nav-signin" href="/">Marketplace</Link></div></div></nav>
      <div className="auth-layout">
        <aside className="auth-story">
          <div className="eyebrow"><span className="eyebrow-dot" /> YOUR NEXT MOVE STARTS HERE</div>
          <h1>Property search,<br /><span>made more personal.</span></h1>
          <p>Join a trusted network of Nigerian property professionals. Match client requirements, collaborate and grow your opportunities.</p>
          <div className="auth-note"><span>“</span><p>A good move begins with the right information.</p></div>
        </aside>
        <section className="auth-card">
          <div className="auth-tabs" role="tablist" aria-label="Account access">
            <button type="button" className={mode === "login" ? "active" : ""} onClick={() => switchMode("login")}>Sign in</button>
            <button type="button" className={mode === "register" ? "active" : ""} onClick={() => switchMode("register")}>Create account</button>
          </div>
          <div className="auth-heading"><div className="eyebrow eyebrow-dark">{mode === "login" ? "WELCOME BACK" : "GET STARTED"}</div><h2>{mode === "login" ? "Sign in to Propulse" : "Create your account"}</h2><p className="muted">{mode === "login" ? "Enter your details to continue." : "A few details and you’re ready to go."}</p></div>
          {error && <div className="form-error" role="alert">{error}</div>}
          <form className="form auth-form" onSubmit={submit}>
            {mode === "register" && <>
              <label className="input-label">Full name<input required autoComplete="name" minLength={2} maxLength={160} placeholder="Your full name" value={fullName} onChange={(event) => setFullName(event.target.value)} /></label>
            <label className="input-label">WhatsApp number<input required type="tel" autoComplete="tel" minLength={7} maxLength={40} placeholder="e.g. +234 803 123 4567" value={whatsappPhone} onChange={(event) => setWhatsappPhone(event.target.value)} /><span className="input-hint">Required for agent verification and collaboration.</span></label>
            <label className="input-label">Referral code (optional)<input autoComplete="off" maxLength={32} placeholder="Enter an agent’s referral code" value={referralCode} onChange={(event) => setReferralCode(event.target.value)} /></label>
            </>}
            <label className="input-label">Email address<input required type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            <label className="input-label">Password<input required type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "register" ? 8 : undefined} maxLength={72} placeholder={mode === "register" ? "At least 8 characters" : "Your password"} value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            <button className="btn auth-submit" disabled={pending}>{pending ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"} <span aria-hidden="true">→</span></button>
          </form>
          <p className="auth-switch">{mode === "login" ? "New to Propulse?" : "Already have an account?"}{" "}<button type="button" onClick={() => switchMode(mode === "login" ? "register" : "login")}>{mode === "login" ? "Create an account" : "Sign in"}</button></p>
          <p className="auth-legal">Accounts are for real estate agents and administrators. By continuing, you agree to use accurate information and verify property details independently.</p>
        </section>
      </div>
    </main>
  );
}
