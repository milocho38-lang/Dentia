import type { Metadata } from "next";
import { AppointmentConfirmation } from "./AppointmentConfirmation";

export const metadata: Metadata = {
  title: "Confirmar cita",
  robots: { index: false, follow: false },
};

export default function AppointmentConfirmationPage() {
  return <AppointmentConfirmation />;
}
