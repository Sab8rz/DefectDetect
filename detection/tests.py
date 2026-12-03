from django.test import TestCase, Client
from django.urls import reverse
from .models import DetectionModel, TrainingImage


class DetectionModelTests(TestCase):
    """Тесты модели DetectionModel."""

    def setUp(self):
        self.client = Client()
        self.model = DetectionModel.objects.create(
            name='Test Model',
            description='Test description',
            status='pending'
        )

    def test_model_creation(self):
        """Тест создания модели."""
        self.assertEqual(self.model.name, 'Test Model')
        self.assertEqual(self.model.status, 'pending')
        self.assertIsNotNone(self.model.id)

    def test_model_str(self):
        """Тест строкового представления."""
        self.assertEqual(str(self.model), 'Test Model (Ожидание)')

    def test_dashboard_view(self):
        """Тест главной страницы."""
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Model')

    def test_create_model_view_get(self):
        """Тест страницы создания модели (GET)."""
        response = self.client.get(reverse('create_model'))
        self.assertEqual(response.status_code, 200)

    def test_model_detail_view(self):
        """Тест страницы деталей модели."""
        response = self.client.get(reverse('model_detail', args=[self.model.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Model')

    def test_check_status_api(self):
        """Тест API проверки статуса."""
        response = self.client.get(reverse('check_model_status', args=[self.model.pk]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'pending')


class TrainingImageTests(TestCase):
    """Тесты модели TrainingImage."""

    def setUp(self):
        self.model = DetectionModel.objects.create(
            name='Test Model',
            status='pending'
        )

    def test_image_creation(self):
        """Тест создания записи изображения."""
        # Без реального файла - только проверка модели
        self.assertEqual(self.model.images.count(), 0)
