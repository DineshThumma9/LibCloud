import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readSSEStream, ScanError } from "../src/streaming";

describe("scan streaming", () => {
  it("preserves the GitHub quota error code for the recovery dialog", async () => {
    const response = new Response('data: {"type":"error","data":{"code":"github_rate_limit","message":"GitHub API rate limit exceeded."}}\n\n');
    const errors: Error[] = [];
    await readSSEStream(response, { onError: (error) => errors.push(error) });

    assert.equal(errors.length, 1);
    assert.ok(errors[0] instanceof ScanError);
    assert.equal(errors[0].code, "github_rate_limit");
  });
});
