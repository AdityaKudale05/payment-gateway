import React, { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { EmptyState, Loading, Notice, OrderStatus, Status } from "../components/ui.jsx";
import { useTitle } from "../hooks.js";
import { formatDate, formatDateTime, formatMoney, shortId } from "../money.js";

const POLL_MS = 1500;
const MAX_POLLS = 24; // a little over half a minute

const isSettled = {
  order: (o) => o.status === "paid" || o.status === "refunded",
  subscription: (s) => s.status !== "incomplete",
};
const load = { order: api.getOrder, subscription: api.getSubscription };

// Stripe adds redirect_status when a payment method sent the customer away.
function wasConfirmed(params) {
  return (
    params.get("confirmed") === "1" ||
    ["succeeded", "pending", "processing"].includes(params.get("redirect_status"))
  );
}

function headline(kind, record, confirmed, timedOut) {
  if (kind === "subscription") {
    if (record.status === "active" || record.status === "trialing") {
      return ["good", "You're subscribed", "Your plan is active."];
    }
    if (record.status === "canceled") return ["mute", "Subscription canceled", "You won't be billed again."];
  } else {
    if (record.status === "refunded") return ["mute", "Order refunded", "The full amount is on its way back to you."];
    if (record.status === "paid") return ["good", "Payment complete", "Thanks for your order."];
  }
  // Stripe accepted the payment. A "failed" here is an earlier declined attempt
  // that the webhook hasn't replaced yet, so never invite a second payment.
  if (confirmed) {
    return timedOut
      ? ["wait", "Your payment is processing", "This is taking longer than usual. You don't need to pay again; check back on this page."]
      : ["wait", "Confirming your payment", "This usually takes a few seconds."];
  }
  if (record.status === "failed") return ["bad", "Payment didn't go through", "You haven't been charged."];
  if (record.status === "past_due" || record.status === "unpaid") {
    return ["bad", "Payment overdue", "The latest payment for this plan failed."];
  }
  return ["wait", "Awaiting payment", "This hasn't been paid for yet."];
}

export default function Receipt({ kind }) {
  const { id } = useParams();
  const [params] = useSearchParams();
  const confirmed = wasConfirmed(params);
  const [record, setRecord] = useState(null);
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState(null);
  const [timedOut, setTimedOut] = useState(false);
  useTitle(kind === "order" ? "Order" : "Subscription");

  useEffect(() => {
    let timer;
    let stopped = false;
    let polls = 0;
    async function poll() {
      try {
        const latest = await load[kind](id);
        if (stopped) return;
        setRecord(latest);
        setError(null);
        if (!confirmed || isSettled[kind](latest)) return;
      } catch (e) {
        if (stopped) return;
        setError(e);
        if (e.status) return; // the server answered; asking again won't help
      }
      polls += 1;
      if (polls >= MAX_POLLS) setTimedOut(true);
      else timer = setTimeout(poll, POLL_MS);
    }
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [kind, id, confirmed]);

  const priceId = record?.stripe_price_id;
  useEffect(() => {
    if (!priceId) return;
    api
      .listProducts()
      .then((all) => setPlan(all.find((p) => p.stripe_price_id === priceId) ?? null))
      .catch(() => {}); // only the plan's name would be missing
  }, [priceId]);

  if (error && !record) {
    return error.status === 404 || error.status === 422 ? (
      <EmptyState title={`We can't find that ${kind}`}>
        <Link className="btn" to="/">
          Browse products
        </Link>
      </EmptyState>
    ) : (
      <Notice>{error.message}</Notice>
    );
  }
  if (!record) return <Loading />;

  const [tone, title, text] = headline(kind, record, confirmed, timedOut);
  const waiting = tone === "wait" && confirmed && !timedOut;
  const canRetry = kind === "order" && !confirmed && record.product_id &&
    ["failed", "pending"].includes(record.status);

  return (
    <article className="card receipt">
      <header className={`receipt-head ${tone}`}>
        {waiting ? <span className="spinner big" aria-hidden="true" /> : <span className="seal" aria-hidden="true" />}
        <div role="status">
          <h1>{title}</h1>
          <p>{text}</p>
        </div>
      </header>
      <dl className="lines">
        {kind === "order" ? (
          <>
            <div><dt>Item</dt><dd>{record.product_name ?? "Removed product"}{record.quantity > 1 && ` × ${record.quantity}`}</dd></div>
            <div><dt>Sold by</dt><dd>{record.merchant_name}</dd></div>
            <div><dt>Date</dt><dd>{formatDateTime(record.created_at)}</dd></div>
            <div><dt>Status</dt><dd>{confirmed && !isSettled.order(record) ? <Status value="processing" /> : <OrderStatus order={record} />}</dd></div>
            {record.refunded_amount_minor > 0 && (
              <div><dt>Refunded</dt><dd>{formatMoney(record.refunded_amount_minor, record.currency)}</dd></div>
            )}
            <div><dt>Reference</dt><dd><code title={record.id}>{shortId(record.id)}</code></dd></div>
            <div className="total"><dt>Total</dt><dd>{formatMoney(record.amount_minor, record.currency)}</dd></div>
          </>
        ) : (
          <>
            {plan && <div><dt>Plan</dt><dd>{plan.name}</dd></div>}
            {plan && <div><dt>Sold by</dt><dd>{plan.merchant_name}</dd></div>}
            <div><dt>Status</dt><dd><Status value={record.status} /></dd></div>
            {record.current_period_end && record.status === "active" && (
              <div><dt>Renews on</dt><dd>{formatDate(record.current_period_end)}</dd></div>
            )}
            <div><dt>Reference</dt><dd><code title={record.id}>{shortId(record.id)}</code></dd></div>
            {plan && (
              <div className="total"><dt>Every {plan.billing_interval}</dt><dd>{formatMoney(plan.amount_minor, plan.currency)}</dd></div>
            )}
          </>
        )}
      </dl>
      <footer className="receipt-actions">
        {canRetry && (
          <Link className="btn primary" to={`/checkout/${record.product_id}`}>
            Try again
          </Link>
        )}
        {tone === "good" && (
          <button className="btn" onClick={() => window.print()}>
            Print receipt
          </button>
        )}
        <Link className="btn" to="/">
          Browse products
        </Link>
      </footer>
    </article>
  );
}
