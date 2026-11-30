import { Link } from "react-router-dom";
import { Empty } from "../components/ui";
import { useScenario } from "../hooks/useScenario";

export default function NoScenario() {
  const { loading } = useScenario();
  return (
    <div className="p-6">
      <Empty title={loading ? "Loading scenarios…" : "No scenario loaded"}>
        Generate a small, medium or large simulated scenario (or load a saved one) on the{" "}
        <Link to="/allocation" className="text-accent hover:underline">Allocation &amp; CSP</Link> page.
      </Empty>
    </div>
  );
}
