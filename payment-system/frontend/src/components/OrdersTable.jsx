import React from "react";
import { Link } from "react-router-dom";
import { formatDateTime, formatMoney, shortId } from "../money.js";
import { OrderStatus } from "./ui.jsx";

export default function OrdersTable({ orders }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Order</th>
            <th>Product</th>
            <th className="wide-only">Customer</th>
            <th>Status</th>
            <th className="wide-only">Date</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((o) => (
            <tr key={o.id}>
              <td>
                <Link to={`/admin/orders/${o.id}`}>
                  <code>{shortId(o.id)}</code>
                </Link>
              </td>
              <td>
                {o.product_name ?? "Removed product"}
                {o.quantity > 1 && <span className="muted"> × {o.quantity}</span>}
              </td>
              <td className="muted wide-only">{o.customer_email ?? "Not given"}</td>
              <td>
                <OrderStatus order={o} />
              </td>
              <td className="muted nowrap wide-only">{formatDateTime(o.created_at)}</td>
              <td className="num">{formatMoney(o.amount_minor, o.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
