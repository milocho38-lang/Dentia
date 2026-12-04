import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { CalendarImpl, DateEnv } from "@fullcalendar/core/internal";

const component = readFileSync(
  new URL("../components/agenda/AgendaView.tsx", import.meta.url),
  "utf8",
);
assert.match(component, /setDate\(calendar\.formatIso\(calendar\.getDate\(\), true\)\)/);

for (const timeZone of ["America/Santiago", "America/Bogota"]) {
  const dateEnv = new DateEnv({
    timeZone,
    calendarSystem: "gregory",
    locale: { week: { dow: 0, doy: 4 }, options: {} },
  });
  const pickerDate = "2026-12-03";
  const marker = dateEnv.createMarker(pickerDate);
  const calendar = Object.create(CalendarImpl.prototype);
  calendar.getCurrentData = () => ({ dateEnv, currentDate: marker });
  const oldConversion = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(calendar.getDate());
  assert.equal(oldConversion, "2026-12-02", "reproduce the double conversion");
  assert.equal(calendar.formatIso(calendar.getDate(), true), pickerDate);
  assert.equal(
    calendar.formatIso(calendar.getDate(), true),
    dateEnv.formatIso(marker, { omitTime: true }),
    "picker and calendar grid use the same civil date",
  );
}

console.log("agenda-calendar-date-tests OK");
