import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { fetchEnvironment } from "@/lib/api";

import { EnvironmentBanner } from "./EnvironmentBanner";

describe("EnvironmentBanner", () => {
  it("toont een banner in de testomgeving", async () => {
    render(<EnvironmentBanner load={() => Promise.resolve("test")} />);
    expect(await screen.findByRole("status")).toHaveTextContent("fictieve demogegevens");
  });

  it("toont niets in productie of als de omgeving onbekend is", async () => {
    const load = () => Promise.resolve("production");
    const { container } = render(<EnvironmentBanner load={load} />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
    const unknown = render(<EnvironmentBanner load={() => Promise.resolve(null)} />);
    await waitFor(() => expect(unknown.container).toBeEmptyDOMElement());
  });

  it("leest de omgeving uit /health", async () => {
    const ok = async () => Response.json({ status: "ok", environment: "test" });
    expect(await fetchEnvironment(ok as typeof fetch, "/api/backend")).toBe("test");
    const down = async () => {
      throw new Error("offline");
    };
    expect(await fetchEnvironment(down as typeof fetch, "/api/backend")).toBeNull();
  });
});
