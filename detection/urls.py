from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('create/', views.create_model, name='create_model'),
    path('model/<uuid:pk>/', views.model_detail, name='model_detail'),
    path('model/<uuid:pk>/retrain/', views.retrain_model, name='retrain_model'),
    path('model/<uuid:pk>/status/', views.check_model_status, name='check_model_status'),
    path('model/<uuid:pk>/download/', views.download_model, name='download_model'),
    path('model/<uuid:pk>/delete/', views.delete_model, name='delete_model'),
]
