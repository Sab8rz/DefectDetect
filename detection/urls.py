from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('create/', views.create_model, name='create_model'),
    path('model/<uuid:pk>/', views.model_detail, name='model_detail'),
    path('model/<uuid:pk>/retrain/', views.retrain_model, name='retrain_model'),
    path('model/<uuid:pk>/status/', views.check_model_status, name='check_model_status'),
    path('model/<uuid:pk>/download/', views.download_model, name='download_model'),
    path('model/<uuid:pk>/delete/', views.delete_model, name='delete_model'),
    path('model/<uuid:pk>/check/', views.check_image, name='check_image'),
    path('model/<uuid:pk>/check-result/<str:task_id>/', views.check_result, name='check_result'),
    path('model/<uuid:pk>/check-batch/<int:batch_pk>/delete/', views.delete_check_batch, name='delete_check_batch'),
]
