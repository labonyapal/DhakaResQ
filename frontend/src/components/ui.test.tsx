import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Bar, PriorityBadge, SimBadge, StatusBadge } from "./ui";

describe("ui primitives", () => {
  it("labels priority with text, not colour alone", () => {
    render(<PriorityBadge p="super_emergency" />);
    expect(screen.getByText("Super-emergency")).toBeInTheDocument();
  });
  it("shows the SIMULATED disclaimer badge", () => {
    render(<SimBadge />);
    expect(screen.getByText("SIMULATED")).toBeInTheDocument();
  });
  it("renders incident status text", () => {
    render(<StatusBadge s="unallocated" />);
    expect(screen.getByText("Unallocated")).toBeInTheDocument();
  });
  it("clamps bar width to 100%", () => {
    const { container } = render(<Bar value={15} max={10} color="#fff" />);
    expect(((container.firstChild as HTMLElement).firstChild as HTMLElement).style.width).toBe("100%");
  });
});
