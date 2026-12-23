import React, { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api.js";
import { Field, Loaded, Modal, Notice, OrderStatus, PageHead, Status } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";
import { formatDateTime, formatMoney, parseMoney, shortId, toMajorText } from "../../money.js";

const REASONS = [
  ["requested_by_customer", "Requested by customer"],
  ["duplicate", "Duplicate payment"],
  ["fraudulent", "Fraudulent"],
];
const reasonLabel = (value) => REASONS.find(([v]) => v === value)?.[1] ?? value ?? "Not given";

function RefundModal({ order, onClose, onChanged }) {
  const remaining = order.amount_minor - order.refunded_amount_minor;
  const [amount, setAmount] = useState(toMajorText(remaining, order.currency));
  const [reason, setReason] = useState(REASONS[0][0]);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  // Identifies this refund, so sending it again can't refund twice.
  const requestId = useRef(crypto.randomUUID());

  const minor = parseMoney(amount, order.currency);
  const valid = minor !== null && minor <= remaining;

  async function submit(e) {
    e.preventDefault();
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      await api.admin.refund({
        order_id: order.id,
        amount_minor: minor,
        reason,
        client_request_id: requestId.current,
      });
      onChanged();
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
      // Once the server has answered, its refund list is up to date and the
      // next attempt is a new refund. With no answer, keep the same id.
      if (err.status) {
        requestId.current = crypto.randomUUID();
        onChanged();
      }
    }
  }

  return (
    <Modal title="Refund order" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Field
          label={`Amount (${order.currency.toUpperCase()})`}
          hint={`Up to ${formatMoney(remaining, order.currency)} can be refunded.`}
        >
          <input
            inputMode="decimal"
            autoFocus
            value={amount}
            aria-invalid={!valid}
            onChange={(e) => setAmount(e.target.value)}
          />
        </Field>
        <Field label="Reason">
          <select value={reason} onChange={(e) => setReason(e.target.value)}>
            {REASONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Notice>{error}</Notice>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose}>
            Keep payment
          </button>
          <button className="btn danger" disabled={!valid || busy}>
            {busy ? "Refunding…" : valid ? `Refund ${formatMoney(minor, order.currency)}` : "Refund"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function RefundHistory({ order, onChanged }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function retry(refund) {
    setBusy(true);
    setError(null);
    try {
      await api.admin.refund({
        order_id: order.id,
        amount_minor: refund.amount_minor,
        client_request_id: refund.client_request_id,
      });
    } catch (e) {
      setError(e.message);
    }
    setBusy(false);
    onChanged();
  }

  return (
    <section className="card flush">
      <div className="card-head">
        <h2>Refunds</h2>
      </div>
      <Notice>{error}</Notice>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Reason</th>
              <th>Status</th>
              <th className="num">Amount</th>
            </tr>
          </thead>
          <tbody>
            {order.refunds.map((r) => (
              <tr key={r.id}>
                <td className="nowrap">{formatDateTime(r.created_at)}</td>
                <td>{reasonLabel(r.reason)}</td>
                <td>
                  <Status value={r.status} />{" "}
                  {r.status === "pending" && (
                    <button className="link" disabled={busy} onClick={() => retry(r)}>
                      Retry
                    </button>
                  )}
                </td>
                <td className="num">{formatMoney(r.amount_minor, order.currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function OrderDetail() {
  const { id } = useParams();
  useTitle(`Order ${shortId(id)}`);
  const order = useLoad(() => api.admin.order(id), [id]);
  const [refunding, setRefunding] = useState(false);

  return (
    <>
      <Link className="quiet-link" to="/admin/orders">
        ← Orders
      </Link>
      <Loaded state={order}>
        {(o) => (
          <>
            <PageHead title={`Order ${shortId(o.id)}`}>
              <OrderStatus order={o} />
              {o.status === "paid" && (
                <button className="btn" onClick={() => setRefunding(true)}>
                  Refund
                </button>
              )}
            </PageHead>
            <section className="card">
              <dl className="lines">
                <div><dt>Product</dt><dd>{o.product_name ?? "Removed product"}{o.quantity > 1 && ` × ${o.quantity}`}</dd></div>
                <div><dt>Merchant</dt><dd>{o.merchant_name}</dd></div>
                <div><dt>Customer</dt><dd>{o.customer_email ?? "Not given"}</dd></div>
                <div><dt>Created</dt><dd>{formatDateTime(o.created_at)}</dd></div>
                <div><dt>Order ID</dt><dd><code>{o.id}</code></dd></div>
                <div><dt>Stripe payment</dt><dd><code>{o.stripe_payment_intent_id ?? "None"}</code></dd></div>
                <div><dt>Refunded</dt><dd>{formatMoney(o.refunded_amount_minor, o.currency)}</dd></div>
                <div className="total"><dt>Total</dt><dd>{formatMoney(o.amount_minor, o.currency)}</dd></div>
              </dl>
            </section>
            {o.refunds.length > 0 && <RefundHistory order={o} onChanged={order.reload} />}
            {refunding && (
              <RefundModal order={o} onClose={() => setRefunding(false)} onChanged={order.reload} />
            )}
          </>
        )}
      </Loaded>
    </>
  );
}
