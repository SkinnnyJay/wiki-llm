"use client";

import type {
  ChangeEvent,
  ClipboardEventHandler,
  ComponentProps,
  KeyboardEventHandler,
} from "react";
import { useCallback, useState } from "react";
import { InputGroupTextarea } from "@/components/ui/input-group";
import { FILE_KIND } from "@/lib/constants/ui";
import { cn } from "@/lib/utils";
import {
  type AttachmentsContext,
  useOptionalPromptInputController,
  usePromptInputAttachments,
} from "./context";

export type PromptInputTextareaProps = ComponentProps<
  typeof InputGroupTextarea
>;

const submitOnEnter = (
  e: Parameters<KeyboardEventHandler<HTMLTextAreaElement>>[0],
  isComposing: boolean,
) => {
  if (isComposing || e.nativeEvent.isComposing || e.shiftKey) {
    return;
  }
  e.preventDefault();

  const { form } = e.currentTarget;
  const submitButton = form?.querySelector(
    'button[type="submit"]',
  ) as HTMLButtonElement | null;
  if (submitButton?.disabled) {
    return;
  }

  form?.requestSubmit();
};

const useTextareaKeyDown = (
  onKeyDown: KeyboardEventHandler<HTMLTextAreaElement> | undefined,
  isComposing: boolean,
  attachments: AttachmentsContext,
) => {
  return useCallback<KeyboardEventHandler<HTMLTextAreaElement>>(
    (e) => {
      onKeyDown?.(e);

      if (e.defaultPrevented) {
        return;
      }

      if (e.key === "Enter") {
        submitOnEnter(e, isComposing);
      }

      if (
        e.key === "Backspace" &&
        e.currentTarget.value === "" &&
        attachments.files.length > 0
      ) {
        e.preventDefault();
        const lastAttachment = attachments.files.at(-1);
        if (lastAttachment) {
          attachments.remove(lastAttachment.id);
        }
      }
    },
    [onKeyDown, isComposing, attachments],
  );
};

const useFilePaste = (attachments: AttachmentsContext) => {
  return useCallback<ClipboardEventHandler<HTMLTextAreaElement>>(
    (event) => {
      const items = event.clipboardData?.items;

      if (!items) {
        return;
      }

      const files: File[] = [];

      for (const item of items) {
        if (item.kind === FILE_KIND) {
          const file = item.getAsFile();
          if (file) {
            files.push(file);
          }
        }
      }

      if (files.length > 0) {
        event.preventDefault();
        attachments.add(files);
      }
    },
    [attachments],
  );
};

export const PromptInputTextarea = ({
  onChange,
  onKeyDown,
  className,
  placeholder = "What would you like to know?",
  ...props
}: PromptInputTextareaProps) => {
  const controller = useOptionalPromptInputController();
  const attachments = usePromptInputAttachments();
  const [isComposing, setIsComposing] = useState(false);

  const handleKeyDown = useTextareaKeyDown(onKeyDown, isComposing, attachments);
  const handlePaste = useFilePaste(attachments);

  const handleCompositionEnd = useCallback(() => setIsComposing(false), []);
  const handleCompositionStart = useCallback(() => setIsComposing(true), []);

  const controlledProps = controller
    ? {
        onChange: (e: ChangeEvent<HTMLTextAreaElement>) => {
          controller.textInput.setInput(e.currentTarget.value);
          onChange?.(e);
        },
        value: controller.textInput.value,
      }
    : {
        onChange,
      };

  return (
    <InputGroupTextarea
      className={cn("field-sizing-content max-h-48 min-h-16", className)}
      name="message"
      onCompositionEnd={handleCompositionEnd}
      onCompositionStart={handleCompositionStart}
      onKeyDown={handleKeyDown}
      onPaste={handlePaste}
      placeholder={placeholder}
      {...props}
      {...controlledProps}
    />
  );
};
