"""Management command to populate Cardiology Desk with realistic test data.

Usage:
    python manage.py seed_data
    python manage.py seed_data --clear
"""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import RegistrationToken
from registryform.models import (
    Admission,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    Encounter,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)


class Command(BaseCommand):
    help = "Generate realistic cardiology sample data for manual testing and development."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Clear existing test data (patients, encounters, rooms, doctors, bills, etc.) before seeding.",
        )

    def handle(self, *args, **options):
        if options["clear"]:
            self.stdout.write(self.style.WARNING("Clearing existing clinical test data..."))
            self._clear_data()
            self.stdout.write(self.style.SUCCESS("Existing clinical data cleared successfully.\n"))

        self.stdout.write(self.style.NOTICE("Seeding Cardiology Desk test data..."))
        with transaction.atomic():
            users = self._create_users()
            doctors = self._create_doctors()
            rooms, beds = self._create_rooms_and_beds()
            codes = self._create_consultation_codes()
            patients = self._create_patients()
            visits = self._create_visits(patients, doctors, rooms)
            admissions = self._create_admissions(patients, doctors, beds)
            self._create_clinical_measurements(patients)
            self._create_medication_plans(patients)
            self._create_bills(patients, visits, admissions, codes)

        self.stdout.write(self.style.SUCCESS("\nTest data generation completed successfully!"))
        self._print_summary(users)

    def _clear_data(self):
        """Safely delete clinical data in reverse dependency order."""
        # Note: We do NOT delete AuditLog or existing superusers.
        Bill.objects.all().delete()
        Encounter.objects.all().delete()
        Admission.objects.all().delete()
        Visit.objects.all().delete()
        ClinicalMeasurement.objects.all().delete()
        MedicationEntry.objects.all().delete()
        MedicationPlan.objects.all().delete()
        Patient.objects.all().delete()
        Bed.objects.all().delete()
        Room.objects.all().delete()
        Doctor.objects.all().delete()
        ConsultationCode.objects.all().delete()

    def _create_users(self):
        User = get_user_model()
        test_accounts = [
            ("doctor1", "dr.ionescu@cardiodesk.local", "Adrian", "Ionescu", "pass1234"),
            ("nurse1", "nurse.popa@cardiodesk.local", "Elena", "Popa", "pass1234"),
        ]
        created_users = []
        for username, email, first_name, last_name, pwd in test_accounts:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "first_name": first_name, "last_name": last_name},
            )
            user.set_password(pwd)
            user.first_name = first_name
            user.last_name = last_name
            user.email = email
            user.save()
            created_users.append((username, pwd, f"{first_name} {last_name}"))

        # Create an unused registration token for testing the registration flow
        lead_user = User.objects.filter(username="doctor1").first()
        RegistrationToken.objects.get_or_create(
            email="newdoctor@cardiodesk.local",
            defaults={"created_by": lead_user, "is_used": False},
        )
        return created_users

    def _create_doctors(self):
        doctors = [
            ("Adrian", "Ionescu", "Cardiologist"),
            ("Maria", "Radu", "Cardiologist"),
            ("Andrei", "Popa", "General"),
        ]
        doc_objs = []
        for fn, ln, spec in doctors:
            doc, _ = Doctor.objects.get_or_create(
                firstname=fn, lastname=ln, defaults={"specialization": spec}
            )
            doc_objs.append(doc)
        return doc_objs

    def _create_rooms_and_beds(self):
        # Outpatient examination rooms
        exam1, _ = Room.objects.get_or_create(
            name="Consultation Room 1",
            room_type="examination",
            defaults={"location": "1st Floor, Outpatient Wing A"},
        )
        exam2, _ = Room.objects.get_or_create(
            name="Consultation Room 2",
            room_type="examination",
            defaults={"location": "1st Floor, Outpatient Wing A"},
        )
        echo_lab, _ = Room.objects.get_or_create(
            name="Echocardiography Lab",
            room_type="examination",
            defaults={"location": "1st Floor, Imaging Wing B"},
        )

        # Inpatient ward rooms
        ward_a, _ = Room.objects.get_or_create(
            name="Cardiology Ward 201",
            room_type="ward",
            defaults={"location": "2nd Floor, Ward Wing East"},
        )
        ward_ccu, _ = Room.objects.get_or_create(
            name="Coronary Care Unit (CCU)",
            room_type="ward",
            defaults={"location": "2nd Floor, Critical Care Unit"},
        )

        beds = []
        for label, room in [
            ("Bed 201-A", ward_a),
            ("Bed 201-B", ward_a),
            ("Bed 201-C", ward_a),
            ("Bed CCU-1", ward_ccu),
            ("Bed CCU-2", ward_ccu),
        ]:
            bed, _ = Bed.objects.get_or_create(label=label, room=room)
            beds.append(bed)

        return [exam1, exam2, echo_lab, ward_a, ward_ccu], beds

    def _create_consultation_codes(self):
        codes_data = [
            ("CARD-INIT", "Initial Cardiology Consultation", Decimal("150.00")),
            ("CARD-FU", "Follow-up Cardiology Consultation", Decimal("90.00")),
            ("CARD-ECHO", "Transthoracic Echocardiogram (TTE)", Decimal("220.00")),
            ("CARD-ECG", "12-Lead Electrocardiogram Interpretation", Decimal("50.00")),
            ("HOSP-WARD", "Inpatient Cardiology Ward Daily Care", Decimal("350.00")),
            ("HOSP-CCU", "Coronary Care Unit (CCU) Daily Care", Decimal("600.00")),
        ]
        created_codes = {}
        for code, desc, cost in codes_data:
            c, _ = ConsultationCode.objects.get_or_create(
                code=code, defaults={"description": desc, "fixed_cost": cost}
            )
            created_codes[code] = c
        return created_codes

    def _create_patients(self):
        patients_data = [
            (
                "Ion",
                "Popescu",
                date(1958, 3, 15),
                "Coronary artery disease s/p PCI to LAD in 2020. Arterial hypertension (stage 2), dyslipidemia. Non-smoker.",
            ),
            (
                "Maria",
                "Dumitrescu",
                date(1974, 8, 22),
                "Paroxysmal atrial fibrillation, CHA2DS2-VASc score 2. Mild mitral regurgitation. No history of stroke or TIA.",
            ),
            (
                "Gheorghe",
                "Vasilescu",
                date(1949, 11, 3),
                "Heart failure with reduced ejection fraction (HFrEF, NYHA class III). Dilated cardiomyopathy. Biventricular ICD implanted 2022.",
            ),
            (
                "Elena",
                "Constantinescu",
                date(1991, 5, 18),
                "Inappropriate sinus tachycardia, postural orthostatic symptoms. Normal structural heart by prior echo.",
            ),
            (
                "Mihai",
                "Stanescu",
                None,
                "Under investigation for atypical chest discomfort. Resting ECG shows non-specific ST-T wave abnormalities.",
            ),
        ]
        created = []
        for fn, ln, dob, hist in patients_data:
            p, _ = Patient.objects.get_or_create(
                firstname=fn,
                lastname=ln,
                defaults={"dateofbirth": dob, "medicalhistory": hist},
            )
            created.append(p)
        return created

    def _create_visits(self, patients, doctors, rooms):
        # Non-overlapping visit schedules
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        exam1, exam2, echo_lab, _, _ = rooms
        dr_ionescu, dr_radu, dr_popa = doctors

        visits_specs = [
            (
                patients[0],  # Ion Popescu
                now - timedelta(days=5, hours=4),
                30,
                dr_ionescu,
                exam1,
                "Post-PCI routine check-up. Patient is asymptomatic with good exercise tolerance.",
            ),
            (
                patients[3],  # Elena Constantinescu
                now - timedelta(days=3, hours=2),
                45,
                dr_radu,
                exam2,
                "Holter monitor follow-up. Sinus tachycardia documented up to 140 bpm during light activity. Lifestyle counseling provided.",
            ),
            (
                patients[4],  # Mihai Stanescu
                now - timedelta(days=1, hours=3),
                30,
                dr_popa,
                exam1,
                "Workup for non-anginal chest pain. ECG shows sinus rhythm, no ischemic ST changes. Exercise treadmill test scheduled.",
            ),
            (
                patients[0],  # Ion Popescu
                now - timedelta(hours=2),
                45,
                dr_radu,
                echo_lab,
                "Follow-up echocardiogram: LVEF 52%, preserved LV diastolic filling, mild aortic sclerosis.",
            ),
        ]

        created_visits = []
        for pat, dt, dur, doc, rm, details in visits_specs:
            visit, _ = Visit.objects.get_or_create(
                patientnumber=pat,
                visitdatetime=dt,
                defaults={"duration": dur, "doctor": doc, "room": rm, "details": details},
            )
            created_visits.append(visit)
        return created_visits

    def _create_admissions(self, patients, doctors, beds):
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        dr_ionescu, dr_radu, _ = doctors
        bed_201a, _, _, bed_ccu1, _ = beds

        admissions_specs = [
            (
                patients[2],  # Gheorghe Vasilescu
                dr_ionescu,
                bed_201a,
                now - timedelta(days=6),
                72,
                now - timedelta(days=3),
                "Acute decompensated heart failure with bilateral pedal edema and orthopnea (NYHA IV).",
                "Treated with IV furosemide infusion. Net diuresis 4.2 L achieved. Successfully transitioned back to oral therapy.",
            ),
            (
                patients[1],  # Maria Dumitrescu
                dr_radu,
                bed_ccu1,
                now - timedelta(days=2),
                48,
                now,
                "Atrial fibrillation with rapid ventricular response (HR 158 bpm) and lightheadedness.",
                "Continuous telemetry. IV diltiazem initiated for rate control, followed by oral beta-blocker and apixaban.",
            ),
        ]

        created_admissions = []
        for pat, doc, bed, adm_date, dur, dis_date, reason, notes in admissions_specs:
            adm, _ = Admission.objects.get_or_create(
                patient=pat,
                admission_date=adm_date,
                defaults={
                    "doctor": doc,
                    "bed": bed,
                    "duration": dur,
                    "discharge_date": dis_date,
                    "reason": reason,
                    "notes": notes,
                },
            )
            created_admissions.append(adm)
        return created_admissions

    def _create_clinical_measurements(self, patients):
        today = date.today()

        measurements_data = [
            # Ion Popescu: 2 measurement records over time
            (
                patients[0],
                today - timedelta(days=30),
                {
                    "systolic_bp": 142,
                    "diastolic_bp": 88,
                    "heart_rate": 78,
                    "respiratory_rate": 16,
                    "spo2": Decimal("97.5"),
                    "body_temperature": Decimal("36.6"),
                    "weight_kg": Decimal("85.0"),
                    "height_cm": Decimal("176.0"),
                    "total_cholesterol": Decimal("5.10"),
                    "ldl_cholesterol": Decimal("2.80"),
                    "hdl_cholesterol": Decimal("1.15"),
                    "triglycerides": Decimal("2.10"),
                    "blood_glucose": Decimal("5.80"),
                    "lvef": Decimal("50.0"),
                    "notes": "Initial follow-up. Statin dose adjusted.",
                },
            ),
            (
                patients[0],
                today - timedelta(days=5),
                {
                    "systolic_bp": 128,
                    "diastolic_bp": 78,
                    "heart_rate": 66,
                    "respiratory_rate": 14,
                    "spo2": Decimal("99.0"),
                    "body_temperature": Decimal("36.5"),
                    "weight_kg": Decimal("83.2"),
                    "height_cm": Decimal("176.0"),
                    "total_cholesterol": Decimal("4.20"),
                    "ldl_cholesterol": Decimal("1.85"),
                    "hdl_cholesterol": Decimal("1.25"),
                    "triglycerides": Decimal("1.70"),
                    "blood_glucose": Decimal("5.30"),
                    "lvef": Decimal("52.0"),
                    "notes": "Target LDL < 1.9 achieved. Excellent BP control.",
                },
            ),
            # Gheorghe Vasilescu: Admission and discharge vitals/biomarkers
            (
                patients[2],
                today - timedelta(days=6),
                {
                    "systolic_bp": 105,
                    "diastolic_bp": 64,
                    "heart_rate": 92,
                    "respiratory_rate": 22,
                    "spo2": Decimal("93.0"),
                    "body_temperature": Decimal("36.8"),
                    "weight_kg": Decimal("89.6"),
                    "height_cm": Decimal("172.0"),
                    "nt_probnp": Decimal("3850.0"),
                    "lvef": Decimal("28.0"),
                    "qrs_duration": 132,
                    "qtc_interval": 445,
                    "notes": "Severe fluid overload on acute presentation.",
                },
            ),
            (
                patients[2],
                today - timedelta(days=3),
                {
                    "systolic_bp": 114,
                    "diastolic_bp": 70,
                    "heart_rate": 70,
                    "respiratory_rate": 15,
                    "spo2": Decimal("97.5"),
                    "body_temperature": Decimal("36.6"),
                    "weight_kg": Decimal("85.4"),
                    "height_cm": Decimal("172.0"),
                    "nt_probnp": Decimal("1920.0"),
                    "lvef": Decimal("30.0"),
                    "qrs_duration": 130,
                    "qtc_interval": 438,
                    "notes": "Substantial decongestion. Weight reduced by 4.2 kg.",
                },
            ),
            # Maria Dumitrescu: Rapid AF presentation
            (
                patients[1],
                today - timedelta(days=2),
                {
                    "systolic_bp": 145,
                    "diastolic_bp": 92,
                    "heart_rate": 156,
                    "respiratory_rate": 20,
                    "spo2": Decimal("96.0"),
                    "body_temperature": Decimal("36.7"),
                    "weight_kg": Decimal("68.0"),
                    "height_cm": Decimal("165.0"),
                    "qtc_interval": 425,
                    "notes": "AF with rapid ventricular response.",
                },
            ),
        ]

        for pat, m_date, values in measurements_data:
            ClinicalMeasurement.objects.get_or_create(
                patient=pat, measured_at=m_date, defaults=values
            )

    def _create_medication_plans(self, patients):
        plans_data = [
            (
                patients[0],  # Ion Popescu
                [
                    ("Bisoprolol", "5 mg", "Once daily in the morning", "Take with water at breakfast"),
                    ("Atorvastatin", "40 mg", "Once daily in the evening", "Lipid goal < 1.4 mmol/L"),
                    ("Aspirin", "75 mg", "Once daily at lunch", "Secondary cardiovascular prevention"),
                    ("Ramipril", "5 mg", "Once daily in the morning", "Monitor serum potassium and creatinine"),
                ],
            ),
            (
                patients[1],  # Maria Dumitrescu
                [
                    ("Apixaban (Eliquis)", "5 mg", "Twice daily (08:00, 20:00)", "Stroke prevention for non-valvular AF"),
                    ("Metoprolol Succinate", "50 mg", "Once daily in the morning", "Rate control"),
                ],
            ),
            (
                patients[2],  # Gheorghe Vasilescu
                [
                    ("Sacubitril / Valsartan (Entresto)", "49/51 mg", "Twice daily", "ARNI guideline-directed medical therapy"),
                    ("Furosemide", "40 mg", "Twice daily (08:00, 14:00)", "Adjust dose based on daily morning dry weight"),
                    ("Spironolactone", "25 mg", "Once daily in the morning", "MRA therapy"),
                    ("Empagliflozin (Jardiance)", "10 mg", "Once daily in the morning", "SGLT2 inhibitor for HFrEF"),
                ],
            ),
        ]

        for pat, entries in plans_data:
            plan, _ = MedicationPlan.objects.get_or_create(patient=pat)
            for name, qty, freq, extra in entries:
                MedicationEntry.objects.get_or_create(
                    plan=plan,
                    name=name,
                    defaults={"quantity": qty, "frequency": freq, "extra_indications": extra},
                )

    def _create_bills(self, patients, visits, admissions, codes):
        bills_specs = [
            # Bill 1: Visit 1 for Ion Popescu
            (patients[0], visits[0], None, codes["CARD-INIT"], Decimal("0.00")),
            # Bill 2: Visit 4 (Echo) for Ion Popescu
            (patients[0], visits[3], None, codes["CARD-ECHO"], Decimal("25.00")),
            # Bill 3: Inpatient admission for Gheorghe Vasilescu
            (patients[2], None, admissions[0], codes["HOSP-WARD"], Decimal("150.00")),
            # Bill 4: CCU admission for Maria Dumitrescu
            (patients[1], None, admissions[1], codes["HOSP-CCU"], Decimal("75.00")),
        ]

        for pat, visit, adm, code, extra_cost in bills_specs:
            if visit:
                Bill.objects.get_or_create(
                    patient=pat,
                    visit=visit,
                    defaults={"consultation_code": code, "additional_cost": extra_cost},
                )
            elif adm:
                Bill.objects.get_or_create(
                    patient=pat,
                    admission=adm,
                    defaults={"consultation_code": code, "additional_cost": extra_cost},
                )

    def _print_summary(self, users):
        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("             CARDIOLOGY DESK TEST DATA SUMMARY")
        self.stdout.write("=" * 60)
        self.stdout.write(f"  Patients:               {Patient.objects.count()}")
        self.stdout.write(f"  Doctors:                {Doctor.objects.count()}")
        self.stdout.write(f"  Rooms:                  {Room.objects.count()}")
        self.stdout.write(f"  Beds:                   {Bed.objects.count()}")
        self.stdout.write(f"  Outpatient Visits:      {Visit.objects.count()}")
        self.stdout.write(f"  Inpatient Admissions:   {Admission.objects.count()}")
        self.stdout.write(f"  Encounters:             {Encounter.objects.count()}")
        self.stdout.write(f"  Clinical Measurements:  {ClinicalMeasurement.objects.count()}")
        self.stdout.write(f"  Medication Plans:       {MedicationPlan.objects.count()}")
        self.stdout.write(f"  Medication Entries:     {MedicationEntry.objects.count()}")
        self.stdout.write(f"  Consultation Codes:     {ConsultationCode.objects.count()}")
        self.stdout.write(f"  Bills:                  {Bill.objects.count()}")
        self.stdout.write("-" * 60)
        self.stdout.write("  Test User Accounts (Username / Password):")
        for username, pwd, name in users:
            self.stdout.write(f"    • {username:<12} / {pwd:<10} ({name})")
        token = RegistrationToken.objects.filter(is_used=False).first()
        if token:
            self.stdout.write(f"\n  Unused Registration Token:")
            self.stdout.write(f"    • Token: {token.token}")
            self.stdout.write(f"    • Email: {token.email}")
        self.stdout.write("=" * 60 + "\n")
