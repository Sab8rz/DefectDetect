import re
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, FileResponse
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from .models import DetectionModel, TrainingImage, DEFECT_TYPE_CHOICES
from .forms import DetectionModelForm, ImageUploadForm
from .tasks import train_model

BATCH_KEY = re.compile(r'^defective_images_(\d+)$')


@login_required
def dashboard(request):
    """Главная страница - список всех моделей"""
    models_list = DetectionModel.objects.all()
    context = {
        'models': models_list,
        'total_models': models_list.count(),
        'completed_models': models_list.filter(status='completed').count(),
        'training_models': models_list.filter(status='training').count(),
    }
    return render(request, 'detection/dashboard.html', context)


@login_required
def create_model(request):
    """Создание модели: эталонные фото + пачки брака по типам дефектов"""
    batch_errors = []

    if request.method == 'POST':
        form = DetectionModelForm(request.POST)
        image_form = ImageUploadForm(request.POST, request.FILES)

        valid_types = dict(DEFECT_TYPE_CHOICES)
        batches = []
        for key in request.FILES:
            match = BATCH_KEY.match(key)
            if not match:
                continue
            index = match.group(1)
            files = request.FILES.getlist(key)
            if files:
                batches.append((int(index), request.POST.get('defect_type_' + index, ''), files))
        batches.sort(key=lambda item: item[0])

        if not batches:
            batch_errors.append('Добавьте хотя бы одну пачку бракованных изображений')

        seen = set()
        for _, dtype, _files in batches:
            if dtype not in valid_types:
                batch_errors.append('У каждой пачки должен быть выбран тип дефекта')
            elif dtype in seen:
                batch_errors.append('Тип «%s» указан больше одного раза.' % valid_types[dtype])
            seen.add(dtype)
        batch_errors = list(dict.fromkeys(batch_errors))

        if form.is_valid() and image_form.is_valid() and not batch_errors:
            with transaction.atomic():
                detection_model = form.save()

                for img in image_form.cleaned_data['reference_images']:
                    TrainingImage.objects.create(
                        model=detection_model, image=img,
                        image_type='reference', filename=img.name
                    )

                for _, dtype, files in batches:
                    for img in files:
                        TrainingImage.objects.create(
                            model=detection_model, image=img,
                            image_type='defective', filename=img.name,
                            defect_type=dtype
                        )

            train_model.delay(str(detection_model.id))
            messages.success(request, 'Модель «%s» создана. Обучение запущено' % detection_model.name)
            return redirect('model_detail', pk=detection_model.id)
    else:
        form = DetectionModelForm()
        image_form = ImageUploadForm()

    return render(request, 'detection/create_model.html', {
        'form': form,
        'image_form': image_form,
        'defect_types': DEFECT_TYPE_CHOICES,
        'batch_errors': batch_errors,
    })


@login_required
def model_detail(request, pk):
    """Детальная страница модели"""
    model = get_object_or_404(DetectionModel, pk=pk)
    reference_images = model.images.filter(image_type='reference')
    defective_images = model.images.filter(image_type='defective')
    labels = dict(DEFECT_TYPE_CHOICES)
    defect_stats = [
        {'label': labels.get(row['defect_type']) or 'Не указан', 'count': row['count']}
        for row in defective_images.values('defect_type')
                                   .annotate(count=Count('id'))
                                   .order_by('-count')
    ]
    
    context = {
        'model': model,
        'reference_images': reference_images,
        'defective_images': defective_images,
        'reference_count': reference_images.count(),
        'defective_count': defective_images.count(),
        'defect_stats': defect_stats,
        'defect_types': DEFECT_TYPE_CHOICES,
    }
    return render(request, 'detection/model_detail.html', context)


@login_required
@require_http_methods(["POST"])
def retrain_model(request, pk):
    """Переобучение модели"""
    model = get_object_or_404(DetectionModel, pk=pk)
    
    # сбрасываем метрики и статус
    model.status = 'pending'
    model.accuracy = None
    model.precision = None
    model.recall = None
    model.f1_score = None
    model.loss = None
    model.training_duration = None
    model.progress = 0
    model.started_at = None
    if model.model_file:
        model.model_file.delete(save=False)
    model.save()
    
    train_model.delay(str(model.id)) # запускаем новое обучение
    
    messages.success(request, f'Переобучение модели "{model.name}" запущено')
    return redirect('model_detail', pk=pk)


@login_required
def check_model_status(request, pk):
    """API для проверки статуса модели"""
    model = get_object_or_404(DetectionModel, pk=pk)
    elapsed = None
    if model.started_at and model.status in ('pending', 'training'):
        elapsed = max(0, int((timezone.now() - model.started_at).total_seconds()))
    return JsonResponse({
        'status': model.status,
        'status_display': model.get_status_display(),
        'progress': model.progress,
        'elapsed': elapsed,
        'accuracy': model.accuracy,
        'precision': model.precision,
        'recall': model.recall,
        'f1_score': model.f1_score,
        'loss': model.loss,
        'training_duration': model.training_duration,
    })


@login_required
def download_model(request, pk):
    """Скачивание обученной модели"""
    model = get_object_or_404(DetectionModel, pk=pk, status='completed')
    if not model.model_file:
        messages.error(request, 'Файл модели ещё не сформирован.')
        return redirect('model_detail', pk=pk)
    safe = re.sub(r'[^\w.\-]+', '_', model.name)
    return FileResponse(
        model.model_file.open('rb'),
        as_attachment=True,
        filename='%s.pkl' % safe,
        content_type='application/octet-stream',
    )


@login_required
@require_http_methods(["DELETE", "POST"])
def delete_model(request, pk):
    """Удаление модели"""
    model = get_object_or_404(DetectionModel, pk=pk)
    model.delete()
    messages.success(request, 'Модель удалена')
    return redirect('dashboard')
