"""Fields of the @@SHOWN@@ descriptions and the values they can take."""

DESCRIPTION_FIELDS = @@FIELDS@@

# Free text. The copy of the descriptions the model is fitted on never had it, so no rule can read it.
UNREAD_FIELDS = frozenset({"@@UNREAD@@"})
