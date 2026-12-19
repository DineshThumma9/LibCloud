import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ExportPopover } from "../src/components/toolbar/ExportPopover";
import { PRESETS, SIZES } from "../src/lib/presets";

const props = {
  open: true,
  preset: PRESETS.paper,
  size: SIZES.web,
  shareResult: null,
  busyAction: null,
  blockedReason: "",
  partialResults: false,
  copyResult() {},
  onToggle() {},
  onClose() {},
  onShare() {},
};

describe("export panel", () => {
  it("disables every export action until the scan or layout is finished", () => {
    const html = renderToStaticMarkup(createElement(ExportPopover, {
      ...props,
      blockedReason: "Wait for repository scanning and logo resolution to finish.",
    }));
    assert.match(html, /Wait for repository scanning and logo resolution to finish/);
    assert.equal((html.match(/<button[^>]* disabled=""/g) || []).length, 4);
  });

  it("renders selectable Markdown and a fresh copy button after clipboard denial", () => {
    const markdown = "[![Stack](https://example.test/image.svg)](https://example.test/page)";
    const html = renderToStaticMarkup(createElement(ExportPopover, {
      ...props,
      shareResult: { kind: "readme", text: markdown, snapshot: "@octocat · Paper · README", copied: false },
    }));
    assert.ok(html.includes(markdown));
    assert.match(html, /textarea[^>]*readonly=""/i);
    assert.match(html, /Click Copy or select the text to copy manually/);
  });
});
