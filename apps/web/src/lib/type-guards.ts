export function isString(value: unknown): value is string {
  return typeof value === "string";
}

/** `typeof value === "object"`, so `null` passes as it does for the operator. */
export function isObjectType(value: unknown): value is object | null {
  return typeof value === "object";
}
