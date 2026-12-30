import { useEffect, useState } from "react";
import { authenticatedFetch } from "../auth";
import type { GalleryPhoto } from "../api/gallery";
type Album = {
  id: string;
  title: string;
  expires: string | null;
  versions: string[];
};
export function useAlbums(refresh: () => void) {
  const [albums, setAlbums] = useState<Album[]>([]),
    [link, setLink] = useState(""),
    [problem, setProblem] = useState(""),
    [saving, setSaving] = useState(false);
  async function send(body?: object) {
    setSaving(true);
    setProblem("");
    setLink("");
    try {
      const response = await authenticatedFetch(
        "/api/albums",
        body
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(body),
            }
          : {},
      );
      const data = await response.json();
      if (!response.ok) throw Error(data.error);
      setAlbums(data.albums);
      if (data.token) setLink(location.origin + "/share#" + data.token);
      if (body) refresh();
      return true;
    } catch {
      setProblem("Albums unavailable. Check your connection and try again.");
      return false;
    } finally {
      setSaving(false);
    }
  }
  useEffect(() => {
    void send();
  }, []);
  return { albums, link, problem, saving, send, setLink };
}
type Manager = ReturnType<typeof useAlbums>;
export function Albums({
  manager,
  album,
  change,
  selected,
}: {
  manager: Manager;
  album: string;
  change: (id: string) => void;
  selected: GalleryPhoto[];
}) {
  const { albums, link, problem, saving, send } = manager;
  const current = albums.find((a) => a.id === album);
  const versions = selected.map(
    (p) => p.versions.find((v) => v.status === "succeeded" && v.resultUrl)?.id,
  );
  function name(action: string) {
    const title = prompt(
      "Album name",
      action === "rename" ? current?.title : "",
    );
    if (title?.trim()) void send({ action, id: album, title });
  }
  return (
    <fieldset disabled={saving} className="albums space-y-3">
      <legend className="font-semibold">Family albums</legend>
      <div className="flex flex-wrap gap-2">
        <select
          aria-label="Browse albums"
          value={album}
          onChange={(e) => {
            manager.setLink("");
            change(e.target.value);
          }}
        >
          <option value="">All photos</option>
          {albums.map((a) => (
            <option key={a.id} value={a.id}>
              {a.title}
            </option>
          ))}
        </select>
        <button onClick={() => name("create")}>New album</button>
        {current && (
          <>
            <button onClick={() => name("rename")}>Rename</button>
            <button
              onClick={async () => {
                if (
                  confirm(
                    "Delete this album and revoke its link? Photos stay in your gallery.",
                  ) &&
                  (await send({ action: "delete", id: album }))
                )
                  change("");
              }}
            >
              Delete album
            </button>
          </>
        )}
      </div>
      {current ? (
        <>
          <p>
            Anyone with the link can save copies. Select up to 25 photos on this
            page. Only their latest completed restorations will be shared for
            seven days. Originals and notes stay private.
          </p>
          {current.expires && (
            <p>
              Link expires {new Date(current.expires).toLocaleString("en-GB")} ·{" "}
              <button onClick={() => send({ action: "revoke", id: album })}>
                Revoke link
              </button>
            </p>
          )}
          <button
            disabled={
              !versions.length ||
              versions.some((v) => !v) ||
              selected.some((p) => p.album !== album)
            }
            onClick={() => {
              if (
                confirm(
                  "Share these restorations and invalidate any previous link?",
                )
              )
                void send({ action: "share", id: album, versions });
            }}
          >
            Share selected ({versions.length})
          </button>
          {link && (
            <label className="block">
              Copy this link now. It cannot be retrieved later.
              <input
                className="w-full"
                readOnly
                value={link}
                onFocus={(e) => e.target.select()}
              />
            </label>
          )}
        </>
      ) : (
        <p>Use “Edit details” on a photo to add it to an album.</p>
      )}
      {problem && (
        <p role="alert">
          {problem} <button onClick={() => send()}>Retry</button>
        </p>
      )}
    </fieldset>
  );
}
export function Details({
  photo,
  manager,
}: {
  photo: GalleryPhoto;
  manager: Manager;
}) {
  return (
    <details className="albums">
      <summary>Edit details</summary>
      <form
        key={JSON.stringify([photo.title, photo.album, photo.description])}
        className="grid gap-2 mt-2"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget,
            fields = new FormData(form);
          if (
            await manager.send({
              action: "move",
              id: photo.id,
              title: fields.get("title"),
              album: fields.get("album") || null,
              description: fields.get("description"),
            })
          )
            form.closest("details")!.open = false;
        }}
      >
        <label>
          Title
          <input
            className="w-full"
            name="title"
            required
            maxLength={200}
            defaultValue={photo.title}
          />
        </label>
        <label>
          Private description
          <textarea
            className="w-full"
            name="description"
            maxLength={2000}
            defaultValue={photo.description}
          />
        </label>
        <label>
          Album
          <select
            className="w-full"
            name="album"
            defaultValue={photo.album || ""}
          >
            <option value="">No album</option>
            {manager.albums.map((a) => (
              <option key={a.id} value={a.id}>
                {a.title}
              </option>
            ))}
          </select>
        </label>
        <button disabled={manager.saving}>Save details</button>
      </form>
    </details>
  );
}
export function Shared() {
  const [urls, setUrls] = useState<string[]>([]),
    [message, status] = useState("Opening album…");
  useEffect(() => {
    const controller = new AbortController(),
      created: string[] = [];
    async function request(id?: string) {
      const response = await fetch("/api/shared", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: location.hash.slice(1), id }),
      });
      if (!response.ok) throw Error();
      return response;
    }
    async function load() {
      const ids = await (await request()).json();
      for (const id of ids) {
        const blob = await (await request(id)).blob();
        if (controller.signal.aborted) return;
        created.push(URL.createObjectURL(blob));
        setUrls([...created]);
      }
      status("AI restorations may contain inaccuracies.");
    }
    load().catch(() => {
      if (!controller.signal.aborted)
        status("Album unavailable. Check the link or ask for a new one.");
    });
    return () => {
      controller.abort();
      created.forEach((url) => URL.revokeObjectURL(url));
    };
  }, []);
  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100 p-6">
      <div className="max-w-3xl mx-auto space-y-5">
        <h1 className="text-3xl">Humanis · Family album</h1>
        <p role="status">{message}</p>
        {urls.map((url, i) => (
          <img
            key={url}
            src={url}
            alt={"Restored family photograph " + (i + 1)}
          />
        ))}
      </div>
    </main>
  );
}
