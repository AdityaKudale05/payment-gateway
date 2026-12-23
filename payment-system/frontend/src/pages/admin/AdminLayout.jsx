import React, { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { adminKey, api } from "../../api.js";
import { Brand, Field, Notice } from "../../components/ui.jsx";
import { useTitle } from "../../hooks.js";

function SignIn({ onDone }) {
  useTitle("Sign in");
  const [key, setKey] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    adminKey.set(key.trim());
    try {
      await api.admin.signIn();
      onDone();
    } catch (err) {
      adminKey.clear();
      setError(err.status === 401 ? "That key isn't right." : err.message);
      setBusy(false);
    }
  }

  return (
    <main className="signin">
      <form className="card stack" onSubmit={submit}>
        <Brand to="/" />
        <h1>Merchant console</h1>
        <Field label="Admin key" hint="The ADMIN_API_KEY value in the backend's .env file.">
          <input
            type="password"
            autoComplete="current-password"
            autoFocus
            required
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
        </Field>
        <Notice>{error}</Notice>
        <button className="btn primary wide" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <Link className="quiet-link" to="/">
          Back to products
        </Link>
      </form>
    </main>
  );
}

const PAGES = [
  ["/admin", "Overview"],
  ["/admin/orders", "Orders"],
  ["/admin/products", "Products"],
  ["/admin/subscriptions", "Subscriptions"],
  ["/admin/merchants", "Merchants"],
];

export default function AdminLayout() {
  const [signedIn, setSignedIn] = useState(() => Boolean(adminKey.get()));

  useEffect(() => {
    // Fired by api.js when the server rejects the stored key.
    const signOut = () => setSignedIn(false);
    window.addEventListener("admin-signed-out", signOut);
    return () => window.removeEventListener("admin-signed-out", signOut);
  }, []);

  if (!signedIn) return <SignIn onDone={() => setSignedIn(true)} />;
  return (
    <div className="admin">
      <aside className="side">
        <Brand to="/admin" />
        <nav aria-label="Console">
          {PAGES.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/admin"}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="side-foot">
          <Link className="quiet-link" to="/">
            View store
          </Link>
          <button
            className="link"
            onClick={() => {
              adminKey.clear();
              setSignedIn(false);
            }}
          >
            Sign out
          </button>
        </div>
      </aside>
      <main className="admin-main">
        <Outlet />
      </main>
    </div>
  );
}
