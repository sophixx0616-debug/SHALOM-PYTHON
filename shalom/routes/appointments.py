"""Appointment booking, editing, cancellation and status workflow."""

import unicodedata
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Appointment, LoyaltyCard, Service, Specialist, User
from ..utils import (
    CLOSING_TIME,
    OPENING_TIME,
    has_conflict,
    validate_business_hours,
)
from ..validators import (
    parse_date_field,
    parse_time_field,
    validate_optional,
)

bp = Blueprint("appointments", __name__, url_prefix="/appointments")

VALID_STATUSES = ("pendiente", "confirmada", "cancelada", "completada")

# Categorías de servicio que puede atender cada grupo de especialidad.
CATEGORY_GROUPS = {
    "hair": ("Cabello", "Color", "Tratamientos capilares", "Extensiones"),
    "nails": ("Uñas",),
    "facial": ("Facial", "Depilación"),
    "lashes": ("Cejas y pestañas",),
    "makeup": ("Maquillaje",),
}

SPECIALTY_KEYWORDS = (
    (("cabello", "peluquer", "color", "extension", "capilar", "estilist"), "hair"),
    (("mano", "pie", "una", "manicur", "pedicur", "nail"), "nails"),
    (("facial", "estetic", "piel", "depila"), "facial"),
    (("pestan", "ceja", "mirada", "lash"), "lashes"),
    (("maquill", "makeup", "visaj"), "makeup"),
)


def _normalize(value):
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.strip().lower()


def _specialist_categories(specialty):
    """Return the service categories a specialist can handle.

    Unknown specialties return an empty list, which means "no restriction".
    """
    text = _normalize(specialty)
    groups = [
        group
        for keywords, group in SPECIALTY_KEYWORDS
        if any(keyword in text for keyword in keywords)
    ]
    categories = []
    for group in groups:
        for category in CATEGORY_GROUPS[group]:
            if category not in categories:
                categories.append(category)
    return categories


def _context_specialists():
    specialists = Specialist.query.all()
    categories = {
        specialist.id: _specialist_categories(specialist.specialty)
        for specialist in specialists
    }
    return specialists, categories


def _admin(user=None):
    user = user or current_user
    return user.role is not None and (user.role.name or "").lower() == "admin"


def _award_loyalty_stamp(appointment):
    """Give one stamp for a confirmed/completed appointment, only once."""
    if appointment is None or appointment.user is None:
        return False, False
    if appointment.user.is_admin:
        return False, False
    if appointment.loyalty_stamped_at is not None:
        return False, False

    card = LoyaltyCard.query.filter_by(user_id=appointment.user_id).first()
    if card is None:
        card = LoyaltyCard(user=appointment.user, stamps=0, available_rewards=0)
        db.session.add(card)
        db.session.flush()

    rewards_before = card.available_rewards
    card.add_stamp()
    appointment.loyalty_stamped_at = datetime.now()
    return True, card.available_rewards > rewards_before


def _revoke_loyalty_stamp(appointment):
    """Undo the stamp when an appointment stops counting for loyalty."""
    if appointment is None or appointment.user is None:
        return False
    if appointment.loyalty_stamped_at is None:
        return False

    card = LoyaltyCard.query.filter_by(user_id=appointment.user_id).first()
    appointment.loyalty_stamped_at = None
    if card is None:
        return False
    card.remove_stamp()
    return True


def _create_context(form=None, errors=None):
    specialists, specialist_categories = _context_specialists()
    return {
        "isAdmin": _admin(),
        "services": Service.query.filter_by(status=True).all(),
        "specialists": specialists,
        "specialist_categories": specialist_categories,
        "clients": [u for u in User.query.all() if not _admin(u)] if _admin() else [],
        "openingTime": OPENING_TIME,
        "closingTime": CLOSING_TIME,
        "today": date.today(),
        "form": form or {},
        "errors": errors or {},
    }


def _edit_context(appointment, form=None, errors=None):
    specialists, specialist_categories = _context_specialists()
    return {
        "appointment": appointment,
        "services": Service.query.filter_by(status=True).all(),
        "specialists": specialists,
        "specialist_categories": specialist_categories,
        "openingTime": OPENING_TIME,
        "closingTime": CLOSING_TIME,
        "today": date.today(),
        "isAdmin": _admin(),
        "form": form or {},
        "errors": errors or {},
    }


def _form_values():
    return {
        "service_id": request.form.get("service_id") or "",
        "date": request.form.get("date") or "",
        "time": request.form.get("time") or "",
        "worker": request.form.get("worker") or "",
        "user_id": request.form.get("user_id") or "",
        "status": request.form.get("status") or "",
    }


def _validate(form, errors):
    service = None
    service_id = form["service_id"]
    if not service_id:
        errors["service_id"] = "Selecciona un servicio."
    elif not service_id.isdigit():
        errors["service_id"] = "El servicio seleccionado no es válido."
    else:
        service = db.session.get(Service, int(service_id))
        if service is None:
            errors["service_id"] = "El servicio seleccionado no existe."

    appointment_date = parse_date_field(form["date"], errors, "date", "La fecha")
    appointment_time = parse_time_field(form["time"], errors, "time", "La hora")
    form["worker"] = validate_optional(
        form["worker"], "La especialista", errors, "worker"
    )
    return service, appointment_date, appointment_time


def _specialist_handles_service(specialist, service):
    if service is None:
        return True
    categories = _specialist_categories(specialist.specialty)
    if not categories:
        return True
    category = _normalize(service.category)
    if not category:
        return True
    if category in {_normalize(item) for item in categories}:
        return True
    # Especialistas en peinados también pueden atender los servicios de peinado.
    return "peinado" in _normalize(service.name) and "peinado" in _normalize(specialist.specialty)


def _validate_specialist_match(form, errors, service):
    """Reject a specialist that does not belong to the selected service."""
    if service is None or "service_id" in errors:
        return
    worker = (form.get("worker") or "").strip()
    if not worker:
        return
    specialist = Specialist.query.filter_by(name=worker).first()
    if specialist is None:
        return
    if not _specialist_categories(specialist.specialty):
        return
    if not _specialist_handles_service(specialist, service):
        errors["worker"] = (
            "La especialista seleccionada no corresponde al servicio elegido. "
            "Elige una especialista acorde al servicio."
        )


def _slot_errors(form, errors, service, appointment_date, appointment_time, appointment_id=None):
    if service is None or appointment_date is None or appointment_time is None:
        return
    if "time" in errors or "date" in errors:
        return
    duration = service.duration if service.duration and service.duration > 0 else 30
    business_error = validate_business_hours(appointment_date, appointment_time, duration)
    if business_error:
        errors["time"] = business_error
        return
    end_time = (
        datetime.combine(appointment_date, appointment_time) + timedelta(minutes=duration)
    ).time()
    if has_conflict(
        appointment_date,
        appointment_time,
        end_time,
        form["worker"] or None,
        Appointment.query.all(),
        appointment_id,
    ):
        errors["time"] = "El horario seleccionado ya está ocupado. Elige otra hora."


@bp.route("")
@login_required
def index():
    if _admin():
        appointments = Appointment.query.order_by(Appointment.date.desc(), Appointment.time.desc()).all()
        return render_template("appointments/index.html", isAdmin=True, appointments=appointments)

    citas = (
        Appointment.query.filter_by(user_id=current_user.id)
        .order_by(Appointment.date.desc(), Appointment.time.desc())
        .all()
    )
    today = date.today()
    proximas = [c for c in citas if c.date is not None and c.date >= today and (c.status or "").lower() != "cancelada"]
    proximas.sort(key=lambda c: (c.date, c.time is None, c.time))
    historial = [
        c for c in citas
        if c.date is None or c.date < today or (c.status or "").lower() == "cancelada"
    ]
    historial.sort(key=lambda c: (c.date is None, c.date, c.time is None, c.time), reverse=True)

    return render_template(
        "appointments/index.html",
        isAdmin=False,
        appointments=citas,
        proximasCitas=proximas,
        historialCitas=historial,
    )


@bp.route("/create")
@login_required
def create():
    return render_template("appointments/create.html", **_create_context())


@bp.route("", methods=["POST"])
@login_required
def store():
    user = current_user
    if _admin() and request.form.get("user_id"):
        selected = db.session.get(User, int(request.form["user_id"]))
        if selected is None:
            abort(404)
        user = selected

    errors = {}
    form = _form_values()
    service, appointment_date, appointment_time = _validate(form, errors)
    _validate_specialist_match(form, errors, service)
    _slot_errors(form, errors, service, appointment_date, appointment_time)

    if errors:
        return render_template("appointments/create.html", **_create_context(form, errors))

    appointment = Appointment(
        user=user,
        service=service,
        date=appointment_date,
        time=appointment_time,
        worker=form["worker"] or None,
        status="pendiente",
    )
    db.session.add(appointment)
    db.session.commit()

    flash("Cita creada correctamente.", "success")
    return redirect("/appointments")


@bp.route("/calendar")
@login_required
def calendar():
    appointments = Appointment.query.order_by(Appointment.date.asc(), Appointment.time.asc()).all()
    events = []
    for appointment in appointments:
        title = "Cita"
        if appointment.service is not None:
            title = appointment.service.name
            if appointment.user is not None:
                title += " - " + (appointment.user.name or "")
        events.append(
            {
                "title": title,
                "start": f"{appointment.date.isoformat()}T{appointment.time.strftime('%H:%M')}",
            }
        )
    return render_template("appointments/calendar.html", appointments=appointments, events=events)


@bp.route("/<int:appointment_id>/edit")
@login_required
def edit(appointment_id):
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        abort(404)
    if not _admin() and appointment.user_id != current_user.id:
        return redirect("/appointments")

    form = {
        "service_id": appointment.service_id,
        "date": appointment.date.isoformat() if appointment.date else "",
        "time": appointment.time.strftime("%H:%M") if appointment.time else "",
        "worker": appointment.worker or "",
        "status": appointment.status or "",
    }
    return render_template(
        "appointments/edit.html", **_edit_context(appointment, form)
    )


@bp.route("/<int:appointment_id>", methods=["POST"])
@login_required
def update(appointment_id):
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        abort(404)
    if not _admin() and appointment.user_id != current_user.id:
        return redirect("/appointments")

    errors = {}
    form = _form_values()
    service, appointment_date, appointment_time = _validate(form, errors)
    _validate_specialist_match(form, errors, service)
    _slot_errors(
        form, errors, service, appointment_date, appointment_time, appointment.id
    )

    if errors:
        return render_template(
            "appointments/edit.html", **_edit_context(appointment, form, errors)
        )

    status = form["status"]
    if _admin() and status and status not in VALID_STATUSES:
        errors["status"] = "El estado seleccionado no es válido."
        return render_template(
            "appointments/edit.html", **_edit_context(appointment, form, errors)
        )

    appointment.service = service
    appointment.date = appointment_date
    appointment.time = appointment_time
    appointment.worker = form["worker"] or None

    awarded = False
    reward_ready = False
    revoked = False
    if _admin() and status:
        appointment.status = status
        if status in ("confirmada", "completada"):
            awarded, reward_ready = _award_loyalty_stamp(appointment)
        else:
            revoked = _revoke_loyalty_stamp(appointment)

    db.session.commit()

    if reward_ready:
        flash(
            "Cita actualizada. La tarjeta se completó y la clienta tiene un servicio gratuito.",
            "success",
        )
    elif awarded:
        flash(
            "Cita actualizada y sello agregado a la tarjeta de fidelidad.",
            "success",
        )
    elif revoked:
        flash(
            "Cita actualizada. Se retiró el sello porque la cita ya no cuenta para fidelidad.",
            "success",
        )
    else:
        flash("Cita actualizada correctamente.", "success")
    return redirect("/appointments")


@bp.route("/<int:appointment_id>/status", methods=["POST"])
@login_required
def quick_status(appointment_id):
    if not _admin():
        return redirect("/appointments")

    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        abort(404)

    status = (request.form.get("status") or "").strip().lower()
    if status not in VALID_STATUSES:
        flash("Debes seleccionar un estado válido.", "error")
        return redirect("/appointments")

    appointment.status = status

    awarded = False
    reward_ready = False
    revoked = False
    if status in ("confirmada", "completada"):
        awarded, reward_ready = _award_loyalty_stamp(appointment)
    else:
        revoked = _revoke_loyalty_stamp(appointment)

    db.session.commit()

    if reward_ready:
        flash(
            "Cita confirmada. La tarjeta se completó y la clienta tiene un servicio gratuito.",
            "success",
        )
    elif awarded:
        flash(
            "Cita confirmada y sello agregado a la tarjeta de fidelidad.",
            "success",
        )
    elif revoked:
        flash(
            "Estado actualizado. Se retiró el sello porque la cita ya no cuenta para fidelidad.",
            "success",
        )
    elif status == "confirmada":
        flash("Cita confirmada correctamente.", "success")
    elif status == "completada":
        flash("Cita completada correctamente.", "success")
    else:
        flash("Estado actualizado correctamente.", "success")

    return redirect("/appointments")


@bp.route("/<int:appointment_id>/cancel", methods=["POST"])
@login_required
def cancel(appointment_id):
    appointment = db.session.get(Appointment, appointment_id)
    if appointment is None:
        abort(404)
    if not _admin() and appointment.user_id != current_user.id:
        return redirect("/appointments")

    if (appointment.status or "").lower() == "cancelada":
        flash("La cita ya estaba cancelada.", "error")
        return redirect("/appointments")

    appointment.status = "cancelada"
    db.session.commit()
    flash("Cita cancelada correctamente.", "success")
    return redirect("/appointments")
