# MiniCPM5-2B IQ8R：Group256 与 16-split attention 复现指南

日期：2026-12-27  
状态：**实验性、AI-assisted、单机实卡验证；可能不持续维护。**

本指南对应两份独立补丁：

1. `patches/minicpm5-iq8r-group256-rdna3.patch`：聚焦于 `libr3diqr` 的 Group256 实验补丁，使本次 MiniCPM5-2B IQ8R 权重路径完成数值回归和真实模型验证。
2. `patches/minicpm5-attention-splitkv16-rdna3.patch`：聚焦于 `libr3d` 的 BF16 paged-attention decode 优化，将已验证路径的 split 上限从 8 提至 16，并修正参数化 scratch 计算。

这不是官方 KVMem/Radiance 发布，也不是对所有 RDNA3、IQ8R 模型或上下文长度的兼容声明。公开材料不含模型权重、DLL、EXE 或原始本机日志。

## 1. 已验证范围

- Windows 11，OS `10.0.26200`；Group256 报告记录为 `10.0.26200.8457`。
- AMD Radeon RX 7800 XT，gfx1101，16 GiB VRAM；驱动 `32.0.32031.5009`。
- MiniCPM5-2B IQ8R，RAD 文件 3,267,162,112 字节。
- Group256 构建 SDK：ROCm/HIP SDK 10.1.0，HIP `7.16.26385-7da43026e4`，AMD clang 24。
- 16-split 最终 A/B 记录：ROCm/HIP SDK 10.0.0，HIP `7.15.26333-6b0e43f341`。
- Group256 真实服务日志另报告运行时 HIP `7.16.26385`。构建 SDK、脚本指定 SDK 与实际运行时不能混写为一个版本。

详细环境和每项限定见：

- [Group256 验证报告](minicpm5-iq8r-group256-rx7800xt-20261227.md)
- [16-split 最终验收报告](minicpm5-attention-splitkv16-rx7800xt-20261227.md)

## 2. 源码身份与补丁哈希

Group256 基线快照没有 `.git` 元数据，因此不能虚构上游 commit。其 1860 个文件的基线清单聚合 SHA256 为：

```text
189E7747027EFA3F7534D93A48BDA3534E4EB3F68E281CB4468EA7916BAF7F37
```

16-split 报告记录的 Radiance 基线 revision 为：

```text
ddcb9c69bb6c9ff270f8436bd4c059fba88ac6b7
```

最终补丁：

| 补丁 | 改动 | SHA256 |
|---|---|---|
| `minicpm5-iq8r-group256-rdna3.patch` | 13 个 `libr3diqr` 文件；455 行新增、145 行删除 | `BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A` |
| `minicpm5-attention-splitkv16-rdna3.patch` | 3 个 `libr3d` 文件；12 行新增、15 行删除 | `BB8C114E9832A90ABFB803899A4AB5072122EB21AD2D40000F4949786A93DB7B` |

本次组合验证按 **Group256 → 16-split** 顺序整理。两者修改的文件不相交，但这不构成“在其他基线上可以任意顺序套用”的验证结论。先按 [RX 7800 XT Radiance v2 复现指南](radiance-v2-rx7800xt-reproduction-20261225.md) 准备相应源码及已有 RDNA3 补丁，再应用本文补丁；基线不同可能产生上下文冲突。

## 3. 准备工作目录

完整路径使用英文，避免中文、空格和权限受限目录。以下 PowerShell 变量只是示例：

```powershell
$Repo      = 'D:\src\kvmem-radiance-rx7800xt-console' # 本仓库
$RadSrc    = 'D:\LocalAI-Lab\work\src\radiance-v2-rdna3'
$Build     = 'D:\LocalAI-Lab\work\build'
$Model     = 'D:\LocalAI-Lab\models\minicpm5-2b-iq8r.rad'
$Rocm      = 'D:\LocalAI\sdk\rocm-10.1.0-gfx110x'
$RuntimeBin = 'D:\LocalAI-Lab\runtime\bin' # 匹配运行包的 DLL 目录
$Result    = 'D:\LocalAI-Lab\results\minicpm5-final'
$Rc        = 'C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\rc.exe'
New-Item -ItemType Directory -Force $Build, $Result | Out-Null
```

需要 CMake、Ninja、Windows SDK 资源编译器、匹配的 ROCm/HIP SDK 和模型文件。模型权重遵循其自身许可证，不要随本仓库再分发。

先核验公开补丁：

```powershell
Get-FileHash "$Repo\patches\minicpm5-iq8r-group256-rdna3.patch" -Algorithm SHA256
Get-FileHash "$Repo\patches\minicpm5-attention-splitkv16-rdna3.patch" -Algorithm SHA256
```

在 Radiance 源码根目录应用，不要使用 `--force` 绕过冲突：

```powershell
Set-Location $RadSrc
git apply --check "$Repo\patches\minicpm5-iq8r-group256-rdna3.patch"
git apply "$Repo\patches\minicpm5-iq8r-group256-rdna3.patch"
git apply --check "$Repo\patches\minicpm5-attention-splitkv16-rdna3.patch"
git apply "$Repo\patches\minicpm5-attention-splitkv16-rdna3.patch"
```

若要分别验证两项补丁，应使用两个独立工作树：先单独验收 Group256，再在另一份包含 Group256 的树上加入 16-split。保留每轮源码快照、diff、测试日志和 EXE/DLL 哈希。

## 4. 配置与编译

以下 CMake 参数来自本次实卡构建，路径已参数化。根据本机 Windows SDK 版本调整 `$Rc`：

```powershell
$CMake = (Get-Command cmake).Source
$Ninja = (Get-Command ninja).Source
$Clang   = "$Rocm\lib\llvm\bin\clang.exe"
$ClangXX = "$Rocm\lib\llvm\bin\clang++.exe"
$HipFlags = "--rocm-path=$Rocm --rocm-device-lib-path=$Rocm/lib/llvm/amdgcn/bitcode"
$env:PATH = "$(Split-Path -Parent $Ninja);$Rocm\bin;$env:PATH"
$env:ROCM_PATH = $Rocm
$env:HIP_PATH = $Rocm

& $CMake -S $RadSrc -B $Build -G Ninja `
  "-DCMAKE_MAKE_PROGRAM=$Ninja" `
  '-DCMAKE_BUILD_TYPE=Release' `
  "-DCMAKE_C_COMPILER=$Clang" `
  "-DCMAKE_CXX_COMPILER=$ClangXX" `
  "-DCMAKE_HIP_COMPILER=$ClangXX" `
  "-DCMAKE_RC_COMPILER=$Rc" `
  '-DCMAKE_HIP_ARCHITECTURES=gfx1101' `
  '-DCMAKE_HIP_PLATFORM=amd' `
  "-DCMAKE_HIP_COMPILER_ROCM_ROOT=$Rocm" `
  "-DCMAKE_HIP_FLAGS=$HipFlags" `
  '-DRAD_GPU_TARGETS=gfx1101' `
  "-DRAD_HIPCC=$Rocm/bin/hipcc.exe" `
  "-DRAD_HIP_RUNTIME=$Rocm/lib/amdhip64.lib" `
  '-DRAD_WITH_HIP=ON' `
  '-DRAD_WITH_FFMPEG=OFF' `
  '-DRAD_BUILD_TESTS=ON' `
  '-DR3D_QUALIFY_QWEN_IQR=ON' `
  '-DRAD_KVMEM_SOURCE_DIR=' `
  "-DCMAKE_INSTALL_PREFIX=$Build\install" `
  "-DRAD_DEFAULT_HOME=$Build/install/share/radiance"
if ($LASTEXITCODE -ne 0) { throw "CMake configure failed: $LASTEXITCODE" }

& $CMake --build $Build --target r3di_iqr_gpu_test libr3diqr rad-kbench libr3d --parallel 8
if ($LASTEXITCODE -ne 0) { throw "Build failed: $LASTEXITCODE" }
```

这组参数只表示本次 gfx1101 实验配置，不代表其他 GPU 架构可以直接沿用。

## 5. 内核回归

### 5.1 Group256 与原有 Group128 路径

测试程序动态加载插件。先让构建目录、匹配运行包和 ROCm 的 DLL 可被找到：

```powershell
$env:PATH = "$Build\bin;$RuntimeBin;$Rocm\bin;$env:PATH"
$IqrDll = "$Build\radiance_home\kernels\libr3diqr.dll"
$IqrTest = "$Build\bin\r3di_iqr_gpu_test.exe"

& $IqrTest $IqrDll '--iq8r'
if ($LASTEXITCODE -ne 0) { throw "IQ8R regression failed: $LASTEXITCODE" }
& $IqrTest $IqrDll
if ($LASTEXITCODE -ne 0) { throw "Full IQR regression failed: $LASTEXITCODE" }
```

若使用原实验的 `Build-IQ8R.ps1` 封装脚本，等价调用形式是 `-Action Test -Target r3di_iqr_gpu_test -TestArg '--iq8r'`；`'--iq8r'` 的引号应保留。公开仓库不包含这份带本机目录约定的原始脚本，以上直接命令才是本指南的复现入口。

期望关键标记：

```text
IQ8R_GROUP256_NUMERICAL_PASS
IQR_GPU_QUALIFICATION_PASS
```

本次最终 Group256 DLL 的 SHA256 为 `630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B`。该哈希用于对应本地证据，不是其他机器重新编译后必须逐字节一致的目标。

### 5.2 16-split attention

最终验收使用以下 `rad-kbench` 形状和选项：

```powershell
$env:PATH = "$Build\bin;$RuntimeBin;$Rocm\bin;$env:PATH"
$KBench = "$Build\bin\rad-kbench.exe"
& $KBench `
  -m $Model `
  --home "$Build\radiance_home" `
  --op attn_paged `
  --max-tok 1 `
  --max-ctx 8192 `
  --max-cases 1 `
  --bench `
  --report "$Result\REPORT.md" `
  --verbose *> "$Result\kbench.log"
if ($LASTEXITCODE -ne 0) { throw "rad-kbench failed: $LASTEXITCODE" }
```

本次最终结果：

```text
12 checked, 12 passed, 0 failed, 0 skipped, 246 capped
worst rel_l2 = 2.536e-05
12 case(s) ran inside guarded allocations
0 wrote outside one
```

微基准使用合成权重、单层、少数测试点、小样本和 ungated timing；8192 使用轮换冷缓存。不能把单层时间简单乘以层数当作完整模型速度，也不要把小数点后几位视为稳定差异。

## 6. 真实模型 A/B

先按控制台复现指南准备 MiniCPM5-2B IQ8R 服务。两侧均保留同一个最终 Group256 `libr3diqr.dll`，只替换独立 `radiance_home\kernels\libr3d.dll`：

- baseline：原始 8-split `libr3d.dll`；本次 SHA256 `BBB00C99BC9E3F2FC8EB10FCED36CDB40BEF3433CB469269E975706F2ECBDEDC`。
- candidate：最终 16-split `libr3d.dll`；本次 SHA256 `24E843402FC026054DBB55C30F83A3BD5CC91661ABF75446D97D555FB2FC58FA`。

不要把实验 DLL 覆盖到日常主线目录。每次只运行一个模型服务，并确认没有另一个服务争用显卡。

固定配置：

```text
Context 8192
GPU KV Budget 512
Generation Reserve 512
Host RAM 2048 MiB
Prefill 256
KV bf16
State Cache f32
Concurrency 1
Retained Sessions 1
Cache Min Tokens 0
Weight Placement all_vram
CPU Threads 2
RADIANCE_HIP_SMALL_D2H=1
KVMEM_CAPTURE_EARLY_SEAL=1
temperature=0
top_p=1
seed=12345
enable_thinking=false
```

API 请求模板：

```powershell
$Body = @{
  model = 'minicpm5-iq8r'
  messages = @(@{ role = 'user'; content = 'Write a detailed description of a quiet morning beside a lake.' })
  temperature = 0
  top_p = 1
  seed = 12345
  max_tokens = 32
  chat_template_kwargs = @{ enable_thinking = $false }
  stream = $false
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Uri 'http://127.0.0.1:18381/v1/chat/completions' `
  -Method Post -ContentType 'application/json' -Body $Body
```

五个已测用例：

| 用例 | 输入 | 最大输出 |
|---|---|---:|
| `short-32` | 上述湖边清晨提示 | 32 |
| `continuous-256` | 同一提示 | 256 |
| `context-512` | 固定英文段落重复 34 次后接同一提示 | 32 |
| `context-2048` | 固定英文段落重复 134 次后接同一提示 | 32 |
| `long-marker-4575` | 开头 `ZEPHYR-731904`、约 300 段填充、结尾 `COPPER-285163`，要求只回答两个精确值 | 96 |

固定英文段落为：

```text
The quick brown fox jumps over the lazy dog near the quiet river bank. 
```

最终同环境小样本 A/B：

| 用例 | 原始 8-split | 最终 16-split |
|---|---:|---:|
| `short-32` | 34.4206 token/s | 63.2143 token/s |
| `continuous-256` | 11.7309 token/s | 58.4617 token/s |
| `context-512` | 3.4966 token/s | 30.5627 token/s |
| `context-2048` | 3.6011 token/s | 32.7016 token/s |
| `long-marker-4575` | 3.7386 token/s | 38.3677 token/s |

两侧均召回 `ZEPHYR-731904` 和 `COPPER-285163`。`continuous-256` 与 `context-512` 文本因浮点求值顺序发生分化，人工阅读均连贯、无乱码；其余三个用例文本相同。不能据此宣称普遍质量等价。

服务 trace 应确认真正使用 16 splits，而不是只看进程未崩溃：

```text
[r3d] attn: 16 slices ...
[r3d] plan: decode ... splits=16 ...
```

## 7. KVMem 历史前缀恢复

16-split 验收另外执行直接多轮后续请求，中间不插入无关对话：

1. 首轮发送上述长标记输入，保存助手回答。
2. 第二轮发送相同首轮用户消息、保存的助手消息，再追加“只重复两个精确标记”的用户消息。
3. 检查后续响应的 `cached_tokens`、服务日志中的 `KVMEM_PREFIX_RESTORE` 和 `KVMEM_PREFIX_RESUME ... exact_prefix=1`，并再次核对两个标记。

本次记录：

```text
frontier=4605
prompt_tokens=4644
cached_tokens=4605
prompt_n=39
TTFT 8473.9576 ms -> 1242.4443 ms
```

这只证明本次源快照仍保留时的精确前缀复用，不是通用吞吐 benchmark。`CacheMinTokens=0`、`RetainedSessions=1` 下，中间无关请求可能替换唯一保留组中的源快照；源被淘汰后不能宣称仍可恢复。

## 8. 思考开关核查（现有控制台功能）

思考开关不是这两份补丁新增的功能。发布前仅核实了完整控制台已有的“思考：开／关”和每轮 `chat_template_kwargs.enable_thinking` 接线。

同一道 `37×46` 的顺序实测：

| 设置 | 思考 token | completion token | decode | 答案 |
|---|---:|---:|---:|---|
| 关闭 | 0 | 85 | 54.3991 token/s | 1702 |
| 开启 | 155 | 166 | 56.2800 token/s | 1702 |

开启时返回了独立思考内容。该结果只证明当前控制台/API 的开关行为，不是速度对照实验，也不属于 Group256 或 16-split 的补丁效果。

## 9. 质量与结论边界

- BF16 与 IQ8R 在相同两道直接乘法题上给出完全相同的错误答案；开启思考后两者又都答对。因此这两次错误不归因于 Group256 补丁或 IQ8R 量化损失。其他已记录的中文指令、JSON、短逻辑和标记召回通过，但不等于完整精度评测通过。
- 早期 4575-token BF16／IQ8R 对照为 3.028 对 3.803 token/s，IQ8R 快约 25.6%。那是 **splitKV 优化前**、用于定位共享 BF16 attention 瓶颈的配对实验，不能与最终 16-split A/B 混写。
- 16-split 的显著长上下文提升来自同一最终模型和配置下只更换 `libr3d.dll` 的小样本 A/B；样本和输入形状有限，不能外推为持续性能或所有上下文的表现。
- 32 splits 曾验证正确，但没有长上下文收益且略有回退，未纳入最终补丁。
- 这些材料为 AI-assisted；提交上游前应由贡献者逐行理解、审查并负责，保留原许可证、版权声明和来源关系。
