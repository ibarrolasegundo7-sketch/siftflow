# SiftFlow Performance Benchmarks (`v1.3.0-beta.1`)

- **OS:** Linux 6.12.105+ (x86_64)
- **Python:** 3.11.2
- **CPU:** 2 vCPU cores
- **Storage:** Container local tmpfs/overlay (`/tmp`)

| Scenario | Dry-Run | Real Execution | Undo | Throughput (Real) | Peak RSS |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **100 files** (grouped stability `0.05s`) | `0.031s` | `0.169s` | `0.105s` | `591 ops/s` | `53.8 MB` |
| **1,000 files** (grouped stability `0.05s`) | `0.290s` | `1.199s` | `1.052s` | `834 ops/s` | `59.2 MB` |
| **2,000 files** (grouped stability `0.05s`) | `0.570s` | `2.407s` | `2.111s` | `831 ops/s` | `67.0 MB` |
| **10,000 files** (grouped stability `0.05s`) | `2.969s` | `12.058s` | `10.827s` | `829 ops/s` | `112.3 MB` |
| **50 MB file + Depth-12 dir** | — | `0.151s` | — | — | — |

## Key Optimizations Applied
1. **Grouped Batch Snapshot Stability:** Single `time.sleep(stability_seconds)` per folder instead of per-file sequential sleeps (eliminated >8 min overhead on 2,000 files).
2. **O(1) WAL Persistence (`batch_operations`):** Single-row `INSERT ... ON CONFLICT DO UPDATE` per operation transition instead of `O(N^2)` full JSON array re-serialization.
