from django.utils.translation import gettext_lazy as _

# Separate scales for measurements with different units.
CHARTS = [
    (_("Blood pressure"), "mmHg", {"systolic_bp": _("Systolic BP"), "diastolic_bp": _("Diastolic BP")}),
    (_("Heart Rate"), "bpm", {"heart_rate": _("Heart Rate")}),
    (
        _("Lipids"),
        "mmol/L",
        {
            "ldl_cholesterol": "LDL",
            "hdl_cholesterol": "HDL",
            "total_cholesterol": _("Total Cholesterol"),
            "triglycerides": _("Triglycerides"),
        },
    ),
    ("LVEF", "%", {"lvef": "LVEF"}),
    ("NT-proBNP", "pg/mL", {"nt_probnp": "NT-proBNP"}),
    (_("Weight"), "kg", {"weight_kg": _("Weight")}),
    (_("BMI"), "kg/m²", {"computed_bmi": _("BMI")}),
]


def measurement_trends(measurements):
    """Reuse the newest-first patient history, limiting chart data to numeric readings."""
    rows = []
    for measurement in reversed(measurements):
        row = {"date": measurement.measured_at.isoformat(), "sequence": measurement.sequence}
        for _name, _unit, fields in CHARTS:
            for field in fields:
                value = getattr(measurement, field)
                row[field] = float(value) if value is not None else None
        rows.append(row)
    return {"charts": CHARTS, "rows": rows}
