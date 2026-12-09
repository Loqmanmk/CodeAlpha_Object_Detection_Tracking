# ADR 0004: Run the Deep SORT appearance embedder ourselves

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

`deep-sort-realtime` (1.3.2, latest) includes a MobileNetV2 appearance
embedder, but its loader imports `pkg_resources`. That module comes from
`setuptools`, which Python 3.14 virtual environments no longer include and
which current setuptools releases have removed. Creating the tracker with the
built-in embedder fails with `ModuleNotFoundError: pkg_resources`.

Pinning an old `setuptools` would break our "latest stable only" rule.

## Decision

- Create `DeepSort(embedder=None)` and pass embeddings to `update_tracks`.
- `MobileNetEmbedder` (`tracker/core/trackers/embedder.py`) reuses the
  package's own `MobileNetV2_bottle` network and **bundled** weights, loaded
  through `importlib.resources` and `torch.load(weights_only=True)`.
  The preprocessing matches the original (RGB, 224×224, ImageNet normalisation).
- The embedder is a small `Embedder` Strategy injected into `DeepSortTracker`.

## Consequences

- Same features as the library default, no extra download, modern APIs only.
- Tests can inject a cheap fake embedder, and still run the real one where it
  matters (the pipeline "IDs persist" test).
- If a future `deep-sort-realtime` release drops `pkg_resources`, we can switch
  back to the built-in embedder by changing one builder function.
