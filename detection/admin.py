from django.contrib import admin
from .models import DetectionModel, TrainingImage


@admin.register(DetectionModel)
class DetectionModelAdmin(admin.ModelAdmin):
    list_display = ['name', 'status', 'accuracy', 'f1_score', 'created_at', 'best_model_name', 'owner']
    list_filter = ['status', 'created_at', 'owner']
    search_fields = ['name', 'description']
    readonly_fields = ['celery_task_id', 'accuracy', 'precision', 'recall', 'f1_score', 'loss', 'training_duration']


@admin.register(TrainingImage)
class TrainingImageAdmin(admin.ModelAdmin):
    list_display = ['filename', 'model', 'image_type', 'uploaded_at']
    list_filter = ['image_type', 'uploaded_at']
