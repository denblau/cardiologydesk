"""Template context for the site menu (#58): which page and section are active."""

# URL names grouped by the menu section that should look active for them.
NAV_SECTIONS = {
    "desk": {"desk"},
    "schedule": {"visit_today", "schedule", "recall_queue"},
    "registry": {
        "patient_list", "patient_edit", "patient_archive",
        "patient_detail", "patient_visits", "patient_admissions", "patient_bills",
        "visit_list", "visit_edit", "visit_delete", "visit_notes", "medical_letter",
        "visit_investigations", "investigation_update", "ecg_report", "ecg_summary",
        "admission_list", "admission_edit", "admission_delete", "admission_discharge",
        "bill_list", "bill_edit", "bill_delete", "bill_pay", "bill_cancel", "bill_report",
        "medication_plan", "medication_entry_edit", "medication_entry_delete",
        "measurement_list", "measurement_edit", "measurement_delete",
        "allergy_list", "allergy_new", "allergy_edit", "allergy_delete",
        "diagnosis_list", "diagnosis_new", "diagnosis_edit", "diagnosis_delete",
    },
    "new": {
        "patient_new", "visit_new", "admission_new", "bill_new",
        "measurement_new", "medication_entry_new",
    },
}


def navigation(request):
    match = getattr(request, "resolver_match", None)
    url_name = match.url_name if match else ""
    section = next(
        (name for name, url_names in NAV_SECTIONS.items() if url_name in url_names),
        "",
    )
    return {"nav": {"url_name": url_name, "section": section}}
