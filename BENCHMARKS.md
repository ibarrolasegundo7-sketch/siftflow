# SiftFlow Benchmarks (v1.3.0-beta.5)

Measured on Linux `6.12.105+ (x86_64)`, Python `3.11.2`, using temporary directories (`tempfile.TemporaryDirectory`) with grouped batch snapshot stability enabled.

## Scale Benchmark (`tests/benchmark_scale.py`)
Command:
```bash
PYTHONPATH=. python3 -m unittest discover -s tests -p benchmark_scale.py -v
```
Output (`v1.3.0-beta.5`):
- `[Benchmark] 2000-file Dry-Run: 1.050s | Real Execution (with 0.10s grouped stability): 3.268s` (`Ran 1 test in 4.362s — OK`)

## Multi-Scale Breakdown (`stability_seconds=0.05`)

| File Count (`N`) | Dry-Run | Real Execution | Throughput | Full Undo |
|---|---|---|---|---|
| **100** | `0.053s` | `0.211s` | `474 ops/s` | `0.131s` |
| **1,000** | `0.524s` | `1.650s` | `606 ops/s` | `1.240s` |
| **2,000** | `1.025s` | `3.122s` | `641 ops/s` | `2.422s` |

*Note: Windows CI performance and compiled `.exe` / `.AppImage` startup benchmarks are not measured in this offline Linux container.*
