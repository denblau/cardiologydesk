# PHI Field Types

| Django field       | Encrypted equivalent             | Use for                        |
|--------------------|----------------------------------|--------------------------------|
| `TextField`        | `EncryptedTextField`             | Free-text clinical notes       |
| `DateField`        | `EncryptedDateField`             | Date of birth, event dates     |
| `IntegerField`     | `EncryptedIntegerField`          | Numeric PHI (e.g. MRN)        |
| `CharField`        | `EncryptedCharField`             | Short PHI strings              |

Import: `from encrypted_model_fields.fields import EncryptedTextField, EncryptedDateField`

Rule: any field that could identify a patient or describe their health status must use an encrypted type.
