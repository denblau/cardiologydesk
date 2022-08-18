from django.db import models


class Patient(models.Model):

    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    
    dateOfBirth = models.DateField()
    age = models.IntegerField()

    def __str__(self):
        return f'Patient {self.pk}'


class Birth(models.Model):

    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)

    entrydate = models.DateField(auto_now_add=True)
    entrytime = models.TimeField(auto_now_add=True)

    internment_datetime = models.DateTimeField()
    birth_datetime = models.DateTimeField()

    extra_info = models.CharField(max_length=300)

    def __str__(self):
        return f'Birth {self.pk}'

class Newborn(models.Model):

    APGAR_SCORES = (
        (1, '1'),
        (2, '2'),
        (3, '3'),
        (4, '4'),
        (5, '5'),
        (6, '6'),
        (7, '7'),
        (8, '8'),
        (9, '9'),
        (10,'10')
    )

    birthnumber = models.ForeignKey(Birth, on_delete=models.CASCADE)
    
    apgar_score = models.PositiveIntegerField(choices=APGAR_SCORES)
    weight = models.IntegerField()

class Visit(models.Model):

    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)
    birthnumber = models.ForeignKey(Birth, blank=True, null=True, on_delete=models.CASCADE)
    
    details = models.CharField(max_length=400)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return f'Visit {self.pk}'