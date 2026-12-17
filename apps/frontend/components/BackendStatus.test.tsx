import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BackendStatus } from "./BackendStatus";

describe("BackendStatus", () => {
  it("toont eerst een laadstatus en daarna het resultaat", async () => {
    render(<BackendStatus load={() => Promise.resolve({ kind: "ok", revision: "0001" })} />);
    expect(screen.getByRole("status")).toHaveTextContent("Backend controleren");
    expect(await screen.findByText(/Backend en database bereikbaar/)).toHaveTextContent("schema 0001");
  });

  it("meldt een onbereikbare backend", async () => {
    render(<BackendStatus load={() => Promise.resolve({ kind: "offline" })} />);
    expect(await screen.findByText("Backend niet bereikbaar")).toBeInTheDocument();
  });
});
