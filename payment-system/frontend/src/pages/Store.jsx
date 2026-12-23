import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Cover from "../components/Cover.jsx";
import { EmptyState, Loaded } from "../components/ui.jsx";
import { useLoad, useTitle } from "../hooks.js";
import { formatMoney } from "../money.js";

function Card({ product }) {
  return (
    <li>
      <Link className="card product" to={`/checkout/${product.id}`}>
        <Cover id={product.id} />
        <div className="product-body">
          <h2>{product.name}</h2>
          <p className="product-by">{product.merchant_name}</p>
          {product.description && <p className="product-desc">{product.description}</p>}
          <p className="product-foot">
            <span className="price">
              {formatMoney(product.amount_minor, product.currency)}
              {product.billing_interval && <small> / {product.billing_interval}</small>}
            </span>
            <span className="product-cta">{product.billing_interval ? "Subscribe" : "Buy"}</span>
          </p>
        </div>
      </Link>
    </li>
  );
}

export default function Store() {
  useTitle("Products");
  const products = useLoad(api.listProducts, []);
  const [merchant, setMerchant] = useState("");

  return (
    <>
      <h1 className="store-title">Products</h1>
      <Loaded state={products}>
        {(items) => {
          if (items.length === 0) {
            return (
              <EmptyState title="Nothing for sale yet">
                <p>Add a merchant and a product in the console and they will appear here.</p>
                <Link className="btn" to="/admin/products">
                  Open the merchant console
                </Link>
              </EmptyState>
            );
          }
          const merchants = [...new Set(items.map((p) => p.merchant_name))].sort();
          return (
            <>
              {merchants.length > 1 && (
                <div className="chips" role="group" aria-label="Filter by merchant">
                  {["", ...merchants].map((m) => (
                    <button key={m} aria-pressed={merchant === m} onClick={() => setMerchant(m)}>
                      {m || "All merchants"}
                    </button>
                  ))}
                </div>
              )}
              <ul className="product-grid">
                {items
                  .filter((p) => !merchant || p.merchant_name === merchant)
                  .map((p) => (
                    <Card key={p.id} product={p} />
                  ))}
              </ul>
            </>
          );
        }}
      </Loaded>
    </>
  );
}
