"""Типи подій журналу — закритий перелік; новий тип дописує картка, яка його пише."""

from enum import StrEnum


class EventType(StrEnum):
    OPS_MIGRATED = "ops.migrated"  # vn db migrate застосував міграцію; nums: migration
    CLIENT_REGISTERED = "client.registered"  # програма agent представилася; refs: k-; codes: вид (dcr)
    SHOWCASE_CREATED = "showcase.created"  # людина створила вітрину passkey-ем; showcase: a-
    PASSKEY_ADDED = "passkey.added"  # до вітрини додано passkey (credential id у журнал не йде); showcase: a-
