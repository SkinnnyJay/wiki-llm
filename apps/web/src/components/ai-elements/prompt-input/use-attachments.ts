"use client";

import type { ChangeEventHandler, RefObject } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AttachmentsContext, PromptInputControllerProps } from "./context";
import {
  type AttachmentFile,
  type AttachmentLimits,
  acceptedFiles,
  capFiles,
  removeById,
  revokeAll,
  toAttachment,
} from "./files";

const useLocalAdd = (
  setItems: (update: (prev: AttachmentFile[]) => AttachmentFile[]) => void,
  { accept, maxFiles, maxFileSize, onError }: AttachmentLimits,
) =>
  useCallback(
    (fileList: File[] | FileList) => {
      const limits = { accept, maxFiles, maxFileSize, onError };
      const sized = acceptedFiles(fileList, limits);
      if (!sized) {
        return;
      }
      setItems((prev) => {
        const capped = capFiles(sized, prev.length, limits);
        return [...prev, ...capped.map(toAttachment)];
      });
    },
    [setItems, accept, maxFiles, maxFileSize, onError],
  );

const useProviderAdd = (
  controller: PromptInputControllerProps | null,
  currentCount: number,
  { accept, maxFiles, maxFileSize, onError }: AttachmentLimits,
) =>
  useCallback(
    (fileList: File[] | FileList) => {
      const limits = { accept, maxFiles, maxFileSize, onError };
      const sized = acceptedFiles(fileList, limits);
      if (!sized) {
        return;
      }
      const capped = capFiles(sized, currentCount, limits);
      if (capped.length > 0) {
        controller?.attachments.add(capped);
      }
    },
    [accept, maxFileSize, maxFiles, onError, currentCount, controller],
  );

const useRevokeOnUnmount = (files: AttachmentFile[], isOwner: boolean) => {
  const filesRef = useRef(files);

  useEffect(() => {
    filesRef.current = files;
  }, [files]);

  useEffect(
    () => () => {
      if (isOwner) {
        revokeAll(filesRef.current);
      }
    },
    [isOwner],
  );
};

/** Attachment state, owned locally or delegated to PromptInputProvider. */
export const useAttachments = (
  controller: PromptInputControllerProps | null,
  inputRef: RefObject<HTMLInputElement | null>,
  limits: AttachmentLimits,
) => {
  const usingProvider = !!controller;
  const [items, setItems] = useState<AttachmentFile[]>([]);
  const files = usingProvider ? controller.attachments.files : items;

  const addLocal = useLocalAdd(setItems, limits);
  const addWithProviderValidation = useProviderAdd(
    controller,
    files.length,
    limits,
  );
  const removeLocal = useCallback(
    (id: string) => setItems((prev) => removeById(prev, id)),
    [],
  );
  const openFileDialogLocal = useCallback(() => {
    inputRef.current?.click();
  }, [inputRef]);

  const clearAttachments = useCallback(
    () =>
      usingProvider
        ? controller?.attachments.clear()
        : setItems((prev) => {
            revokeAll(prev);
            return [];
          }),
    [usingProvider, controller],
  );

  const add = usingProvider ? addWithProviderValidation : addLocal;
  const remove = usingProvider ? controller.attachments.remove : removeLocal;
  const openFileDialog = usingProvider
    ? controller.attachments.openFileDialog
    : openFileDialogLocal;

  useEffect(() => {
    if (!usingProvider) {
      return;
    }
    controller.__registerFileInput(inputRef, () => inputRef.current?.click());
  }, [usingProvider, controller, inputRef]);

  useRevokeOnUnmount(files, !usingProvider);

  const context = useMemo<AttachmentsContext>(
    () => ({
      add,
      clear: clearAttachments,
      fileInputRef: inputRef,
      files: files.map((item) => ({ ...item, id: item.id })),
      openFileDialog,
      remove,
    }),
    [files, add, remove, clearAttachments, openFileDialog, inputRef],
  );

  const handleChange: ChangeEventHandler<HTMLInputElement> = useCallback(
    (event) => {
      if (event.currentTarget.files) {
        add(event.currentTarget.files);
      }
      event.currentTarget.value = "";
    },
    [add],
  );

  return { add, clearAttachments, context, files, handleChange };
};
