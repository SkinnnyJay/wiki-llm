"use client";

import type { PropsWithChildren, RefObject } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type AttachmentsContext,
  PromptInputController,
  type PromptInputControllerProps,
  ProviderAttachmentsContext,
} from "./context";
import {
  type AttachmentFile,
  removeById,
  revokeAll,
  toAttachment,
} from "./files";

export type PromptInputProviderProps = PropsWithChildren<{
  initialInput?: string;
}>;

const useProviderFiles = () => {
  const [attachmentFiles, setAttachmentFiles] = useState<AttachmentFile[]>([]);

  const add = useCallback((files: File[] | FileList) => {
    const incoming = [...files];
    if (incoming.length === 0) {
      return;
    }

    setAttachmentFiles((prev) => [...prev, ...incoming.map(toAttachment)]);
  }, []);

  const remove = useCallback((id: string) => {
    setAttachmentFiles((prev) => removeById(prev, id));
  }, []);

  const clear = useCallback(() => {
    setAttachmentFiles((prev) => {
      revokeAll(prev);
      return [];
    });
  }, []);

  const attachmentsRef = useRef(attachmentFiles);

  useEffect(() => {
    attachmentsRef.current = attachmentFiles;
  }, [attachmentFiles]);

  useEffect(() => () => revokeAll(attachmentsRef.current), []);

  return { add, clear, files: attachmentFiles, remove };
};

/**
 * Optional global provider that lifts PromptInput state outside of PromptInput.
 * If you don't use it, PromptInput stays fully self-managed.
 */
export const PromptInputProvider = ({
  initialInput: initialTextInput = "",
  children,
}: PromptInputProviderProps) => {
  const [textInput, setTextInput] = useState(initialTextInput);
  const clearInput = useCallback(() => setTextInput(""), []);

  const { add, clear, files, remove } = useProviderFiles();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const openRef = useRef<() => void>(() => {});

  const openFileDialog = useCallback(() => {
    openRef.current?.();
  }, []);

  const attachments = useMemo<AttachmentsContext>(
    () => ({
      add,
      clear,
      fileInputRef,
      files,
      openFileDialog,
      remove,
    }),
    [files, add, remove, clear, openFileDialog],
  );

  const __registerFileInput = useCallback(
    (ref: RefObject<HTMLInputElement | null>, open: () => void) => {
      fileInputRef.current = ref.current;
      openRef.current = open;
    },
    [],
  );

  const controller = useMemo<PromptInputControllerProps>(
    () => ({
      __registerFileInput,
      attachments,
      textInput: {
        clear: clearInput,
        setInput: setTextInput,
        value: textInput,
      },
    }),
    [textInput, clearInput, attachments, __registerFileInput],
  );

  return (
    <PromptInputController.Provider value={controller}>
      <ProviderAttachmentsContext.Provider value={attachments}>
        {children}
      </ProviderAttachmentsContext.Provider>
    </PromptInputController.Provider>
  );
};
