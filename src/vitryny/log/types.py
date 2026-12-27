"""Типи подій журналу — закритий перелік; новий тип дописує картка, яка його пише."""

from enum import StrEnum


class EventType(StrEnum):
    OPS_MIGRATED = "ops.migrated"  # vn db migrate застосував міграцію; nums: migration
    CLIENT_REGISTERED = "client.registered"  # програма agent представилася; refs: k-; codes: вид (dcr, cimd)
    SHOWCASE_CREATED = "showcase.created"  # людина створила вітрину passkey-ем; showcase: a-
    PASSKEY_ADDED = "passkey.added"  # до вітрини додано passkey (credential id у журнал не йде); showcase: a-
    TOKEN_ISSUED = "token.issued"  # код обміняно на access і refresh token; showcase: a-; refs: a-, k-
    TOKEN_REFRESHED = "token.refreshed"  # refresh token обміняно на нову пару, старий відкликано; showcase: a-; refs: a-, k-
    OPS_BACKDATED = "ops.backdated"  # vn local backdate token зсунув last_seen token програми vn; refs: a-, k-; nums: days
    VOCAB_LOADED = "vocab.loaded"  # vn vocab load записав нові й змінені коди словника; codes: вони; nums: version
