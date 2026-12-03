# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""A small, honest text filter for the practice accounts' public chat.

No filter catches everything, and this one doesn't pretend to. It stops the common cases cheaply, so a visitor who
opens the chat isn't greeted by swearing, slurs or a scam link:
* links: web addresses and email addresses (a public chat is where scam links spread, and where people overshare)
* words: common English swear words and slurs, also when written with look-alike characters (sh1t, $hit) or spaced
  out (f u c k)
It checks whole words only, so ordinary words that happen to contain a bad one ("class", "Scunthorpe") pass.
"""
import re

LINK = re.compile(
    r"https?://|www\.|\S+@\S+\.\S+|"
    r"\b[a-z0-9-]+\.(?:com|net|org|info|io|co|me|xyz|ru|cn|ly|gg|app|dev|biz|tk|uk|de|link|site|online|top|click|"
    r"shop|live|tv|us|ca|au|in|fr|be|nl|it|es|pl|br|to|cc|ws|su|club|store|win|bid|lol|fun|vip|cam|icu)\b",
    re.IGNORECASE,
)

# Common English swear words and slurs. Matched as whole words, after the clean-up in _words().
BLOCKED = frozenset("""
    fuck fucks fucked fucker fuckers fucking fuckin fuk fck motherfucker motherfuckers mf stfu wtf
    shit shits shitty bullshit horseshit
    bitch bitches bitchy son-of-a-bitch
    bastard bastards
    asshole assholes ass arse arsehole jackass dumbass
    dick dicks dickhead cock cocks cocksucker prick pricks
    pussy pussies cunt cunts twat twats wanker wankers
    whore whores slut sluts hoe hoes
    piss pissed
    porn porno rape raped rapist
    retard retarded retards
    nigger niggers nigga niggas faggot faggots fag fags dyke dykes tranny trannies
    kike kikes spic spics chink chinks gook gooks wetback wetbacks coon coons raghead ragheads
    kys
""".split())

LOOKALIKE = str.maketrans({"0": "o", "1": "i", "!": "i", "|": "i", "3": "e", "4": "a", "@": "a", "5": "s", "$": "s",
                           "7": "t", "+": "t", "8": "b"})


def _words(text: str) -> list[str]:
    """Lower-case words, look-alike characters replaced, letters repeated 3+ times squeezed (shiiit -> shit), and
    runs of single letters joined (f u c k -> fuck)."""
    text = text.lower().translate(LOOKALIKE)
    text = re.sub(r"(.)\1{2,}", r"\1\1", text)
    words = re.findall(r"[a-z]+(?:-[a-z]+)*", text)
    out, run = [], []
    for word in words + [""]:  # the empty word at the end flushes the last run
        if len(word) == 1:
            run.append(word)
            continue
        if run:
            out.append("".join(run))
            run = []
        if word:
            out.append(word)
    return out


def _blocked(word: str) -> bool:
    if word in BLOCKED:
        return True
    # A doubled letter squeezed to two may still hide a word (shiit): try it once with single letters.
    return re.sub(r"(.)\1", r"\1", word) in BLOCKED


def check(text: str, what: str = "message") -> None:
    """Raise ValueError, with a reason a person can act on, if the text has a link or a blocked word."""
    if LINK.search(text):
        raise ValueError(f"Links and email addresses can't go in a {what}: a public chat is where scams spread. "
                         "Describe it in words instead.")
    if any(_blocked(word) for word in _words(text)):
        raise ValueError(f"That {what} has a word this chat doesn't allow. Everyone here shares the room, so keep "
                         "it friendly.")
