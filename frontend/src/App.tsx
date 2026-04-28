import { useMemo, useState } from "react";
import { LiveRunPage } from "./pages/LiveRunPage";
import { RunAnalysisPage } from "./pages/RunAnalysisPage";
import { RunsPage } from "./pages/RunsPage";

type View =
  | { name: "runs" }
  | { name: "live"; runId: string }
  | { name: "analysis"; runId: string };

export function App() {
  const initialView = useMemo<View>(() => {
    const hash = window.location.hash.replace("#", "");
    const [name, runId] = hash.split("/");
    if (name === "live" && runId) return { name: "live", runId };
    if (name === "analysis" && runId) return { name: "analysis", runId };
    return { name: "runs" };
  }, []);
  const [view, setView] = useState<View>(initialView);

  function navigate(next: View) {
    setView(next);
    if (next.name === "runs") window.location.hash = "";
    if (next.name === "live") window.location.hash = `live/${next.runId}`;
    if (next.name === "analysis") window.location.hash = `analysis/${next.runId}`;
  }

  if (view.name === "live") {
    return (
      <LiveRunPage
        runId={view.runId}
        onBack={() => navigate({ name: "runs" })}
        onAnalysis={(runId) => navigate({ name: "analysis", runId })}
      />
    );
  }

  if (view.name === "analysis") {
    return <RunAnalysisPage runId={view.runId} onBack={() => navigate({ name: "runs" })} />;
  }

  return (
    <RunsPage
      onOpenLive={(runId) => navigate({ name: "live", runId })}
      onOpenAnalysis={(runId) => navigate({ name: "analysis", runId })}
    />
  );
}
