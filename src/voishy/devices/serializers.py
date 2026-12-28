from rest_framework import serializers

# A known fault gave this number to many old phones, and they would share one account.
SHARED = "9774d56d682e549c"


class SignUp(serializers.Serializer):
    number = serializers.RegexField(
        r"\A[0-9A-Za-z-]{8,64}\Z",
        help_text="`ANDROID_ID`, or a random UUID. Handle it like a password.",
        trim_whitespace=False,
    )

    def validate_number(self, number: str) -> str:
        if number.lower() == SHARED or not number.strip("0-"):
            raise serializers.ValidationError("shared")
        return number


class Account(serializers.Serializer):
    nickname = serializers.CharField(max_length=30, allow_blank=True)


class NewKey(Account):
    key = serializers.CharField(help_text="Send it as `Authorization: Bearer <key>`.")
    blocked = serializers.BooleanField(help_text="A blocked phone can only delete its data.")
