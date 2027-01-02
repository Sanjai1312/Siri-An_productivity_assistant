# Siri local coding benchmark

Ten first-pass JavaScript answers per model, 40 deterministic cases per problem. Both models used Q4_K_M, an 8,192-token context, and the same prompts. Timings exclude model startup and the optional review pass. Small cases measure returned values. Complexity was reviewed separately.

| Problem | Qwen 14B passed | Seconds | DeepSeek 16B passed | Seconds |
|---|---:|---:|---:|---:|
| 4 | 20/40 | 105.73 | 40/40 | 39.44 |
| 32 | 40/40 | 48.09 | 40/40 | 21.11 |
| 41 | 40/40 | 72.38 | 40/40 | 22.69 |
| 42 | 40/40 | 67.44 | 40/40 | 18.52 |
| 84 | 40/40 | 84.97 | 40/40 | 21.55 |
| 115 | 40/40 | 69.2 | 40/40 | 22.51 |
| 410 | 40/40 | 64.22 | 40/40 | 18.55 |
| 862 | 32/40 | 62.03 | 35/40 | 13.75 |
| 1235 | 40/40 | 71.16 | 40/40 | 22.36 |
| 1289 | 40/40 | 69.23 | 40/40 | 19.83 |

Both models missed signed inputs on 862. Qwen also failed median cases on 4. Both used a quadratic scan for 1235 and cubic dynamic programming for 1289, exceeding the requested bounds. Combining output tests and complexity review gives 6/10 for Qwen and 7/10 for DeepSeek.

Sampled peak server working set was 9,792 MiB for Qwen and 10,682 MiB for DeepSeek. Peak total GPU usage was 3,261 and 3,250 MiB respectively. Runs occurred across a Windows restart, so background load may have differed. These results apply to this small suite only.
