import assert from "node:assert/strict";
import { applyAgendaChanges, refreshOpenConfirmation } from "../lib/agendaRefresh.ts";

const first = { id: "first", starts_at: "2026-12-10T10:00:00Z", status: "Programada", notes: "local" };
const second = { id: "second", starts_at: "2026-12-10T11:00:00Z", status: "Programada" };
const confirmed = {
  ...first,
  notes: "server",
  status: "Confirmada",
  confirmation_method: "Enlace paciente",
  confirmed_at: "2026-12-09T10:00:00Z",
};
const newEvent = { id: "new", starts_at: "2026-12-10T09:00:00Z", status: "Programada" };
const snapshot = { items: [first, second], versions: { first: "one", second: "two" } };

assert.equal(applyAgendaChanges(snapshot, { items: [], versions: {}, removed_ids: [] }), snapshot);
const changes = { items: [confirmed, newEvent], versions: { first: "next", new: "three" }, removed_ids: ["second"] };
assert.deepEqual(applyAgendaChanges(snapshot, changes), {
  items: [newEvent, confirmed], versions: { first: "next", new: "three" },
});
assert.deepEqual(snapshot.items, [first, second]);
assert.equal(refreshOpenConfirmation(first, [second]), first);
assert.equal(refreshOpenConfirmation(first, [{ ...confirmed, confirmation_method: "Llamada" }]), first);
assert.deepEqual(refreshOpenConfirmation(first, [confirmed]), { ...confirmed, notes: "local" });
console.log("Agenda delta updates, removals, order and open confirmation passed");
