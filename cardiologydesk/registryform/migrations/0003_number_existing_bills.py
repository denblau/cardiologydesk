from django.db import migrations


def number_existing_bills(apps, schema_editor):
    """Give existing bills sequential invoice numbers in creation order."""
    Bill = apps.get_model("registryform", "Bill")
    HistoricalBill = apps.get_model("registryform", "HistoricalBill")
    InvoiceCounter = apps.get_model("registryform", "InvoiceCounter")
    last = 0
    for bill_id in Bill.objects.order_by("created_at", "pk").values_list("pk", flat=True):
        last += 1
        Bill.objects.filter(pk=bill_id).update(invoice_number=last)
        HistoricalBill.objects.filter(id=bill_id).update(invoice_number=last)
    # History rows of bills deleted before numbering existed get 0 ("none").
    HistoricalBill.objects.filter(invoice_number__isnull=True).update(invoice_number=0)
    InvoiceCounter.objects.update_or_create(
        name="invoice", defaults={"last_value": last}
    )


class Migration(migrations.Migration):

    dependencies = [
        ("registryform", "0002_bill_payment_status"),
    ]

    operations = [
        migrations.RunPython(number_existing_bills, migrations.RunPython.noop),
    ]
