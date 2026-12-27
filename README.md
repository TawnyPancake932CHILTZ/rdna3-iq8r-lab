# RDNA3 IQ8R Group256 Lab

一个在 **RX 7800 XT／gfx1101／Windows** 上验证过的实验基线，包含 Group256 补丁、MiniCPM5-2B 复现脚本、独立 split-KV 结果，以及 Ornith 的已知阻塞。欢迎 fork 后继续补 GDN group256，或验证其他模型和其他 RDNA3 显卡。

> **当前状态：离线固定源干净复现已通过。** 本次证据来自全新英文路径中的独立源码、空构建目录和最终二进制；在线默认获取路径仍受本机 TLS／代理影响，尚未验证。本仓库是 AI-assisted 实验材料，可能不持续维护，不是官方 Radiance／KVMem 发布。

> **欢迎其他 RDNA3 显卡用户和开发者复现、移植与交叉验证！** 欢迎有兴趣的用户和开发者在自己的 fork 中尝试复现或自行移植验证。
>
> **实验性发布：不承诺长期维护，也不保证在其他 RDNA3 型号上可用。** 发布本项目的目的，是探索让更多老款 RDNA3 显卡运行 IQ8R 量化的可能性，并希望为更多型号的显卡部署本地大模型积累一些可验证的经验。

## 三层成果，不混合归因

| 层次 | 已验证内容 | 不代表 |
|---|---|---|
| Group256 兼容性 | MiniCPM5-2B IQ8R 从原版路径不支持 group256，到补丁版完成数值回归、真实加载和生成 | 所有 IQ8R 架构均已兼容；Ornith GDN 已补齐 |
| split-KV／16-split | 同一 Group256 模型与服务配置下，只替换 `libr3d.dll` 的 8／16-split A/B；trace 确认 `splits=16` | Group256 补丁本身带来的加速；其他几何或其他模型同样提速 |
| IQ8R vs BF16 | 同一模型、服务、配置下的量化速度／显存与功能对照 | split-KV 的收益；全面模型精度评测 |

**不要计算混合“总加速倍数”。** 三组结果分别属于兼容性、attention 调度和量化路径。

## 支持矩阵

| 项目 | 状态 | 范围 |
|---|---|---|
| MiniCPM5-2B IQ8R Group256 | 本仓库离线固定源干净复现已通过 | RX 7800 XT、Windows、已记录配置 |
| MiniCPM5-2B BF16 vs IQ8R | 本次最终二进制同条件对照已通过 | 仅所列提示、长度与单并发配置 |
| BF16 attention 16-split | 独立历史 A/B 已通过；不属于本次 baseline 新编译结果 | 只更换 `libr3d.dll`；trace 确认实际 16 splits |
| KVMem 长上下文与标记召回 | 本次两侧均复核 spill／restore、标记召回及直接历史前缀恢复 | 不是 256K 或全面质量认证 |
| Ornith-1.5-9B IQ8R | **WIP／部分验证／不进入 baseline 已通过行** | 阻塞于 GDN group256；端到端生成未成功 |
| 其他 RDNA3 显卡（包括 gfx1100、gfx1102 等） | **未实测；仅存在未验证的架构可移植性推测** | 只有 RX 7800 XT 实测；须在对应显卡上独立验证数值回归、真实模型和性能 |
| 其他 IQ8R 模型／形状 | 未验证 | 需要独立实验分支与证据，不能从 MiniCPM5-2B 外推 |

### 其他 RDNA3：可尝试，但不声明支持

由于补丁针对的是 RDNA3／gfx11 内核路径，其他 RDNA3 显卡**可能有适用空间**，这是有理由继续实验的推测，不是“RDNA3 通用支持”声明。当前实验环境只有一张 RX 7800 XT，没有条件在其他 RDNA3 显卡上完成数值回归、真实模型加载和性能测试；没有跨型号实测证据，因此这些平台的状态只能是“未验证”。

尚未测试的范围包括 gfx1100、gfx1102 等其他型号、不同显存容量、不同驱动，以及不同 RDNA3 型号对应的 ROCm 环境。是否能够运行、能否通过数值回归以及实际性能如何，均不能保证，必须在对应显卡上独立重跑。即使其他型号能够运行，也不能据此推断其他 IQ8R 模型、其他上下文长度、其他并发或其他 ROCm 版本同样适用。**没有其他显卡只是当前实验覆盖范围的限制，不是软件本身的限制。**

## 本次离线固定源干净复现

第七次干净工作目录完成独立构建，随后只修正验收脚本的英文 junction 保留和精确历史回放；内核、补丁及最终二进制未再改动。最终 `model-ab-003` 输出 `MINICPM_VALIDATION_PASS`，哈希验收 `passed=true`、`failures=[]`。

### Group256 与 KVMem

- `IQ8R_GROUP256_NUMERICAL_PASS`、`IQR_GPU_QUALIFICATION_PASS`、`REGRESSION_PASS` 均出现。
- IQ8R 与 BF16 均通过短回答、连续 128-token 生成、JSON、4868-token 首尾标记召回。
- 两侧后续请求均为 `cached_tokens=4897`，日志均含 `KVMEM_PREFIX_RESUME ... exact_prefix=1`。
- 两侧 KVMem 汇总均为 `spill=34`、`restore=1`。

### IQ8R vs BF16：本次最终二进制、小样本量化对照

| 用例 | IQ8R（token/s） | BF16（token/s） | IQ8R／BF16 |
|---|---:|---:|---:|
| 精确短回答 | 43.501 | 9.490 | 4.584× |
| 连续 128-token | 16.524 | 7.341 | 2.251× |
| JSON | 27.639 | 8.986 | 3.076× |
| 4868-token 标记 | 3.261 | 2.622 | 1.243× |
| 历史前缀后续请求 | 3.766 | 2.926 | 1.287× |

这些数字只来自本次同一 EXE、Radiance home、插件、端口、服务参数、提示词和采样设置下更换模型的配对结果。它们不是 split-KV 对照，也不是 Group256 补丁前后消融；样本量小，不能外推为持续性能。完整七项数据、最终二进制哈希和失败尝试见 [VALIDATION.md](VALIDATION.md)。

## 历史本机受控结果摘要

以下历史结果用于说明研发过程，**不冒充本次干净复现的新二进制测量**。

### Group256 兼容性

最终 Group256 插件完成四轮完整回归记录，第四轮为 `IQR_GPU_QUALIFICATION_PASS`；真实服务完成短回答、连续 128-token 生成和 4573-token KVMem 标记恢复。最终 `libr3diqr.dll` 的历史 SHA256 为 `630C1714…164B`。这组结果只说明兼容性路径打通，不把后续 split-KV 提速归给它。

### split-KV：只替换 `libr3d.dll`

| 用例 | 原始 8-split（token/s） | 最终 16-split（token/s） |
|---|---:|---:|
| short-32 | 34.4206 | 63.2143 |
| continuous-256 | 11.7309 | 58.4617 |
| context-512 | 3.4966 | 30.5627 |
| context-2048 | 3.6011 | 32.7016 |
| long-marker-4575 | 3.7386 | 38.3677 |

实际 trace 包含 `[r3d] attn: 16 slices` 和 `splits=16`。这是小样本、选定几何的服务 A/B，不是持续性能承诺。

### IQ8R vs BF16：split-KV 前的量化对照

| 用例 | IQ8R（token/s） | BF16（token/s） | IQ8R／BF16 |
|---|---:|---:|---:|
| 中文精确指令 | 36.170 | 10.167 | 3.558× |
| JSON | 24.309 | 9.278 | 2.620× |
| 中文连续短文 | 19.355 | 8.257 | 2.344× |
| 4575-token 标记 | 3.803 | 3.028 | 1.256× |

这些数字属于量化路径对照，不能用来解释 16-split 的收益。两道直接乘法在两种精度下给出完全相同的错误答案，开启思考后又都答对；因此这两次错误不归因于 Group256 或 IQ8R 量化损失，也不构成全面精度结论。

## Ornith WIP

Ornith 已通过架构声明、约 9.62 GiB／卡的模型加载和 h256/gqa4/BF16 注意力选择，首个 prefill step 产生 logits，随后被 `gdn_conv_recurrent_update_had` 的 `group=256` 拒绝。

**相关候选实现已经编译，但完整数值回归尚未通过，当前入口修复尚未重新编译验证。** 因此只能写“GDN group256 支持仍在进行中／未验证”，不能写“GDN 已补齐”。Ornith 的端到端生成、质量、速度和 split-KV 对照均未作为已验证成果。详见 [Ornith WIP 证据](evidence/ornith-wip/sanitized/README.md)。

## 固定源码身份

- Radiance 上游：`https://codeberg.org/StillDeadcode/radiance.git`
- Radiance commit：`ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7`
- KVMem commit：`ecfcc82f75348f453982a21352397e2d39c45a25`
- 基础补丁：由上述 KVMem commit 中 `backends/radiance/upstream.json` 固定顺序和 SHA256。
- KVMem RDNA3 测试门控 patch：`F53D3DFFA99F09297AFDF913264060F094B356C4B169475898BBF4C8AD6D636D`（只在 `libr4d` target 存在时注册两项 RDNA4 测试，不改模型或数值内核）
- Group256 patch：`BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A`
- 独立 16-split patch：`BB8C114E9832A90ABFB803899A4AB5072122EB21AD2D40000F4949786A93DB7B`

模型权重不入库，但其 SHA256 固定在配置中。历史二进制哈希用于核对本地证据，不要求不同机器重编译后逐字节一致。

## 复现与参与

从 [REPRODUCING.md](REPRODUCING.md) 开始。不要在旧 build、旧 DLL 或旧缓存上验收 baseline。

- `configs/`：已验证模型配置与 `_template`。
- `scripts/`：环境检查、源码准备、构建、回归、真实模型 A/B 和哈希验证。
- `experiments/_template/`：新实验的统一记录格式。
- `docs/`：Group256、split-KV 和原复现报告。
- `evidence/`：脱敏公开证据与 Ornith WIP；本机原始路径日志不入库，后续干净复现结果单独存放。

新模型、新显卡或新几何请从固定基线开 `exp/...` 分支；split-KV 改动开 `perf/...` 分支。只有完整回归和真实模型证据通过，才讨论合并。

## 结论边界

只实测了 RX 7800 XT／gfx1101／Windows／MiniCPM5-2B 及文中配置。其他 RDNA3 的可移植性只是未验证推测，不是支持声明；不能推广到所有 RDNA3、所有 IQ8R 模型、所有上下文长度或所有并发。样本量有限，不构成全面质量、稳定性或通用性能榜单。外部资料仅作参考，不作为本机结论依据。

本阶段在 RX 7800 XT（gfx1101，Windows）上完成了 MiniCPM5-2B IQ8R 的 group256 端到端实卡验证，并记录了向 Ornith-1.5-9B（Qwen3.5）跨架构迁移时的新增阻塞：RDNA3 缺少 GDN 的 group256 融合量化支持。Ornith 的端到端生成、质量、速度及 split-KV 对照均未作为已验证成果。
