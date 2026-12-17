import { tNow } from "./i18n";

const LIMIT = 4 * 1024 * 1024;

const MAX_SIDE = 1600;

// Shrinks photos to about 1600 px on the long side, which reads as well and uploads faster, and below the 4 MB
// API limit. PDFs and small photos pass through.
export async function prepareUpload(file: File): Promise<File> {
  if (!file.type.startsWith("image/")) return file;
  const bmp = await createImageBitmap(file);
  if (Math.max(bmp.width, bmp.height) <= MAX_SIDE && file.size <= LIMIT * 0.9) return file;
  let scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  let quality = 0.85;
  for (let i = 0; i < 6; i++) {
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * scale);
    c.height = Math.round(bmp.height * scale);
    c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
    const blob = await new Promise<Blob | null>((res) => c.toBlob(res, "image/jpeg", quality));
    if (blob && blob.size <= LIMIT * 0.9) {
      return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
    }
    scale *= 0.8;
    quality = Math.max(0.5, quality - 0.1);
  }
  throw new Error("This image is too large to compress. Try a smaller photo or a PDF.");
}

// The host rejects a whole request over 4.5 MB, so the files of one upload together stay under 4 MB.
export function checkSize(files: File[]) {
  if (files.reduce((n, f) => n + f.size, 0) > LIMIT) throw new Error(tNow("errTooLarge"));
}
