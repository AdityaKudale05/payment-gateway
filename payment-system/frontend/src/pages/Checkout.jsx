import React, { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { loadStripe } from "@stripe/stripe-js";
import { Elements, PaymentElement, useElements, useStripe } from "@stripe/react-stripe-js";
import { api } from "../api.js";
import Cover from "../components/Cover.jsx";
import { EmptyState, Field, Loaded, Notice } from "../components/ui.jsx";
import { useLoad, useTitle } from "../hooks.js";
import { formatMoney } from "../money.js";

const MAX_QUANTITY = 1000; // same limit as the API

const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// Rendered inside <Elements>. Card data goes from Stripe's iframe to Stripe.
function StripeForm({ label, receiptPath }) {
  const stripe = useStripe();
  const elements = useElements();
  const navigate = useNavigate();
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function pay(e) {
    e.preventDefault();
    if (!stripe || !elements) return;
    setBusy(true);
    setError(null);
    // Methods that need a redirect come back to return_url; cards stay here.
    const { error: failure } = await stripe.confirmPayment({
      elements,
      confirmParams: { return_url: window.location.origin + receiptPath },
      redirect: "if_required",
    });
    if (failure) {
      setError(failure.message || "The payment didn't go through. Try another card.");
      setBusy(false);
      return;
    }
    // The receipt page waits for the webhook, which has the final say.
    navigate(`${receiptPath}?confirmed=1`, { replace: true });
  }

  return (
    <form onSubmit={pay} className="stack">
      <PaymentElement />
      <Notice>{error}</Notice>
      <button className="btn primary wide" disabled={!stripe || busy}>
        {busy ? "Processing…" : label}
      </button>
    </form>
  );
}

// Demo mode has no Stripe to talk to. There are deliberately no card inputs,
// so nobody can type a real number into a simulation.
function DemoForm({ label, kind, id, receiptPath }) {
  const navigate = useNavigate();
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function pay(outcome) {
    setBusy(true);
    setError(null);
    try {
      await api.demoPay(kind, id, outcome);
      if (outcome === "succeeded") {
        navigate(`${receiptPath}?confirmed=1`, { replace: true });
        return;
      }
      setError("Your card was declined. You haven't been charged, so you can try again.");
    } catch (e) {
      setError(e.message);
    }
    setBusy(false);
  }

  return (
    <div className="stack">
      <div className="demo-card">
        <span>Simulated card</span>
        <strong>4242 4242 4242 4242</strong>
      </div>
      <Notice>{error}</Notice>
      <button className="btn primary wide" disabled={busy} onClick={() => pay("succeeded")}>
        {busy ? "Processing…" : label}
      </button>
      <button className="btn wide" disabled={busy} onClick={() => pay("declined")}>
        Simulate a declined card
      </button>
    </div>
  );
}

function Payment({ session, demo, label }) {
  const { kind, id, clientSecret, publishableKey, stripeAccount } = session;
  const receiptPath = `/${kind}s/${id}`;
  const stripePromise = useMemo(
    () =>
      demo
        ? null
        : loadStripe(publishableKey, stripeAccount ? { stripeAccount } : undefined),
    [demo, publishableKey, stripeAccount]
  );
  if (demo) return <DemoForm label={label} kind={kind} id={id} receiptPath={receiptPath} />;

  const appearance = {
    theme: matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "stripe",
    variables: {
      colorPrimary: cssVar("--accent"),
      colorBackground: cssVar("--surface"),
      colorText: cssVar("--ink"),
      borderRadius: "8px",
    },
  };
  return (
    <Elements stripe={stripePromise} options={{ clientSecret, appearance }}>
      <StripeForm label={label} receiptPath={receiptPath} />
    </Elements>
  );
}

function CheckoutFor({ product, demo }) {
  const recurring = product.billing_interval;
  const [quantity, setQuantity] = useState(1);
  const [email, setEmail] = useState("");
  const [session, setSession] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const total = formatMoney(product.amount_minor * quantity, product.currency);

  async function start(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (recurring) {
        const s = await api.createSubscription({
          merchant_id: product.merchant_id,
          customer_email: email,
          stripe_price_id: product.stripe_price_id,
        });
        if (!s.client_secret) throw new Error("This plan can't be paid for online right now.");
        setSession({
          kind: "subscription",
          id: s.subscription_id,
          clientSecret: s.client_secret,
          publishableKey: s.publishable_key,
          // Subscriptions live on the merchant's own Stripe account.
          stripeAccount: s.stripe_account_id,
        });
      } else {
        const c = await api.createCheckout({
          product_id: product.id,
          quantity,
          customer_email: email || null,
        });
        setSession({
          kind: "order",
          id: c.order_id,
          clientSecret: c.client_secret,
          publishableKey: c.publishable_key,
        });
      }
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  }

  return (
    <div className="checkout">
      <section className="summary">
        <Link className="quiet-link" to="/">
          ← All products
        </Link>
        <Cover id={product.id} />
        <h1>{product.name}</h1>
        <p className="product-by">Sold by {product.merchant_name}</p>
        {product.description && <p>{product.description}</p>}
        <dl className="lines">
          <div>
            <dt>{recurring ? `Billed every ${recurring}` : "Price"}</dt>
            <dd>{formatMoney(product.amount_minor, product.currency)}</dd>
          </div>
          {!recurring && (
            <div>
              <dt>Quantity</dt>
              <dd>{quantity}</dd>
            </div>
          )}
          <div className="total">
            <dt>Due today</dt>
            <dd>{total}</dd>
          </div>
        </dl>
      </section>

      <section className="card pay-card">
        {session ? (
          <>
            <h2>Payment</h2>
            <p className="muted">
              {email ? `Receipt to ${email}. ` : ""}
              <button className="link" onClick={() => setSession(null)}>
                Change details
              </button>
            </p>
            <Payment
              session={session}
              demo={demo}
              label={recurring ? `Subscribe for ${total}` : `Pay ${total}`}
            />
          </>
        ) : (
          <form onSubmit={start} className="stack">
            <h2>Your details</h2>
            <Field
              label={recurring ? "Email" : "Email (optional)"}
              hint={recurring ? "Your subscription is linked to this address." : "For your receipt."}
            >
              <input
                type="email"
                autoComplete="email"
                required={Boolean(recurring)}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </Field>
            {!recurring && (
              <div className="field">
                <span className="field-label" id="qty">
                  Quantity
                </span>
                <div className="stepper" role="group" aria-labelledby="qty">
                  <button
                    type="button"
                    aria-label="One fewer"
                    disabled={quantity <= 1}
                    onClick={() => setQuantity((q) => q - 1)}
                  >
                    −
                  </button>
                  <output aria-live="polite">{quantity}</output>
                  <button
                    type="button"
                    aria-label="One more"
                    disabled={quantity >= MAX_QUANTITY}
                    onClick={() => setQuantity((q) => q + 1)}
                  >
                    +
                  </button>
                </div>
              </div>
            )}
            <Notice>{error}</Notice>
            <button className="btn primary wide" disabled={busy}>
              {busy ? "One moment…" : "Continue to payment"}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}

export default function Checkout({ demo }) {
  useTitle("Checkout");
  const { productId } = useParams();
  const product = useLoad(() => api.getProduct(productId), [productId]);

  if (product.error && [404, 422].includes(product.status)) {
    return (
      <EmptyState title="This product isn't available">
        <Link className="btn" to="/">
          Browse products
        </Link>
      </EmptyState>
    );
  }
  return (
    <Loaded state={product}>
      {(p) => <CheckoutFor key={p.id} product={p} demo={demo} />}
    </Loaded>
  );
}
