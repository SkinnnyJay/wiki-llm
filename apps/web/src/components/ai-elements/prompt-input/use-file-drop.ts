"use client";

import type { RefObject } from "react";
import { useEffect } from "react";

const listenForFiles = (
  target: HTMLElement | Document,
  add: (files: FileList) => void,
) => {
  const onDragOver = (e: Event) => {
    if ((e as DragEvent).dataTransfer?.types?.includes("Files")) {
      e.preventDefault();
    }
  };
  const onDrop = (e: Event) => {
    const { dataTransfer } = e as DragEvent;
    if (dataTransfer?.types?.includes("Files")) {
      e.preventDefault();
    }
    if (dataTransfer?.files && dataTransfer.files.length > 0) {
      add(dataTransfer.files);
    }
  };
  target.addEventListener("dragover", onDragOver);
  target.addEventListener("drop", onDrop);
  return () => {
    target.removeEventListener("dragover", onDragOver);
    target.removeEventListener("drop", onDrop);
  };
};

/** Accepts dropped files on the form, or anywhere when globalDrop is set. */
export const useFileDrop = (
  formRef: RefObject<HTMLFormElement | null>,
  add: (files: FileList) => void,
  globalDrop: boolean | undefined,
) => {
  useEffect(() => {
    const target = globalDrop ? document : formRef.current;
    if (!target) {
      return;
    }
    return listenForFiles(target, add);
  }, [add, globalDrop, formRef]);
};
