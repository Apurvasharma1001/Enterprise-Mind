import { describeDay, describeDistance } from "@/lib/dates";

/** A day and how long ago it was: "4 Dec 2026, 23 days ago". It breaks only after the comma. */
export function Day({ moment }: { moment: string }) {
  return (
    <time dateTime={moment}>
      <span className="whitespace-nowrap">{describeDay(moment)},</span>{" "}
      <span className="whitespace-nowrap">{describeDistance(moment)}</span>
    </time>
  );
}
