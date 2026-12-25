import os
import re
import uuid

from celery.result import AsyncResult
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import DetectionModel, TrainingImage, CheckBatch
from .forms import DetectionModelForm, ImageUploadForm
from .tasks import train_model, predict_images


def home(request):
    return render(request, 'detection/home.html')


@login_required
def dashboard(request):
    models_list = DetectionModel.objects.filter(owner=request.user)
    return render(request, 'detection/dashboard.html', {
        'models': models_list,
        'total_models': models_list.count(),
        'completed_models': models_list.filter(status='completed').count(),
        'training_models': models_list.filter(status='training').count(),
    })


@login_required
def create_model(request):
    if request.method == 'POST':
        form = DetectionModelForm(request.POST)
        image_form = ImageUploadForm(request.POST, request.FILES)
        if form.is_valid() and image_form.is_valid():
            with transaction.atomic():
                detection_model = form.save(commit=False)
                detection_model.owner = request.user
                detection_model.save()
                for img in image_form.cleaned_data['reference_images']:
                    TrainingImage.objects.create(
                        model=detection_model, image=img,
                        image_type='reference', filename=img.name)
                for img in image_form.cleaned_data['defective_images']:
                    TrainingImage.objects.create(
                        model=detection_model, image=img,
                        image_type='defective', filename=img.name)
            train_model.delay(str(detection_model.id))
            messages.success(request, 'Модель «%s» создана. Обучение запущено' % detection_model.name)
            return redirect('model_detail', pk=detection_model.id)
    else:
        form = DetectionModelForm()
        image_form = ImageUploadForm()
    return render(request, 'detection/create_model.html', {'form': form, 'image_form': image_form})


@login_required
def model_detail(request, pk):
    model = get_object_or_404(DetectionModel, pk=pk, owner=request.user)
    reference_images = model.images.filter(image_type='reference')
    defective_images = model.images.filter(image_type='defective')
    check_batches = model.check_batches.prefetch_related('items').all()[:10]
    return render(request, 'detection/model_detail.html', {
        'model': model,
        'reference_images': reference_images,
        'defective_images': defective_images,
        'reference_count': reference_images.count(),
        'defective_count': defective_images.count(),
        'check_batches': check_batches,
    })


@login_required
@require_http_methods(["POST"])
def retrain_model(request, pk):
    model = get_object_or_404(DetectionModel, pk=pk, owner=request.user)
    model.status = 'pending'
    model.progress = 0
    model.started_at = None
    model.accuracy = model.precision = model.recall = model.f1_score = model.loss = None
    model.training_duration = None
    model.best_model_name = ''
    model.candidate_metrics = None
    if model.model_file:
        model.model_file.delete(save=False)
    model.save()
    train_model.delay(str(model.id))
    messages.success(request, 'Переобучение модели «%s» запущено.' % model.name)
    return redirect('model_detail', pk=pk)


@login_required
def check_model_status(request, pk):
    model = get_object_or_404(DetectionModel, pk=pk, owner=request.user)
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
    model = get_object_or_404(DetectionModel, pk=pk, status='completed', owner=request.user)
    if not model.model_file:
        messages.error(request, 'Файл модели ещё не сформирован')
        return redirect('model_detail', pk=pk)
    safe = re.sub(r'[^\w.\-]+', '_', model.name)
    return FileResponse(model.model_file.open('rb'), as_attachment=True,
                        filename='%s.pkl' % safe, content_type='application/octet-stream')


@login_required
@require_http_methods(["POST"])
def check_image(request, pk):
    model = get_object_or_404(DetectionModel, pk=pk, status='completed', owner=request.user)
    if not model.model_file:
        return JsonResponse({'error': 'Модель ещё не обучена'}, status=400)
    files = request.FILES.getlist('images')
    if not files:
        return JsonResponse({'error': 'Файлы не переданы'}, status=400)
    if len(files) > 300:
        return JsonResponse({'error': 'Максимум 300 файлов за раз'}, status=400)
    tmp_dir = os.path.join(settings.MEDIA_ROOT, 'checks_tmp')
    os.makedirs(tmp_dir, exist_ok=True)
    pairs = []
    for img in files:
        tmp_path = os.path.join(tmp_dir, '%s_%s' % (uuid.uuid4().hex, img.name))
        with open(tmp_path, 'wb') as f:
            for chunk in img.chunks():
                f.write(chunk)
        pairs.append([tmp_path, img.name])
    task = predict_images.delay(str(model.pk), pairs)
    return JsonResponse({'task_id': task.id})


@login_required
def check_result(request, pk, task_id):
    get_object_or_404(DetectionModel, pk=pk, owner=request.user)
    res = AsyncResult(task_id)
    if not res.ready():
        return JsonResponse({'status': 'pending'})
    result = res.result
    if isinstance(result, dict) and 'results' in result:
        return JsonResponse({'status': 'done', 'batch_id': result['batch_id'], 'results': result['results']})
    if isinstance(result, dict) and 'error' in result:
        return JsonResponse({'status': 'failed', 'error': result['error']})
    return JsonResponse({'status': 'failed', 'error': str(result)})


@login_required
@require_http_methods(["DELETE", "POST"])
def delete_model(request, pk):
    model = get_object_or_404(DetectionModel, pk=pk, owner=request.user)
    files = []
    if model.model_file:
        files.append(model.model_file)
    for img in model.images.all():
        files.append(img.image)
    for batch in model.check_batches.all():
        for item in batch.items.all():
            files.append(item.image)
    for f in files:
        try:
            f.delete(save=False)
        except Exception:
            pass
    model.delete()
    messages.success(request, 'Модель и все её файлы удалены.')
    return redirect('dashboard')


@login_required
@require_http_methods(["POST"])
def delete_check_batch(request, pk, batch_pk):
    model = get_object_or_404(DetectionModel, pk=pk, owner=request.user)
    batch = get_object_or_404(CheckBatch, pk=batch_pk, model=model)
    for item in batch.items.all():
        try:
            item.image.delete(save=False)
        except Exception:
            pass
    batch.delete()
    messages.success(request, 'Пачка проверки удалена.')
    return redirect('model_detail', pk=pk)
