// Tiny fetch wrapper around the payments backend.
const BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(body.error || body.detail || `Request failed (${res.status})`);
  }
  return body;
}

export const api = {
  listProducts: (merchantId) =>
    request(`/products${merchantId ? `?merchant_id=${merchantId}` : ""}`),
  createCheckout: (productId, quantity = 1) =>
    request("/checkout", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, quantity }),
    }),
  getOrder: (orderId) => request(`/orders/${orderId}`),
};

// Format integer minor units for display. Zero-decimal currencies show no cents.
const ZERO_DECIMAL = new Set(["jpy", "krw", "vnd", "clp", "xof", "xaf"]);
export function formatMoney(amountMinor, currency) {
  const c = (currency || "").toLowerCase();
  if (ZERO_DECIMAL.has(c)) return `${amountMinor} ${c.toUpperCase()}`;
  return `${(amountMinor / 100).toFixed(2)} ${c.toUpperCase()}`;
}
