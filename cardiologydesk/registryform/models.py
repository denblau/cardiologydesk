from django.db import models


class Patient(models.Model):

    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    
    dateofbirth = models.DateField()
    age = models.IntegerField()

    def __str__(self):
        return f'Patient {self.pk}'


class Visit(models.Model):

    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)
    
    details = models.TextField(max_length=400, null=True)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return f'Visit {self.pk}'