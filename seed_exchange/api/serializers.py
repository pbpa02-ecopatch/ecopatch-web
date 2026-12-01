from rest_framework import serializers

from seed_exchange.models import SeedExchange


class SeedExchangeSerializer(serializers.ModelSerializer):
    """Satu listing Seed Exchange untuk `/api/seeds/`."""

    item_type_display = serializers.CharField(source='get_item_type_display', read_only=True)
    transaction_type_display = serializers.CharField(
        source='get_transaction_type_display', read_only=True
    )
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    owner = serializers.CharField(source='user.username', read_only=True)
    owner_contact = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    is_requester = serializers.SerializerMethodField()
    image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = SeedExchange
        fields = [
            'id',
            'title',
            'item_type',
            'item_type_display',
            'plant_name',
            'city',
            'transaction_type',
            'transaction_type_display',
            'status',
            'status_display',
            'description',
            'image',
            'owner',
            'owner_contact',
            'is_owner',
            'is_requester',
            'created_at',
            'updated_at',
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

    def get_is_requester(self, listing):
        request = self.context.get('request')
        return bool(
            request
            and request.user.is_authenticated
            and listing.reserved_by_id == request.user.id
        )
