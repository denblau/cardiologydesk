"""Seed common ICD-10 codes for a cardiology clinic (#61).

Hand-picked: chapter IX (I00-I99) codes a cardiology clinic uses, plus the
usual comorbidities, symptoms and implant/history codes. More can be added in
the admin. Romanian names should be reviewed by a clinician.
"""

from django.db import migrations

CODES = [
    # Rheumatic heart disease
    ("I05.0", "Mitral stenosis", "Stenoză mitrală"),
    ("I05.1", "Rheumatic mitral insufficiency", "Insuficiență mitrală reumatismală"),
    ("I05.2", "Mitral stenosis with insufficiency", "Stenoză mitrală cu insuficiență mitrală"),
    ("I06.0", "Rheumatic aortic stenosis", "Stenoză aortică reumatismală"),
    ("I08.0", "Disorders of both mitral and aortic valves", "Afectarea valvelor mitrală și aortică"),
    ("I09.9", "Rheumatic heart disease, unspecified", "Cardiopatie reumatismală, nespecificată"),
    # Hypertensive diseases
    ("I10", "Essential (primary) hypertension", "Hipertensiune arterială esențială (primară)"),
    ("I11.0", "Hypertensive heart disease with (congestive) heart failure",
     "Cardiopatie hipertensivă cu insuficiență cardiacă (congestivă)"),
    ("I11.9", "Hypertensive heart disease without (congestive) heart failure",
     "Cardiopatie hipertensivă fără insuficiență cardiacă (congestivă)"),
    ("I12.0", "Hypertensive renal disease with renal failure", "Nefropatie hipertensivă cu insuficiență renală"),
    ("I12.9", "Hypertensive renal disease without renal failure", "Nefropatie hipertensivă fără insuficiență renală"),
    ("I13.0", "Hypertensive heart and renal disease with (congestive) heart failure",
     "Cardiopatie și nefropatie hipertensivă cu insuficiență cardiacă (congestivă)"),
    ("I15.0", "Renovascular hypertension", "Hipertensiune renovasculară"),
    ("I15.9", "Secondary hypertension, unspecified", "Hipertensiune secundară, nespecificată"),
    # Ischaemic heart diseases
    ("I20.0", "Unstable angina", "Angină pectorală instabilă"),
    ("I20.1", "Angina pectoris with documented spasm", "Angină pectorală cu spasm documentat"),
    ("I20.8", "Other forms of angina pectoris", "Alte forme de angină pectorală"),
    ("I20.9", "Angina pectoris, unspecified", "Angină pectorală, nespecificată"),
    ("I21.0", "Acute transmural myocardial infarction of anterior wall",
     "Infarct miocardic acut transmural al peretelui anterior"),
    ("I21.1", "Acute transmural myocardial infarction of inferior wall",
     "Infarct miocardic acut transmural al peretelui inferior"),
    ("I21.2", "Acute transmural myocardial infarction of other sites",
     "Infarct miocardic acut transmural cu alte localizări"),
    ("I21.3", "Acute transmural myocardial infarction of unspecified site",
     "Infarct miocardic acut transmural cu localizare nespecificată"),
    ("I21.4", "Acute subendocardial myocardial infarction", "Infarct miocardic acut subendocardic"),
    ("I21.9", "Acute myocardial infarction, unspecified", "Infarct miocardic acut, nespecificat"),
    ("I22.9", "Subsequent myocardial infarction of unspecified site",
     "Infarct miocardic ulterior cu localizare nespecificată"),
    ("I24.9", "Acute ischaemic heart disease, unspecified", "Cardiopatie ischemică acută, nespecificată"),
    ("I25.1", "Atherosclerotic heart disease", "Cardiopatie aterosclerotică"),
    ("I25.2", "Old myocardial infarction", "Infarct miocardic vechi"),
    ("I25.3", "Aneurysm of heart", "Anevrism cardiac"),
    ("I25.5", "Ischaemic cardiomyopathy", "Cardiomiopatie ischemică"),
    ("I25.6", "Silent myocardial ischaemia", "Ischemie miocardică silențioasă"),
    ("I25.8", "Other forms of chronic ischaemic heart disease", "Alte forme de cardiopatie ischemică cronică"),
    ("I25.9", "Chronic ischaemic heart disease, unspecified", "Cardiopatie ischemică cronică, nespecificată"),
    # Pulmonary heart disease
    ("I26.0", "Pulmonary embolism with mention of acute cor pulmonale", "Embolie pulmonară cu cord pulmonar acut"),
    ("I26.9", "Pulmonary embolism without mention of acute cor pulmonale", "Embolie pulmonară fără cord pulmonar acut"),
    ("I27.0", "Primary pulmonary hypertension", "Hipertensiune pulmonară primară"),
    ("I27.2", "Other secondary pulmonary hypertension", "Alte forme de hipertensiune pulmonară secundară"),
    ("I27.9", "Pulmonary heart disease, unspecified", "Cord pulmonar, nespecificat"),
    # Other forms of heart disease
    ("I30.9", "Acute pericarditis, unspecified", "Pericardită acută, nespecificată"),
    ("I31.3", "Pericardial effusion (noninflammatory)", "Revărsat pericardic (neinflamator)"),
    ("I31.9", "Disease of pericardium, unspecified", "Boală a pericardului, nespecificată"),
    ("I33.0", "Acute and subacute infective endocarditis", "Endocardită infecțioasă acută și subacută"),
    ("I34.0", "Mitral (valve) insufficiency", "Insuficiență mitrală"),
    ("I34.1", "Mitral (valve) prolapse", "Prolaps de valvă mitrală"),
    ("I34.2", "Nonrheumatic mitral (valve) stenosis", "Stenoză mitrală nereumatismală"),
    ("I35.0", "Aortic (valve) stenosis", "Stenoză aortică"),
    ("I35.1", "Aortic (valve) insufficiency", "Insuficiență aortică"),
    ("I35.2", "Aortic (valve) stenosis with insufficiency", "Stenoză aortică cu insuficiență aortică"),
    ("I36.1", "Nonrheumatic tricuspid (valve) insufficiency", "Insuficiență tricuspidiană nereumatismală"),
    ("I37.0", "Pulmonary valve stenosis", "Stenoză de valvă pulmonară"),
    ("I40.9", "Acute myocarditis, unspecified", "Miocardită acută, nespecificată"),
    ("I42.0", "Dilated cardiomyopathy", "Cardiomiopatie dilatativă"),
    ("I42.1", "Obstructive hypertrophic cardiomyopathy", "Cardiomiopatie hipertrofică obstructivă"),
    ("I42.2", "Other hypertrophic cardiomyopathy", "Alte cardiomiopatii hipertrofice"),
    ("I42.5", "Other restrictive cardiomyopathy", "Alte cardiomiopatii restrictive"),
    ("I42.6", "Alcoholic cardiomyopathy", "Cardiomiopatie alcoolică"),
    ("I42.9", "Cardiomyopathy, unspecified", "Cardiomiopatie, nespecificată"),
    ("I44.0", "Atrioventricular block, first degree", "Bloc atrioventricular de gradul I"),
    ("I44.1", "Atrioventricular block, second degree", "Bloc atrioventricular de gradul II"),
    ("I44.2", "Atrioventricular block, complete", "Bloc atrioventricular complet"),
    ("I44.4", "Left anterior fascicular block", "Bloc fascicular anterior stâng"),
    ("I44.7", "Left bundle-branch block, unspecified", "Bloc de ramură stângă, nespecificat"),
    ("I45.1", "Other and unspecified right bundle-branch block", "Bloc de ramură dreaptă, alt și nespecificat"),
    ("I45.6", "Pre-excitation syndrome", "Sindrom de preexcitație"),
    ("I45.8", "Other specified conduction disorders", "Alte tulburări de conducere specificate"),
    ("I46.9", "Cardiac arrest, unspecified", "Stop cardiac, nespecificat"),
    ("I47.1", "Supraventricular tachycardia", "Tahicardie supraventriculară"),
    ("I47.2", "Ventricular tachycardia", "Tahicardie ventriculară"),
    ("I48.0", "Paroxysmal atrial fibrillation", "Fibrilație atrială paroxistică"),
    ("I48.1", "Persistent atrial fibrillation", "Fibrilație atrială persistentă"),
    ("I48.2", "Chronic atrial fibrillation", "Fibrilație atrială cronică (permanentă)"),
    ("I48.3", "Typical atrial flutter", "Flutter atrial tipic"),
    ("I48.4", "Atypical atrial flutter", "Flutter atrial atipic"),
    ("I48.9", "Atrial fibrillation and atrial flutter, unspecified",
     "Fibrilație atrială și flutter atrial, nespecificate"),
    ("I49.0", "Ventricular fibrillation and flutter", "Fibrilație și flutter ventricular"),
    ("I49.1", "Atrial premature depolarization", "Extrasistole atriale"),
    ("I49.3", "Ventricular premature depolarization", "Extrasistole ventriculare"),
    ("I49.5", "Sick sinus syndrome", "Boala nodului sinusal"),
    ("I49.8", "Other specified cardiac arrhythmias", "Alte aritmii cardiace specificate"),
    ("I49.9", "Cardiac arrhythmia, unspecified", "Aritmie cardiacă, nespecificată"),
    ("I50.0", "Congestive heart failure", "Insuficiență cardiacă congestivă"),
    ("I50.1", "Left ventricular failure", "Insuficiență ventriculară stângă"),
    ("I50.9", "Heart failure, unspecified", "Insuficiență cardiacă, nespecificată"),
    ("I51.7", "Cardiomegaly", "Cardiomegalie"),
    ("I51.9", "Heart disease, unspecified", "Cardiopatie, nespecificată"),
    # Cerebrovascular diseases
    ("I63.9", "Cerebral infarction, unspecified", "Infarct cerebral, nespecificat"),
    ("I64", "Stroke, not specified as haemorrhage or infarction",
     "Accident vascular cerebral, nespecificat ca hemoragie sau infarct"),
    ("I65.2", "Occlusion and stenosis of carotid artery", "Ocluzia și stenoza arterei carotide"),
    ("I69.4", "Sequelae of stroke, not specified as haemorrhage or infarction",
     "Sechele de accident vascular cerebral, nespecificat ca hemoragie sau infarct"),
    ("G45.9", "Transient cerebral ischaemic attack, unspecified", "Accident ischemic tranzitoriu, nespecificat"),
    # Diseases of arteries and veins
    ("I70.0", "Atherosclerosis of aorta", "Ateroscleroza aortei"),
    ("I70.2", "Atherosclerosis of arteries of extremities", "Ateroscleroza arterelor membrelor"),
    ("I71.0", "Dissection of aorta", "Disecție de aortă"),
    ("I71.2", "Thoracic aortic aneurysm, without mention of rupture", "Anevrism de aortă toracică, fără ruptură"),
    ("I71.4", "Abdominal aortic aneurysm, without mention of rupture", "Anevrism de aortă abdominală, fără ruptură"),
    ("I73.9", "Peripheral vascular disease, unspecified", "Boală vasculară periferică, nespecificată"),
    ("I74.3", "Embolism and thrombosis of arteries of lower extremities",
     "Embolia și tromboza arterelor membrelor inferioare"),
    ("I80.2", "Phlebitis and thrombophlebitis of other deep vessels of lower extremities",
     "Flebita și tromboflebita altor vase profunde ale membrelor inferioare"),
    ("I83.9", "Varicose veins of lower extremities without ulcer or inflammation",
     "Varice ale membrelor inferioare fără ulcer sau inflamație"),
    ("I87.2", "Venous insufficiency (chronic) (peripheral)", "Insuficiență venoasă (cronică) (periferică)"),
    ("I95.1", "Orthostatic hypotension", "Hipotensiune ortostatică"),
    ("I95.9", "Hypotension, unspecified", "Hipotensiune, nespecificată"),
    # Congenital heart defects
    ("Q21.0", "Ventricular septal defect", "Defect septal ventricular"),
    ("Q21.1", "Atrial septal defect", "Defect septal atrial"),
    ("Q23.1", "Congenital insufficiency of aortic valve", "Insuficiență congenitală a valvei aortice"),
    # Comorbidities
    ("E03.9", "Hypothyroidism, unspecified", "Hipotiroidie, nespecificată"),
    ("E05.9", "Thyrotoxicosis, unspecified", "Tireotoxicoză, nespecificată"),
    ("E10.9", "Type 1 diabetes mellitus without complications", "Diabet zaharat de tip 1 fără complicații"),
    ("E11.2", "Type 2 diabetes mellitus with renal complications", "Diabet zaharat de tip 2 cu complicații renale"),
    ("E11.5", "Type 2 diabetes mellitus with peripheral circulatory complications",
     "Diabet zaharat de tip 2 cu complicații circulatorii periferice"),
    ("E11.9", "Type 2 diabetes mellitus without complications", "Diabet zaharat de tip 2 fără complicații"),
    ("E66.9", "Obesity, unspecified", "Obezitate, nespecificată"),
    ("E78.0", "Pure hypercholesterolaemia", "Hipercolesterolemie pură"),
    ("E78.1", "Pure hyperglyceridaemia", "Hipergliceridemie pură"),
    ("E78.2", "Mixed hyperlipidaemia", "Hiperlipidemie mixtă"),
    ("E78.5", "Hyperlipidaemia, unspecified", "Hiperlipidemie, nespecificată"),
    ("E79.0", "Hyperuricaemia without signs of inflammatory arthritis and tophaceous disease",
     "Hiperuricemie fără semne de artrită inflamatorie și boală tofacee"),
    ("D50.9", "Iron deficiency anaemia, unspecified", "Anemie feriprivă, nespecificată"),
    ("D64.9", "Anaemia, unspecified", "Anemie, nespecificată"),
    ("F17.2", "Mental and behavioural disorders due to use of tobacco: dependence syndrome",
     "Tulburări mintale și de comportament datorate consumului de tutun: sindrom de dependență"),
    ("G47.3", "Sleep apnoea", "Apnee în somn"),
    ("J44.9", "Chronic obstructive pulmonary disease, unspecified",
     "Bronhopneumopatie obstructivă cronică, nespecificată"),
    ("J45.9", "Asthma, unspecified", "Astm bronșic, nespecificat"),
    ("N18.3", "Chronic kidney disease, stage 3", "Boală cronică de rinichi, stadiul 3"),
    ("N18.4", "Chronic kidney disease, stage 4", "Boală cronică de rinichi, stadiul 4"),
    ("N18.5", "Chronic kidney disease, stage 5", "Boală cronică de rinichi, stadiul 5"),
    ("N18.9", "Chronic kidney disease, unspecified", "Boală cronică de rinichi, nespecificată"),
    # Symptoms and signs
    ("R00.0", "Tachycardia, unspecified", "Tahicardie, nespecificată"),
    ("R00.1", "Bradycardia, unspecified", "Bradicardie, nespecificată"),
    ("R00.2", "Palpitations", "Palpitații"),
    ("R01.1", "Cardiac murmur, unspecified", "Suflu cardiac, nespecificat"),
    ("R06.0", "Dyspnoea", "Dispnee"),
    ("R07.4", "Chest pain, unspecified", "Durere toracică, nespecificată"),
    ("R55", "Syncope and collapse", "Sincopă și colaps"),
    ("R60.0", "Localized oedema", "Edem localizat"),
    # History, implants and risk factors
    ("Z72.0", "Tobacco use", "Consum de tutun"),
    ("Z82.4", "Family history of ischaemic heart disease and other diseases of the circulatory system",
     "Antecedente familiale de cardiopatie ischemică și alte boli ale aparatului circulator"),
    ("Z86.7", "Personal history of diseases of the circulatory system",
     "Antecedente personale de boli ale aparatului circulator"),
    ("Z92.1", "Personal history of long-term (current) use of anticoagulants",
     "Antecedente personale de tratament anticoagulant de lungă durată (actual)"),
    ("Z95.0", "Presence of cardiac pacemaker", "Prezența unui stimulator cardiac"),
    ("Z95.1", "Presence of aortocoronary bypass graft", "Prezența unui bypass aortocoronarian"),
    ("Z95.2", "Presence of prosthetic heart valve", "Prezența unei proteze valvulare cardiace"),
    ("Z95.5", "Presence of coronary angioplasty implant and graft",
     "Prezența unui implant de angioplastie coronariană (stent)"),
    ("Z95.8", "Presence of other cardiac and vascular implants and grafts",
     "Prezența altor implanturi și grefe cardiace și vasculare"),
]


def seed(apps, schema_editor):
    DiagnosisCode = apps.get_model("registryform", "DiagnosisCode")
    for code, name_en, name_ro in CODES:
        DiagnosisCode.objects.get_or_create(
            code=code, defaults={"name_en": name_en, "name_ro": name_ro}
        )


def unseed(apps, schema_editor):
    # Keep any code a diagnosis already uses (the FK is PROTECT).
    DiagnosisCode = apps.get_model("registryform", "DiagnosisCode")
    DiagnosisCode.objects.filter(
        code__in=[code for code, _en, _ro in CODES], diagnoses__isnull=True
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("registryform", "0019_diagnosis"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
