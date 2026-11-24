import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Uncaught error caught by ErrorBoundary:", error, errorInfo);
  }

  private handleReset = () => {
    this.setState({ hasError: false, error: null });
    window.location.reload();
  };

  public render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      return (
        <div className="flex min-h-[400px] w-full flex-col items-center justify-center p-6 text-center">
          <div className="rounded-full bg-red-100 p-3 text-red-600 dark:bg-red-950/40 dark:text-red-400">
            <AlertCircle className="size-8" />
          </div>
          <h2 className="mt-4 text-lg font-bold text-neutral-900 dark:text-neutral-100">
            Terjadi Kesalahan pada Halaman Ini
          </h2>
          <p className="mt-1 max-w-md text-xs text-neutral-500">
            {this.state.error?.message || "Komponen mengalami error saat memuat data."}
          </p>
          <div className="mt-6 flex gap-3">
            <Button
              variant="default"
              size="sm"
              onClick={this.handleReset}
              className="flex items-center gap-2"
            >
              <RefreshCw className="size-4" />
              <span>Muat Ulang Halaman</span>
            </Button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
