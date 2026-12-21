"""Restore known tokens locally. Unknown tokens remain visible and are reported."""
from app.services.anonymizer import RESERVED_TOKEN
from app.services.mapping_vault import MappingVault


def restore(response: str, vault: MappingVault) -> tuple[str, bool]:
    unknown = False

    def replace(match):
        nonlocal unknown
        value = vault.restore(match.group())
        if value is None:
            unknown = True
            return match.group()
        return value

    return RESERVED_TOKEN.sub(replace, response), unknown

