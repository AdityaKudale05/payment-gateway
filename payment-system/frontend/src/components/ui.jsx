import React, { useEffect, useRef } from "react";
import { Link } from "react-router-dom";

export function Brand({ to }) {
  return (
    <Link className="brand" to={to}>
      <img src="/favicon.svg" alt="" width="26" height="26" />
      Paydesk
    </Link>
  );
}

const TONES = {
  paid: "good",
  active: "good",
  succeeded: "good",
  trialing: "good",
  pending: "wait",
  incomplete: "wait",
  past_due: "warn",
  unpaid: "warn",
  failed: "bad",
};

export function Status({ value }) {
  const label = value.replace(/_/g, " ");
  return (
    <span className={`status ${TONES[value] ?? "mute"}`}>
      {label[0].toUpperCase() + label.slice(1)}
    </span>
  );
}

// Partly refunded orders are still "paid" in the API; say so here.
export function OrderStatus({ order }) {
  const partial = order.status === "paid" && order.refunded_amount_minor > 0;
  return <Status value={partial ? "partly refunded" : order.status} />;
}

export function Notice({ tone = "bad", children }) {
  if (!children) return null;
  return (
    <p className={`notice ${tone}`} role={tone === "bad" ? "alert" : "status"}>
      {children}
    </p>
  );
}

export function EmptyState({ title, children }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

export function Loading({ label = "Loading" }) {
  return (
    <p className="loading" role="status">
      <span className="spinner" aria-hidden="true" /> {label}
    </p>
  );
}

// Shows whichever of loading / error / content applies. Existing content stays
// on screen (dimmed) during a reload.
export function Loaded({ state, children }) {
  if (state.error) {
    return (
      <Notice>
        {state.error}{" "}
        <button className="link" onClick={state.reload}>
          Try again
        </button>
      </Notice>
    );
  }
  if (!state.data) return <Loading />;
  return <div className={`loaded ${state.loading ? "reloading" : ""}`}>{children(state.data)}</div>;
}

export function Field({ label, hint, children }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

// Native <dialog>: focus trapping, Escape and the backdrop come for free.
export function Modal({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="modal-head">
        <h2>{title}</h2>
        <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}>
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function PageHead({ title, children }) {
  return (
    <div className="page-head">
      <h1>{title}</h1>
      <div className="page-actions">{children}</div>
    </div>
  );
}
