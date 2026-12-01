import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import A3Gate from "./A3Gate";
import { ModeProvider, useMode } from "./ModeContext";

function Probe() {
  const { mode, activateA3, exitA3 } = useMode();
  return (
    <div>
      <span data-testid="mode">{mode}</span>
      <button onClick={activateA3}>on</button>
      <button onClick={exitA3}>off</button>
    </div>
  );
}

describe("assignment mode", () => {
  it("starts in Assignment 2 by default", () => {
    render(<ModeProvider><Probe /></ModeProvider>);
    expect(screen.getByTestId("mode").textContent).toBe("a2");
  });

  it("switches to Assignment 3 only when requested and back again", () => {
    render(<ModeProvider><Probe /></ModeProvider>);
    fireEvent.click(screen.getByText("on"));
    expect(screen.getByTestId("mode").textContent).toBe("a3");
    fireEvent.click(screen.getByText("off"));
    expect(screen.getByTestId("mode").textContent).toBe("a2");
  });

  it("gates Assignment 3 pages until the user activates the mode", () => {
    render(
      <ModeProvider>
        <MemoryRouter initialEntries={["/a3"]}>
          <Routes>
            <Route path="/a3" element={<A3Gate><div>A3 CONTENT</div></A3Gate>} />
          </Routes>
        </MemoryRouter>
      </ModeProvider>,
    );
    expect(screen.queryByText("A3 CONTENT")).toBeNull();
    expect(screen.getByText(/Optional mode · inactive/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Activate Assignment 3" }));
    expect(screen.getByText("A3 CONTENT")).toBeInTheDocument();
  });
});
