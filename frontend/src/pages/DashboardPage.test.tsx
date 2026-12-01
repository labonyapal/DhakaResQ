import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CommittedCard, ProposalCard } from "./DashboardPage";
import type { AllocationProposal, CommittedState, RunBrief } from "../types/api";

const pri = { incidents: 2, fully_served_within_window: 1, slots: 3, slots_filled: 2 };
const run = {
  id: 12, algorithm: "min_conflicts", seed: 1, batch_id: null, created_at: "", feasible: true, committed: false,
  metrics: { solution_found: true, avg_travel_minutes: 9.5, priority: { super_emergency: pri, emergency: pri, less_urgent: pri } },
  timings: {}, solver_stats: {}, ac3: {}, violations: [], params: {},
} as unknown as RunBrief;

// The reported situation: everything still open in committed state, while the proposal
// would fully allocate most incidents. The two cards must not borrow each other's numbers.
const committed: CommittedState = {
  run_ids: [], latest_run: null, incidents_active: 26, fully_allocated: 0, partially_allocated: 0,
  unallocated: 0, open: 26, awaiting_allocation: 26, slots_filled: 0, slots_total: 0, units_committed: 0,
};
const proposal: AllocationProposal = {
  run, incidents: 26, fully_allocated: 25, partially_allocated: 1, unallocated: 0,
  slots_filled: 50, slots_total: 51, units_used: 48, commit_ready: true, issues: [],
};

const kv = (card: HTMLElement, label: string) => within(card).getByText(label).nextElementSibling?.textContent;

describe("dashboard allocation cards", () => {
  it("shows committed state and the latest proposal from their own data", () => {
    render(<MemoryRouter>
      <div data-testid="c"><CommittedCard c={committed} /></div>
      <div data-testid="p"><ProposalCard p={proposal} onCommit={() => {}} committing={false} error={null} /></div>
    </MemoryRouter>);
    const c = screen.getByTestId("c");
    expect(kv(c, "Fully allocated")).toBe("0");
    expect(kv(c, "Open (not yet allocated)")).toBe("26");
    expect(within(c).getByText("No allocation has been committed yet.")).toBeInTheDocument();
    const p = screen.getByTestId("p");
    expect(kv(p, "Fully allocated incidents")).toBe("25");
    expect(kv(p, "Partially allocated incidents")).toBe("1");
    expect(kv(p, "Unallocated incidents")).toBe("0");
    expect(kv(p, "Resource slots filled")).toBe("50 / 51");
    expect(within(p).getByText("Proposal · not committed")).toBeInTheDocument();
  });

  it("commits the proposal's run and hides the button when it cannot be committed", () => {
    const onCommit = vi.fn();
    const { rerender } = render(<MemoryRouter><ProposalCard p={proposal} onCommit={onCommit} committing={false} error={null} /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: "Commit proposal" }));
    expect(onCommit).toHaveBeenCalledWith(12);
    const stale = { ...proposal, commit_ready: false, issues: ["1 pending incident(s) are not in this proposal"] };
    rerender(<MemoryRouter><ProposalCard p={stale} onCommit={onCommit} committing={false} error={null} /></MemoryRouter>);
    expect(screen.queryByRole("button", { name: "Commit proposal" })).toBeNull();
    expect(screen.getByText(/not in this proposal/)).toBeInTheDocument();
  });

  it("explains when there is no pending proposal", () => {
    render(<MemoryRouter><ProposalCard p={null} onCommit={() => {}} committing={false} error={null} /></MemoryRouter>);
    expect(screen.getByText("No pending proposal")).toBeInTheDocument();
  });
});
