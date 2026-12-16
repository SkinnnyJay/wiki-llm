"use client";

import type { FileUIPart } from "ai";
import type { FormEvent, HTMLAttributes, RefObject } from "react";
import { useCallback, useEffect, useRef } from "react";
import { InputGroup } from "@/components/ui/input-group";
import { FILE_KIND, HIDDEN_CLASS } from "@/lib/constants/ui";
import { cn } from "@/lib/utils";
import {
  LocalAttachmentsContext,
  LocalReferencedSourcesContext,
  useOptionalPromptInputController,
} from "./context";
import type { PromptInputError } from "./files";
import { useAttachments } from "./use-attachments";
import { useFileDrop } from "./use-file-drop";
import { useReferencedSources } from "./use-referenced-sources";
import { usePromptSubmit } from "./use-submit";

export interface PromptInputMessage {
  text: string;
  files: FileUIPart[];
}

export type PromptInputProps = Omit<
  HTMLAttributes<HTMLFormElement>,
  "onSubmit" | "onError"
> & {
  accept?: string;
  multiple?: boolean;
  globalDrop?: boolean;
  syncHiddenInput?: boolean;
  maxFiles?: number;
  maxFileSize?: number;
  onError?: (err: PromptInputError) => void;
  onSubmit: (
    message: PromptInputMessage,
    event: FormEvent<HTMLFormElement>,
  ) => void | Promise<void>;
};

const useHiddenInputSync = (
  inputRef: RefObject<HTMLInputElement | null>,
  fileCount: number,
  enabled: boolean | undefined,
) => {
  useEffect(() => {
    if (enabled && inputRef.current && fileCount === 0) {
      inputRef.current.value = "";
    }
  }, [fileCount, enabled, inputRef]);
};

export const PromptInput = ({
  className,
  accept,
  multiple,
  globalDrop,
  syncHiddenInput,
  maxFiles,
  maxFileSize,
  onError,
  onSubmit,
  children,
  ...props
}: PromptInputProps) => {
  const controller = useOptionalPromptInputController();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const formRef = useRef<HTMLFormElement | null>(null);

  const attachments = useAttachments(controller, inputRef, {
    accept,
    maxFileSize,
    maxFiles,
    onError,
  });
  const { add, clearAttachments, files, handleChange } = attachments;
  const sources = useReferencedSources();
  const { clearReferencedSources } = sources;

  const clear = useCallback(() => {
    clearAttachments();
    clearReferencedSources();
  }, [clearAttachments, clearReferencedSources]);

  useHiddenInputSync(inputRef, files.length, syncHiddenInput);
  useFileDrop(formRef, add, globalDrop);
  const handleSubmit = usePromptSubmit({ clear, controller, files, onSubmit });

  const inner = (
    <>
      <input
        accept={accept}
        aria-label="Upload files"
        className={HIDDEN_CLASS}
        multiple={multiple}
        onChange={handleChange}
        ref={inputRef}
        title="Upload files"
        type={FILE_KIND}
      />
      <form
        className={cn("w-full", className)}
        onSubmit={handleSubmit}
        ref={formRef}
        {...props}
      >
        <InputGroup className="overflow-hidden">{children}</InputGroup>
      </form>
    </>
  );

  const withReferencedSources = (
    <LocalReferencedSourcesContext.Provider value={sources.context}>
      {inner}
    </LocalReferencedSourcesContext.Provider>
  );

  return (
    <LocalAttachmentsContext.Provider value={attachments.context}>
      {withReferencedSources}
    </LocalAttachmentsContext.Provider>
  );
};
