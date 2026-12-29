from rest_framework import serializers


class SentenceBody(serializers.Serializer):
    number = serializers.IntegerField(help_text="From 1. Send it as `sentence` with a recording.")
    text = serializers.CharField(help_text="Send exactly this as `text` with a recording.")


class ArticleTitle(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    level = serializers.CharField(help_text="`A1`, `A2`, `B1`, `B2` or `C1`.")
    author = serializers.CharField(help_text="Can be empty.")


class ArticleBody(ArticleTitle):
    source = serializers.CharField(help_text="Can be empty.")  # type: ignore[assignment]
    sentences = SentenceBody(many=True)
