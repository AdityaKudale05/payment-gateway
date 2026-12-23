import React, { useState } from "react";
import { api } from "../../api.js";
import { EmptyState, Loaded, Modal, Notice, PageHead, Status } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";
import { formatDate, formatMoney } from "../../money.js";

const ENDED = ["canceled", "incomplete_expired"];

function CancelModal({ subscription, onClose, onDone }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function cancel() {
    setBusy(true);
    setError(null);
    try {
      await api.admin.cancelSubscription(subscription.id);
      onDone();
      onClose();
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <Modal title="Cancel subscription" onClose={onClose}>
      <div className="stack">
        <p>
          {subscription.customer_email} loses {subscription.product_name ?? "this plan"} right away
          and won't be billed again. Past payments aren't refunded.
        </p>
        <Notice>{error}</Notice>
        <div className="modal-actions">
          <button className="btn" onClick={onClose}>
            Keep subscription
          </button>
          <button className="btn danger" disabled={busy} onClick={cancel}>
            {busy ? "Canceling…" : "Cancel subscription"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

export default function Subscriptions() {
  useTitle("Subscriptions");
  const subscriptions = useLoad(api.admin.subscriptions, []);
  const [canceling, setCanceling] = useState(null);

  return (
    <>
      <PageHead title="Subscriptions" />
      <section className="card flush">
        <Loaded state={subscriptions}>
          {(items) =>
            items.length === 0 ? (
              <EmptyState title="No subscriptions yet">
                <p>Add a product sold monthly or yearly to start taking them.</p>
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Customer</th>
                      <th>Plan</th>
                      <th>Merchant</th>
                      <th>Status</th>
                      <th>Paid until</th>
                      <th className="num">Price</th>
                      <th aria-label="Actions" />
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((s) => (
                      <tr key={s.id}>
                        <td>{s.customer_email}</td>
                        <td>{s.product_name ?? <code>{s.stripe_price_id}</code>}</td>
                        <td className="muted">{s.merchant_name}</td>
                        <td>
                          <Status value={s.status} />
                        </td>
                        <td className="muted nowrap">
                          {s.current_period_end && !ENDED.includes(s.status)
                            ? formatDate(s.current_period_end)
                            : ""}
                        </td>
                        <td className="num nowrap">
                          {s.amount_minor != null &&
                            `${formatMoney(s.amount_minor, s.currency)} / ${s.billing_interval}`}
                        </td>
                        <td className="row-actions">
                          {!ENDED.includes(s.status) && (
                            <button className="link" onClick={() => setCanceling(s)}>
                              Cancel
                            </button>
                          )}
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
      {canceling && (
        <CancelModal
          subscription={canceling}
          onClose={() => setCanceling(null)}
          onDone={subscriptions.reload}
        />
      )}
    </>
  );
}
