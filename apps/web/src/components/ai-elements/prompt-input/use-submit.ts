"use client";

import type { FormEvent, FormEventHandler } from "react";
import { useCallback } from "react";
import type { PromptInputControllerProps } from "./context";
import { type AttachmentFile, inlineBlobUrls } from "./files";
import type { PromptInputMessage } from "./prompt-input";

type SubmitOptions = {
  controller: PromptInputControllerProps | null;
  files: AttachmentFile[];
  clear: () => void;
  onSubmit: (
    message: PromptInputMessage,
    event: FormEvent<HTMLFormElement>,
  ) => void | Promise<void>;
};

export const usePromptSubmit = ({
  controller,
  files,
  clear,
  onSubmit,
}: SubmitOptions) => {
  const usingProvider = !!controller;

  return useCallback<FormEventHandler<HTMLFormElement>>(
    async (event) => {
      event.preventDefault();

      const form = event.currentTarget;
      const text = usingProvider
        ? controller.textInput.value
        : (() => {
            const formData = new FormData(form);
            return (formData.get("message") as string) || "";
          })();

      // Reset form immediately after capturing text to avoid race condition
      // where user input during async blob conversion would be lost
      if (!usingProvider) {
        form.reset();
      }

      try {
        const convertedFiles = await inlineBlobUrls(files);
        await onSubmit({ files: convertedFiles, text }, event);
        clear();
        if (usingProvider) {
          controller.textInput.clear();
        }
      } catch {
        // A failed submit keeps the draft so the user can retry.
      }
    },
    [usingProvider, controller, files, onSubmit, clear],
  );
};
