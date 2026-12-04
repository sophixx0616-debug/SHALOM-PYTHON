"""Database initialisation: roles, the admin account and the service catalog.

Ported from com.shalom.config.DataInitializer.
"""

from .extensions import db
from .models import Inventory, Role, Service, Specialist, User
from .seed_inventory import INVENTORY_ITEMS
from .seed_services import SERVICES

ADMIN_EMAIL = "admin@shalom.com"
ADMIN_PASSWORD = "admin123"

SPECIALISTS = [
    {
        "name": "Valentina Ríos",
        "specialty": "Peluquería y Cabello",
        "description": "Especialista en color, balayage y tratamientos capilares que devuelven el brillo natural a tu cabello.",
    },
    {
        "name": "Camila Torres",
        "specialty": "Estética Facial",
        "description": "Cuida tu piel con limpiezas faciales, hidratación profunda y tratamientos personalizados.",
    },
    {
        "name": "Isabella Gómez",
        "specialty": "Cuidado de Manos y Pies",
        "description": "Manicura, pedicura y nail art con acabados impecables y una atención delicada.",
    },
    {
        "name": "Mariana López",
        "specialty": "Mirada, Pestañas y Cejas",
        "description": "Realza tu mirada con extensiones de pestañas, laminado y diseño de cejas.",
    },
    {
        "name": "Daniela Herrera",
        "specialty": "Maquillaje y Peinados",
        "description": "Maquillaje social, novias y peinados pensados para cada ocasión especial.",
    },
]


def seed_database():
    """Idempotent seed, mirroring the Spring CommandLineRunner."""
    admin_role = Role.query.filter_by(name="ADMIN").first()
    if admin_role is None:
        admin_role = Role(name="ADMIN")
        db.session.add(admin_role)

    client_role = Role.query.filter_by(name="CLIENTE").first()
    if client_role is None:
        client_role = Role(name="CLIENTE")
        db.session.add(client_role)

    db.session.flush()

    if User.query.filter_by(email=ADMIN_EMAIL).first() is None:
        admin = User(name="Administrador", email=ADMIN_EMAIL, role=admin_role, enabled=True)
        admin.set_password(ADMIN_PASSWORD)
        db.session.add(admin)

    if Service.query.count() == 0:
        for item in SERVICES:
            db.session.add(Service(**item))

    if Specialist.query.count() == 0:
        for item in SPECIALISTS:
            db.session.add(Specialist(**item))

    if Inventory.query.count() == 0:
        for item in INVENTORY_ITEMS:
            db.session.add(Inventory(**item))

    db.session.commit()


def reset_database():
    db.drop_all()
    db.create_all()
    seed_database()
