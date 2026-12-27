SANITIZED COPY: local absolute paths replaced with <LOCAL_PATH>; source evidence is not modified.
# Ornith-1.5-9B IQ8R on RDNA3

在 RX 7800 XT（gfx1101）／Windows 上验证 Ornith-1.5-9B IQ8R 与 Radiance＋KVMem 的兼容性，并在相同权重、相同服务参数下评估既有 Group256 与 split-KV 补丁。

## 当前状态

Group256 补丁已通过 Ornith 的架构声明阶段；同源原版在该阶段被拒绝。共同的 `h256/gqa4/BF16` 注意力支持此前通过 66 项主机契约检查、28 项 gqa6 GPU 回归和 14 项 gqa4 独立 FP64 数值对照。真实模型已成功加载（约 9.62 GiB／卡）并选择新增 gqa4 decode／prefill 内核，但首个 prefill step 后被 GDN 的 `group=256` 检查拒绝。

本轮 GDN HAD Group256 候选已成功编译，但完整数值回归未通过：原有 8 组 group128 GDN 用例全部通过，首个 group256 用例在非融合参考入口以 `RAD_E_UNSUPPORTED (-18)` 停止，尚未执行新融合路径的 Group256 数值比较。已确认原因是候选补丁误把 `group` 拒绝检查扩展到了非融合入口；当前源码已做一行限定修复，但**尚未重新编译或验证**。实验在此暂停，端到端生成和 8／16-split 对照仍未成功或开始。

## 已验证 / 未验证

- **已验证**：MiniCPM5-2B 的 group256 运行与 BF16 对照；此前共同注意力二进制的 66 项主机检查、28 项 gqa6 GPU 回归与 14 项 gqa4 FP64 数值对照；本轮 GDN 候选中原有 8 组 group128 用例。
- **部分验证**：Ornith 已成功加载（约 9.62 GiB／卡），Qwen3.5 架构的 group256 声明阶段，以及新增 gqa4 decode／prefill 的实际算子选择均已通过；首个 prefill step 已产生 logits。GDN Group256 候选已编译，但 group256 数值比较尚未执行。
- **未验证 / 当前暂停点**：GDN 完整回归在非融合参考入口失败；一行修复后的当前源码尚未重编译，本轮新 `libr3d.dll` 也尚未重跑注意力回归。Ornith 端到端生成、回答质量、速度、8/16-split 和所有 RDNA3 其他 SKU 均未验证。早先的主机固定内存 OOM 是加载阶段的环境问题，与这次 GDN 入口拒绝是不同事件。

详细证据和后续结果见 [VALIDATION.md](VALIDATION.md)。

## 固定实验条件

- GPU：RX 7800 XT，gfx1101，16 GB 显存。
- 模型：`<LOCAL_PATH>
- 模型 SHA256：`C5D8C10EB4820E20CFD60DABA3E4D370C27092DD201CE6B250C52804491B1A47`。
- 上下文：2048；单并发；`all_vram`；BF16 KV；固定采样参数与提示词。
- Group256 对照只替换 `libr3diqr.dll`；split 对照只替换 `libr3d.dll`。
- 原版与补丁版必须共享同一 Radiance 快照及相同的架构、服务和通用算子支持。

## 目录

- `work/`：同源候选、对照源码与独立构建目录。
- `runtime-integrated/`：受控运行目录。
- `logs/`：配置、编译、启动和测试日志。
- `results/`：完整命令、环境覆盖、响应与计时 JSON。
- `state/`：源码快照、DLL 哈希和运行清单。
- `Run-Ornith.py`：短文本测试入口。
- `Prepare-Integrated.py`：受控运行目录准备与差异检查。

## 结论边界

结果只适用于实际测试的显卡、Windows 环境、模型、量化格式、输入长度和服务配置。不得推广为所有 RDNA3、所有 IQ8R 模型或所有上下文长度均已支持。外部资料仅作参考，不参与本机提升比例计算。

本项目为 AI-assisted 实验；每轮修改均保留快照、日志和二进制哈希，失败结论不因后续补丁而改写。
