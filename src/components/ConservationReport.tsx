import React from "react";
import { PhotoItem } from "../types";
import {
  FileText,
  Upload,
  ShieldCheck,
  User,
  Sparkles,
  Shirt,
  Camera,
} from "lucide-react";

interface ConservationReportProps {
  photo: PhotoItem;
  onOpenUpload?: () => void;
}

export const ConservationReport: React.FC<ConservationReportProps> = ({
  photo,
  onOpenUpload,
}) => {
  return (
    <section className="mx-auto max-w-xl space-y-5 p-6 text-zinc-200">
      <h1 className="text-2xl">Check your restoration</h1>
      <p>{photo.title}</p>
      <p>
        AI can invent details. A restored photograph is an interpretation, not
        historical evidence.
      </p>
      <ol className="list-decimal pl-5 space-y-3">
        <li>
          Compare faces, expressions, hands and the number of people with the
          original.
        </li>
        <li>Check lettering, clothing and buildings for changes.</li>
        <li>
          Look for blurred edges or repeating textures near scratches. Keep your
          original even if the repair looks convincing.
        </li>
      </ol>
      {!photo.originalUrl && (
        <button onClick={onOpenUpload}>Choose a photo</button>
      )}
    </section>
  );
};
