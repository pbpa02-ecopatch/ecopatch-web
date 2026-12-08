from rest_framework import serializers

from my_ecopatch.models import EcoPatch, PatchPlant
from plant_library.models import Plant


class EcoPatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = EcoPatch
        fields = ('id', 'name', 'space_type', 'size_m2', 'sunlight', 'city', 'goal')
        read_only_fields = ('id', 'city')


class PatchPlantSerializer(serializers.ModelSerializer):
    plant = serializers.PrimaryKeyRelatedField(queryset=Plant.objects.all())
    plant_name = serializers.SerializerMethodField()

    class Meta:
        model = PatchPlant
        fields = ('id', 'plant', 'plant_name', 'quantity', 'status', 'planted_at')

    def get_plant_name(self, row):
        return row.plant.name if row.plant_id else row.plant_name


class PatchPlantStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatchPlant
        fields = ('id', 'status')

    def update(self, instance, validated_data):
        instance.status = validated_data.get('status', instance.status)
        instance.save(update_fields=['status'])
        return instance
