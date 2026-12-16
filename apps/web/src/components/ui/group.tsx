import type { ComponentProps } from "react";

export function Group(props: ComponentProps<"div">) {
  return <div role="group" {...props} />;
}
