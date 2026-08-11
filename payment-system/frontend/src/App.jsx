import React, { useEffect, useMemo, useState } from "react";
import { loadStripe } from "@stripe/stripe-js";
import {
  Elements,
  PaymentElement,
  useElements,
  useStripe,
} from "@stripe/react-stripe-js";
import { api, formatMoney } from "./api.js";

const box = {
  maxWidth: 520,
  margin: "40px auto",
  fontFamily: "system-ui, sans-serif",
  color: "#1a1a2e",
};
const btn = {
  padding: "10px 16px",
  borderRadius: 8,
  border: "none",
  background: "#635bff",
  color: "white",
  fontWeight: 600,
  cursor: "pointer",
};

// The actual card form. Rendered inside <Elements> once we have a clientSecret.
function CheckoutForm({ orderId, onPaid }) {
  const stripe = useStripe();
  const elements = useElements();
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!stripe || !elements) return;
    setBusy(true);
    setError(null);

    // Confirm the payment. redirect:"if_required" keeps us on-page for cards
    // that don't need a redirect (most test cards).
    const { error: confirmError } = await stripe.confirmPayment({
      elements,
      redirect: "if_required",
    });

    if (confirmError) {
      setError(confirmError.message || "Payment failed");
      setBusy(false);
      return;
    }

    // Payment confirmed on Stripe's side. The authoritative status comes from
    // our webhook updating the order; poll our own API for it.
    for (let i = 0; i < 10; i++) {
      const order = await api.getOrder(orderId);
      if (order.status === "paid") {
        onPaid(order);
        return;
      }
      if (order.status === "failed") {
        setError("Payment failed.");
        break;
      }
      await new Promise((r) => setTimeout(r, 1000));
    }
    setBusy(false);
  }

  return (
    <form onSubmit={handleSubmit}>
      <PaymentElement />
      {error && <p style={{ color: "#e5424d" }}>{error}</p>}
      <button style={{ ...btn, marginTop: 16 }} disabled={!stripe || busy}>
        {busy ? "Processing…" : "Pay now"}
      </button>
    </form>
  );
}

export default function App() {
  const [products, setProducts] = useState([]);
  const [checkout, setCheckout] = useState(null); // {client_secret, publishable_key, ...}
  const [paidOrder, setPaidOrder] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.listProducts().then(setProducts).catch((e) => setError(e.message));
  }, []);

  // loadStripe must be called with the publishable key returned by /checkout.
  const stripePromise = useMemo(
    () => (checkout ? loadStripe(checkout.publishable_key) : null),
    [checkout]
  );

  async function startCheckout(productId) {
    setError(null);
    try {
      setCheckout(await api.createCheckout(productId, 1));
    } catch (e) {
      setError(e.message);
    }
  }

  if (paidOrder) {
    return (
      <div style={box}>
        <h1>✅ Payment complete</h1>
        <p>
          Order <code>{paidOrder.id}</code> is now{" "}
          <strong>{paidOrder.status}</strong>.
        </p>
        <p>{formatMoney(paidOrder.amount_minor, paidOrder.currency)}</p>
        <button style={btn} onClick={() => { setPaidOrder(null); setCheckout(null); }}>
          Buy something else
        </button>
      </div>
    );
  }

  if (checkout && stripePromise) {
    return (
      <div style={box}>
        <h1>Checkout</h1>
        <p>
          Paying {formatMoney(checkout.amount_minor, checkout.currency)} to
          merchant account <code>{checkout.stripe_account_id}</code>
        </p>
        <Elements stripe={stripePromise} options={{ clientSecret: checkout.client_secret }}>
          <CheckoutForm orderId={checkout.order_id} onPaid={setPaidOrder} />
        </Elements>
      </div>
    );
  }

  return (
    <div style={box}>
      <h1>Products</h1>
      {error && <p style={{ color: "#e5424d" }}>{error}</p>}
      {products.length === 0 && <p>No products yet. Create one via the API.</p>}
      <ul style={{ listStyle: "none", padding: 0 }}>
        {products.map((p) => (
          <li
            key={p.id}
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              padding: "12px 0",
              borderBottom: "1px solid #eee",
            }}
          >
            <span>
              <strong>{p.name}</strong>
              <br />
              <small>{formatMoney(p.amount_minor, p.currency)}</small>
            </span>
            <button style={btn} onClick={() => startCheckout(p.id)}>
              Buy
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
