# 从零复现 MiniCPM5-2B Group256 baseline

本流程的**离线固定源路径**已于 2026-12-27 在全新英文路径中完成构建、完整回归、真实模型 A/B、KVMem 前缀恢复和哈希验收；结果见 [VALIDATION.md](VALIDATION.md)。在线默认获取路径尚未验证。不要在旧实验目录中直接验收，也不要复用旧 build、旧 DLL、旧缓存或旧 `RADIANCE_*`／`KVMEM_*` 环境变量。

## 1. 前置条件

- Windows x64；本轮干净复现记录为 build `26200.8457`，注册表 `ProductName` 原始字段为 `Windows 10 Pro`（原样保留，不据此擅自改写系统名称）；GPU 为 RX 7800 XT／gfx1101／16 GiB VRAM。
- Git、Python 3、CMake、Ninja。
- Visual Studio 2022 Build Tools 与 Windows SDK 资源编译器 `rc.exe`。
- 匹配 gfx110x 的 ROCm/HIP SDK；历史 Group256 构建使用 10.1.0。
- MiniCPM5-2B IQ8R 与 BF16 `.rad` 模型，路径只含英文且不含空格。
- nlohmann/json 3.12.0 的 `include` 目录，其中应有 `nlohmann/json.hpp`。

所有路径使用英文。每次只运行一个模型服务，并保留足够主机内存。若使用 junction 提供英文入口，验证脚本会保留该入口，不用 `Path.resolve()` 展开成可能含中文的实际路径。

## 2. 准备全新工作路径

以下只是示例，不是脚本中的写死路径：

```powershell
$Repo = 'D:\src\rdna3-iq8r-lab'
$Work = 'D:\clean\minicpm-prebaseline-001'
$Rocm = 'D:\sdk\rocm-10.1.0-gfx110x'
$Json = 'D:\deps\nlohmann-json-3.12.0\include'
$Iq8r = 'D:\models\minicpm5-2b-iq8r.rad'
$Bf16 = 'D:\models\minicpm5-2b-bf16.rad'
```

`$Work` 必须不存在或为空。不要把它指向任何旧实验目录。

模型哈希：

```text
IQ8R  6048448B1FFBB29DF9ED44D5277CC00FC71DB686959CC67F678C203E4D1D80AC
BF16  F3C69DDA8A22FD5D2007711800AF8D8C23CBC753B419BAA0832058A5184413A1
```

## 3. 环境检查

```powershell
Set-Location $Repo
powershell -ExecutionPolicy Bypass -File scripts/Test-Environment.ps1 `
  -WorkRoot $Work -Rocm $Rocm -JsonInclude $Json `
  -IQ8RModel $Iq8r -BF16Model $Bf16
```

任何工具、模型、路径或哈希失败都先修复，不要跳过。

## 4. 获取固定源码、应用补丁并干净构建

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Build-MiniCPM.ps1 `
  -WorkRoot $Work -Rocm $Rocm -JsonInclude $Json -Jobs 8
```

脚本执行以下动作：

1. 固定 KVMem 到 `ecfcc82f75348f453982a21352397e2d39c45a25`，记录独立克隆的 HEAD 与 clean 状态，再应用单独的 `kvmem-rdna3-libr4d-test-gating.patch`。
2. 用其 `prepare_native.py` 获取 Radiance `ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7` 和五个有序基础补丁。
3. 校验基础源码 1860 文件的聚合 SHA256：`189E7747027EFA3F7534D93A48BDA3534E4EB3F68E281CB4468EA7916BAF7F37`。
4. 只应用 `patches/minicpm5-iq8r-group256-rdna3.patch`。baseline 不应用 split-KV 或 Ornith 候选补丁。
5. 核对 Group256 修改后的源码文件哈希，再从空 build 目录编译服务、架构插件、内核和回归程序。

KVMem 构建兼容补丁只把两项 `$<TARGET_FILE:libr4d>` 测试注册放进 `if(TARGET libr4d)`：RDNA4 构建仍保留测试，gfx1101／RDNA3 跳过这两项，其余测试不关闭。它不改变 KVMem 运行时、Radiance 源码或 Group256 数值内核，是固定 KVMem 提交在 gfx1101 上完成 CMake 配置的最小改动。

若本机代理使 Git 的 schannel／CA 校验无法完成，不要关闭证书校验。可显式使用已通过相同身份校验的离线源：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Build-MiniCPM.ps1 `
  -WorkRoot $Work -Rocm $Rocm -JsonInclude $Json -Jobs 8 `
  -KvmemMirror 'D:\mirrors\kvmem' `
  -RadianceArchive 'D:\mirrors\radiance-ddcb9c69-base-patched'
```

- `KvmemMirror` 必须含固定 KVMem Git commit；脚本用 `git clone --no-local` 重新克隆，不采用其工作区改动，并记录 `git rev-parse HEAD`、`git status` 和 clean 状态。
- `RadianceArchive` 必须是无 `.git` 的固定源码快照，含 `.radiance-source-manifest.json`，且完整匹配 1860 文件清单和五个基础补丁；脚本复制后重新校验，不是复用旧 build。精确文件清单同时拒绝额外 build、DLL、EXE、缓存和 Ornith 文件。
- 两种模式都会从空目录编译。离线模式在核验时以反向 `git apply --check` 和全部文件哈希替代 Git working-tree diff，并明确记录 `git_metadata=false`。
- **验证范围：离线固定源路径与在线默认路径必须分别验收。** 本轮本机只验证离线路径；在线 GitHub 拉取受 TLS／代理影响，尚未验证。README 的默认方式仍为在线固定提交获取，需由网络正常的环境另行完整复现后才能标记为已验证。

## 5. group128＋group256 完整回归与数值专项

```powershell
python scripts/Run-Regression.py --build "$Work\build" --rocm $Rocm --out "$Work\results\regression"
```

必须同时出现：

```text
IQ8R_GROUP256_NUMERICAL_PASS
IQR_GPU_QUALIFICATION_PASS
```

失败时先查看日志原文，不用旧日志替代。

## 6. 真实模型、BF16／IQ8R A/B 与 KVMem 长上下文

```powershell
python scripts/Run-MiniCPMValidation.py `
  --build "$Work\build" --rocm $Rocm `
  --iq8r-model $Iq8r --bf16-model $Bf16 `
  --out "$Work\results\model-ab"
```

脚本依次启动一侧模型，保持相同服务参数、提示词和采样设置，完成：

- 确定性短回答与连续生成；
- 相同功能／算术探针；
- 4300–5000 token 首尾标记召回（每侧实际 `prompt_tokens` 写入摘要）；
- KVMem spill／restore 日志检查；
- 直接后续请求的历史前缀恢复检查；后续消息必须回放首轮响应中的原始 assistant `content`，不能用同义改写或只保留标记的简化文本；
- 两侧响应、usage、timings、服务日志和模型／二进制哈希留档。

算术结果只记录，不把“两种精度都答错”自动判成补丁失败，也不把它当作量化无损证明。

## 7. 核验源码、补丁、模型和二进制

```powershell
python scripts/Verify-Hashes.py `
  --source "$Work\src\radiance-native" --kvmem "$Work\src\kvmem" --build "$Work\build" `
  --iq8r-model $Iq8r --bf16-model $Bf16 `
  --out "$Work\results\hash-verification.json"
```

该命令同时要求 lab 仓库自身没有未提交改动，并记录实际 Git commit。历史 DLL／EXE 哈希用于身份比对；如果本机结果不同，必须查清编译配置、源码和路径原因，不能直接忽略。

## 8. 发布门槛

只有全新路径中的上述步骤全部通过，才可以：

1. 把新证据和修正后的文档提交到最终 commit；
2. 确认该 commit 中的源码、补丁、脚本和结果清单一致；
3. 创建并推送 `v0.1-rdna3-iq8r-baseline`；
4. 编写 release notes，之后不移动或改写 tag。

Ornith、16-split 新实验及其他模型／显卡均从该固定提交另开分支，不回写 baseline。

## 详细历史报告

- [Group256 验证](docs/minicpm5-iq8r-group256-rx7800xt-20261227.md)
- [16-split 独立验收](docs/minicpm5-attention-splitkv16-rx7800xt-20261227.md)
- [原复现指南](docs/minicpm5-iq8r-rdna3-reproduction-20261227.md)

历史报告中的本机路径和旧脚本只作证据，不是本仓库的干净复现入口。
