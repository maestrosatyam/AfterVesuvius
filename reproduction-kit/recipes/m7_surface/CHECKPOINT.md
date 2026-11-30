# Checkpoint, licence and normalisation line

## Checkpoint
- Name: `scrollprize/surface_m7_nnunet`, file `fold_0/checkpoint_best.pth` (820,473,701 bytes).
- Revision (commit): `cd83ccf7e1d58b70bd9074a9a7e158cd2c894f20` (also the repo's sha on the Hugging Face API on 2026-11-29; last modified 2026-07-01).
- File sha256: `17465b77591b794638e671f1a9f79c4cf1e79821f302e6fc235e3725e5da7d7e`.
- plans.json at that revision: sha256 `5358b6973982815b727384d8ed3d6ef86db047c07ff00d85f8ae390f07c49fbc`. Model card (README.md) at that revision: sha256 `aeab2dde2e2097d07ece17a6e34f0e8b2ea52945e209cc9f4f048a0887a78bf7`.
- Origin per the card: the nnU-Net component ("m7") of the 1st-place solution to the Kaggle competition "Vesuvius Challenge - Surface Detection"; "a partial component of that solution", not the full ensemble.

## Licence, exactly as the card and API give it
- Card front matter: `license: apache-2.0`. Hugging Face API tags on 2026-11-29: `license:apache-2.0` (cardData.license = apache-2.0); not gated, not private.
- Card text, section "Attribution & license" (lines 65-69 of the card at that revision), verbatim:

```
## Attribution & license

The model originates from the 1st-place Kaggle *Vesuvius Challenge – Surface Detection* solution
(linked above); please credit the original authors. Released here under Apache-2.0 to match the
other Scroll Prize surface models. If the original authors specify different terms, those govern.
```

- Can the weights be redistributed? UNCLEAR. Apache-2.0 would allow it. The card, however, says that if the original authors specify different terms, those govern, and the author has not seen the original authors' terms (the Kaggle writeup and competition rules; the writeup page cannot be read from the author's environment). Treat the licence as unclear: this kit ships method and configuration pointing to the upstream card, and redistributes no weights.

## Normalisation declared in plans.json (verbatim excerpts, line numbers in that file)
3d_fullres configuration, lines 201-207:
```
            "normalization_schemes": [
                "CTNormalization"
            ],
            "use_mask_for_norm": [
                false
            ],
            "resampling_fn_data": "resample_data_or_seg_to_shape",
```
Dataset-level intensity properties, lines 345-355:
```
    "foreground_intensity_properties_per_channel": {
        "0": {
            "max": 255.0,
            "mean": 87.54424285888672,
            "median": 81.0,
            "min": 0.0,
            "percentile_00_5": 0.0,
            "percentile_99_5": 212.0,
            "std": 47.74376678466797
        }
    }
```
The 2d configuration declares the same scheme. These values are what arm (i) uses.
