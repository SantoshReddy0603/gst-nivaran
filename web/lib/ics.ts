import { download } from "./utils";

function stamp(iso: string) {
  return iso.replace(/-/g, "");
}

function nextDay(iso: string) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10).replace(/-/g, "");
}

export function downloadIcs(opts: { form: string; due: string; ref?: string | null }) {
  const summary = `GST reply due: ${opts.form}${opts.ref ? " (" + opts.ref + ")" : ""}`;
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//GST Nivaran//EN",
    "CALSCALE:GREGORIAN",
    "BEGIN:VEVENT",
    `UID:${stamp(opts.due)}-${opts.ref ?? opts.form}@gst-nivaran`,
    `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").slice(0, 15)}Z`,
    `DTSTART;VALUE=DATE:${stamp(opts.due)}`,
    `DTEND;VALUE=DATE:${nextDay(opts.due)}`,
    `SUMMARY:${summary}`,
    "DESCRIPTION:Last day to reply to your GST notice. Review the reply with your CA before filing.",
    "BEGIN:VALARM",
    "TRIGGER:-P3D",
    "ACTION:DISPLAY",
    "DESCRIPTION:GST notice reply due in 3 days",
    "END:VALARM",
    "END:VEVENT",
    "END:VCALENDAR",
  ];
  download(`gst-reply-due-${opts.due}.ics`, lines.join("\r\n"), "text/calendar");
}
