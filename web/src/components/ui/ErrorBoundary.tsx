import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  failed: boolean;
}

/**
 * Catches rendering errors in a page so the rest of the app keeps working.
 * The error is logged to the console for developers; users see a plain
 * message and never a stack trace.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Spectra page error:", error, info.componentStack);
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="alert alert-error" role="alert">
          <p className="alert-title">Something went wrong while showing this page.</p>
          <p>Reload the page to try again. Other pages are still available from the navigation.</p>
          <button type="button" className="btn btn-secondary btn-small" onClick={() => window.location.reload()}>
            Reload page
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
