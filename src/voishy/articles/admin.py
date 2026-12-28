from django import forms
from django.apps import apps
from django.contrib import admin
from django.http import HttpRequest

from voishy.articles import texts
from voishy.articles.models import Article
from voishy.problems import Problem
from voishy.words import check_text


class Lines(forms.CharField):
    def has_changed(self, initial: str | None, data: str | None) -> bool:
        """Browsers send other line ends than the ones that were in the form."""
        return (initial or "").splitlines() != (data or "").splitlines()


class ArticleForm(forms.ModelForm):
    text = Lines(
        label="Text",
        widget=forms.Textarea(attrs={"rows": 25, "cols": 100}),
        help_text="One sentence on each line, at most 30 words.",
    )

    class Meta:
        model = Article
        fields = ("title", "level", "author", "source", "text", "published")

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.before = [s.text for s in self.instance.sentences.all()] if self.instance.pk else []
        self.fields["text"].initial = "\n".join(self.before)

    def clean_text(self) -> list[str]:
        lines = []
        for number, line in enumerate(self.cleaned_data["text"].splitlines(), 1):
            if not line.strip():
                continue
            try:
                check_text(line.strip())
            except Problem as problem:
                self.add_error("text", f"Line {number}: {problem.body['detail']}")
            lines.append(line.strip())
        return lines

    def clean(self) -> None:
        super().clean()
        lines = self.cleaned_data.get("text")
        appears = self.cleaned_data.get("published") and "published" in self.changed_data
        if self.errors or not self.cleaned_data.get("published"):
            return
        if appears or lines != self.before:
            self._refuse_unknown_words("\n".join(lines or []))

    def _refuse_unknown_words(self, text: str) -> None:
        try:
            unknown = apps.get_app_config("practice").scorer.unknown_words(text)  # type: ignore[attr-defined]
        except Problem:
            message = "The scorer does not answer, so nobody can check the words. Save a draft."
            raise forms.ValidationError(message) from None
        if unknown:
            message = f"The scorer does not know these words: {', '.join(unknown)}."
            self.add_error("text", message)


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    form = ArticleForm
    list_display = ("title", "level", "published", "changed")
    list_filter = ("published", "level")
    search_fields = ("title", "author")
    ordering = ("level", "title")

    def save_model(self, request: HttpRequest, obj: Article, form, change: bool) -> None:
        super().save_model(request, obj, form, change)
        texts.write(obj, form.cleaned_data["text"])
