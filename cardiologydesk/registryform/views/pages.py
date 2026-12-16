
from django.shortcuts import redirect
from django.views.generic import (
    TemplateView,
)


class HomePageView(TemplateView):
    """Public homepage; signed-in staff go straight to the desk."""

    template_name = "registryform/home.html"

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("desk")
        return super().get(request, *args, **kwargs)


class AboutPageView(TemplateView):
    template_name = "registryform/about.html"
