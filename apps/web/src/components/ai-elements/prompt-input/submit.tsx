"use client";

import type { ChatStatus } from "ai";
import { CornerDownLeftIcon, SquareIcon, XIcon } from "lucide-react";
import type { ComponentProps, MouseEvent } from "react";
import { useCallback } from "react";
import { InputGroupButton } from "@/components/ui/input-group";
import { Spinner } from "@/components/ui/spinner";
import {
  STREAMING_STATUS,
  SUBMITTED_STATUS,
} from "@/lib/constants/agent-protocol";
import { STATUS_ERROR } from "@/lib/constants/desk-status";
import {
  BUTTON_TYPE,
  DEFAULT_VARIANT,
  ICON_SIZE_CLASS,
  SMALL_ICON_SIZE,
} from "@/lib/constants/ui";
import { cn } from "@/lib/utils";

export type PromptInputSubmitProps = ComponentProps<typeof InputGroupButton> & {
  status?: ChatStatus;
  onStop?: () => void;
};

export const PromptInputSubmit = ({
  className,
  variant = DEFAULT_VARIANT,
  size = SMALL_ICON_SIZE,
  status,
  onStop,
  onClick,
  children,
  ...props
}: PromptInputSubmitProps) => {
  const isGenerating =
    status === SUBMITTED_STATUS || status === STREAMING_STATUS;

  let Icon = <CornerDownLeftIcon className={ICON_SIZE_CLASS} />;

  if (status === SUBMITTED_STATUS) {
    Icon = <Spinner />;
  } else if (status === STREAMING_STATUS) {
    Icon = <SquareIcon className={ICON_SIZE_CLASS} />;
  } else if (status === STATUS_ERROR) {
    Icon = <XIcon className={ICON_SIZE_CLASS} />;
  }

  const handleClick = useCallback(
    (e: MouseEvent<HTMLButtonElement>) => {
      if (isGenerating && onStop) {
        e.preventDefault();
        onStop();
        return;
      }
      onClick?.(e);
    },
    [isGenerating, onStop, onClick],
  );

  return (
    <InputGroupButton
      aria-label={isGenerating ? "Stop" : "Submit"}
      className={cn(className)}
      onClick={handleClick}
      size={size}
      type={isGenerating && onStop ? BUTTON_TYPE : "submit"}
      variant={variant}
      {...props}
    >
      {children ?? Icon}
    </InputGroupButton>
  );
};
