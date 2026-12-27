# RDNA3 IQ8R Group256 Lab

一个在 **RX 7800 XT／gfx1101／Windows** 上验证过的实验基线，包含 Group256 补丁、MiniCPM5-2B 复现脚本、独立 split-KV 结果，以及 Ornith 的已知阻塞。欢迎 fork 后继续补 GDN group256，或验证其他模型和其他 RDNA3 显卡。

> **当前状态：pre-baseline。** 正式 `v0.1-rdna3-iq8r-baseline` tag 只有在全新英文路径完成干净复现后才会创建。本仓库是 AI-assisted 实验材料，可能不持续维护，不是官方 Radiance／KVMem 发布。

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
| MiniCPM5-2B IQ8R Group256 | 已有最终二进制实卡证据；等待本仓库干净复现 | RX 7800 XT、Windows、已记录配置 |
| MiniCPM5-2B BF16 vs IQ8R | 已做同条件对照；等待本仓库干净复现 | 仅所列提示、长度与单并发配置 |
| BF16 attention 16-split | 独立最终 A/B 已通过 | 只更换 `libr3d.dll`；trace 确认实际 16 splits |
| KVMem 长上下文与标记召回 | 已有 spill／restore、标记召回及直接历史前缀恢复证据 | 不是 256K 或全面质量认证 |
| Ornith-1.5-9B IQ8R | **WIP／部分验证／不进入 baseline 已通过行** | 阻塞于 GDN group256；端到端生成未成功 |
| 其他 RDNA3 SKU／模型／形状 | 未验证 | 需要独立实验分支与证据 |

## MiniCPM 本机受控结果摘要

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

只实测了 RX 7800 XT／gfx1101／Windows／MiniCPM5-2B 及文中配置。不能推广到所有 RDNA3、所有 IQ8R 模型、所有上下文长度或所有并发。样本量有限，不构成全面质量、稳定性或通用性能榜单。外部资料仅作参考，不作为本机结论依据。

本阶段在 RX 7800 XT（gfx1101，Windows）上完成了 MiniCPM5-2B IQ8R 的 group256 端到端实卡验证，并记录了向 Ornith-1.5-9B（Qwen3.5）跨架构迁移时的新增阻塞：RDNA3 缺少 GDN 的 group256 融合量化支持。Ornith 的端到端生成、质量、速度及 split-KV 对照均未作为已验证成果。
