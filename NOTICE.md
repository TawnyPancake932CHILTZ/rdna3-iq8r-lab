# 来源、许可证与实验声明

本仓库包含 AI-assisted 的实验补丁、复现脚本、配置和验证报告，可能不持续维护。它不是 Radiance 或 KVMem 的官方发布。

- Radiance：`https://codeberg.org/StillDeadcode/radiance.git`，固定 revision `ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7`，Apache-2.0。构建时由固定 KVMem revision 的准备工具获取上游源码及有序补丁；上游 LICENSE／NOTICE 随源码保留。
- KVMem：`https://github.com/kvmem/kvmem.git`，固定 revision `ecfcc82f75348f453982a21352397e2d39c45a25`。其 `backends/radiance/upstream.json` 固定基础补丁顺序和哈希。
- Group256 与 16-split 补丁是本实验的独立改动；参考关系已在报告中保留。未将第三方模型权重、DLL 或 EXE 作为本仓库发布内容。
- MiniCPM、Ornith 及其他模型遵循各自许可证。使用者需自行获取权重并确认使用权限；测试结果不再分发模型。
- nlohmann/json 3.12.0 仅作为外部构建依赖，其头文件未收入本仓库。

对 AI 辅助内容，提交者负责审阅、实卡验证、来源标注和错误修正；不声称代码完全手写，也不以生成记录替代技术审查。
