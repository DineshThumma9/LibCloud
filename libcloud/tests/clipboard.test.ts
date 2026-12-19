import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { copyDeferredText, copyText } from "../src/lib/clipboard";

class TestClipboardItem {
  constructor(public data: Record<string, Promise<Blob>>) {}
}

function mockClipboard(clipboard: object) {
  const previousNavigator = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  const previousItem = Object.getOwnPropertyDescriptor(globalThis, "ClipboardItem");
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: { clipboard },
  });
  Object.defineProperty(globalThis, "ClipboardItem", {
    configurable: true,
    value: TestClipboardItem,
  });
  return () => {
    if (previousNavigator) Object.defineProperty(globalThis, "navigator", previousNavigator);
    else Reflect.deleteProperty(globalThis, "navigator");
    if (previousItem) Object.defineProperty(globalThis, "ClipboardItem", previousItem);
    else Reflect.deleteProperty(globalThis, "ClipboardItem");
  };
}

describe("share clipboard", () => {
  it("starts copying during the click, before the share text is ready", async () => {
    let finish!: (text: string) => void;
    const pending = new Promise<string>((resolve) => { finish = resolve; });
    let started = false;
    let written = "";
    const restore = mockClipboard({
      async write(items: TestClipboardItem[]) {
        started = true;
        written = await (await items[0].data["text/plain"]).text();
      },
      async writeText() {
        throw new Error("The deferred clipboard path should be used");
      },
    });
    try {
      const copying = copyDeferredText(pending);
      assert.equal(started, true);
      const markdown = "[![Stack](https://example.test/s/id/cloud.svg)](https://example.test/s/id)";
      finish(markdown);
      assert.equal(await copying, true);
      assert.equal(written, markdown);
    } finally {
      restore();
    }
  });

  it("falls back to the requested text if the deferred clipboard write is denied", async () => {
    let written = "";
    const restore = mockClipboard({
      async write() {
        throw new Error("Permission denied");
      },
      async writeText(text: string) {
        written = text;
      },
    });
    try {
      const markdown = "[![Stack](image)](page)";
      assert.equal(await copyDeferredText(Promise.resolve(markdown)), true);
      assert.equal(written, markdown);
      assert.equal(await copyText("https://example.test/s/id"), true);
      assert.equal(written, "https://example.test/s/id");
    } finally {
      restore();
    }
  });
});

describe("clipboard permission denial", () => {
  it("reports failure and cleans up the fallback selection when both methods are blocked", async () => {
    const restore = mockClipboard({
      async writeText() {
        throw new Error("Permission denied");
      },
    });
    const previous = Object.getOwnPropertyDescriptor(globalThis, "document");
    let removed = false;
    Object.defineProperty(globalThis, "document", {
      configurable: true,
      value: {
        activeElement: null,
        createElement: () => ({
          style: {},
          focus() {},
          select() {},
          remove() { removed = true; },
        }),
        body: { appendChild() {} },
        execCommand: () => false,
      },
    });
    try {
      assert.equal(await copyText("[![Stack](image)](page)"), false);
      assert.equal(removed, true);
    } finally {
      restore();
      if (previous) Object.defineProperty(globalThis, "document", previous);
      else Reflect.deleteProperty(globalThis, "document");
    }
  });
});
