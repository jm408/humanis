import { useEffect, useRef, useState } from "react";
export function Scan({
  add,
  disabled,
}: {
  add: (file: File, original: File) => void;
  disabled: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [file, setFile] = useState<File>(),
    [turn, rotate] = useState(0),
    [crop, setCrop] = useState([0, 0, 0, 0]),
    [error, setError] = useState(""),
    [ready, setReady] = useState(false);
  useEffect(() => {
    if (!file) return;
    const image = new Image(),
      url = URL.createObjectURL(file);
    setReady(false);
    image.onload = () => {
      const c = canvas.current!;
      const [left, top, right, bottom] = crop;
      const w = image.width * (1 - (left + right) / 100),
        h = image.height * (1 - (top + bottom) / 100);
      const scale = Math.min(1, 4096 / Math.max(w, h));
      c.width = (turn % 2 ? h : w) * scale;
      c.height = (turn % 2 ? w : h) * scale;
      const ctx = c.getContext("2d")!;
      ctx.translate(c.width / 2, c.height / 2);
      ctx.rotate((turn * Math.PI) / 2);
      ctx.drawImage(
        image,
        (image.width * left) / 100,
        (image.height * top) / 100,
        w,
        h,
        (-w * scale) / 2,
        (-h * scale) / 2,
        w * scale,
        h * scale,
      );
      setReady(true);
    };
    image.onerror = () => setError("Cannot open this photo. Try a JPEG.");
    image.src = url;
    return () => {
      image.onload = image.onerror = null;
      URL.revokeObjectURL(url);
    };
  }, [file, turn, crop]);
  return (
    <fieldset className="albums space-y-3" disabled={disabled}>
      <label className="block">
        Scan a print · keep the camera parallel and avoid reflections
        <input
          className="block mt-2 w-full"
          type="file"
          capture="environment"
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            setError("");
            rotate(0);
            setCrop([0, 0, 0, 0]);
            setFile(undefined);
            if (
              f.size > 18 * 1024 * 1024 ||
              !["image/jpeg", "image/png", "image/webp"].includes(f.type)
            )
              return setError("Choose JPEG, PNG or WebP up to 18 MB.");
            setFile(f);
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      {file && (
        <>
          <canvas
            ref={canvas}
            className="max-w-full max-h-80 mx-auto"
            aria-label="Scan preview"
          />
          <div className="grid grid-cols-2 gap-3">
            {["Left", "Top", "Right", "Bottom"].map((label, i) => (
              <label key={label}>
                {label} crop {crop[i]}%
                <input
                  className="block w-full"
                  type="range"
                  min="0"
                  max="45"
                  value={crop[i]}
                  onChange={(e) =>
                    setCrop(
                      crop.map((v, j) =>
                        j === i ? Number(e.target.value) : v,
                      ),
                    )
                  }
                />
              </label>
            ))}
          </div>
          <p>
            The original is saved separately. Only the edited scan will be
            restored.
          </p>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => rotate((turn + 1) % 4)}>Rotate 90°</button>
            <button
              disabled={!ready}
              onClick={() => {
                setReady(false);
                canvas.current!.toBlob(
                  (blob) => {
                    if (!blob || blob.size > 18 * 1024 * 1024) {
                      setError("Scan too large. Crop further.");
                      return;
                    }
                    add(
                      new File([blob], "Scan.jpg", { type: "image/jpeg" }),
                      file,
                    );
                    setFile(undefined);
                  },
                  "image/jpeg",
                  0.96,
                );
              }}
            >
              Add scan to batch
            </button>
            <button onClick={() => setFile(undefined)}>Discard</button>
          </div>
        </>
      )}
    </fieldset>
  );
}
