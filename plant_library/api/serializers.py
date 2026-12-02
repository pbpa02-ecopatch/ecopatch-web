from rest_framework import serializers

from plant_library.models import Plant


class PlantSerializer(serializers.ModelSerializer):
    """Serializer master data tanaman untuk endpoint `/api/plants/`."""

    category_display = serializers.CharField(source='get_category_display', read_only=True)
    sunlight_display = serializers.CharField(source='get_sunlight_display', read_only=True)
    watering_display = serializers.CharField(source='get_watering_display', read_only=True)
    difficulty_display = serializers.CharField(source='get_difficulty_display', read_only=True)
    indoor_outdoor_display = serializers.CharField(source='get_indoor_outdoor_display', read_only=True)
    space_requirement_display = serializers.CharField(source='get_space_requirement_display', read_only=True)
    watering_interval_days = serializers.IntegerField(read_only=True)

    class Meta:
        model = Plant
        fields = [
            'id',
            'name',
            'scientific_name',
            'category',
            'category_display',
            'sunlight',
            'sunlight_display',
            'watering',
            'watering_display',
            'difficulty',
            'difficulty_display',
            'indoor_outdoor',
            'indoor_outdoor_display',
            'space_requirement',
            'space_requirement_display',
            'description',
            'image_url',
            'watering_interval_days',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'watering_interval_days', 'created_at', 'updated_at']
        extra_kwargs = {
            'name': {
                'error_messages': {
                    'required': 'Nama tanaman wajib diisi.',
                    'blank': 'Nama tanaman wajib diisi.',
                },
            },
            'category': {
                'error_messages': {
                    'required': 'Pilih kategori tanaman.',
                    'invalid_choice': 'Kategori tanaman tidak tersedia.',
                },
            },
            'sunlight': {
                'error_messages': {
                    'required': 'Pilih kebutuhan cahaya.',
                    'invalid_choice': 'Pilihan cahaya tidak tersedia.',
                },
            },
            'watering': {
                'error_messages': {
                    'required': 'Pilih frekuensi penyiraman.',
                    'invalid_choice': 'Pilihan penyiraman tidak tersedia.',
                },
            },
            'difficulty': {
                'error_messages': {
                    'required': 'Pilih tingkat kesulitan.',
                    'invalid_choice': 'Pilihan kesulitan tidak tersedia.',
                },
            },
            'indoor_outdoor': {
                'error_messages': {
                    'required': 'Pilih penempatan tanaman.',
                    'invalid_choice': 'Pilihan penempatan tidak tersedia.',
                },
            },
            'space_requirement': {
                'error_messages': {
                    'required': 'Pilih kebutuhan ruang.',
                    'invalid_choice': 'Pilihan ruang tidak tersedia.',
                },
            },
        }
