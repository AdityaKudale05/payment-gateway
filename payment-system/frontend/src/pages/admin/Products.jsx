import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api.js";
import { EmptyState, Field, Loaded, Modal, Notice, PageHead, Status } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";
import { formatMoney, parseMoney, toMajorText } from "../../money.js";

function ProductModal({ product, merchants, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    merchant_id: product?.merchant_id ?? merchants[0].id,
    name: product?.name ?? "",
    description: product?.description ?? "",
    currency: product?.currency ?? merchants[0].default_currency,
    price: product ? toMajorText(product.amount_minor, product.currency) : "",
    billing_interval: product?.billing_interval ?? "",
  }));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => {
    setError(null);
    setForm((f) => ({ ...f, [field]: e.target.value }));
  };
  const fixedPrice = Boolean(product?.billing_interval);

  async function submit(e) {
    e.preventDefault();
    const amount_minor = parseMoney(form.price, form.currency);
    if (amount_minor === null) {
      setError(`Enter a price above zero, like ${toMajorText(1999, form.currency)}.`);
      return;
    }
    setBusy(true);
    setError(null);
    const details = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      amount_minor,
    };
    try {
      if (product) await api.admin.updateProduct(product.id, details);
      else {
        await api.admin.createProduct({
          ...details,
          merchant_id: form.merchant_id,
          currency: form.currency,
          billing_interval: form.billing_interval || null,
        });
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title={product ? "Edit product" : "Add product"} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Field label="Name">
          <input autoFocus required maxLength={200} value={form.name} onChange={set("name")} />
        </Field>
        <Field label="Description (optional)">
          <textarea rows={3} maxLength={2000} value={form.description} onChange={set("description")} />
        </Field>
        {!product && (
          <>
            <Field label="Merchant">
              <select
                value={form.merchant_id}
                onChange={(e) => {
                  const merchant = merchants.find((m) => m.id === e.target.value);
                  setForm((f) => ({
                    ...f,
                    merchant_id: merchant.id,
                    currency: merchant.default_currency,
                  }));
                }}
              >
                {merchants.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Sold as">
              <select value={form.billing_interval} onChange={set("billing_interval")}>
                <option value="">One-time purchase</option>
                <option value="month">Monthly subscription</option>
                <option value="year">Yearly subscription</option>
              </select>
            </Field>
          </>
        )}
        <div className="field-row">
          <Field
            label="Price"
            hint={fixedPrice ? "Fixed. Archive this plan and add a new one to change it." : undefined}
          >
            <input
              inputMode="decimal"
              required
              disabled={fixedPrice}
              value={form.price}
              onChange={set("price")}
            />
          </Field>
          <Field label="Currency">
            <input
              required
              disabled={Boolean(product)}
              pattern="[A-Za-z]{3}"
              maxLength={3}
              title="A three-letter code such as INR"
              value={form.currency.toUpperCase()}
              onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value.toLowerCase() }))}
            />
          </Field>
        </div>
        <Notice>{error}</Notice>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn primary" disabled={busy}>
            {busy ? "Saving…" : product ? "Save changes" : "Add product"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function Products() {
  useTitle("Products");
  const products = useLoad(api.admin.products, []);
  const merchants = useLoad(api.admin.merchants, []);
  const [editing, setEditing] = useState(null); // null, "new" or a product
  const [error, setError] = useState(null);

  async function setActive(product, active) {
    setError(null);
    try {
      await api.admin.updateProduct(product.id, { active });
      products.reload();
    } catch (e) {
      setError(e.message);
    }
  }

  const hasMerchants = merchants.data?.length > 0;
  return (
    <>
      <PageHead title="Products">
        <button className="btn primary" disabled={!hasMerchants} onClick={() => setEditing("new")}>
          Add product
        </button>
      </PageHead>
      <Notice>{error ?? merchants.error}</Notice>
      <section className="card flush">
        <Loaded state={products}>
          {(items) =>
            items.length === 0 ? (
              <EmptyState title="No products yet">
                {merchants.data && !hasMerchants && (
                  <>
                    <p>A product belongs to a merchant, so add a merchant first.</p>
                    <Link className="btn" to="/admin/merchants">
                      Go to merchants
                    </Link>
                  </>
                )}
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Merchant</th>
                      <th>Sold as</th>
                      <th>Status</th>
                      <th className="num">Price</th>
                      <th aria-label="Actions" />
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((p) => (
                      <tr key={p.id}>
                        <td>{p.name}</td>
                        <td className="muted">{p.merchant_name}</td>
                        <td className="muted">
                          {{ month: "Monthly plan", year: "Yearly plan" }[p.billing_interval] ?? "One-time"}
                        </td>
                        <td>
                          <Status value={p.active ? "active" : "archived"} />
                        </td>
                        <td className="num">{formatMoney(p.amount_minor, p.currency)}</td>
                        <td className="row-actions">
                          <button className="link" onClick={() => setEditing(p)}>
                            Edit
                          </button>
                          <button className="link" onClick={() => setActive(p, !p.active)}>
                            {p.active ? "Archive" : "Restore"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        </Loaded>
      </section>
      {editing && (
        <ProductModal
          product={editing === "new" ? null : editing}
          merchants={merchants.data ?? []}
          onClose={() => setEditing(null)}
          onSaved={products.reload}
        />
      )}
    </>
  );
}
