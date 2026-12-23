import React, { useEffect, useState } from "react";
import { Link, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api.js";
import { Brand, EmptyState } from "./components/ui.jsx";
import Store from "./pages/Store.jsx";
import Checkout from "./pages/Checkout.jsx";
import Receipt from "./pages/Receipt.jsx";
import AdminLayout from "./pages/admin/AdminLayout.jsx";
import Dashboard from "./pages/admin/Dashboard.jsx";
import Orders from "./pages/admin/Orders.jsx";
import OrderDetail from "./pages/admin/OrderDetail.jsx";
import Products from "./pages/admin/Products.jsx";
import Subscriptions from "./pages/admin/Subscriptions.jsx";
import Merchants from "./pages/admin/Merchants.jsx";

function StoreLayout({ demo }) {
  return (
    <div className="store">
      <header className="store-bar">
        <div className="wrap store-bar-in">
          <Brand to="/" />
          <Link className="quiet-link" to="/admin">
            Merchant console
          </Link>
        </div>
      </header>
      <main className="wrap store-main">
        <Outlet />
      </main>
      {!demo && (
        <footer className="wrap store-foot">
          Card details go straight to Stripe and never reach this server.
        </footer>
      )}
    </div>
  );
}

export default function App() {
  const [demo, setDemo] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    // If this fails, the page's own request reports the problem.
    api.config().then((c) => setDemo(c.demo_mode)).catch(() => {});
  }, []);

  useEffect(() => {
    // Braces matter: Chrome's scrollTo returns a promise, and React would treat
    // a returned value as the cleanup function.
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <>
      {demo && (
        <p className="demo-bar">
          <strong>Demo mode.</strong> Payments are simulated and no money moves.
        </p>
      )}
      <Routes>
        <Route element={<StoreLayout demo={demo} />}>
          <Route index element={<Store />} />
          <Route path="checkout/:productId" element={<Checkout demo={demo} />} />
          <Route path="orders/:id" element={<Receipt kind="order" />} />
          <Route path="subscriptions/:id" element={<Receipt kind="subscription" />} />
          <Route
            path="*"
            element={
              <EmptyState title="Page not found">
                <Link className="btn" to="/">
                  Browse products
                </Link>
              </EmptyState>
            }
          />
        </Route>
        <Route path="admin" element={<AdminLayout />}>
          <Route index element={<Dashboard />} />
          <Route path="orders" element={<Orders />} />
          <Route path="orders/:id" element={<OrderDetail />} />
          <Route path="products" element={<Products />} />
          <Route path="subscriptions" element={<Subscriptions />} />
          <Route path="merchants" element={<Merchants />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Route>
      </Routes>
    </>
  );
}
