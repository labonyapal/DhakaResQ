import { useState } from "react";
import { useAction, useAsync } from "../../hooks/useAsync";
import { useScenario } from "../../hooks/useScenario";
import { api } from "../../services/api";
import type { GenerateParams } from "../../types/api";
import { Button, Card, ErrorBanner, Field, Input, Select } from "../../components/ui";

const SCALE_HINT = { small: "20–30 incidents", medium: "≈100 (80–120)", large: "250–300" };

export default function ScenarioControls() {
  const { scenarioId, refresh, select, touch, current } = useScenario();
  const [p, setP] = useState<GenerateParams>({ scale: "small", seed: 42, supply_level: "normal", road_level: "light" });
  const [count, setCount] = useState("");
  const [budget, setBudget] = useState("");
  const [file, setFile] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const files = useAsync(() => api.scenarioFiles(), []);

  const gen = useAction(async () => {
    const sc = await api.generate({ ...p, incident_count: count ? Number(count) : null, budget: budget ? Number(budget) : null });
    await refresh();
    select(sc.id);
    touch();
    setMsg(`Generated scenario #${sc.id}: ${sc.incident_count} incidents, ${sc.resource_count} units.`);
  });
  const load = useAction(async () => {
    const sc = await api.load(file);
    await refresh();
    select(sc.id);
    touch();
    setMsg(`Loaded ${file} as scenario #${sc.id}.`);
  });
  const reset = useAction(async () => {
    if (scenarioId === null) return;
    await api.reset(scenarioId);
    touch();
    setMsg("Scenario reset: unit states restored, incidents reopened, runs cleared.");
  });
  const exp = useAction(async () => {
    if (scenarioId === null) return;
    const r = await api.exportScenario(scenarioId);
    files.reload();
    setMsg(`Saved to data/scenarios/${r.filename}`);
  });

  return (
    <Card title="Scenario">
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Field label="Scale" hint={SCALE_HINT[p.scale]}>
            <Select value={p.scale} onChange={(e) => setP({ ...p, scale: e.target.value as GenerateParams["scale"] })}>
              <option value="small">Small</option><option value="medium">Medium</option><option value="large">Large</option>
            </Select>
          </Field>
          <Field label="Random seed" hint="Same seed → same scenario">
            <Input type="number" min={0} value={p.seed} onChange={(e) => setP({ ...p, seed: Number(e.target.value) })} />
          </Field>
          <Field label="Resource supply">
            <Select value={p.supply_level} onChange={(e) => setP({ ...p, supply_level: e.target.value as GenerateParams["supply_level"] })}>
              <option value="ample">Ample</option><option value="normal">Normal</option><option value="scarce">Scarce (over-subscribed)</option>
            </Select>
          </Field>
          <Field label="Road conditions">
            <Select value={p.road_level} onChange={(e) => setP({ ...p, road_level: e.target.value as GenerateParams["road_level"] })}>
              <option value="none">None</option><option value="light">Light</option><option value="heavy">Heavy</option>
            </Select>
          </Field>
          <Field label="Incident count" hint="Optional, within scale range">
            <Input type="number" placeholder="default" value={count} onChange={(e) => setCount(e.target.value)} />
          </Field>
          <Field label="Budget cap" hint="Optional modelled cost limit">
            <Input type="number" placeholder="none" value={budget} onChange={(e) => setBudget(e.target.value)} />
          </Field>
          <div className="col-span-2 flex items-end">
            <Button variant="primary" busy={gen.busy} onClick={() => void gen.run()} className="w-full">Generate scenario</Button>
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-2 border-t border-ink-700 pt-4">
          <Field label="Saved scenario files (data/scenarios)">
            <Select value={file} onChange={(e) => setFile(e.target.value)} className="min-w-56">
              <option value="">— choose —</option>
              {files.data?.files.map((f) => <option key={f} value={f}>{f}</option>)}
            </Select>
          </Field>
          <Button disabled={!file} busy={load.busy} onClick={() => void load.run()}>Load</Button>
          <div className="ml-auto flex gap-2">
            <Button disabled={scenarioId === null} busy={exp.busy} onClick={() => void exp.run()}>Save current to file</Button>
            <Button variant="danger" disabled={scenarioId === null} busy={reset.busy} onClick={() => void reset.run()}>Reset scenario</Button>
          </div>
        </div>
        {current && <div className="text-xs text-ink-400">Current: #{current.id} {current.name}</div>}
        {msg && <div className="text-xs text-emerald-300">{msg}</div>}
        <ErrorBanner error={gen.error ?? load.error ?? reset.error ?? exp.error} />
      </div>
    </Card>
  );
}
