# MiniCPM5-2B RDNA3 IQ8R baseline 验证记录

日期：2026-12-27
状态：**离线固定源干净复现已通过；实验性、AI-assisted、可能不持续维护。**

本记录对应 `v0.1-rdna3-iq8r-baseline` 的本地验收证据。结论只覆盖 RX 7800 XT／gfx1101／Windows／MiniCPM5-2B 及本文配置。在线默认源码获取路径受本机 TLS／代理影响，**尚未验证**；本轮证据全部来自经过相同身份校验的离线固定源路径。

## 1. 最终结论

- 全新英文路径、独立 KVMem 克隆、固定 Radiance 快照和空构建目录中的编译成功。
- group128＋group256 完整回归通过，出现 `IQ8R_GROUP256_NUMERICAL_PASS`、`IQR_GPU_QUALIFICATION_PASS` 和 `REGRESSION_PASS`。
- 最终二进制完成 IQ8R／BF16 真实模型 A/B，输出 `MINICPM_VALIDATION_PASS`。
- 两侧均通过短回答、连续 128-token 生成、JSON、4868-token 标记召回和直接历史前缀恢复门槛。
- 两侧后续请求均为 `cached_tokens=4897`，日志均含 `KVMEM_PREFIX_RESUME ... exact_prefix=1`；KVMem 汇总均为 `spill=34`、`restore=1`。
- 最终源码、补丁、模型和二进制哈希验收为 `passed=true`、`failures=[]`。
- 16-split 是独立历史性能成果，未应用于本次 baseline；Ornith／GDN group256 仍为 WIP，不进入已通过结论。

## 2. 本机环境

| 项目 | 本次记录 |
|---|---|
| GPU | AMD Radeon RX 7800 XT，gfx1101，16 GiB VRAM |
| 驱动 | `32.0.31035.1003`，日期字段 `7-24-2026` |
| Windows | build `26200.8457`；注册表 `ProductName` 原始字段为 `Windows 10 Pro`，原样保留，不据此擅自改写系统名称 |
| ROCm/HIP SDK | `10.1.0-gfx110x` |
| Clang | AMD clang `24.0.0git` |
| CMake／Ninja | `4.5.2`／`1.13.2` |
| Python／Git | `3.12.16`／`2.54.0.windows.1` |

环境原始字段的脱敏副本见 [host-environment.json](evidence/cleanroom/sanitized/host-environment.json)。

## 3. 固定输入身份

### 源码与补丁

| 项目 | 固定值 |
|---|---|
| KVMem commit | `ecfcc82f75348f453982a21352397e2d39c45a25` |
| Radiance commit | `ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7` |
| Radiance 基础源码 | 1860 文件；聚合 SHA256 `189E7747027EFA3F7534D93A48BDA3534E4EB3F68E281CB4468EA7916BAF7F37` |
| Group256 patch | `BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A` |
| KVMem RDNA3 测试门控 patch | `F53D3DFFA99F09297AFDF913264060F094B356C4B169475898BBF4C8AD6D636D` |
| 独立 16-split patch，**未应用** | `BB8C114E9832A90ABFB803899A4AB5072122EB21AD2D40000F4949786A93DB7B` |

KVMem 构建补丁只将两项 RDNA4 `libr4d` 测试注册放入 `if(TARGET libr4d)`。RDNA4 构建仍保留测试，gfx1101 构建跳过这两项；其他测试不关闭。它不改变 KVMem 运行时、Radiance 源码或 Group256 数值内核。

### 模型

| 模型 | 字节数 | SHA256 |
|---|---:|---|
| MiniCPM5-2B IQ8R | 3,267,162,112 | `6048448B1FFBB29DF9ED44D5277CC00FC71DB686959CC67F678C203E4D1D80AC` |
| MiniCPM5-2B BF16 | 5,501,632,512 | `F3C69DDA8A22FD5D2007711800AF8D8C23CBC753B419BAA0832058A5184413A1` |

模型权重不入库，也不随本仓库再分发。

## 4. 本次最终二进制

| 文件 | SHA256 |
|---|---|
| `bin/radiance-kvmem-server.exe` | `FF116468C2E388408A9766A9E0C938CB7F2DEECF365F0B59F45375F0AB104B78` |
| `bin/r3di_iqr_gpu_test.exe` | `21733E502BF26B09468527767C85965464F1E1E68119C90FACA6C9A07A940C8B` |
| `radiance_home/kernels/libr3diqr.dll` | `C43F13EAE996C5C679BAB979B57510DDF684ED777A6EFF419152FCD9639830F9` |
| `radiance_home/kernels/libr3d.dll` | `D17B34134D211991042410A179885ED08381B120210E21A14CC1C9D89FCE2558` |
| `radiance_home/architectures/llama_dense_fp8.dll` | `1AF04DEA5CEDA866981F7B8044C480E6B174CFF286B78E77ABAFE2CF8B3CA98D` |

这些哈希与部分历史二进制不同。历史相等不是跨机器可移植性的要求；本次回归和真实模型证据均明确对应上表的新二进制，不套用旧二进制的端到端结论。时间戳和字节数见 [artifacts.json](evidence/cleanroom/sanitized/attempt-007/artifacts.json)。

## 5. 验收链与失败保留

1. 干净构建使用提交 `dda1ccbad3d6182e136417c5eeea982e636b68be` 的固定脚本和补丁，从空目录完成编译及完整回归。
2. 第一次真实模型验收因脚本将英文 junction 展开为中文实际路径，在加载初期退出；该次没有进入生成，不能归因于 Group256 数值路径。
3. 提交 `434debf8791955bd466807b4c09b8ebfd7108be8` 改为保留英文 junction。第二次验收已完成真实生成，但脚本用简化标记文本替换首轮 assistant 原回答，导致精确历史不一致、后续 `cached_tokens=0`。
4. 提交 `f9b93b46b80621bfc60aec9d4557470907126b9b` 改为回放首轮响应的原始 assistant `content`，未放宽任何门槛。第三次完整 A/B 通过，最终哈希验收也记录该脚本提交为 clean。
5. 提交 `74a8b8f60a6d6a4d6e04d008cf92cf35b491289a` 只修复公开证据的 JSON 脱敏，不改变构建、内核或模型验收脚本。

失败日志和修复后的成功日志均保留；公开目录只含脱敏副本，原始本机路径日志不入 Git。

## 6. Group256 完整回归

| 检查 | 结果 |
|---|---|
| IQ8R group256 数值专项 | 退出码 0；`IQ8R_GROUP256_NUMERICAL_PASS` |
| 原有 group128＋新增 group256 完整回归 | 退出码 0；`IQR_GPU_QUALIFICATION_PASS` |
| 封装脚本总判定 | `REGRESSION_PASS` |

证据：[regression-summary.json](evidence/cleanroom/sanitized/attempt-007/regression-summary.json)、[group256 日志](evidence/cleanroom/sanitized/attempt-007/regression-group256.log)、[完整回归日志](evidence/cleanroom/sanitized/attempt-007/regression-full.log)。

## 7. 真实模型与 KVMem

两侧使用同一 EXE、Radiance home、插件、端口、服务参数、提示词、采样和请求限制，只更换模型文件。配置包括：context 8192、单并发、all_vram、KV bf16、KVMem GPU budget 512、host 2048 MiB、 deterministic、temperature 0、top_p 1、seed 12345、关闭思考。

| 用例 | IQ8R | BF16 |
|---|---|---|
| 精确短回答 `OK` | 通过 | 通过 |
| 连续 128-token 生成 | 非空、正常结束于长度限制 | 非空、正常结束于长度限制 |
| 精确 JSON 对象 | `{"status":"ok","count":2}`，通过解析与值检查 | 同左 |
| 长标记输入 | 4868 prompt tokens；两个标记均召回 | 4868 prompt tokens；两个标记均召回 |
| 直接历史后续请求 | 4925 prompt tokens；`cached_tokens=4897`；两个标记均召回 | 4925 prompt tokens；`cached_tokens=4897`；两个标记均召回 |
| KVMem 汇总 | `spill=34`、`restore=1` | `spill=34`、`restore=1` |

两侧服务日志均明确包含：

```text
KVMEM_SELECTION_SUMMARY session=6 rounds=17 spill=34 restore=0
KVMEM_PREFIX_RESTORE ...
KVMEM_PREFIX_RESUME request=7 session=7 frontier=4897 exact_prefix=1
KVMEM_SELECTION_SUMMARY session=7 rounds=1 spill=0 restore=1
```

这里验证的是本次源快照仍存在时的精确前缀复用，不是任意会话淘汰后的恢复保证，也不是 256K 上下文认证。

### 算术探针的质量边界

算术-a 两侧均出现相同的错误前缀 `287, ...`，算术-b 两侧均返回 `932680`。它们只作观察记录，不纳入 Group256 pass/fail 门槛；既不能据此把错误归因于 Group256 或 IQ8R，也不能据此声称全面精度无损。短回答、JSON 和标记召回通过不等于完整模型质量评测通过。

完整结果：[model-ab-003 summary.json](evidence/cleanroom/sanitized/attempt-007/model-ab-003/summary.json)。

## 8. 本次 IQ8R／BF16 量化对照

以下为服务端 `predicted_per_second`，小样本、单并发、固定配置；只表示量化路径对照。

| 用例 | IQ8R（token/s） | BF16（token/s） | IQ8R／BF16 |
|---|---:|---:|---:|
| `short-ok` | 43.501 | 9.490 | 4.584× |
| `continuous-128` | 16.524 | 7.341 | 2.251× |
| `json-object` | 27.639 | 8.986 | 3.076× |
| `arithmetic-a`，仅计时 | 23.262 | 10.027 | 2.320× |
| `arithmetic-b`，仅计时 | 36.399 | 9.744 | 3.736× |
| `long-marker` | 3.261 | 2.622 | 1.243× |
| `long-followup-prefix` | 3.766 | 2.926 | 1.287× |

这不是 Group256 补丁前后消融，也不是 split-KV 对照。不能把这些比值与历史 16-split 结果相乘或合并成“总加速倍数”。

## 9. 三层成果分别归因

| 层次 | 本次结论 | 明确不代表 |
|---|---|---|
| Group256 兼容性 | 固定 MiniCPM5-2B IQ8R 路径完成构建、数值回归、真实加载和生成 | 所有 IQ8R 架构、所有 RDNA3 SKU 或 Ornith 均已兼容 |
| IQ8R vs BF16 | 本次最终二进制在同一环境下完成七项配对计时 | split-KV 收益；全面质量或持续性能承诺 |
| split-KV／16-split | 仅引用既有独立 A/B；本次 baseline 未应用该补丁，哈希核验确认没有 `libr3d/` 源码改动 | 本次 Group256 编译带来的加速；其他模型或几何同样提速 |

独立历史 16-split 结果见 [split-KV 报告](docs/minicpm5-attention-splitkv16-rx7800xt-20261227.md)，不与本次数据混算。

## 10. 最终哈希验收

[hash-verification.json](evidence/cleanroom/sanitized/attempt-007/hash-verification.json) 记录：

- `passed=true`，`failures=[]`；
- 验收 lab commit 为 `f9b93b46b80621bfc60aec9d4557470907126b9b`，工作树 clean；
- KVMem HEAD 固定，唯一改动为 `backends/radiance/CMakeLists.txt`，`git diff --check` 通过；
- Radiance 固定 revision 正确，离线反向 `git apply --check` 通过，Group256 文件清单全部匹配；
- 没有 `libr3d/` split-KV 改动；
- 三个补丁、两个模型和五个最终二进制均已重新计算 SHA256；
- 历史二进制不同只产生身份警告，本次新二进制已有自己的回归和端到端证据。

逐文件源码结果见 [hash-source-files.json](evidence/cleanroom/sanitized/attempt-007/hash-source-files.json)。

## 11. Ornith 与其他未验证范围

Ornith-1.5-9B 只完成架构声明阶段等部分验证，端到端生成仍阻塞于 GDN group256。**相关候选实现已经编译，但完整数值回归尚未通过，当前入口修复尚未重新编译验证。** 因此只能写“GDN group256 支持仍在进行中／未验证”，不能写“GDN 已补齐”。

Ornith 的端到端生成、质量、速度及 split-KV 对照均未作为已验证成果。其他 RDNA3 SKU、其他模型、其他上下文长度、多并发和在线默认获取路径也均需独立复现。

对于其他 RDNA3 显卡，需要分别保留三层表述：

1. **有理由尝试：** 补丁针对 RDNA3／gfx11 内核路径，因此在架构上可能存在可移植性。
2. **没有证据保证：** 当前只有 RX 7800 XT／gfx1101／Windows 实测，没有其他 RDNA3 显卡可用；gfx1100、gfx1102 等型号、不同显存容量、驱动和 ROCm 环境均未测试。“可能适用”只是未验证推测，不是支持声明。
3. **需要独立验证：** 对应显卡必须重新完成数值回归、真实模型加载与生成和性能测试，才能分别判断能否运行、结果是否正确以及速度如何。

当前没有其他显卡只是实验覆盖范围的限制，不是软件限制。即使另一型号能够运行，也不能推广到其他 IQ8R 模型、上下文长度、并发或 ROCm 版本；仍不能写成“RDNA3 通用支持”。

## 12. 证据入口

- 干净构建与回归：`evidence/cleanroom/sanitized/attempt-007/`
- 最终真实模型 A/B：`evidence/cleanroom/sanitized/attempt-007/model-ab-003/`
- 最终哈希验收：`evidence/cleanroom/sanitized/attempt-007/hash-verification.json`
- Ornith WIP：`evidence/ornith-wip/sanitized/`
- 独立 split-KV：`evidence/splitkv/sanitized/`

所有公开证据均为脱敏副本；模型、DLL、EXE、密钥和原始本机路径日志不入库。对外引用时必须保留本记录中的范围、样本量、离线路径和 AI-assisted 限定。
