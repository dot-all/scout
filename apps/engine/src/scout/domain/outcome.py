VOID_STATUS_PREFIXES = ("desierta", "revocada")


def is_void(status: str) -> bool:
    """A tender that closed without an award: declared deserted or revoked by the buyer."""
    return status.strip().lower().startswith(VOID_STATUS_PREFIXES)
