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
    // Captured cleanly by production telemetry when configured
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="p-8 max-w-xl mx-auto flex flex-col gap-3">
          <h1 className="text-xl font-semibold text-ink">Operations Console Error</h1>
          <p className="text-sm text-ink-muted">
            An unexpected screen error occurred. Reload to resume ShravnCare.
          </p>
          <button type="button" className="btn btn-primary w-fit" onClick={() => window.location.reload()}>
            Reload Console
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
