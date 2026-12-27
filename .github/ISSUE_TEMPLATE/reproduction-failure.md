---
name: 复现失败
about: 按 REPRODUCING.md 从零执行但未得到基线结果
title: "[Reproduction]: "
labels: reproduction
---

## 执行到的步骤

- [ ] 环境检查
- [ ] 固定源码与 Group256 构建
- [ ] group128＋group256 回归
- [ ] 真实模型与 BF16／IQ8R A/B
- [ ] KVMem spill／restore 与前缀恢复
- [ ] SHA256 核验

## 基线与全新路径

Lab tag／commit、工作目录是否为空、是否应用了额外补丁、是否使用旧 DLL／缓存。

## 失败命令和日志原文

附完整命令、退出码、错误附近日志、构建输入和哈希核验输出。不要删掉与文档不符的路径或版本信息。
