import express from "express";
import { createHash, randomBytes } from "node:crypto";
import { adminClient, validateUuid, GalleryError } from "./gallery.js";

const digest = (token: string) =>
  createHash("sha256").update(token).digest("hex");
export const shared: express.RequestHandler = async (req, res) => {
  try {
    const { token, id } = req.body ?? {};
    if (typeof token !== "string" || !/^[-\w]{43}$/.test(token)) throw Error();
    const db = adminClient();
    const { data, error } = await db.rpc("humanis_shared", {
      token_hash: digest(token),
    });
    if (error || !data?.length) throw Error();
    if (!id) return void res.json(data.map((row: { id: string }) => row.id));
    const row = data.find((r: { id: string }) => r.id === id);
    if (!row) throw Error();
    const file = await db.storage
      .from("humanis-private")
      .download(row.result_path);
    if (!file.data || !/^image\/(png|jpeg|webp)$/.test(file.data.type))
      throw Error();
    res.type(file.data.type).send(Buffer.from(await file.data.arrayBuffer()));
  } catch {
    res.status(404).json({ error: "This link is unavailable or has expired." });
  }
};

export const albums: express.RequestHandler = async (req, res) => {
  try {
    const db = adminClient(),
      owner = res.locals.userId;
    const table = () => db.from("humanis_albums");
    const { action, id, title, album, description, versions } = req.body ?? {};
    const name = () => {
      if (typeof title !== "string" || !title.trim() || title.length > 200)
        throw TypeError();
      return title.trim();
    };
    const check = (result: { error: unknown }) => {
      if (result.error) throw Error();
    };
    let token;
    if (req.method === "POST") {
      if (action === "create")
        check(await table().insert({ title: name(), owner_id: owner }));
      else if (action === "move") {
        if (typeof description !== "string" || description.length > 2000)
          throw TypeError();
        check(
          await db
            .from("humanis_photos")
            .update({
              title: name(),
              description,
              album_id: album === null ? null : validateUuid(album),
            })
            .eq("owner_id", owner)
            .eq("id", validateUuid(id))
            .select("id")
            .single(),
        );
      } else {
        validateUuid(id);
        let query;
        if (action === "delete") query = table().delete();
        else if (action === "rename") query = table().update({ title: name() });
        else if (action === "revoke")
          query = table().update({ digest: null, expires: null, versions: [] });
        else if (action === "share") {
          if (
            !Array.isArray(versions) ||
            !versions.length ||
            versions.length > 25
          )
            throw TypeError();
          const jobs = await db
            .from("humanis_jobs")
            .select("id,humanis_photos!inner(album_id)")
            .eq("owner_id", owner)
            .eq("humanis_photos.album_id", id)
            .eq("status", "succeeded")
            .in("id", versions.map(validateUuid));
          if (jobs.data?.length !== versions.length) throw TypeError();
          token = randomBytes(32).toString("base64url");
          query = table().update({
            digest: digest(token),
            expires: new Date(Date.now() + 604800000).toISOString(),
            versions,
          });
        } else throw TypeError();
        check(
          await query.eq("owner_id", owner).eq("id", id).select("id").single(),
        );
      }
    }
    const list = await table()
      .select("id,title,expires,versions")
      .eq("owner_id", owner)
      .order("title");
    check(list);
    res.json({ albums: list.data, token });
  } catch (e) {
    res
      .status(e instanceof TypeError || e instanceof GalleryError ? 400 : 503)
      .json({ error: "Unable to update albums. Refresh and try again." });
  }
};
