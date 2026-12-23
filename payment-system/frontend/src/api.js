// Tiny fetch wrapper around the payments backend.
const BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

// The admin key lives in sessionStorage: it is gone when the tab closes.
const KEY = "admin-key";
export const adminKey = {
  get: () => sessionStorage.getItem(KEY),
  set: (value) => sessionStorage.setItem(KEY, value),
  clear: () => sessionStorage.removeItem(KEY),
};

export class ApiError extends Error {
  // status 0 means no answer arrived, so the request may or may not have run.
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function describe(body, status) {
  if (body.error) return body.error;
  // FastAPI validation errors: [{loc: ["body", "name"], msg: "..."}]
  if (Array.isArray(body.detail)) {
    return body.detail
      .map((d) => `${d.loc?.[d.loc.length - 1] ?? "request"}: ${d.msg}`)
      .join("; ");
  }
  return body.detail || `Request failed (${status})`;
}

async function request(path, { method = "GET", body, admin = false } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (admin) headers.Authorization = `Bearer ${adminKey.get() ?? ""}`;
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError(`Can't reach the payments API at ${BASE}. Check that it is running.`, 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && admin) {
      adminKey.clear();
      window.dispatchEvent(new Event("admin-signed-out"));
    }
    throw new ApiError(describe(data, res.status), res.status);
  }
  return data;
}

const query = (params) => {
  const set = Object.entries(params).filter(([, v]) => v !== "" && v != null);
  return set.length ? `?${new URLSearchParams(set)}` : "";
};
const admin = (path, method, body) => request(path, { method, body, admin: true });

export const api = {
  config: () => request("/config"),
  listProducts: () => request("/products"),
  getProduct: (id) => request(`/products/${id}`),
  createCheckout: (body) => request("/checkout", { method: "POST", body }),
  createSubscription: (body) => request("/subscriptions", { method: "POST", body }),
  getOrder: (id) => request(`/orders/${id}`),
  getSubscription: (id) => request(`/subscriptions/${id}`),
  demoPay: (kind, id, outcome) =>
    request(`/demo/${kind}s/${id}/pay`, { method: "POST", body: { outcome } }),

  admin: {
    signIn: () => admin("/admin/session"),
    stats: (params) => admin(`/admin/stats${query(params)}`),
    orders: (params) => admin(`/admin/orders${query(params)}`),
    order: (id) => admin(`/admin/orders/${id}`),
    refund: (body) => admin("/refunds", "POST", body),
    products: () => admin("/admin/products"),
    createProduct: (body) => admin("/products", "POST", body),
    updateProduct: (id, body) => admin(`/products/${id}`, "PATCH", body),
    merchants: () => admin("/admin/merchants"),
    createMerchant: (body) => admin("/merchants", "POST", body),
    subscriptions: () => admin("/admin/subscriptions"),
    cancelSubscription: (id) => admin(`/subscriptions/${id}/cancel`, "POST"),
  },
};
