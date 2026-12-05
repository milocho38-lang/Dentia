import type { Appointment } from "@/types/agenda";

export type AgendaSnapshot = {
  items: Appointment[];
  versions?: Record<string, string>;
};

export type AgendaChanges = {
  items: Appointment[];
  versions: Record<string, string>;
  removed_ids: string[];
};

export function applyAgendaChanges(snapshot: AgendaSnapshot, changes: AgendaChanges): AgendaSnapshot {
  if (!changes.items.length && !changes.removed_ids.length) return snapshot;

  const byId = new Map(snapshot.items.map((item) => [item.id, item]));
  const versions = { ...snapshot.versions, ...changes.versions };
  for (const id of changes.removed_ids) {
    byId.delete(id);
    delete versions[id];
  }
  for (const item of changes.items) byId.set(item.id, item);

  return {
    items: [...byId.values()].sort((first, second) =>
      Date.parse(first.starts_at) - Date.parse(second.starts_at) || first.id.localeCompare(second.id),
    ),
    versions,
  };
}

export function refreshOpenConfirmation(current: Appointment | null, items: Appointment[]) {
  // Update only the confirmation so an open form keeps any unsaved fields.
  if (!current || current.status !== "Programada") return current;
  const fresh = items.find((item) => item.id === current.id);
  if (fresh?.status !== "Confirmada" || fresh.confirmation_method !== "Enlace paciente") return current;
  return {
    ...current,
    status: fresh.status,
    confirmation_method: fresh.confirmation_method,
    confirmed_at: fresh.confirmed_at,
  };
}
