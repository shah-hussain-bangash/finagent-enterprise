"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

export default function DemoLogin() {
  const router = useRouter();
  const [error, setError] = useState("");

  function enterDemo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("username") !== "demo.analyst" || form.get("password") !== "FinAgent-Demo-2026") {
      setError("Those sample credentials do not match. Use the demo credentials shown below.");
      return;
    }
    setError("");
    router.push("/portal/");
  }

  return <form onSubmit={enterDemo} className="demo-login-form" autoComplete="off" aria-label="Public demo sign-in">
    <label htmlFor="demo-username">Demo username</label>
    <input id="demo-username" name="username" autoComplete="off" required maxLength={80} />
    <label htmlFor="demo-password">Demo password</label>
    <input id="demo-password" name="password" type="password" autoComplete="new-password" required maxLength={80} />
    {error && <p role="alert" className="demo-login-error">{error}</p>}
    <button className="fin-google-button demo-enter" type="submit">Sign in to demo →</button>
    <p className="demo-copy">Public sample username: <strong>demo.analyst</strong><br />Public sample password: <strong>FinAgent-Demo-2026</strong></p>
    <p className="demo-copy">Demo credentials are checked in your browser. They do not secure this website; do not use a real password.</p>
  </form>;
}
