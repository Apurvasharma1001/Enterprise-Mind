export function isWholeNumber(value: unknown, minimum: number): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= minimum;
}

export function isText(value: unknown): value is string {
  return typeof value === "string" && value.trim() !== "";
}
