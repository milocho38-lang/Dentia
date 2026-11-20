# Confirmación de citas desde WhatsApp

- En Configuración → Odontólogos, el tratamiento del recordatorio se elige explícitamente: Dr., Dra. o sin título.
- Se mantiene el flujo manual: Dentia abre un mensaje preparado, el consultorio decide si lo envía. Para una cita futura programada, el mensaje incluye un enlace; no se usa la API de WhatsApp.
- El enlace se emite para una sola cita y vence al iniciar la cita o a los siete días, lo que ocurra primero. Volver a generar un mensaje reemplaza el enlace anterior. Cancelar, reprogramar o corregir el horario invalida el enlace previo. Los cambios de cita siguen a cargo del consultorio.
- El token aleatorio va en el fragmento de la URL y no aparece en la solicitud de la página, sus metadatos ni los registros de acceso por URL. Dentia guarda su hash y no lo incluye en el evento de auditoría. El enlace se debe compartir solo con el destinatario previsto: quien lo tenga puede confirmar esa cita.
- La página muestra solo día y hora en la zona de la sede, sin datos del paciente, nombre del profesional, motivo ni historia. Abrir la página o consultar sus detalles no confirma nada. Solo el botón envía la confirmación. Las confirmaciones repetidas no crean registros adicionales.
- Para una futura publicación, validar `PUBLIC_FRONTEND_URL` con HTTPS, la ruta `/confirmar-cita` y los endpoints bajo `/api/public/appointment-confirmation/` en el dominio de la aplicación. La migración `20261119_0060` es requisito. No registrar cuerpos de estas solicitudes en proxies.

Con citas programadas a la vista, Agenda consulta los cambios cada cinco segundos mientras está visible y tiene el foco, y consulta al volver a esa pestaña. La actualización conserva la fecha, los filtros y los formularios abiertos.

La agenda abre directamente la pantalla de compartir de WhatsApp (app o web) para evitar que la redirección de `wa.me` sustituya el emoji. Los enlaces de confirmación de una demo en `127.0.0.1` solo se prueban en ese mismo equipo; no son enlaces para compartir con pacientes.
