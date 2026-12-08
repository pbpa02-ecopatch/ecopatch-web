from rest_framework import serializers
from .models import GardenJournal

MAX_JOURNAL_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


class GardenJournalSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    plant_condition_display = serializers.CharField(source="get_plant_condition_display", read_only=True)
    cover_pattern_display = serializers.CharField(source="get_cover_pattern_display", read_only=True)
    badge_color = serializers.CharField(source="get_condition_display_badge", read_only=True)

    class Meta:
        model = GardenJournal
        fields = [
            "id",
            "user",
            "username",
            "ecopatch",
            "ecopatch_name",
            "plant_name",
            "date",
            "title",
            "notes",
            "plant_condition",
            "plant_condition_display",
            "plant_height",
            "cover_pattern",
            "cover_pattern_display",
            "cover_color",
            "image",
            "badge_color",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "user", "username", "created_at", "updated_at"]

    def validate_plant_name(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Nama tanaman wajib diisi.")
        return value.strip()

    def validate_plant_height(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Ukuran atau tinggi tanaman tidak boleh negatif.")
        return value

    def validate_image(self, value):
        if value is None:
            return value
        if value.size > MAX_JOURNAL_IMAGE_BYTES:
            raise serializers.ValidationError("Ukuran foto maksimal 5 MB.")
        content_type = getattr(value, "content_type", None)
        if content_type and content_type not in ALLOWED_IMAGE_TYPES:
            raise serializers.ValidationError("Format foto harus JPG, PNG, atau WebP.")
        return value
