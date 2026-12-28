from rest_framework.negotiation import DefaultContentNegotiation


class First(DefaultContentNegotiation):
    """Each address has one kind of answer, so no `Accept` header is refused."""

    def select_renderer(self, request, renderers, format_suffix=None):
        first = next(iter(renderers))
        return first, first.media_type
