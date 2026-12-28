from rest_framework import serializers


class MovieBody(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    overview = serializers.CharField(help_text="Can be empty.")
    poster = serializers.CharField(help_text="The https address of a picture. Can be empty.")
    year = serializers.IntegerField(allow_null=True)
    source = serializers.ChoiceField(  # type: ignore[assignment]
        ["tmdb", "own"], help_text="Show the notice of TMDB with its movies."
    )
