import React, { useState } from "react";
import { api } from "../../api.js";
import { EmptyState, Field, Loaded, Modal, Notice, PageHead } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";

function MerchantModal({ onClose, onSaved }) {
  const [form, setForm] = useState({ name: "", stripe_account_id: "", default_currency: "INR" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.admin.createMerchant({
        ...form,
        name: form.name.trim(),
        stripe_account_id: form.stripe_account_id.trim(),
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title="Add merchant" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Field label="Name" hint="Customers see this on products and receipts.">
          <input autoFocus required maxLength={200} value={form.name} onChange={set("name")} />
        </Field>
        <Field label="Stripe account ID" hint="The connected account that receives the money.">
          <input
            required
            placeholder="acct_…"
            pattern="\s*acct_\w+\s*"
            title="Starts with acct_"
            value={form.stripe_account_id}
            onChange={set("stripe_account_id")}
          />
        </Field>
        <Field label="Default currency">
          <input
            required
            pattern="[A-Za-z]{3}"
            maxLength={3}
            title="A three-letter code such as INR"
            value={form.default_currency}
            onChange={(e) => setForm((f) => ({ ...f, default_currency: e.target.value.toUpperCase() }))}
          />
        </Field>
        <Notice>{error}</Notice>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose}>
            Cancel
          </button>
          <button className="btn primary" disabled={busy}>
            {busy ? "Adding…" : "Add merchant"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function Merchants() {
  useTitle("Merchants");
  const merchants = useLoad(api.admin.merchants, []);
  const [adding, setAdding] = useState(false);

  return (
    <>
      <PageHead title="Merchants">
        <button className="btn primary" onClick={() => setAdding(true)}>
          Add merchant
        </button>
      </PageHead>
      <section className="card flush">
        <Loaded state={merchants}>
          {(items) =>
            items.length === 0 ? (
              <EmptyState title="No merchants yet">
                <p>Add the first one to start selling its products.</p>
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Stripe account</th>
                      <th>Currency</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((m) => (
                      <tr key={m.id}>
                        <td>{m.name}</td>
                        <td>
                          <code>{m.stripe_account_id}</code>
                        </td>
                        <td>{m.default_currency.toUpperCase()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        </Loaded>
      </section>
      {adding && <MerchantModal onClose={() => setAdding(false)} onSaved={merchants.reload} />}
    </>
  );
}
