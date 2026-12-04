"""Admin reports and the template-method export endpoint."""

from flask import Blueprint, Response, abort, render_template, request

from ..decorators import admin_required
from ..excel import build_xlsx
from ..models import Appointment, Inventory, Service, Specialist, User

bp = Blueprint("reports", __name__)


def _confirmed_appointments():
    return [
        a
        for a in Appointment.query.order_by(Appointment.date.desc(), Appointment.time.desc()).all()
        if (a.status or "").lower() in ("confirmada", "completada")
    ]


def _specialist_counts():
    counts = {}
    for appointment in Appointment.query.all():
        key = appointment.worker or "Sin asignar"
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts.items(), key=lambda item: item[1], reverse=True)


def _service_counts():
    counts = {}
    for appointment in Appointment.query.all():
        if appointment.service is not None:
            counts[appointment.service.name] = counts.get(appointment.service.name, 0) + 1
    return [
        {"service": name, "total": total}
        for name, total in sorted(counts.items(), key=lambda item: item[1], reverse=True)
    ]


def _low_stock_products():
    return (
        Inventory.query.filter(Inventory.stock <= Inventory.min_stock)
        .order_by(Inventory.stock.asc())
        .all()
    )


@bp.route("/reportes")
@admin_required
def index():
    citas_confirmadas = _confirmed_appointments()
    total_ingresos = sum((a.service.price or 0) for a in citas_confirmadas if a.service is not None)
    return render_template(
        "reportes/index.html",
        totalUsuarios=User.query.count(),
        totalCitas=Appointment.query.count(),
        totalIngresos=total_ingresos,
        totalServicios=Service.query.count(),
        totalEspecialistas=Specialist.query.count(),
        totalInventario=Inventory.query.count(),
        totalInventarioBajo=len(_low_stock_products()),
    )


@bp.route("/reportes/usuarios")
@admin_required
def usuarios():
    users = User.query.order_by(User.id.asc()).all()
    return render_template("reportes/usuarios.html", usuarios=users)


@bp.route("/reportes/citas")
@admin_required
def citas():
    appointments = Appointment.query.order_by(Appointment.date.desc(), Appointment.time.desc()).all()
    return render_template("reportes/citas.html", citas=appointments)


@bp.route("/reportes/especialistas")
@admin_required
def especialistas():
    return render_template("reportes/especialistas.html", especialistas=_specialist_counts())


@bp.route("/reportes/ingresos")
@admin_required
def ingresos():
    citas_confirmadas = _confirmed_appointments()
    total = sum((a.service.price or 0) for a in citas_confirmadas if a.service is not None)
    return render_template("reportes/ingresos.html", ingresos=total, citas=citas_confirmadas)


@bp.route("/reportes/inventario")
@admin_required
def inventario():
    productos = Inventory.query.order_by(Inventory.category.asc(), Inventory.product_name.asc()).all()
    return render_template("reportes/inventario.html", productos=productos)


@bp.route("/reportes/inventario-bajo")
@admin_required
def inventario_bajo():
    return render_template("reportes/inventario-bajo.html", productos=_low_stock_products())


@bp.route("/reportes/servicios")
@admin_required
def servicios():
    return render_template("reportes/servicios.html", servicioCounts=_service_counts())


def _excel_usuarios():
    headers = ["Nombre", "Apellido", "Correo", "Teléfono", "Rol", "Estado", "Citas registradas"]
    rows = [
        [
            u.name,
            u.last_name or "—",
            u.email,
            u.phone or "—",
            u.role.name if u.role else "—",
            "Activo" if u.enabled else "Inactivo",
            len(u.appointments),
        ]
        for u in User.query.order_by(User.id.asc()).all()
    ]
    return "Usuarios", "Reporte_Usuarios_Shalom.xlsx", headers, rows


def _excel_citas():
    headers = ["Cliente", "Servicio", "Especialista", "Fecha", "Hora", "Estado", "Precio"]
    rows = [
        [
            c.user.full_name if c.user else "N/A",
            c.service.name if c.service else "N/A",
            c.worker or "Sin asignar",
            c.date.strftime("%d/%m/%Y") if c.date else "",
            c.time.strftime("%H:%M") if c.time else "",
            c.status or "",
            float(c.service.price) if c.service and c.service.price is not None else 0,
        ]
        for c in Appointment.query.order_by(Appointment.date.desc(), Appointment.time.desc()).all()
    ]
    return "Reporte Citas", "Reporte_Citas_Shalom.xlsx", headers, rows


def _excel_ingresos():
    headers = ["Cliente", "Servicio", "Fecha", "Estado", "Precio"]
    rows = [
        [
            c.user.full_name if c.user else "N/A",
            c.service.name if c.service else "N/A",
            c.date.strftime("%d/%m/%Y") if c.date else "",
            c.status or "",
            float(c.service.price) if c.service and c.service.price is not None else 0,
        ]
        for c in _confirmed_appointments()
    ]
    return "Ingresos Estimados", "Reporte_Ingresos_Shalom.xlsx", headers, rows


def _excel_servicios():
    headers = ["Servicio", "Veces solicitado"]
    rows = [[r["service"], r["total"]] for r in _service_counts()]
    return "Servicios Solicitados", "Reporte_Servicios_Solicitados_Shalom.xlsx", headers, rows


def _excel_especialistas():
    headers = ["Especialista", "Citas asignadas"]
    rows = [[name, total] for name, total in _specialist_counts()]
    return "Especialistas", "Reporte_Especialistas_Shalom.xlsx", headers, rows


def _excel_inventario():
    headers = ["Producto", "Marca", "Categoría", "Stock", "Stock mínimo", "Precio", "Estado"]
    rows = []
    for p in Inventory.query.order_by(Inventory.category.asc(), Inventory.product_name.asc()).all():
        estado = "Sin stock" if p.stock == 0 else ("Stock bajo" if p.stock <= p.min_stock else "Normal")
        rows.append(
            [
                p.product_name,
                p.brand or "—",
                p.category,
                p.stock,
                p.min_stock,
                float(p.price) if p.price is not None else 0,
                estado,
            ]
        )
    return "Inventario", "Reporte_Inventario_Shalom.xlsx", headers, rows


def _excel_inventario_bajo():
    headers = ["Producto", "Marca", "Categoría", "Stock actual", "Stock mínimo"]
    rows = [
        [p.product_name, p.brand or "—", p.category, p.stock, p.min_stock]
        for p in _low_stock_products()
    ]
    return "Inventario Bajo", "Reporte_Inventario_Bajo_Shalom.xlsx", headers, rows


EXCEL_BUILDERS = {
    "usuarios": _excel_usuarios,
    "citas": _excel_citas,
    "ingresos": _excel_ingresos,
    "servicios": _excel_servicios,
    "especialistas": _excel_especialistas,
    "inventario": _excel_inventario,
    "inventario-bajo": _excel_inventario_bajo,
}


@bp.route("/reportes/<report_key>/excel")
@admin_required
def export_excel(report_key):
    builder = EXCEL_BUILDERS.get(report_key)
    if builder is None:
        abort(404)
    sheet_name, filename, headers, rows = builder()
    content = build_xlsx(sheet_name, headers, rows)
    return Response(
        content,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Template Method pattern, as in the original ReporteController.
# ---------------------------------------------------------------------------
class ReportTemplate:
    def generate_report(self, title, data):
        parts = [
            self.initialize_document(),
            self.build_header(title),
            self.build_body(data),
            self.finalize_document(),
        ]
        return "".join(parts).encode("utf-8")

    def initialize_document(self):
        raise NotImplementedError

    def build_header(self, title):
        raise NotImplementedError

    def build_body(self, data):
        raise NotImplementedError

    def finalize_document(self):
        raise NotImplementedError


class PdfReportGenerator(ReportTemplate):
    def initialize_document(self):
        return "[PDF Inicializado]\n"

    def build_header(self, title):
        return f"[Encabezado PDF: {title}]\n"

    def build_body(self, data):
        return "[Cuerpo PDF: Dibujando tablas y celdas estilizadas]\n"

    def finalize_document(self):
        return "[PDF Cerrado y Guardado]\n"


class ExcelReportGenerator(ReportTemplate):
    def initialize_document(self):
        return "[Excel Inicializado (Workbook)]\n"

    def build_header(self, title):
        return f"[Fila 1 Excel - Título: {title}]\n"

    def build_body(self, data):
        return "[Cuerpo Excel: Insertando datos en filas y columnas de celdas]\n"

    def finalize_document(self):
        return "[Excel Autoajustado y Guardado]\n"


@bp.route("/api/reportes/ventas")
@admin_required
def download_sales_report():
    report_format = (request.args.get("format") or "").lower()
    generator = None
    mimetype = None
    extension = None

    if report_format == "pdf":
        generator = PdfReportGenerator()
        mimetype = "application/pdf"
        extension = ".pdf"
    elif report_format == "excel":
        generator = ExcelReportGenerator()
        mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        extension = ".xlsx"
    else:
        return Response(status=400)

    content = generator.generate_report("Reporte de Ventas Shalom", [{"id": 1, "monto": 150.0}])
    return Response(
        content,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="reporte_ventas{extension}"'},
    )
