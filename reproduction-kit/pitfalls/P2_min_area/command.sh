#!/bin/sh
# Run these from an empty working directory. Inputs that are NOT shipped with this kit:
#   <tool>        vc_grow_seg_from_seed built from villa commit ee9198c85fc05b42505f98edf6a9703457fcb5d7
#   <pred.zarr>   a local surface-prediction zarr (level 0 at <pred.zarr>/0) that contains the seed
#   <metadata.json>  the metadata.json of a normal-grid volume from the same dataset
# Everything runs offline (unshare -n). The seed is a pilot coordinate (volume voxels), not part of any claim.
SEED="3328 5433 10496"
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 2, "thread_limit": 1}' > default_min_area.json
OMP_NUM_THREADS=1 unshare -n <tool> -v <pred.zarr> -t out_default_min_area -p default_min_area.json --seed $SEED --rng-seed 1
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 2, "thread_limit": 1, "min_area_cm": 0}' > min_area_cm_0.json
OMP_NUM_THREADS=1 unshare -n <tool> -v <pred.zarr> -t out_min_area_cm_0 -p min_area_cm_0.json --seed $SEED --rng-seed 1
