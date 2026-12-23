import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api.js";
import OrdersTable from "../../components/OrdersTable.jsx";
import RevenueChart from "../../components/RevenueChart.jsx";
import { EmptyState, Loaded, PageHead } from "../../components/ui.jsx";
import { useLoad, useTitle } from "../../hooks.js";
import { formatMoney } from "../../money.js";

const RANGES = [7, 30, 90];

function Delta({ now, before, days }) {
  if (!before) return <p className="tile-note">No sales in the previous {days} days</p>;
  const change = Math.round(((now - before) / before) * 100);
  const tone = change > 0 ? "up" : change < 0 ? "down" : "";
  return (
    <p className="tile-note">
      <span className={tone}>
        {change > 0 ? "▲ " : change < 0 ? "▼ " : ""}
        {Math.abs(change)}%
      </span>{" "}
      vs previous {days} days
    </p>
  );
}

function Tile({ label, value, children }) {
  return (
    <div className="card tile">
      <p className="tile-label">{label}</p>
      <p className="tile-value">{value}</p>
      {children}
    </div>
  );
}

function SalesCard({ stats }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <section className="card">
      <div className="card-head">
        <h2>
          Gross sales per day <small className="muted">UTC</small>
        </h2>
        <button className="link" onClick={() => setAsTable((v) => !v)}>
          {asTable ? "Show as chart" : "Show as table"}
        </button>
      </div>
      {asTable ? (
        <div className="table-wrap short">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th className="num">Orders</th>
                <th className="num">Gross sales</th>
              </tr>
            </thead>
            <tbody>
              {[...stats.series].reverse().map((d) => (
                <tr key={d.date}>
                  <td>{d.date}</td>
                  <td className="num">{d.orders}</td>
                  <td className="num">{formatMoney(d.gross_minor, stats.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <RevenueChart series={stats.series} currency={stats.currency} />
      )}
    </section>
  );
}

function TopProducts({ stats }) {
  const max = Math.max(1, ...stats.top_products.map((p) => p.gross_minor));
  return (
    <section className="card">
      <div className="card-head">
        <h2>Top products</h2>
      </div>
      {stats.top_products.length === 0 && <p className="muted">No sales in this period.</p>}
      <ol className="ranks">
        {stats.top_products.map((p) => (
          <li key={p.name}>
            <span>{p.name}</span>
            <span className="num">{formatMoney(p.gross_minor, stats.currency)}</span>
            <span className="rank-bar" style={{ width: `${(p.gross_minor / max) * 100}%` }} />
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function Dashboard() {
  useTitle("Overview");
  const [days, setDays] = useState(30);
  const [currency, setCurrency] = useState("");
  const stats = useLoad(() => api.admin.stats({ days, currency }), [days, currency]);
  const recent = useLoad(() => api.admin.orders({ limit: 6 }), []);

  return (
    <>
      <PageHead title="Overview" />
      <Loaded state={stats}>
        {(s) => {
          const attempts = s.sales + s.orders_by_status.failed;
          return (
            <>
              <div className="filters">
                <div className="segmented" role="group" aria-label="Period">
                  {RANGES.map((d) => (
                    <button key={d} aria-pressed={days === d} onClick={() => setDays(d)}>
                      {d} days
                    </button>
                  ))}
                </div>
                {s.currencies.length > 1 && (
                  <select
                    aria-label="Currency"
                    value={s.currency}
                    onChange={(e) => setCurrency(e.target.value)}
                  >
                    {s.currencies.map((c) => (
                      <option key={c} value={c}>
                        {c.toUpperCase()}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              <div className="tiles">
                <Tile label="Gross sales" value={formatMoney(s.gross_minor, s.currency)}>
                  <Delta now={s.gross_minor} before={s.previous_gross_minor} days={s.days} />
                </Tile>
                <Tile label="Net of refunds" value={formatMoney(s.net_minor, s.currency)}>
                  <p className="tile-note">{formatMoney(s.refunded_minor, s.currency)} refunded</p>
                </Tile>
                <Tile
                  label="Payment success"
                  value={attempts ? `${Math.round((s.sales / attempts) * 100)}%` : "No payments"}
                >
                  <p className="tile-note">
                    {s.sales} paid, {s.orders_by_status.failed} failed
                  </p>
                </Tile>
                <Tile label="Active subscriptions" value={s.active_subscriptions}>
                  <p className="tile-note">Right now, all currencies</p>
                </Tile>
              </div>
              <div className="split">
                <SalesCard stats={s} />
                <TopProducts stats={s} />
              </div>
            </>
          );
        }}
      </Loaded>
      <section className="card flush">
        <div className="card-head">
          <h2>Recent orders</h2>
          <Link to="/admin/orders">All orders</Link>
        </div>
        <Loaded state={recent}>
          {({ items }) =>
            items.length ? (
              <OrdersTable orders={items} />
            ) : (
              <EmptyState title="No orders yet">
                <p>Orders appear here as soon as a customer starts a checkout.</p>
              </EmptyState>
            )
          }
        </Loaded>
      </section>
    </>
  );
}
