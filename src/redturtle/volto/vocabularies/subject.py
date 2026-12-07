from plone.app.vocabularies.terms import safe_encode
from zope.interface import directlyProvides
from zope.interface import implementer
from zope.schema.interfaces import ITitledTokenizedTerm
from zope.schema.interfaces import ITokenizedTerm
from zope.schema.vocabulary import SimpleVocabulary


@implementer(ITokenizedTerm)
class UnsafeSimpleSubjectTerm:
    """Simple tokenized term that allows unicode in the token"""

    def __init__(self, value, token, title):
        self.value = value
        self.token = token
        self.title = title
        if title is not None:
            directlyProvides(self, ITitledTokenizedTerm)


def unsafe_simplevocabulary_from_values(values, query=None):
    return SimpleVocabulary(
        [
            UnsafeSimpleSubjectTerm(value, value, value)
            for value in values
            if query is None or safe_encode(query) in safe_encode(value)
        ]
    )
