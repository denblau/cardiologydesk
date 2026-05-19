# PHI Field Inventory

All fields listed below must remain encrypted. Any new field that holds patient-identifiable or health data must be added here.

| Model       | Field            | Encrypted type          |
|-------------|------------------|-------------------------|
| `Patient`   | `medicalhistory` | `EncryptedTextField`    |
| `Patient`   | `dateofbirth`    | `EncryptedDateField`    |
| `Visit`     | `details`        | `EncryptedTextField`    |
| `Admission` | `reason`         | `EncryptedTextField`    |
| `Admission` | `notes`          | `EncryptedTextField`    |

## Non-encrypted but sensitive
- `Patient.firstname`, `Patient.lastname` — identifying but not PHI under the project's current threat model.
- `Bill.additional_cost`, `Bill.total_cost` — financial data; not PHI but access-controlled.
