"""Serializer untuk API mobile EcoPatch.

Aturan yang dipegang di sini:

- Nama field JSON sama dengan field model Django (snake_case).
- Field pilihan mengirim nilai mentah (mis. ``watering: "high"``) sekaligus
  label bacaannya (``watering_display: "Sering"``), supaya aplikasi tidak perlu
  menyalin daftar pilihan.
- URL gambar dikirim absolut, jadi Flutter bisa langsung memakainya.
"""

from django.contrib.auth.models import User
from rest_framework import serializers

from garden_journal.models import GardenJournal
from main.models import Profile
from my_ecopatch.models import EcoPatch, PatchPlant
from plant_library.models import Plant
from seed_exchange.models import SeedExchange
from smart_care.models import CareTask


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ['city', 'whatsapp', 'instagram']


class UserSerializer(serializers.ModelSerializer):
    """Data user untuk ``auth/me/`` dan respons register/login."""

    profile = ProfileSerializer(read_only=True)
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'full_name', 'is_staff', 'profile']

    def get_full_name(self, user):
        return user.get_full_name() or user.username


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError('Username sudah dipakai.')
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data['username'],
            email=validated_data.get('email', ''),
            password=validated_data['password'],
            first_name=validated_data.get('first_name', ''),
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class PlantSerializer(serializers.ModelSerializer):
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
            'id', 'name', 'scientific_name',
            'category', 'category_display',
            'sunlight', 'sunlight_display',
            'watering', 'watering_display', 'watering_interval_days',
            'difficulty', 'difficulty_display',
            'indoor_outdoor', 'indoor_outdoor_display',
            'space_requirement', 'space_requirement_display',
            'description', 'image_url',
        ]


class PatchPlantSerializer(serializers.ModelSerializer):
    """Tanaman di dalam satu EcoPatch.

    ``patch`` selalu diisi dari URL (``ecopatches/<id>/plants/``) atau dari
    tanaman yang sudah ada, jadi tidak pernah diterima dari body.
    """

    plant_detail = PlantSerializer(source='plant', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = PatchPlant
        fields = ['id', 'plant', 'plant_detail', 'plant_name', 'quantity', 'status', 'status_display', 'planted_at']
        read_only_fields = ['id']
        extra_kwargs = {
            'plant': {'required': False, 'allow_null': True},
            'plant_name': {'required': False, 'allow_blank': True},
        }

    def validate(self, attrs):
        plant = attrs.get('plant') or getattr(self.instance, 'plant', None)
        if plant is None:
            raise serializers.ValidationError({'plant': 'Pilih tanaman dari Plant Library.'})
        if not attrs.get('plant_name') and not getattr(self.instance, 'plant_name', ''):
            attrs['plant_name'] = plant.name
        return attrs


class EcoPatchSerializer(serializers.ModelSerializer):
    plants = PatchPlantSerializer(many=True, read_only=True)
    space_type_display = serializers.CharField(source='get_space_type_display', read_only=True)
    sunlight_display = serializers.CharField(source='get_sunlight_display', read_only=True)
    city = serializers.ChoiceField(choices=EcoPatch.CITY_CHOICES, required=False)

    class Meta:
        model = EcoPatch
        fields = [
            'id', 'name',
            'space_type', 'space_type_display',
            'size_m2',
            'sunlight', 'sunlight_display',
            'city', 'goal', 'created_at', 'plants',
        ]
        read_only_fields = ['id', 'created_at']


class CareTaskSerializer(serializers.ModelSerializer):
    task_type_display = serializers.CharField(source='get_task_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    patch_plant_name = serializers.CharField(source='patch_plant.plant_name', read_only=True)

    class Meta:
        model = CareTask
        fields = [
            'id', 'patch_plant', 'patch_plant_name', 'plant_name',
            'task_type', 'task_type_display',
            'due_date', 'notes', 'is_outdoor',
            'status', 'status_display', 'completed_at',
            'source', 'created_at',
        ]
        read_only_fields = ['id', 'completed_at', 'source', 'created_at']

    def validate_patch_plant(self, patch_plant):
        request = self.context.get('request')
        if patch_plant is not None and request is not None and patch_plant.patch.owner_id != request.user.id:
            raise serializers.ValidationError('Tanaman ini bukan milikmu.')
        return patch_plant

    def validate(self, attrs):
        patch_plant = attrs.get('patch_plant') or getattr(self.instance, 'patch_plant', None)
        if patch_plant is not None:
            if not attrs.get('plant_name') and not getattr(self.instance, 'plant_name', ''):
                attrs['plant_name'] = patch_plant.plant_name
            if 'is_outdoor' not in attrs and self.instance is None:
                attrs['is_outdoor'] = patch_plant.patch.space_type != EcoPatch.SpaceType.INDOOR
        return attrs


class GardenJournalSerializer(serializers.ModelSerializer):
    condition_display = serializers.CharField(source='get_plant_condition_display', read_only=True)
    cover_pattern_display = serializers.CharField(source='get_cover_pattern_display', read_only=True)
    image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = GardenJournal
        fields = [
            'id', 'ecopatch', 'ecopatch_name', 'plant_name',
            'date', 'title', 'notes',
            'plant_condition', 'condition_display',
            'plant_height',
            'cover_pattern', 'cover_pattern_display', 'cover_color',
            'image', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'ecopatch_name', 'created_at', 'updated_at']

    def validate_plant_height(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError('Tinggi tanaman tidak boleh negatif.')
        return value

    def validate_ecopatch(self, ecopatch):
        request = self.context.get('request')
        if ecopatch is not None and request is not None and ecopatch.owner_id != request.user.id:
            raise serializers.ValidationError('EcoPatch ini bukan milikmu.')
        return ecopatch


class SeedExchangeSerializer(serializers.ModelSerializer):
    item_type_display = serializers.CharField(source='get_item_type_display', read_only=True)
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    owner = serializers.CharField(source='user.username', read_only=True)
    owner_contact = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = SeedExchange
        fields = [
            'id', 'title', 'item_type', 'item_type_display',
            'plant_name', 'city',
            'transaction_type', 'transaction_type_display',
            'status', 'status_display',
            'description', 'image', 'owner', 'owner_contact', 'is_owner',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'status', 'created_at', 'updated_at']

    def get_owner_contact(self, listing):
        """Kontak hanya untuk pengguna yang sudah login, sama seperti di web."""
        request = self.context.get('request')
        if request is None or not request.user.is_authenticated:
            return ''
        return listing.owner_contact

    def get_is_owner(self, listing):
        request = self.context.get('request')
        return bool(request and request.user.is_authenticated and listing.user_id == request.user.id)
