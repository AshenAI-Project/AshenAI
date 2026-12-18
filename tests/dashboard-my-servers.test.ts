import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { describe, expect, it, vi } from "vitest";

class FakeElement {
  children: FakeElement[] = [];
  attributes: Record<string, string> = {};
  textContent = "";
  className = "";
  href = "";
  src = "";
  alt = "";
  loading = "";
  decoding = "";
  width = 0;
  height = 0;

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
  new URL("../website/dashboard/my-servers.js", import.meta.url),
  "utf8",
);

function mountServers(payload: unknown) {
  const elements = {
    servers: new FakeElement(),
    message: new FakeElement(),
    state: new FakeElement(),
  };
  const api = vi.fn().mockResolvedValue(payload);
  const document = {
    getElementById: (id: keyof typeof elements) => elements[id] ?? null,
    createElement: () => new FakeElement(),
  };
  runInNewContext(source, { document, URL, window: { AshenAI: { api } } });
  return { elements, api };
}

describe("dashboard My Servers", () => {
  it("renders server names as text and only accepts Discord CDN icons", async () => {
    const { elements } = mountServers({
      servers: [
        {
          id: "123456789",
          name: "<img src=x onerror=alert(1)>",
          memberCount: 12,
          iconUrl: "javascript:alert(1)",
        },
      ],
    });

    await vi.waitFor(() => {
      expect(elements.servers.children).toHaveLength(1);
      expect(elements.state.textContent).toBe("Live Discord permissions");
    });
    const card = elements.servers.children[0];
    expect(card.attributes.role).toBe("listitem");
    expect(card.children[0].textContent).toBe("<");
    expect(card.children[0].children).toHaveLength(0);
    expect(card.children[1].children[0].textContent).toBe("<img src=x onerror=alert(1)>");
    expect(card.children[1].children[1].textContent).toBe("12 members");
    expect(card.children[1].children[3].children[0].href).toBe("server-settings.html?guild=123456789");
  });

  it("loads valid Discord CDN icons and handles malformed member counts", async () => {
    const { elements } = mountServers({
      servers: [{
        id: "guild/with spaces",
        name: "Community",
        memberCount: "not-a-number",
        iconUrl: "https://cdn.discordapp.com/icons/123/avatar.png",
      }],
    });
    await vi.waitFor(() => expect(elements.servers.children).toHaveLength(1));
    const card = elements.servers.children[0];
    expect(card.children[0].children[0].src).toBe("https://cdn.discordapp.com/icons/123/avatar.png");
    expect(card.children[1].children[1].textContent).toBe("Member count unavailable");
    expect(card.children[1].children[3].children[0].href).toBe("server-settings.html?guild=guild%2Fwith%20spaces");
  });

  it("shows a safe, actionable message when Discord access expires", async () => {
    const api = vi.fn().mockRejectedValue(Object.assign(new Error("internal session details"), { status: 401 }));
    const elements = {
      servers: new FakeElement(),
      message: new FakeElement(),
      state: new FakeElement(),
    };
    const document = {
      getElementById: (id: keyof typeof elements) => elements[id] ?? null,
      createElement: () => new FakeElement(),
    };
    runInNewContext(source, { document, URL, window: { AshenAI: { api } } });
    await vi.waitFor(() => {
      expect(elements.state.textContent).toBe("Unavailable");
      expect(elements.message.textContent).toContain("session has expired");
    });
    expect(elements.message.textContent).not.toContain("internal session details");
    expect(elements.servers.children).toHaveLength(0);
  });
  it("explains missing Discord server access without exposing API details", async () => {
    const api = vi.fn().mockRejectedValue(Object.assign(new Error("raw permission payload"), { status: 403 }));
    const elements = { servers: new FakeElement(), message: new FakeElement(), state: new FakeElement() };
    const document = {
      getElementById: (id: keyof typeof elements) => elements[id] ?? null,
      createElement: () => new FakeElement(),
    };
    runInNewContext(source, { document, URL, window: { AshenAI: { api } } });
    await vi.waitFor(() => expect(elements.message.textContent).toContain("Reconnect Discord"));
    expect(elements.message.textContent).not.toContain("raw permission payload");
  });

  it("uses a generic retry message for unexpected server-list failures", async () => {
    const api = vi.fn().mockRejectedValue(Object.assign(new Error("database host or stack details"), { status: 500 }));
    const elements = { servers: new FakeElement(), message: new FakeElement(), state: new FakeElement() };
    const document = {
      getElementById: (id: keyof typeof elements) => elements[id] ?? null,
      createElement: () => new FakeElement(),
    };
    runInNewContext(source, { document, URL, window: { AshenAI: { api } } });
    await vi.waitFor(() => expect(elements.message.textContent).toContain("Please reload and try again"));
    expect(elements.message.textContent).not.toContain("database host");
  });
});
