import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { describe, expect, it, vi } from "vitest";

class FakeElement {
  children: FakeElement[] = [];
  style: Record<string, string> = {};
  attributes: Record<string, string> = {};
  textContent = "";
  className = "";
  hidden = false;
  colSpan = 1;

  append(...children: FakeElement[]) {
    this.children.push(...children);
  }

  replaceChildren(...children: FakeElement[]) {
    this.children = [...children];
  }

  setAttribute(name: string, value: string) {
    this.attributes[name] = value;
  }
}

const source = readFileSync(
  new URL("../website/dashboard/insights.js", import.meta.url),
  "utf8",
);

function mountInsights(payload: unknown) {
  const ids = [
    "insights-status",
    "month-summary",
    "daily-chart",
    "daily-summary",
    "daily-empty",
    "daily-rows",
  ];
  const elements = Object.fromEntries(
    ids.map((id) => [id, new FakeElement()]),
  ) as Record<string, FakeElement>;
  const document = {
    getElementById: (id: string) => elements[id] ?? null,
    createElement: () => new FakeElement(),
  };
  const api = vi.fn().mockResolvedValue(payload);
  const window = { AshenAI: { api } };

  runInNewContext(source, { document, window });
  return { elements, api };
}

describe("dashboard Usage Insights", () => {
  it("renders the success rate as a percentage instead of NaN", async () => {
    const { elements, api } = mountInsights({
      periods: {
        currentMonth: {
          requests: 10,
          successes: 9,
          failures: 1,
          inputTokens: 120,
          outputTokens: 340,
          reportedUsageRequests: 6,
          estimatedUsageRequests: 4,
        },
      },
      daily: [
        {
          date: "2026-12-18",
          requests: 4,
          successes: 3,
          failures: 1,
          inputTokens: 20,
          outputTokens: 30,
          reportedUsageRequests: 2,
          estimatedUsageRequests: 1,
        },
      ],
      timezone: "UTC",
    });

    await vi.waitFor(() => {
      expect(elements["month-summary"].children).toHaveLength(6);
      expect(
        elements["month-summary"].children[1].children[0].textContent,
      ).toBe("90.0%");
    });
    expect(api).toHaveBeenCalledWith("/api/v1/dashboard/provider-usage");
    expect(elements["insights-status"].textContent).toContain("Updated from stored dashboard analytics");
    expect(elements["daily-summary"].textContent).toContain("busiest day: 2026-12-18 (4)");
    expect(elements["daily-summary"].textContent).toContain("2 provider-reported usage requests");
    expect(elements["daily-summary"].textContent).toContain("1 estimated usage requests");
  });

  it("renders an em dash when there are no requests in the month", async () => {
    const { elements } = mountInsights({
      periods: {
        currentMonth: {
          requests: 0,
          successes: 0,
          failures: 0,
          inputTokens: 0,
          outputTokens: 0,
        },
      },
      daily: [],
      timezone: "UTC",
    });

    await vi.waitFor(() => {
      expect(
        elements["month-summary"].children[1].children[0].textContent,
      ).toBe("—");
    });
    expect(elements["daily-summary"].textContent).toContain("No daily usage records");
  });
  it("normalizes invalid daily counts before building the trend", async () => {
    const { elements } = mountInsights({
      periods: { currentMonth: { requests: 1, successes: 1, failures: 0 } },
      daily: [
        { date: "2026-12-17", requests: Number.POSITIVE_INFINITY, successes: -2 },
        { date: "2026-12-18", requests: 2, successes: 2, inputTokens: 5 },
      ],
      timezone: "UTC",
    });
    await vi.waitFor(() => {
      expect(elements["daily-summary"].textContent).toContain("2 requests across 2 available days");
      expect(elements["daily-summary"].textContent).toContain("busiest day: 2026-12-18 (2)");
      expect(elements["daily-chart"].children[1].children[2].textContent).toBe("0");
    });
  });
});
