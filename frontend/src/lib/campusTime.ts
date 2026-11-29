const campusZone = "Asia/Kolkata";
const localDate = new Intl.DateTimeFormat("en-CA", {
  timeZone: campusZone, year: "numeric", month: "2-digit", day: "2-digit",
});

export function campusDateInput(value: Date) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: campusZone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(value);
  const get = (name: Intl.DateTimeFormatPartTypes) => parts.find((part) => part.type === name)?.value;
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

export function campusTime(value: string, relative = false) {
  const when = new Date(value);
  const today = Date.now();
  const day = relative && localDate.format(when) === localDate.format(today) ? "Today"
    : relative && localDate.format(when) === localDate.format(today + 86_400_000) ? "Tomorrow"
    : new Intl.DateTimeFormat("en-IN", {
      timeZone: campusZone, weekday: "short", day: "numeric", month: "short", ...(relative ? {} : { year: "numeric" }),
    }).format(when);
  const time = new Intl.DateTimeFormat("en-IN", {
    timeZone: campusZone, hour: "numeric", minute: "2-digit", hour12: true,
  }).format(when);
  return `${day} · ${time} IST`;
}
