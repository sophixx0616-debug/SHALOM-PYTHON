"""Appointment notification creation and agreed-time reminder checks."""

from datetime import datetime

from .extensions import db
from .models import Appointment, Notification
from .utils import format_date_es, format_time_es

REMINDER_KINDS = ("appointment_today", "appointment_soon", "appointment_at_time")


def _appointment_labels(appointment):
    service_name = appointment.service.name if appointment.service else "tu servicio"
    date_label = (
        format_date_es(appointment.date, "EEEE, d 'de' MMMM")
        if appointment.date
        else "la fecha acordada"
    )
    time_label = (
        format_time_es(appointment.time, "h:mm a")
        if appointment.time
        else "la hora acordada"
    )
    worker_label = f" con {appointment.worker}" if appointment.worker else ""
    return service_name, date_label, time_label, worker_label


def _add_notification(user_id, appointment_id, kind, title, message):
    notif = Notification(
        user_id=user_id,
        appointment_id=appointment_id,
        kind=kind,
        title=title,
        message=message,
        is_read=False,
    )
    db.session.add(notif)
    return notif


def notify_appointment_event(appointment, event_type):
    """Create a notification for the appointment owner when status or schedule changes."""
    if appointment is None or appointment.user_id is None:
        return None
    if appointment.user is not None and appointment.user.is_admin:
        return None

    service_name, date_label, time_label, worker_label = _appointment_labels(appointment)

    if event_type == "created":
        return _add_notification(
            appointment.user_id,
            appointment.id,
            "appointment_created",
            "Cita agendada",
            f"Tu cita de {service_name} quedó agendada para el {date_label} a la hora acordada: {time_label}{worker_label}.",
        )

    if event_type == "confirmed":
        return _add_notification(
            appointment.user_id,
            appointment.id,
            "appointment_confirmed",
            "Cita confirmada",
            f"Tu cita de {service_name} fue confirmada para el {date_label} a la hora acordada ({time_label}){worker_label}. ¡Te esperamos en SHALOM!",
        )

    if event_type == "completed":
        return _add_notification(
            appointment.user_id,
            appointment.id,
            "appointment_completed",
            "Cita completada",
            f"Tu cita de {service_name} del {date_label} a las {time_label} fue completada. ¡Gracias por elegir SHALOM!",
        )

    if event_type == "cancelled":
        return _add_notification(
            appointment.user_id,
            appointment.id,
            "appointment_cancelled",
            "Cita cancelada",
            f"Tu cita de {service_name} del {date_label} a las {time_label} fue cancelada.",
        )

    # Rescheduled or updated: clear old time-based reminders so they re-trigger at the new time.
    Notification.query.filter(
        Notification.appointment_id == appointment.id,
        Notification.kind.in_(REMINDER_KINDS),
    ).delete(synchronize_session=False)

    return _add_notification(
        appointment.user_id,
        appointment.id,
        "appointment_updated",
        "Cita actualizada",
        f"Tu cita de {service_name} quedó programada para el {date_label} a la hora acordada ({time_label}){worker_label}.",
    )


def sync_due_appointment_notifications(user, now=None):
    """Ensure reminders exist for today's appointments and agreed-time arrivals."""
    if user is None or not getattr(user, "is_authenticated", False) or user.is_admin:
        return False

    now = now or datetime.now()
    today = now.date()

    appointments = (
        Appointment.query.filter_by(user_id=user.id, date=today)
        .filter(Appointment.status.in_(["pendiente", "confirmada", "Pendiente", "Confirmada"]))
        .all()
    )
    if not appointments:
        return False

    created_any = False
    for appt in appointments:
        if appt.time is None:
            continue
        appt_dt = datetime.combine(appt.date, appt.time)
        diff_minutes = (appt_dt - now).total_seconds() / 60.0
        service_name, _, time_label, worker_label = _appointment_labels(appt)

        existing_kinds = {
            n.kind
            for n in Notification.query.filter_by(
                user_id=user.id, appointment_id=appt.id
            ).all()
        }

        # Exact agreed-time arrival (5 min before up to 15 min after the agreed time)
        if -15.0 <= diff_minutes <= 5.0 and "appointment_at_time" not in existing_kinds:
            _add_notification(
                user.id,
                appt.id,
                "appointment_at_time",
                "¡Es la hora de tu cita!",
                f"Tu cita de {service_name} es a la hora acordada ({time_label}){worker_label}. ¡Te esperamos en SHALOM Beauty Salon!",
            )
            created_any = True
        # Within 1 hour before the agreed time
        elif 5.0 < diff_minutes <= 60.0 and "appointment_soon" not in existing_kinds and "appointment_at_time" not in existing_kinds:
            _add_notification(
                user.id,
                appt.id,
                "appointment_soon",
                "Tu cita es pronto",
                f"Recuerda que tu cita de {service_name} es hoy a la hora acordada ({time_label}){worker_label}.",
            )
            created_any = True
        # Earlier on the same day (> 60 min remaining)
        elif diff_minutes > 60.0 and not existing_kinds.intersection(REMINDER_KINDS):
            _add_notification(
                user.id,
                appt.id,
                "appointment_today",
                "Tienes una cita hoy",
                f"Hoy tienes cita de {service_name} a la hora acordada: {time_label}{worker_label}.",
            )
            created_any = True

    if created_any:
        db.session.commit()
    return created_any
