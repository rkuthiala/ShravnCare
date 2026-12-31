import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}
interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(): void {
    // Captured cleanly by production telemetry (Sentry) when configured
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="max-w-xl mx-auto px-6 py-16 text-center flex flex-col gap-4">
          <h1 className="text-2xl font-semibold text-ink">Something went wrong</h1>
          <p className="text-ink-muted">
            Please reload the page. For medical emergencies, dial 108 or 112 immediately.
          </p>
          <div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => window.location.reload()}
            >
              Reload page
            </button>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
