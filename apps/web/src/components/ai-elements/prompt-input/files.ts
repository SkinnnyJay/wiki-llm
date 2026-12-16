import type { FileUIPart } from "ai";
import { nanoid } from "nanoid";
import { FILE_KIND } from "@/lib/constants/ui";

export type AttachmentFile = FileUIPart & { id: string };

export type PromptInputError = {
  code: "max_files" | "max_file_size" | "accept";
  message: string;
};

export type AttachmentLimits = {
  accept?: string | undefined;
  maxFiles?: number | undefined;
  maxFileSize?: number | undefined;
  onError?: ((err: PromptInputError) => void) | undefined;
};

export const toAttachment = (file: File): AttachmentFile => ({
  filename: file.name,
  id: nanoid(),
  mediaType: file.type,
  type: FILE_KIND,
  url: URL.createObjectURL(file),
});

export const revokeAll = (files: AttachmentFile[]) => {
  for (const file of files) {
    if (file.url) {
      URL.revokeObjectURL(file.url);
    }
  }
};

export const removeById = (files: AttachmentFile[], id: string) => {
  const found = files.find((file) => file.id === id);
  if (found?.url) {
    URL.revokeObjectURL(found.url);
  }
  return files.filter((file) => file.id !== id);
};

const matchesAccept = (f: File, accept: string | undefined) => {
  if (!accept || accept.trim() === "") {
    return true;
  }

  const patterns = accept
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  return patterns.some((pattern) => {
    if (pattern.endsWith("/*")) {
      const prefix = pattern.slice(0, -1);
      return f.type.startsWith(prefix);
    }
    return f.type === pattern;
  });
};

/** Files passing the type and size limits, or null when all were rejected. */
export const acceptedFiles = (
  fileList: File[] | FileList,
  { accept, maxFileSize, onError }: AttachmentLimits,
): File[] | null => {
  const incoming = [...fileList];
  const accepted = incoming.filter((f) => matchesAccept(f, accept));
  if (incoming.length && accepted.length === 0) {
    onError?.({
      code: "accept",
      message: "No files match the accepted types.",
    });
    return null;
  }
  const withinSize = (f: File) => (maxFileSize ? f.size <= maxFileSize : true);
  const sized = accepted.filter(withinSize);
  if (accepted.length > 0 && sized.length === 0) {
    onError?.({
      code: "max_file_size",
      message: "All files exceed the maximum size.",
    });
    return null;
  }
  return sized;
};

export const capFiles = (
  files: File[],
  currentCount: number,
  { maxFiles, onError }: AttachmentLimits,
): File[] => {
  if (typeof maxFiles !== "number") {
    return files;
  }
  const capacity = Math.max(0, maxFiles - currentCount);
  if (files.length > capacity) {
    onError?.({
      code: "max_files",
      message: "Too many files. Some were not added.",
    });
  }
  return files.slice(0, capacity);
};

const convertBlobUrlToDataUrl = async (url: string): Promise<string | null> => {
  try {
    const response = await fetch(url);
    const blob = await response.blob();
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result as string);
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
};

export const inlineBlobUrls = (
  files: AttachmentFile[],
): Promise<FileUIPart[]> =>
  Promise.all(
    files.map(async ({ id, ...item }) => {
      void id;
      if (!item.url?.startsWith("blob:")) {
        return item;
      }
      const dataUrl = await convertBlobUrlToDataUrl(item.url);
      return { ...item, url: dataUrl ?? item.url };
    }),
  );
