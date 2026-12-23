import { useCallback, useEffect, useState } from "react";

// Runs an async loader and re-runs it when `deps` change. The previous data
// stays available while reloading, and answers that arrive late are dropped.
// `status` is the HTTP status of the error, if there is one.
export function useLoad(loader, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let current = true;
    setState((s) => ({ ...s, loading: true }));
    loader().then(
      (data) => current && setState({ data, error: null, loading: false }),
      (error) =>
        current &&
        setState((s) => ({ ...s, error: error.message, status: error.status, loading: false }))
    );
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { ...state, reload };
}

export function useTitle(title) {
  useEffect(() => {
    document.title = `${title} · Paydesk`;
  }, [title]);
}
