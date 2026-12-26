from rest_framework import serializers

from .models import Category, City, District, State


class CategorySerializer(serializers.ModelSerializer):
    artist_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "artist_count"]


class StateSerializer(serializers.ModelSerializer):
    class Meta:
        model = State
        fields = ["id", "name", "code", "is_union_territory"]


class DistrictSerializer(serializers.ModelSerializer):
    state_name = serializers.CharField(source="state.name", read_only=True)

    class Meta:
        model = District
        fields = ["id", "name", "state_id", "state_name"]


class CitySerializer(serializers.ModelSerializer):
    district_name = serializers.CharField(source="district.name", read_only=True)
    state_name = serializers.CharField(source="state.name", read_only=True)

    class Meta:
        model = City
        fields = [
            "id",
            "name",
            "district_id",
            "district_name",
            "state_id",
            "state_name",
        ]


class StrictCharField(serializers.CharField):
    """CharField that rejects non-string JSON inputs (e.g., int, bool, list, dict)."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class SupportInquirySerializer(serializers.Serializer):
    subject = StrictCharField(
        max_length=120,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "Subject is required.",
            "blank": "Subject cannot be empty.",
            "null": "Subject cannot be null.",
            "invalid": "Subject must be a valid string.",
            "max_length": "Subject cannot exceed 120 characters.",
        },
    )
    message = StrictCharField(
        max_length=2000,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "Message is required.",
            "blank": "Message cannot be empty.",
            "null": "Message cannot be null.",
            "invalid": "Message must be a valid string.",
            "max_length": "Message cannot exceed 2000 characters.",
        },
    )

    def validate_subject(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Subject cannot be empty.")
        return cleaned

    def validate_message(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Message cannot be empty.")
        return cleaned
