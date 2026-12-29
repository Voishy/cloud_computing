"""The answers of the API, for `openapi.json` and its pages."""

from typing import Any, get_args

from drf_spectacular.utils import OpenApiResponse
from rest_framework import serializers

from voishy.problems import MEDIA_TYPE, USUAL, Code


class SoundScore(serializers.Serializer):
    sound = serializers.CharField(help_text="A CMUdict sound without stress, such as `IY`.")
    score = serializers.FloatField()


class WordScore(serializers.Serializer):
    text = serializers.CharField()
    start = serializers.IntegerField(
        help_text="Position in the sent text, in UTF-16 units as in Kotlin."
    )
    end = serializers.IntegerField(help_text="Position after the word.")
    score = serializers.FloatField()
    needs_practice = serializers.BooleanField(
        help_text="False does not mean correct: the beta misses most badly said words."
    )
    sounds = SoundScore(many=True)


class Scores(serializers.Serializer):
    score = serializers.FloatField(help_text="0 to 10, not rescaled. Native speakers get about 8.")
    words = WordScore(many=True)
    model = serializers.CharField()


class Sentence(serializers.Serializer):
    audio = serializers.FileField(help_text="WAV, 8 to 48 kHz, mono or stereo, 15 seconds.")
    text = serializers.CharField(help_text="The sentence that was read, at most 30 words.")
    article = serializers.IntegerField(
        required=False, help_text="The `id` of the article that holds this sentence, if any."
    )
    sentence = serializers.IntegerField(
        required=False, help_text="The `number` of the sentence. Send both or neither."
    )


class Health(serializers.Serializer):
    status = serializers.CharField(help_text="`ok` or `loading`.")
    model = serializers.CharField()


class Week(serializers.Serializer):
    start = serializers.DateField(help_text="A Monday.")
    practices = serializers.IntegerField()
    score = serializers.FloatField(allow_null=True, help_text="The average, if there is one.")


class WeakWord(serializers.Serializer):
    word = serializers.CharField()
    score = serializers.FloatField(help_text="The average, below 6.")
    times = serializers.IntegerField()


class Report(serializers.Serializer):
    beta = serializers.BooleanField(help_text="Always true for now.")
    practices = serializers.IntegerField(help_text="All scored recordings.")
    finished_articles = serializers.ListField(
        child=serializers.IntegerField(),
        help_text="The `id` of each article of which every sentence was scored.",
    )
    weeks = Week(many=True, help_text="The last 12 weeks, the oldest first.")
    words = WeakWord(many=True, help_text="At most 10, the lowest first. From articles only.")


class ProblemBody(serializers.Serializer):
    title = serializers.CharField()
    status = serializers.IntegerField()
    detail = serializers.CharField()
    code = serializers.ChoiceField(get_args(Code))
    words = serializers.ListField(
        child=serializers.CharField(), required=False, help_text="Only with `unknown_words`."
    )


# What every address with a key can answer.
USUAL_ERRORS: tuple[Code, ...] = (
    "device_unknown",
    "device_blocked",
    "too_many_requests",
    "internal_error",
)


def problems(*codes: Code) -> dict[Any, OpenApiResponse]:
    """The error answers of an address, one for each status."""
    names: dict[int, list[str]] = {}
    for code in codes:
        names.setdefault(USUAL[code][0], []).append(f"`{code}`")
    return {
        (status, MEDIA_TYPE): OpenApiResponse(ProblemBody, ", ".join(found))
        for status, found in names.items()
    }


NO_SIZE = {
    (411, MEDIA_TYPE): OpenApiResponse(ProblemBody, "`invalid_request`: send the Content-Length.")
}
