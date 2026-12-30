import type { RequestHandler } from "express";
import { adminClient, validateUuid } from "./gallery.js";

export const eraseAccount: RequestHandler = async (req, res) => {
  if (req.get("X-Humanis-Confirm") !== "DELETE")
    return void res.sendStatus(400);
  try {
    const owner = validateUuid(res.locals.userId),
      db = adminClient();
    const start = await db.rpc("humanis_erase_start", { account: owner });
    if (start.error) throw Error();
    if (!start.data) return void res.sendStatus(409);
    const bucket = db.storage.from("humanis-private");
    // Include abandoned uploads and results written before a worker crash.
    async function clear(prefix: string, depth: number) {
      for (;;) {
        const { data, error } = await bucket.list(prefix, { limit: 100 });
        if (error || !data) throw Error();
        if (!data.length) return;
        const files: string[] = [];
        for (const entry of data) {
          const path = prefix + "/" + entry.name;
          if (entry.id) files.push(path);
          else if (depth === 0) await clear(path, 1);
          else throw Error();
        }
        if (files.length) {
          const removed = await bucket.remove(files);
          if (removed.error || !removed.data?.length) throw Error();
        }
      }
    }
    await clear(owner, 0);
    const deleted = await db.auth.admin.deleteUser(owner);
    if (deleted.error) throw Error();
    res.status(204).end();
  } catch {
    res.sendStatus(503);
  }
};
