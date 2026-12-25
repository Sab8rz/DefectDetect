from django.db import models
from django.conf import settings
import uuid


class DetectionModel(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Ожидание'),
        ('training', 'Обучение'),
        ('completed', 'Завершено'),
        ('failed', 'Ошибка'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField('Название модели', max_length=200)
    description = models.TextField('Описание', blank=True, default='')
    status = models.CharField('Статус', max_length=20, choices=STATUS_CHOICES, default='pending')
    celery_task_id = models.CharField('ID задачи Celery', max_length=255, blank=True, default='')
    progress = models.PositiveSmallIntegerField('Прогресс обучения, %', default=0)
    started_at = models.DateTimeField('Начало обучения', null=True, blank=True)
    accuracy = models.FloatField('Точность', null=True, blank=True)
    precision = models.FloatField('Precision', null=True, blank=True)
    recall = models.FloatField('Recall', null=True, blank=True)
    f1_score = models.FloatField('F1 Score', null=True, blank=True)
    loss = models.FloatField('Loss', null=True, blank=True)
    training_duration = models.IntegerField('Длительность обучения (сек)', null=True, blank=True)
    best_model_name = models.CharField('Лучшая модель', max_length=50, blank=True, default='')
    candidate_metrics = models.JSONField('Метрики кандидатов', null=True, blank=True)
    metrics_note = models.CharField('Как получены метрики', max_length=200, blank=True, default='')
    model_file = models.FileField('Файл модели', upload_to='models/', null=True, blank=True)
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлена', auto_now=True)
    
    class Meta:
        verbose_name = 'Модель обнаружения'
        verbose_name_plural = 'Модели обнаружения'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_status_display()})"


DEFECT_TYPE_CHOICES = [
    ('crack', 'Трещина'),
    ('chip', 'Скол'),
    ('scratch', 'Царапина'),
    ('corrosion', 'Коррозия'),
    ('deformation', 'Деформация'),
    ('other', 'Другое'),
]


class TrainingImage(models.Model):
    """Изображения для обучения модели"""
    
    IMAGE_TYPE_CHOICES = [
        ('reference', 'Эталонная'),
        ('defective', 'Бракованная'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    model = models.ForeignKey(DetectionModel, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField('Изображение', upload_to='images/')
    image_type = models.CharField('Тип', max_length=20, choices=IMAGE_TYPE_CHOICES)
    filename = models.CharField('Имя файла', max_length=255, blank=True)
    uploaded_at = models.DateTimeField('Загружено', auto_now_add=True)
    defect_type = models.CharField('Тип дефекта', max_length=20, choices=DEFECT_TYPE_CHOICES, blank=True, default='')
    
    class Meta:
        verbose_name = 'Изображение'
        verbose_name_plural = 'Изображения'
    
    def __str__(self):
        return f"{self.filename} ({self.get_image_type_display()})"


class CheckBatch(models.Model):
    model = models.ForeignKey(DetectionModel, on_delete=models.CASCADE, related_name='check_batches')
    created_at = models.DateTimeField('Дата проверки', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Проверка деталей'
        verbose_name_plural = 'Проверки деталей'

    @property
    def good_count(self):
        return self.items.filter(label='reference').count()

    @property
    def bad_count(self):
        return self.items.filter(label='defective').count()

    def __str__(self):
        return 'Проверка %s (%s)' % (self.model.name, self.created_at.strftime('%d.%m.%Y %H:%M'))


class CheckItem(models.Model):
    """Результат по одному фото внутри проверки."""
    batch = models.ForeignKey(CheckBatch, on_delete=models.CASCADE, related_name='items')
    image = models.ImageField('Фото', upload_to='checks/')
    filename = models.CharField('Исходное имя файла', max_length=255)
    label = models.CharField('Вердикт', max_length=20)
    confidence = models.FloatField('Вероятность', null=True, blank=True)

    def __str__(self):
        return self.filename
