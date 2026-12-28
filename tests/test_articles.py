import httpx2
import pytest
from django.apps import apps
from django.contrib.admin.models import LogEntry
from test_scores import code

from voishy.articles import texts
from voishy.articles.models import Article, Sentence
from voishy.practice.remote import RemoteScorer

ADD = "/admin/articles/article/add/"
TEXT = "She sells sea shells.\r\n\r\n  By the sea shore.  \r\n"


def fill(browser, page=ADD, **changes):
    form = {"title": "The shore", "level": "A2", "author": "", "source": "", "text": TEXT}
    return browser.post(page, form | changes)


def errors(answer):
    assert answer.status_code == 200, "the form was accepted"
    form = answer.context["adminform"].form
    return str(form.errors)


@pytest.fixture
def scorer_off(client, monkeypatch):
    def off(request):
        raise httpx2.ConnectError("off")

    practice = apps.get_app_config("practice")
    monkeypatch.setattr(
        practice, "scorer", RemoteScorer("http://scorer", httpx2.MockTransport(off))
    )


def sentences():
    return list(Sentence.objects.order_by("number").values_list("number", "text"))


def test_only_published_articles_are_served(admin, client):
    assert fill(admin).status_code == 302
    draft = Article.objects.get()
    assert client.get("/v1/articles").json() == []
    for number in (draft.pk, 999, 2**70):
        assert code(client.get(f"/v1/articles/{number}")) == (404, "not_found")

    page = f"/admin/articles/article/{draft.pk}/change/"
    assert fill(admin, page, published="on", author="Sari", source="Own").status_code == 302
    listed = {"id": draft.pk, "title": "The shore", "level": "A2", "author": "Sari"}
    assert client.get("/v1/articles").json() == [listed]
    assert client.get(f"/v1/articles/{draft.pk}").json() == listed | {
        "source": "Own",
        "sentences": [
            {"number": 1, "text": "She sells sea shells."},
            {"number": 2, "text": "By the sea shore."},
        ],
    }


def test_one_line_is_one_sentence_and_comes_back_in_the_form(admin, client):
    fill(admin)
    assert sentences() == [(1, "She sells sea shells."), (2, "By the sea shore.")]
    page = admin.get(f"/admin/articles/article/{Article.objects.get().pk}/change/")
    assert "She sells sea shells.\nBy the sea shore.</textarea>" in page.content.decode()


@pytest.mark.parametrize("line", ["word " * 31, "a" * 501, "...", "she\0"])
def test_a_sentence_must_fit_the_scorer(admin, client, line):
    found = errors(fill(admin, text=f"Good one.\r\n\r\n{line}"))
    assert "Line 3" in found or "Null" in found
    assert not Article.objects.exists()


def test_an_article_needs_a_sentence(admin, client):
    assert "required" in errors(fill(admin, text=" \r\n "))


def test_a_draft_may_hold_an_unknown_word(admin, client):
    assert fill(admin, text="She blorpt.").status_code == 302


def test_publishing_names_the_unknown_words(admin, client):
    assert "blorpt" in errors(fill(admin, text="She blorpt.", published="on"))
    assert not Article.objects.exists()


def test_nothing_is_published_while_the_scorer_is_off(admin, scorer_off):
    assert "draft" in errors(fill(admin, published="on"))
    assert fill(admin).status_code == 302


@pytest.fixture
def published(client):
    article = Article.objects.create(title="The shore", level="A2", published=True)
    texts.write(article, ["She sells.", "By the sea."])
    return article


def test_a_published_article_stays_when_an_edit_is_refused(admin, published, scorer_off):
    page = f"/admin/articles/article/{published.pk}/change/"
    assert errors(fill(admin, page, published="on", text="She sells.\r\nNew one."))
    assert sentences() == [(1, "She sells."), (2, "By the sea.")]
    published.refresh_from_db()
    assert published.published


def test_a_changed_title_needs_no_scorer(admin, published, scorer_off):
    page = f"/admin/articles/article/{published.pk}/change/"
    same = "She sells.\r\nBy the sea."
    assert fill(admin, page, published="on", text=same, title="New").status_code == 302
    assert Article.objects.get().title == "New"


def test_unchanged_sentences_keep_their_rows(published):
    texts.write(published, ["One.", "Same.", "Two.", "Same."])
    before = {number: pk for pk, number in Sentence.objects.values_list("pk", "number")}
    texts.write(published, ["Same.", "New.", "One.", "Same."])
    after = {number: pk for pk, number in Sentence.objects.values_list("pk", "number")}
    assert sentences() == [(1, "Same."), (2, "New."), (3, "One."), (4, "Same.")]
    assert (after[1], after[3], after[4]) == (before[2], before[1], before[4])
    assert after[2] not in before.values()


def test_a_sentence_is_only_found_as_it_stands_now(published):
    found = texts.find(published.pk, 2, "By the sea.")
    assert found is not None and found.number == 2
    for wrong in [(published.pk, 1, "By the sea."), (published.pk, 3, "x"), (2**70, 2**70, "x")]:
        assert texts.find(*wrong) is None
    Article.objects.update(published=False)
    assert texts.find(published.pk, 2, "By the sea.") is None


def test_the_log_says_what_was_changed(admin, published):
    page = f"/admin/articles/article/{published.pk}/change/"
    same = "She sells.\r\nBy the sea."
    fill(admin, page, published="on", text=same, title="New")
    fill(admin, page, published="on", text="She sells.", title="New")
    log = [entry.get_change_message() for entry in LogEntry.objects.order_by("pk")]
    assert log == ["Changed Title.", "Changed Text."]
