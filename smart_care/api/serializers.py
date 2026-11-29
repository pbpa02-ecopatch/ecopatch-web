from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from smart_care.forms import DATE_WINDOW_DAYS, NOTES_MAX_LENGTH
from smart_care.models import CareTask
from smart_care.plant_source import link_task, user_patch_plants


class UserPlantField(serializers.PrimaryKeyRelatedField):
    """Pilihan tanaman dibatasi ke tanaman milik user yang login (sama seperti dropdown di form web).

    Id tanaman user lain diperlakukan sebagai id yang tidak ada, jadi keberadaannya tidak bocor. Tanaman dari
    tugas yang sedang diubah tetap boleh dipilih walau statusnya di My EcoPatch sudah berpindah.
    """

    def get_queryset(self):
        instance = getattr(self.parent, 'instance', None)
        keep = instance.patch_plant_id if isinstance(instance, CareTask) else None
        return user_patch_plants(self.context['request'].user, keep=keep)


class CareTaskSerializer(serializers.ModelSerializer):
    # Aturan validasi mengikuti CareTaskForm di web: tanaman wajib, tanggal dalam jendela 30 hari, catatan maks 500.
    patch_plant = UserPlantField(
        required=False,
        error_messages={
            'required': 'Pilih tanamannya dulu.',
            'null': 'Pilih tanamannya dulu.',
            'does_not_exist': 'Tanaman ini tidak tersedia. Pilih dari daftar.',
            'incorrect_type': 'Tanaman ini tidak tersedia. Pilih dari daftar.',
        },
    )
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=NOTES_MAX_LENGTH,
        error_messages={'max_length': f'Catatan maksimal {NOTES_MAX_LENGTH} karakter.'},
    )
    task_type_display = serializers.CharField(source='get_task_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    patch_name = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = CareTask
        fields = [
            'id', 'patch_plant', 'plant_name', 'patch_name', 'task_type', 'task_type_display', 'due_date', 'notes',
            'is_outdoor', 'status', 'status_display', 'source', 'completed_at', 'created_at', 'is_overdue',
        ]
        # Nama dan flag outdoor disalin dari tanaman saat disimpan (link_task); status berubah lewat complete/undo;
        # pemilik diisi dari token. Semuanya tidak bisa dipalsukan lewat body request.
        read_only_fields = ['plant_name', 'is_outdoor', 'status', 'source', 'completed_at', 'created_at']
        extra_kwargs = {
            'task_type': {
                'error_messages': {
                    'required': 'Pilih jenis tugasnya dulu.',
                    'invalid_choice': 'Jenis tugas ini tidak tersedia.',
                },
            },
            # Model punya default (hari ini), tapi form web mewajibkan tanggal; API ikut mewajibkannya.
            'due_date': {
                'required': True,
                'error_messages': {'required': 'Isi tanggalnya dulu.', 'invalid': 'Tanggalnya belum benar.'},
            },
        }

    def get_patch_name(self, obj):
        return obj.patch_plant.patch.name if obj.patch_plant_id else ''

    def get_is_overdue(self, obj):
        return obj.status == CareTask.Status.PENDING and obj.due_date < timezone.localdate()

    def validate_due_date(self, value):
        # Tugas lama yang tanggalnya tidak diubah tetap boleh diedit (catatan atau jenisnya bisa dibetulkan).
        if self.instance is not None and value == self.instance.due_date:
            return value
        today = timezone.localdate()
        if not today - timedelta(days=DATE_WINDOW_DAYS) <= value <= today + timedelta(days=DATE_WINDOW_DAYS):
            raise serializers.ValidationError('Tanggal harus dalam rentang 30 hari dari hari ini.')
        return value

    def validate(self, attrs):
        instance = self.instance
        plant = attrs.get('patch_plant', instance.patch_plant if instance else None)
        # Tugas lama tanpa tautan tanaman boleh tetap tanpa tanaman; tugas baru wajib memilih tanaman.
        if plant is None and (instance is None or instance.patch_plant_id is not None):
            raise serializers.ValidationError({'patch_plant': 'Pilih tanamannya dulu.'})

        # Tugas hasil saran dilindungi constraint unik di database; dicek di sini supaya error-nya 400, bukan 500.
        if instance is not None and plant is not None and instance.source == CareTask.Source.SUGGESTED:
            clash = CareTask.objects.filter(
                user=self.context['request'].user,
                patch_plant=plant,
                task_type=attrs.get('task_type', instance.task_type),
                due_date=attrs.get('due_date', instance.due_date),
                source=CareTask.Source.SUGGESTED,
            ).exclude(pk=instance.pk)
            if clash.exists():
                raise serializers.ValidationError('Saran yang sama untuk tanaman dan tanggal ini sudah ada.')
        return attrs

    def create(self, validated_data):
        plant = validated_data.pop('patch_plant')
        task = CareTask(user=self.context['request'].user, **validated_data)
        link_task(task, plant)
        task.save()
        return task

    def update(self, instance, validated_data):
        plant = validated_data.pop('patch_plant', None)
        for name, value in validated_data.items():
            setattr(instance, name, value)
        if plant is not None and plant.pk != instance.patch_plant_id:
            link_task(instance, plant)
        instance.save()
        return instance
