import { apiFetch, resolveApiUrl } from "@/api/client";
import type { ProjectRecord } from "@/api/projectsApi";

interface PresignedPart {
  part_number: number;
  url: string;
}

interface UploadInitiateResponse {
  project_id: string;
  upload_id: string;
  part_size_bytes: number;
  parts: PresignedPart[];
}

function uploadChunkWithProgress(
  url: string,
  chunk: Blob,
  signal: AbortSignal,
  onProgress: (loadedBytes: number) => void,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url, true);

    const onAbort = () => {
      xhr.abort();
      reject(new DOMException("Upload cancelled by user.", "AbortError"));
    };
    if (signal.aborted) {
      onAbort();
      return;
    }
    signal.addEventListener("abort", onAbort, { once: true });

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable) {
        onProgress(evt.loaded);
      }
    };

    xhr.onload = () => {
      signal.removeEventListener("abort", onAbort);
      if (xhr.status >= 200 && xhr.status < 300) {
        let etag = xhr.getResponseHeader("ETag")?.replace(/"/g, "") ?? "";
        if (!etag && xhr.responseText) {
          try {
            const parsed = JSON.parse(xhr.responseText);
            if (parsed?.etag) etag = String(parsed.etag);
          } catch {
            // ignore
          }
        }
        resolve(etag || "uploaded");
      } else {
        reject(new Error(`Storage upload failed (${xhr.status})`));
      }
    };

    xhr.onerror = () => {
      signal.removeEventListener("abort", onAbort);
      reject(new Error("Network error while uploading video chunk."));
    };

    xhr.send(chunk);
  });
}

export async function uploadVideoDirect(params: {
  file: File;
  title?: string;
  languagePreference: "auto" | "en" | "ur" | "hi" | "ar";
  ownershipConfirmed: boolean;
  signal: AbortSignal;
  onProgress: (percent: number) => void;
}): Promise<ProjectRecord> {
  const { file, title, languagePreference, ownershipConfirmed, signal, onProgress } = params;
  const contentType =
    file.type || (file.name.toLowerCase().endsWith(".mov") ? "video/quicktime" : "video/mp4");

  const init = await apiFetch<UploadInitiateResponse>("/api/uploads/initiate", {
    method: "POST",
    signal,
    body: JSON.stringify({
      filename: file.name,
      content_type: contentType,
      file_size_bytes: file.size,
      title: title?.trim() || undefined,
      language_preference: languagePreference,
      ownership_confirmed: ownershipConfirmed,
    }),
  });

  const completedParts: Array<{ part_number: number; etag: string }> = [];
  let uploadedBeforePart = 0;

  try {
    for (const part of init.parts) {
      const start = (part.part_number - 1) * init.part_size_bytes;
      const end = Math.min(file.size, start + init.part_size_bytes);
      const blob = file.slice(start, end);

      const etag = await uploadChunkWithProgress(
        resolveApiUrl(part.url),
        blob,
        signal,
        (loadedInPart) => {
          const totalLoaded = uploadedBeforePart + loadedInPart;
          const pct = Math.min(99, Math.round((totalLoaded / file.size) * 100));
          onProgress(pct);
        },
      );

      uploadedBeforePart += blob.size;
      completedParts.push({ part_number: part.part_number, etag });
    }

    onProgress(99);
    const completed = await apiFetch<ProjectRecord>(
      `/api/uploads/${init.project_id}/complete`,
      {
        method: "POST",
        signal,
        body: JSON.stringify({ parts: completedParts }),
      },
    );
    onProgress(100);
    return completed;
  } catch (err) {
    // Clean up aborted/failed multipart upload on server
    try {
      await apiFetch(`/api/uploads/${init.project_id}/abort`, {
        method: "POST",
      });
    } catch {
      // Ignore cleanup errors
    }
    throw err;
  }
}
