# 后续实验路线图

以下均是可认领任务，不属于 `v0.1-rdna3-iq8r-baseline` 已通过范围。每项从固定 tag 开独立分支，并先复制 `experiments/_template/`。

| 建议分支 | 任务 | 最低验收证据 | 当前状态 |
|---|---|---|---|
| `exp/online-source-reproduction` | 用 README 默认在线固定提交路径完整复现 | 在线获取、同一回归／A/B／KVMem／哈希证据；与离线路径分开报告 | 本机受 TLS／代理影响，未验证；当前只验收离线路径 |
| `exp/gdn-group256` | RDNA3 的 GDN group256 融合与非融合参考路径 | 原有 group128 全回归、新增 group256 数值对照、最终二进制哈希 | 候选编译过，但 group256 回归失败；入口修复未重编译 |
| `exp/ornith-qwen35` | Ornith-1.5-9B 端到端生成 | 真实加载、HTTP 生成、功能探针、明确阻塞日志 | 部分验证；未端到端生成 |
| `exp/w-series-validation` | W7700／W7800／W7900 等专业卡验证 | 每卡独立环境、数值回归、真实模型和支持矩阵 | 未验证 |
| `exp/other-rdna3-sku` | 其他 gfx1100／1102／1103 设备 | 不跨卡推断；每 SKU 独立结果 | 未验证 |
| `perf/splitkv-other-shapes` | 其他 head_dim／GQA／上下文的 split-KV | 实际算子 trace、同配置 A/B、数值回归 | 仅 MiniCPM 已测几何有证据 |
| `exp/model-compatibility` | 其他 IQ8R 模型与厂商 | 原版失败点、补丁后数值和端到端结果 | 未验证 |

## 合并门槛

- Group256 兼容补丁与 split-KV 性能补丁分别提交、分别回归。
- 不用 BF16 CPU offload 与 IQ8R 全显存的速度差证明量化本身收益。
- 不用合成微基准乘层数冒充满模型实测。
- 候选代码编译成功不等于数值通过；首个 logits 不等于端到端生成。
- 最终结论必须对应最终源码、最终二进制、最终日志和不可变 Git commit。
