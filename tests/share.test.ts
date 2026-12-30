import { test } from "node:test";
import assert from "node:assert/strict";
import { createApp } from "../server.js";
import { createHash } from "node:crypto";

test("guest endpoint rechecks token per file and never returns storage paths or notes", async () => {
  const env = { ...process.env },
    realFetch = globalThis.fetch;
  process.env.SUPABASE_URL = "https://test.supabase.co";
  process.env.SUPABASE_SECRET_KEY = "fake";
  const token = "x".repeat(43),
    id = "44444444-4444-4444-8444-444444444444";
  let revoked = false,
    downloads = 0;
  globalThis.fetch = async (input, init) => {
    const url = String(input);
    if (url.endsWith("/rpc/humanis_shared")) {
      const value = JSON.parse(String(init?.body));
      assert.equal(
        value.token_hash,
        createHash("sha256").update(token).digest("hex"),
      );
      return Response.json(
        revoked ? [] : [{ id, result_path: "private/path.png" }],
      );
    }
    if (url.endsWith("/humanis-private/private/path.png")) {
      downloads++;
      return new Response("restored", {
        headers: { "Content-Type": "image/png" },
      });
    }
    throw Error("Unexpected upstream");
  };
  const server = createApp().listen(0, "127.0.0.1");
  try {
    await new Promise((resolve) => server.once("listening", resolve));
    const address = server.address() as { port: number };
    const read = (body: object) =>
      realFetch("http://127.0.0.1:" + address.port + "/api/shared", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    assert.equal((await read({ token: "short" })).status, 404);
    assert.deepEqual(await (await read({ token })).json(), [id]);
    assert.equal((await read({ token, id: "original" })).status, 404);
    const file = await read({ token, id });
    assert.equal(file.headers.get("cache-control"), "no-store");
    assert.equal(await file.text(), "restored");
    revoked = true;
    assert.equal((await read({ token, id })).status, 404);
    assert.equal(downloads, 1);
  } finally {
    globalThis.fetch = realFetch;
    process.env = env;
    server.close();
  }
});
