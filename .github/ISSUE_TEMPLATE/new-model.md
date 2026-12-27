---
name: 新模型验证
about: 报告一个新模型的复现或兼容性实验
title: "[Model]: "
labels: model-validation
---

## 固定基线

- Lab tag／commit：
- Radiance／KVMem commit：
- 补丁及 SHA256：

## 模型（不要上传权重）

- 名称、架构、量化：
- 来源与许可证：
- 文件大小与 SHA256：

## 环境与配置

显卡／gfx target／VRAM、内存、Windows、AMD 驱动、ROCm/HIP SDK、完整服务参数。

## 结果与原始日志

说明原版和补丁版各自结果。失败先贴日志原文；成功附数值回归、真实生成和最终二进制哈希。区分已验证、部分验证和未验证。
