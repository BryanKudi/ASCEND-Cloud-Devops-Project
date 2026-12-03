import { useState } from "react";
import { api, ApiError } from "./api";

type AuthResponse = { token: string; username: string };

export default function Login({ onLogin }: { onLogin: (token: string, username: string) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const creds = { username, password };
      const data = (await (mode === "login" ? api.login(creds) : api.register(creds))) as AuthResponse;
      onLogin(data.token, data.username);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login">
      <section className="login-intro" aria-label="About Ascend">
        <span className="logo">ASCEND</span>
        <div>
          <span className="eyebrow">Your media workspace</span>
          <h1>A little less work.<br />A lot more ready.</h1>
          <p>Resize images, prepare videos, and save the steps you use most. Your files, ready for what comes next.</p>
        </div>
        <div className="login-capabilities"><span>Image processing</span><span>Video tools</span><span>Batch workflows</span></div>
      </section>
      <div className="login-panel">
      <form className="card login-card" onSubmit={handleSubmit}>
        <div className="login-heading">
          <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p className="muted">{mode === "login" ? "Sign in to your workspace." : "A workspace for your files and workflows."}</p>
        </div>
        <label className="field">
        <span className="field-label">Username</span>
        <input
          autoComplete="username"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          autoFocus
        />
        </label>
        <label className="field">
        <span className="field-label">Password</span>
        <input
          type="password"
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" type="submit" disabled={loading}>
          {loading ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button
          type="button"
          className="link"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
        >
          {mode === "login" ? "Need an account? Sign up" : "Have an account? Sign in"}
        </button>
      </form>
      </div>
    </main>
  );
}
