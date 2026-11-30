#!/bin/sh
# Run these from an empty working directory. Inputs that are NOT shipped with this kit:
#   <tool>        vc_grow_seg_from_seed built from villa commit ee9198c85fc05b42505f98edf6a9703457fcb5d7
#   <pred.zarr>   a local surface-prediction zarr (level 0 at <pred.zarr>/0) that contains the seed
#   <metadata.json>  the metadata.json of a normal-grid volume from the same dataset
# Everything runs offline (unshare -n). The seed is a pilot coordinate (volume voxels), not part of any claim.
SEED="3328 5433 10496"
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 30, "thread_limit": 1}' > single_a.json
OMP_NUM_THREADS=1 unshare -n <tool> -v <pred.zarr> -t out_single_a -p single_a.json --seed $SEED --rng-seed 1
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 30, "thread_limit": 1}' > single_b.json
OMP_NUM_THREADS=1 unshare -n <tool> -v <pred.zarr> -t out_single_b -p single_b.json --seed $SEED --rng-seed 1
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 30, "thread_limit": 4}' > threads4_a.json
OMP_NUM_THREADS=4 unshare -n <tool> -v <pred.zarr> -t out_threads4_a -p threads4_a.json --seed $SEED --rng-seed 1
echo '{"mode": "seed", "cache_size": 2000000000, "generations": 30, "thread_limit": 4}' > threads4_b.json
OMP_NUM_THREADS=4 unshare -n <tool> -v <pred.zarr> -t out_threads4_b -p threads4_b.json --seed $SEED --rng-seed 1
# Compare the two single-thread patches and the two 4-thread patches coordinate by coordinate (x.tif, y.tif, z.tif in each patch directory).
