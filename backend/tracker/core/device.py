"""Compute-device selection shared by the detector and the tracker embedder."""


def resolve_device(device: str) -> str:
    """Turn ``auto`` into ``cuda`` when a GPU is usable, otherwise ``cpu``."""
    if device != "auto":
        return device
    import torch  # noqa: PLC0415 - heavy import, only when "auto" is requested

    return "cuda" if torch.cuda.is_available() else "cpu"
