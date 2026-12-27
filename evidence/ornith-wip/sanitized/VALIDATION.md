SANITIZED COPY: local absolute paths replaced with <LOCAL_PATH>; source evidence is not modified.
# Ornith RDNA3 实验验证记录

日期：2026-12-27  
环境：Windows／RX 7800 XT（gfx1101）／ROCm-HIP SDK 10.1.0／Clang 24  
模型：Ornith-1.5-9B IQ8R，Qwen3.5 Dense，32 层，`w8a8_fwht128`，`group=256`

## 早期阶段性结论（共同支持移植前，保留原始记录）

Group256 补丁在 Ornith 上已通过架构声明阶段；原版在同一位置被拒绝。端到端生成尚未验证，因为当前 RDNA3 缺少 h256/gqa4/BF16 注意力内核；8/16-split 速度对照暂不成立

## 已观察证据

| 测试 | 结果 | 日志 |
|---|---|---|
| 同源原版 `libr3diqr.dll` | `rad_arch_declare returned invalid argument`，在 Group256 声明阶段停止 | `logs/integrated-original-iqr-original-iqr-8split-18584.log` |
| Group256 补丁版 | 越过架构声明；在执行图解析时缺少 `head_dim=256, gqa=4, BF16 KV` 设备注意力内核 | `logs/integrated-ascii-preserved-group256-8split-18583.log` |
| 参考内核诊断 | 即使传入 `--debug-accept-reference-kernels`，仍因无设备执行带而停止；未进入生成 | `logs/reference-diagnostic-group256-8split-18583.log` |

原版关键原文：

```text
E qwen35_w8a8: rad_arch_declare returned invalid argument
D engine_bringup.cpp:4870  declare() -> invalid argument
```

补丁版关键原文：

```text
E attn_paged head_dim=256 gqa=4 ... q_dtype=bf16 kv_dtype=bf16
[device] -> head_dim == 128, have 256; kv_dtype in {fp8_e4m3}, have bf16; gqa == 6, have 4
E not starting: the kernel libraries loaded have no kernel for the required execution band(s) above
```

## 已排除的环境问题

中文真实路径曾触发：

```text
KVMEM_UNCAUGHT_STD_EXCEPTION: No mapping for the Unicode character exists in the target multi-byte code page.
```

测试脚本改为保留 `<LOCAL_PATH> 英文目录入口后，该异常消失，服务端进入执行图检查。此问题不被归因于模型或 Group256。

## 当前构建与对照

- 同源服务端：`work/build-candidate-integrated/bin/radiance-kvmem-server.exe`
- 服务端 SHA256：`C27D5FFDA8D6F6ED5F08E11C9228F53EDA403ADA4C417DD0EB869662C4D534C3`
- `rad_core.dll` SHA256：`5EE0DB8D3DF2976EC6EC9D0327E7F56557659A0347A6FD9F033EA6716ECDE62A`
- 初版受控清单：`state/integrated-runtime-manifest.json`
- 后续加入共同注意力支持后，必须重新生成运行清单与哈希；上述哈希只对应初次启动诊断。

## 共同注意力支持：构建与主机验证

- 候选构建命令退出码为 0；`libr3d.dll`、`r3di_attention_contract_test.exe`、`r3di_attention_gpu_test.exe` 和 `r3di_attention_gqa4_gpu_test.exe` 均已生成。构建日志：`logs/build-h256-gqa4-candidate.log`。
- 新 `libr3d.dll` SHA256：`E7E161C702D7797F5DFA55DA702D90D494061DEC8D41294A6BC5C78F42001D16`；大小 12,271,616 字节；时间戳 2026-12-27 16:20:27 +0800。全部构建产物哈希见 `state/h256-gqa4-candidate-build-artifacts.txt`。
- 主机契约测试结果：`PASS: 66 host admission checks (no GPU execution)`；日志：`logs/test-h256-contract-gqa4.log`。这只是参数／声明检查，不能证明 GPU 数值正确。
- 修改后源码快照：`state/source/h256-gqa4-candidate-built/`；两源码树差异：`state/h256-gqa4-candidate-source.diff`，SHA256：`2F494B07991D798A0C7BED51A0D894167AABEC24D9C929A0A92EFFC3F0BFCCD`。
- 原快照未包含 `libr3diqr/CMakeLists.txt`；本轮 diff 已将该文件按新增内容完整记录，不把原快照称为完整快照。

## 当前状态与下一步

共同 `h256/gqa4 BF16` 支持已通过构建、66 项主机契约检查、原有 gqa6 的 28 项 GPU 回归和新增 gqa4 的 14 项独立 FP64 数值对照。两项 GPU 测试的所有用例均为 `failures=0`；日志分别为 `logs/test-h256-gqa6-regression.log` 与 `logs/test-h256-gqa4-gpu.log`。这些结果只覆盖实际测试形状，不能代替模型端到端验证。

### 共同支持后的真实模型重试

受控目录：`runtime-gqa4-compat/`；清单：`state/gqa4-compat-runtime-manifest.json`。两组共享完全相同的 `libr3d.dll`（SHA256：`E7E161C702D7797F5DFA55DA702D90D494061DEC8D41294A6BC5C78F42001D16`），唯一允许的差别是 `libr3diqr.dll`。

| 测试 | 结果 | 日志 |
|---|---|---|
| 原版 `libr3diqr.dll` | 仍在 Group256 声明阶段以 `rad_arch_declare returned invalid argument` 停止 | `logs/gqa4-compat-original-iqr-18585.log` |
| Group256 首次重试 | 越过声明、执行带和显存预算；权重加载后以 `0xC0000409` 退出，未给出故障算子 | `logs/gqa4-compat-group256-18586.log` |
| Group256 同步 HIP 诊断 | 明确报 `hipHostMalloc: out of memory`，无法取得 8 个 64 MiB 固定内存 staging 窗口；未进入生成 | `logs/gqa4-hipsync-group256-18587.log` |
| 并行后台构建 | `ld.lld` 同时报 `LLVM ERROR: out of memory`；证明实验期间存在主机内存压力 | `logs/build-h256-gqa4-baseline-8split.log` |

同步 HIP 日志确认实际算子选择：

```text
attn_paged -> attn_paged_h256_gqa4_bf16_decode
attn_paged -> attn_paged_h256_gqa4_bf16_prefill
```

第一次 `0xC0000409` 不能直接等同于第二次的固定内存 OOM；目前只能确认第二次失败原因。第三次在停止并行编译、保持同步 HIP 诊断的环境下重试，模型已成功加载并进入请求执行：

```text
I model ornith-iq8r: ready
I model ornith-iq8r: loaded on card(s) 0 in 4.8 s, holding 9.62 GiB a card
I server: listening on http://127.0.0.1:18588
attn_paged -> attn_paged_h256_gqa4_bf16_decode
attn_paged -> attn_paged_h256_gqa4_bf16_prefill
```

首个 prefill step 已产生 logits，但请求随后失败，不算端到端生成成功。当前真正的阻塞原文：

```text
E kernel gdn_conv_recurrent_update_had_k128_v128 ... refused op
'gdn_conv_recurrent_update_had' at q_len=1 [band q_len<=8]
geometry {head_k=128 head_v=128 conv_width=4 n_head_v=32
scale=0.0883883 eps=1e-06 act=silu state_form=per_candidate
group=256 q_len=8}: unsupported
E step 1 failed: unsupported -- the engine cannot continue
```

完整日志：`logs/gqa4-idle-group256-18588.log`；请求记录为 `gen=1`、HTTP 500。它证明当时已构建的 GDN 融合内核在运行时拒绝了 `group=256`，不能归因于注意力、权重加载或 IQ8R Group256 权重解码。当时源码对应检查位于 `libr3d/r3dh_gdn_recurrent_update.hip`：旧 HAD 路径只接受 `group=128`。架构文档规定 group256 为“每个 head 独立 FWHT128、相邻两个 value heads 共用一个 scale，由一对 workgroup 中后到达者量化”，因此不能只放宽入口条件，必须补齐跨 workgroup 协作和数值验证。

当前两个源码树的 `libr3d` 源码完全一致，仅 13 个 `libr3diqr` 文件不同，见 `state/candidate-vs-baseline-source-files.txt`；因此不能把这两个构建直接标为 8／16-split 对照。真实 split 基线另行恢复，测速仍暂停。

## GDN HAD Group256：本轮收尾状态（暂停于重编译前）

候选源码成功编译，构建日志为 `logs/build-gdn-had-group256-candidate.log`。该次构建的 `libr3d.dll` SHA256 为 `A901529150678D46D1AFA27FF22F2B98AEE9AFA15785B559CC865AE5ABB13D33`，大小 12,460,032 字节；`r3di_iqr_gpu_test.exe` SHA256 为 `1966F14528F85170F13CF036C8E082CAB7B3C9B034865BE7DAE409D37553F026`。完整产物时间戳和哈希见 `state/gdn-had-group256-candidate-build-artifacts.txt`，对应源码快照为 `state/source/gdn-had-group256-built/`。

完整 IQR／融合回归在首个 GDN group256 用例失败，日志：`logs/test-gdn-had-group256-iqr-fusion.log`。关键原文：

```text
FAIL: GDN reference
GDN reference status=-18
```

`abi/rad_types.h` 确认 `-18` 为 `RAD_E_UNSUPPORTED`。同一日志中，原有 8 组 GDN group128 用例均通过，包含四种 `m={1,2,7,8}`、两种状态形式和连续四步比较；首个 group256 用例是在**非融合参考算子**被拒绝，尚未进入新融合 group256 的数值比较。因此不能声称 Group256 数值验证通过，也不能据此判断其数值错误。

源码二重核对确认：修改前只有 `_had` 入口检查 `group`，候选代码将拒绝检查扩展到了非融合入口。当前源码已把该项拒绝重新限定为 `had && ...`，非融合参考入口恢复原行为。这个一行修复**尚未重新编译、尚未跑回归、尚未用于真实模型**，不得与上述已构建 DLL 混为同一版本。

收尾证据：

- 当前未构建源码快照：`state/source/gdn-had-group256-current-unbuilt/`。
- 完整候选 diff：`state/gdn-had-group256-current-unbuilt.diff`，SHA256：`8470B7FF4A7AD394FE42E8D26816EB3CB1AAF48B76A14085FACF994188645370`。
- 最后构建之后的一行修复 diff：`state/gdn-had-group256-unbuilt-fix.diff`，SHA256：`B9638A6C1EF1C43D17EF4F1FBCCB2DE1A1116ABF58843F8450AF50198FC4CA05`。
- 机器可读暂停清单：`state/gdn-had-group256-pause-manifest.json`。
- `Prepare-Gdn256-Compat.py` 已写好但尚未执行；没有创建或使用新的 `runtime-gdn256-compat` 运行目录。
- 本轮 `libr3d.dll` 变化后尚未重跑 66 项注意力主机检查、28 项 gqa6 和 14 项 gqa4 GPU 回归；此前注意力通过记录只对应此前的二进制。

恢复时的第一步是重编译当前源码，再跑完整 IQR／GDN 回归及全部注意力回归；全部通过后才准备新受控运行目录并重试真实模型。

## 待完成

1. 重编译当前一行修复后的 GDN 候选，跑通完整 IQR／GDN 回归；保留原 group128 路径，并对 group256 做独立数值验证。
2. 同一 `libr3d.dll` 变化后重跑 gqa4/gqa6 回归。
3. 使用新受控目录重新验证 Group256 原版／补丁版的 Ornith 短文本加载和生成。
4. 确认 Ornith 的实际算子选择及 16-split 是否触发；未触发则只记录“未触发该优化”。
5. 仅在有效生成路径上，按相同预热、提示词、采样与服务参数完成 8／16-split A/B。
6. 汇总三张结果表：MiniCPM 本机受控结果、Ornith 本机兼容性结果、外部参考（非本机对照，不作为结论依据）。
