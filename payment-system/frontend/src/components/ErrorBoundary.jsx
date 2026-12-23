import React from "react";
import { EmptyState } from "./ui.jsx";

// Without this, any rendering error leaves the customer on a blank page.
export default class ErrorBoundary extends React.Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <EmptyState title="This page stopped working">
        <p>If you were paying, check your order before you try again.</p>
        <button className="btn primary" onClick={() => window.location.reload()}>
          Reload the page
        </button>
      </EmptyState>
    );
  }
}
