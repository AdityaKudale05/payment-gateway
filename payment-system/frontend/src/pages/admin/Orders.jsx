import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../api.js";
import OrdersTable from "../../components/OrdersTable.jsx";
import { EmptyState, Loaded, PageHead } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";

const PAGE = 20;
const STATUSES = ["paid", "pending", "failed", "refunded"];

export default function Orders() {
  useTitle("Orders");
  // Filters live in the URL, so Back from an order returns to the same list.
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const merchant = params.get("merchant") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [text, setText] = useState(q);

  function update(changes) {
    const next = new URLSearchParams(params);
    if (!("page" in changes)) next.delete("page"); // a new filter starts at page 1
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  useEffect(() => {
    if (text === q) return undefined;
    const timer = setTimeout(() => update({ q: text }), 300);
    return () => clearTimeout(timer);
  });

  const merchants = useLoad(api.admin.merchants, []);
  const orders = useLoad(
    () =>
      api.admin.orders({
        q,
        status,
        merchant_id: merchant,
        limit: PAGE,
        offset: (page - 1) * PAGE,
      }),
    [q, status, merchant, page]
  );

  return (
    <>
      <PageHead title="Orders" />
      <div className="filters">
        <input
          type="search"
          className="grow"
          placeholder="Search by email, product or order ID"
          aria-label="Search orders"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <select aria-label="Status" value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s[0].toUpperCase() + s.slice(1)}
            </option>
          ))}
        </select>
        <select
          aria-label="Merchant"
          value={merchant}
          onChange={(e) => update({ merchant: e.target.value })}
        >
          <option value="">All merchants</option>
          {merchants.data?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
      </div>
      <section className="card flush">
        <Loaded state={orders}>
          {({ items, total }) =>
            items.length === 0 ? (
              <EmptyState title={q || status || merchant ? "No matching orders" : "No orders yet"} />
            ) : (
              <>
                <OrdersTable orders={items} />
                <div className="pager">
                  <span className="muted">
                    {(page - 1) * PAGE + 1} to {(page - 1) * PAGE + items.length} of {total}
                  </span>
                  <button className="btn" disabled={page === 1} onClick={() => update({ page: page - 1 })}>
                    Previous
                  </button>
                  <button
                    className="btn"
                    disabled={page * PAGE >= total}
                    onClick={() => update({ page: page + 1 })}
                  >
                    Next
                  </button>
                </div>
              </>
            )
          }
        </Loaded>
      </section>
    </>
  );
}
