
from django.views.generic import (
    TemplateView,
)


class HomePageView(TemplateView):
    template_name = "registryform/home.html"


class AboutPageView(TemplateView):
    template_name = "registryform/about.html"
