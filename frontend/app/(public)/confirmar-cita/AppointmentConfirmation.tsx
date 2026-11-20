"use client";

import { useEffect, useRef, useState } from "react";

type Confirmation = { confirmed: boolean; date: string; time: string };

async function appointmentRequest(
  action: "details" | "confirm",
  token: string,
  signal?: AbortSignal,
): Promise<Confirmation | null> {
  const response = await fetch(`/api/public/appointment-confirmation/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
    cache: "no-store",
    credentials: "omit",
    signal,
  });
  if (response.status === 404 || response.status === 422) return null;
  if (!response.ok) throw new Error("No se pudo consultar la cita");
  return response.json();
}

export function AppointmentConfirmation() {
  const [appointment, setAppointment] = useState<Confirmation | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "unavailable" | "error">("loading");
  const [submitting, setSubmitting] = useState(false);
  const [submitFailed, setSubmitFailed] = useState(false);
  const inFlight = useRef(false);
  const token = useRef("");

  useEffect(() => {
    token.current = window.location.hash.slice(1);
    const controller = new AbortController();
    // No request from link previews can change the appointment.
    Promise.resolve().then(async () => {
      if (controller.signal.aborted) return;
      if (!/^[A-Za-z0-9_-]{43}$/.test(token.current)) {
        setState("unavailable");
        return;
      }
      try {
        const result = await appointmentRequest("details", token.current, controller.signal);
        if (controller.signal.aborted) return;
        setAppointment(result);
        setState(result ? "ready" : "unavailable");
      } catch {
        if (!controller.signal.aborted) setState("error");
      }
    });
    return () => controller.abort();
  }, []);

  async function confirm() {
    if (!appointment || appointment.confirmed || inFlight.current) return;
    inFlight.current = true;
    setSubmitting(true);
    setSubmitFailed(false);
    try {
      const result = await appointmentRequest("confirm", token.current);
      setAppointment(result);
      setState(result ? "ready" : "unavailable");
    } catch {
      setSubmitFailed(true);
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-lg items-center px-5 py-12">
      <section className="w-full space-y-5 rounded-xl border border-slate-200 bg-white p-6 text-slate-900 shadow-sm sm:p-8">
        <h1 className="text-2xl font-semibold">Confirmar cita</h1>
        <div aria-live="polite" className="space-y-2">
          {state === "loading" && <p>Consultando tu cita…</p>}
          {state === "unavailable" && (
            <p>Este enlace ya no está disponible. Escríbenos por WhatsApp para revisar tu cita.</p>
          )}
          {state === "error" && (
            <p>No pudimos consultar tu cita. Recarga la página para intentar de nuevo.</p>
          )}
          {appointment && state === "ready" && (
            <>
              <p>Cita: {appointment.date} a las {appointment.time} (hora del consultorio).</p>
              {appointment.confirmed && <p className="font-semibold text-emerald-800">Tu cita ya está confirmada.</p>}
            </>
          )}
          {submitFailed && <p>No pudimos confirmar tu cita. Vuelve a intentarlo.</p>}
        </div>
        {state === "ready" && appointment && !appointment.confirmed && (
          <button
            type="button"
            onClick={confirm}
            disabled={submitting}
            className="min-h-11 w-full rounded-md bg-emerald-700 px-5 py-3 font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
          >
            {submitting ? "Confirmando…" : "Confirmar mi cita"}
          </button>
        )}
      </section>
    </main>
  );
}
