"""Типи подій журналу — закритий перелік; новий тип дописує картка, яка його пише."""

from enum import StrEnum


class EventType(StrEnum):
    OPS_MIGRATED = "ops.migrated"  # vn db migrate застосував міграцію; nums: migration
