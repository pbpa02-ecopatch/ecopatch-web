from rest_framework import serializers

from my_ecopatch.models import EcoPatch


class EcoPatchSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = EcoPatch
        fields = ('id', 'name', 'space_type', 'size_m2', 'sunlight', 'city', 'goal')
        read_only_fields = fields
