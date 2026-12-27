# MiniCPM5-2B BF16 Attention Split-KV 16：最终实卡验收

## 结论

**在本次记录的环境、配置和测试范围内，最终 16-split 候选已通过内核回归、完整模型 A/B、KVMem query pressure 与历史前缀恢复验收。**

本结论仅适用于 **RX 7800 XT／gfx1101／Windows／MiniCPM5-2B-IQ8R**。不能推广为所有 RDNA3 显卡、所有 IQ8R 模型、所有上下文长度或所有并发配置均已验证。本补丁与测试为 **AI-assisted**，由本地实卡运行验证；样本量仍小，不构成全面模型质量证明。

## 1. 最终源码与二进制身份

Radiance 基线源码清单记录：

```text
revision = ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7
```

最终补丁只包含以下三个文件的完整差异：

| 文件 | 最后写入时间（UTC） | SHA256 |
|---|---|---|
| `libr3d/r3d_attn_paged_h128.hip` | 2026-12-27T05:59:33.886799100Z | `464DAEC57994EF89E59BBE83B36B81173AEFAA2F0A328A2BA52B985AFFBC15E5` |
| `libr3d/r3d_rows_qualification.cpp` | 2026-12-27T05:59:33.886799100Z | `D81A30A1DE712726819616206E5CEAF21A187BEC6126BA97294406C656A51377` |
| `libr3d/r3d_rows.cpp` | 2026-12-27T05:58:43.379494700Z | `2FA3323F326DC2D0D32FF30DDA9D15CF8A3B3ED1810E8A64B5A3C3163399E2C4` |

| 产物 | 最后写入时间（UTC） | SHA256 |
|---|---|---|
| `minicpm5-attention-splitkv16-rdna3.patch` | 2026-12-27T05:59:34.233402000Z | `BB8C114E9832A90ABFB803899A4AB5072122EB21AD2D40000F4949786A93DB7B` |
| 最终 `libr3d.dll` | 2026-12-27T06:03:28.119623100Z | `24E843402FC026054DBB55C30F83A3BD5CC91661ABF75446D97D555FB2FC58FA` |
| `rad-kbench.exe` | 2026-12-27T04:58:12.955418600Z | `29ADAF47454194E470BBAB6DC76B1C961CC239F10FE270C7C76B7C8BE04810E5` |
| A/B 原始基线 `libr3d.dll` | 2026-12-26T12:52:51.508565500Z | `BBB00C99BC9E3F2FC8EB10FCED36CDB40BEF3433CB469269E975706F2ECBDEDC` |

最终 DLL 已分别在工作构建目录、证据目录和端到端 candidate home 重算哈希，三者一致。完整模型 A/B 的 candidate 与 baseline 只有 `libr3d.dll` 不同，因此以下结果对应当前最终二进制，而非早期构建。

## 2. 测试环境与配置

- Windows 11，`10.0.26200`，build `26200`
- AMD Radeon RX 7800 XT，gfx1101
- AMD 驱动：`32.0.32031.5009`
- HIP：`7.15.26333-6b0e43f341`
- ROCm：`<LOCALAI>\sdk\rocm-10.0.0-gfx110x`
- 模型：`<LAB>\models\minicpm5-2b-iq8r.rad`
- Context `8192`，KVMem Budget `512`，Generation Reserve `512`
- Host `2048 MiB`，Prefill `256`
- KV `bf16`，State Cache `f32`
- Concurrency `1`，Retained Sessions `1`，Cache Min Tokens `0`
- Weight Placement `all_vram`，CPU Threads `2`
- `RADIANCE_HIP_SMALL_D2H=1`
- `KVMEM_CAPTURE_EARLY_SEAL=1`

## 3. 最终内核回归

最终二进制的 `rad-kbench` 结果：

```text
12 checked, 12 passed, 0 failed, 0 skipped, 246 capped
worst rel_l2 = 2.536e-05
12 case(s) ran inside guarded allocations
0 wrote outside one
```

16 splits、causal=1 的微基准：

| Context | Device time |
|---:|---:|
| 1 | 21.90 µs |
| 512 | 354.95 µs |
| 1024 | 693.02 µs |
| 2048 | 1350.45 µs |
| 4096 | 2720.80 µs |
| 8192 | 5452.20 µs |

限定：这些数字来自合成权重、单层、少数测试点、小样本、ungated timing；8192 使用轮换冷缓存。不能将小数点后几位视为稳定差异，也不能简单乘以层数后当作完整模型实测。

## 4. 最终二进制的完整模型 A/B

| 用例 | 原始基线 | 最终 16 splits | 约倍率 |
|---|---:|---:|---:|
| short-32 | 34.4206 token/s | 63.2143 token/s | 1.84× |
| continuous-256 | 11.7309 token/s | 58.4617 token/s | 4.98× |
| context-512 | 3.4966 token/s | 30.5627 token/s | 8.74× |
| context-2048 | 3.6011 token/s | 32.7016 token/s | 9.08× |
| long-marker-4575 | 3.7386 token/s | 38.3677 token/s | 10.26× |

4575-token 标记用例两边均成功召回：

```text
ZEPHYR-731904
COPPER-285163
```

连续 256-token 用例的平均 decode 分解：

| 路径 | step decode | collect |
|---|---:|---:|
| 原始基线 | 70.240 ms | 67.990 ms |
| 最终 16 splits | 16.460 ms | 14.035 ms |

`continuous-256` 与 `context-512` 的输出文本发生分化，人工阅读均连贯、无乱码；其余三个用例文本相同。这里只记录 split 改变浮点求值顺序后的输出分化，不据此宣称普遍质量等价。

## 5. 服务中实际使用 16 splits

独立 trace 日志明确包含：

```text
[r3d] attn: 16 slices into 2162688 of 2162688 bytes needed
[r3d] plan: decode ... splits=16 ... part=非空
```

因此最终服务没有再次静默退化为 1 split。历史前缀恢复用例未开启这条插件 trace，其 `verdict.json` 中 `split16_confirmed=false` 只表示该份日志不能用于确认 split 数；16-split 结论来自上述独立 trace，而非该字段。

## 6. KVMem 覆盖范围

### 6.1 Query pressure／reselect

最终 candidate 的 4575-token 用例记录：

```text
KVMEM_SELECTION_SUMMARY session=5 rounds=18 spill=32 restore=3
KVMEM_SPILL_COPY session=5 avoided_bytes=176160768 avoided_staging_peak_bytes=11010048
```

这证明 query pressure 路径发生了 spill 和 restore，**不等同于历史前缀恢复**。

### 6.2 历史前缀恢复

直接多轮后续请求在源快照仍存在时记录：

```text
KVMEM_CHECKPOINT_SELECT request=2 purpose=terminal frontier=4605 lcp=4605
KVMEM_SESSION_FORK source=1 branch=2 frontier=4605 immutable_payload_shared=1
KVMEM_PREFIX_RESTORE bytes=22020096 kv_staging_bytes=16777216 batches=2
KVMEM_PREFIX_RESUME request=2 session=2 frontier=4605 exact_prefix=1
```

结果：

- 后续请求 `prompt_tokens=4644`，其中 `cached_tokens=4605`；新计算 `prompt_n=39`。
- 首轮 TTFT `8473.9576 ms`，后续请求 TTFT `1242.4443 ms`。
- 首轮与后续请求均正确返回两个首尾标记。
- 该 TTFT 对比只说明本次历史前缀复用效果，不是通用吞吐 benchmark。

之前带中间无关请求的用例未出现 prefix restore，原因已核清：在 `CacheMinTokens=0`、`RetainedSessions=1` 下，中间请求把唯一保留组中的长对话源快照替换掉，后续只能 `cache 0`。这与项目自带缓存准入测试中的 default-zero negative control 一致，不能作为补丁恢复失败的证据，也不能宣称“源被淘汰后仍能恢复”。

## 7. 证据索引

- `validation-manifest.json`：自动交叉核验结果、环境、配置、源码／产物／证据哈希与时间戳
- `kbench.log`、`REPORT.md`：最终内核正确性、内存边界和微基准
- `end-to-end/comparison.json`、`end-to-end-run.log`：最终完整模型 A/B
- `kvmem-trace-restore/trace-and-kvmem-lines.log`：16-split 服务运行轨迹
- `end-to-end/candidate/long-marker-4575-service.log`：query pressure 证据
- `kvmem-prefix-restore/service.log`：历史前缀恢复原始日志
- `kvmem-prefix-restore/summary.json`、`verdict.json`：缓存命中、TTFT 与标记结果
- `Test-KVMem-Prefix-Restore.py`：可重复的直接历史前缀恢复测试
- `Finalize-Validation.py`：最终证据自动交叉核验脚本
