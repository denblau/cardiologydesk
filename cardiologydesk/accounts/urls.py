from django.contrib.auth import views as auth_views
from django.urls import path

from .forms import CustomPasswordResetForm, CustomSetPasswordForm
from .views import CustomLoginView, CustomLogoutView, CustomRegisterView

app_name = 'accounts'

urlpatterns = [
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', CustomLogoutView.as_view(), name='logout'),
    path('register/', CustomRegisterView.as_view(), name='register'),

    # Password reset flow (uses Django's auth views)
    path('password_reset/',
        auth_views.PasswordResetView.as_view(template_name='accounts/password_reset_form.html', form_class=CustomPasswordResetForm),
        name='password_reset'),
    path('password_reset/done/',
        auth_views.PasswordResetDoneView.as_view(template_name='accounts/password_reset_done.html'),
        name='password_reset_done'),
    path('reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(template_name='accounts/password_reset_confirm.html', form_class=CustomSetPasswordForm),
        name='password_reset_confirm'),
    path('reset/done/',
        auth_views.PasswordResetCompleteView.as_view(template_name='accounts/password_reset_complete.html'),
        name='password_reset_complete'),
]
