from .base import Atlas, Cancelled


def open_atlas(cfg):
    if cfg.atlas == "allen_mouse":
        from .allen_mouse import AllenMouseAtlas    # imports AllenSDK, so only when needed
        return AllenMouseAtlas(cfg)
    raise ValueError(f"Unknown atlas {cfg.atlas!r}")


__all__ = ["Atlas", "Cancelled", "open_atlas"]
