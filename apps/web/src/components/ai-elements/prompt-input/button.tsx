"use client";

import type { ComponentProps, ReactNode } from "react";
import { Children } from "react";
import { InputGroupButton } from "@/components/ui/input-group";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  BUTTON_TYPE,
  GHOST_VARIANT,
  SMALL_ICON_SIZE,
} from "@/lib/constants/ui";
import { isString } from "@/lib/type-guards";
import { cn } from "@/lib/utils";

export type PromptInputButtonTooltip =
  | string
  | {
      content: ReactNode;
      shortcut?: string;
      side?: ComponentProps<typeof TooltipContent>["side"];
    };

export type PromptInputButtonProps = ComponentProps<typeof InputGroupButton> & {
  tooltip?: PromptInputButtonTooltip;
};

export const PromptInputButton = ({
  variant = GHOST_VARIANT,
  className,
  size,
  tooltip,
  ...props
}: PromptInputButtonProps) => {
  const newSize =
    size ?? (Children.count(props.children) > 1 ? "sm" : SMALL_ICON_SIZE);

  const button = (
    <InputGroupButton
      className={cn(className)}
      size={newSize}
      type={BUTTON_TYPE}
      variant={variant}
      {...props}
    />
  );

  if (!tooltip) {
    return button;
  }

  const tooltipContent = isString(tooltip) ? tooltip : tooltip.content;
  const shortcut = isString(tooltip) ? undefined : tooltip.shortcut;
  const side = isString(tooltip) ? "top" : (tooltip.side ?? "top");

  return (
    <Tooltip>
      <TooltipTrigger asChild>{button}</TooltipTrigger>
      <TooltipContent side={side}>
        {tooltipContent}
        {shortcut && (
          <span className="ml-2 text-muted-foreground">{shortcut}</span>
        )}
      </TooltipContent>
    </Tooltip>
  );
};
