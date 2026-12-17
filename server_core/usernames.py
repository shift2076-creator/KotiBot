"""Usernames for people who join KotiBot.

A person chooses a username. Nothing is ever emailed to them: the apps (Password Manager, Pocket ID and the
rest) still want an email-shaped sign-in name, so KotiBot makes one from the username. The address ends in
``.invalid``, a name that can never be delivered to, so nothing could ever leave the house through it.

The address is also the salt of the person's vault key, so a username cannot be renamed after joining.
"""
import re

DOMAIN = 'kotibot.invalid'
MIN_LENGTH, MAX_LENGTH = 3, 32
RULE = 'Use 3 to 32 lowercase letters, numbers, dots, dashes or underscores, starting with a letter or number.'
_NAME = re.compile(r'[a-z0-9][a-z0-9._-]{%d,%d}' % (MIN_LENGTH - 1, MAX_LENGTH - 1), re.ASCII)
# Names that mean something else in the apps or that would be mistaken for the household's own accounts.
RESERVED = frozenset({'admin', 'administrator', 'root', 'system', 'kotibot', 'kotibot-connect', 'family', 'guest'})


def clean(username):
    return str(username or '').strip().lower()


def valid(username):
    name = clean(username)
    return bool(_NAME.fullmatch(name)) and name not in RESERVED


def address(username):
    """The hidden address for a username. Raises ValueError with the rule when the name is not allowed."""
    name = clean(username)
    if not _NAME.fullmatch(name):
        raise ValueError(RULE)
    if name in RESERVED:
        raise ValueError('That username is not available.')
    return name + '@' + DOMAIN


def complete(value):
    """What someone typed at sign-in, as the account address: a plain username gets the address's ending,
    anything with an ``@`` (the owner's own email, say) is left exactly as typed."""
    typed = str(value or '').strip().lower()
    if typed and '@' not in typed and _NAME.fullmatch(typed):
        return typed + '@' + DOMAIN
    return typed
