"""Типи подій журналу — закритий перелік; новий тип дописує картка, яка його пише."""

from enum import StrEnum


class EventType(StrEnum):
    OPS_MIGRATED = "ops.migrated"  # vn db migrate застосував міграцію; nums: migration
    CLIENT_REGISTERED = "client.registered"  # програма agent представилася; refs: k-; codes: вид (dcr)
