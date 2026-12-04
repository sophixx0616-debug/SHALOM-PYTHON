"""Loyalty cards: client card view and admin stamp management."""

import time

from flask import Blueprint, abort, flash, redirect, render_template, session
from flask_login import current_user, login_required

from ..decorators import admin_required
from ..extensions import db
from ..models import LoyaltyCard, STAMPS_PER_REWARD, User

bp = Blueprint("loyalty", __name__)


def _get_or_create(user):
    card = LoyaltyCard.query.filter_by(user_id=user.id).first()
    if card is None:
        card = LoyaltyCard(user=user, stamps=0, available_rewards=0)
        db.session.add(card)
        db.session.commit()
    return card


def _client_or_404(user_id):
    """Load a client account, never an administrator."""
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


@bp.route("/mi-tarjeta")
@login_required
def show():
    if current_user.is_admin:
        return redirect("/fidelizacion")
    card = _get_or_create(current_user)
    return render_template(
        "loyalty/show.html",
        card=card,
        user=current_user,
        remainingStamps=max(0, STAMPS_PER_REWARD - card.stamps),
        progressPct=card.progress_pct,
    )


@bp.route("/fidelizacion")
@admin_required
def index():
    clients = [
        user
        for user in User.query.order_by(User.name.asc(), User.id.asc()).all()
        if not user.is_admin
    ]

    cards = []
    created = False
    for user in clients:
        card = LoyaltyCard.query.filter_by(user_id=user.id).first()
        if card is None:
            card = LoyaltyCard(user=user, stamps=0, available_rewards=0)
            db.session.add(card)
            created = True
        cards.append(card)
    if created:
        db.session.commit()

    return render_template("loyalty/index.html", cards=cards)


@bp.route("/fidelizacion/<int:user_id>/sello", methods=["POST"])
@admin_required
def add_stamp(user_id):
    user = _client_or_404(user_id)
    if user.is_admin:
        flash("No se pueden agregar sellos a una cuenta administradora.", "error")
        return redirect("/fidelizacion")

    # Evita que un doble clic agregue dos sellos seguidos a la misma tarjeta.
    key = f"loyalty_stamp_at_{user.id}"
    now = time.time()
    last = session.get(key)
    if last is not None and now - float(last) < 3:
        flash(
            "Espera unos segundos antes de agregar otro sello a esta clienta.",
            "error",
        )
        return redirect("/fidelizacion")

    card = _get_or_create(user)
    rewards_before = card.available_rewards
    card.add_stamp()
    session[key] = now
    db.session.commit()

    if card.available_rewards > rewards_before:
        flash(
            "Tarjeta completada. La clienta tiene un servicio gratuito disponible.",
            "success",
        )
    else:
        flash("Sello agregado correctamente a la tarjeta de fidelidad.", "success")
    return redirect("/fidelizacion")


@bp.route("/fidelizacion/<int:user_id>/sello/quitar", methods=["POST"])
@admin_required
def remove_stamp(user_id):
    user = _client_or_404(user_id)
    if user.is_admin:
        flash("No se pueden modificar los sellos de una cuenta administradora.", "error")
        return redirect("/fidelizacion")

    card = _get_or_create(user)
    if not card.remove_stamp():
        flash("La tarjeta no tiene sellos ni premios para quitar.", "error")
        return redirect("/fidelizacion")

    db.session.commit()
    flash("Sello retirado de la tarjeta de fidelidad.", "success")
    return redirect("/fidelizacion")


@bp.route("/fidelizacion/<int:user_id>/canjear", methods=["POST"])
@admin_required
def redeem_reward(user_id):
    user = _client_or_404(user_id)
    if user.is_admin:
        flash("No se pueden canjear premios de una cuenta administradora.", "error")
        return redirect("/fidelizacion")

    card = _get_or_create(user)
    if not card.redeem_reward():
        flash(
            "La clienta no tiene servicios gratis disponibles para canjear.",
            "error",
        )
        return redirect("/fidelizacion")

    db.session.commit()
    flash("Servicio gratis canjeado y validado correctamente.", "success")
    return redirect("/fidelizacion")
