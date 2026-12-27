"""The answers of the API."""

from pydantic import BaseModel, Field


class SoundScore(BaseModel):
    sound: str = Field(description="A CMUdict sound without stress, such as `IY`.")
    score: float


class WordScore(BaseModel):
    text: str
    start: int = Field(description="Position in the sent text, in UTF-16 units as in Kotlin.")
    end: int = Field(description="Position after the word.")
    score: float
    needs_practice: bool = Field(
        description="False does not mean correct: the beta misses most badly said words."
    )
    sounds: list[SoundScore]


class Scores(BaseModel):
    score: float = Field(description="0 to 10, not rescaled. Native speakers get about 8.")
    words: list[WordScore]
    model: str


class Health(BaseModel):
    status: str
    model: str
