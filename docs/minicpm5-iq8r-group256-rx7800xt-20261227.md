# 验证记录

> 本文记录 Group256 阶段的最终验证。其中“长上下文性能尚未优化”等表述是该阶段的历史结论；后续共享 BF16 attention 的 16-split 优化与最终 A/B 见 [16-split 最终验收报告](minicpm5-attention-splitkv16-rx7800xt-20261227.md)，两阶段数据不要混写。

日期：2026-12-27  
硬件：AMD Radeon RX 7800 XT，gfx1101，16 GiB VRAM  
模型：MiniCPM5-2B IQ8R，RAD 文件 3,267,162,112 字节  
方式：AI 辅助修改与测试，独立源码、构建和运行目录

本记录区分旧实验插件 `961C…C198` 与最终插件 `630C…164B`。最终结论使用第四轮完整回归和 `evidence/final-630c/` 中的真实模型证据；旧响应只作历史对照。

## 1. 具体环境与源码基线

### 操作系统与显卡

```text
Windows 11
OS version 10.0.26200.8457
AMD Radeon RX 7800 XT
AMD DriverVersion 32.0.32031.5009
Architecture gfx1101
VRAM 16 GiB
```

### 构建 SDK

```text
Path: <LOCALAI>\sdk\rocm-10.1.0-gfx110x
HIP: 7.16.26385-7da43026e4
AMD clang: 24.0.0git
clang commit: d6f6cb691863e9258034ab48c1dfce21689d5606
```

### 运行脚本指定的 SDK

```text
Path: <LOCALAI>\sdk\rocm-10.0.0-gfx110x
hipcc reports HIP: 7.15.26333-6b0e43f341
AMD clang: 23.0.0git
clang commit: 8f497e0992fb7513f7f78a6f6b6f1056c375e961
```

最终真实服务日志另外报告：

```text
runtime HIP 7.16.26385 | backend device
```

因此这里分别记录“构建 SDK”“运行脚本指定的 SDK／hipcc”和“服务实际加载的运行时”，不把三个观察值合并成一个未经区分的版本号。

### 基线源码 manifest

基线快照没有 `.git` 元数据，不能虚构上游 commit。交付中改为提供：

```text
evidence/baseline/baseline-radiance-source-manifest.csv
evidence/baseline/baseline-radiance-source-manifest.sha256.txt
Files: 1860
ROOT_MANIFEST_SHA256=189E7747027EFA3F7534D93A48BDA3534E4EB3F68E281CB4468EA7916BAF7F37
```

聚合算法：逐文件按相对 POSIX 路径排序，对 UTF-8 的 `relative_path + NUL + file_sha256 + LF` 连续计算 SHA256。生成脚本为 `scripts/Hash-SourceManifest.py`。

## 2. 完整回归留档

每轮均保存源码快照、diff、完整日志、源码哈希、EXE/DLL 时间戳和 SHA256，位于 `<LAB>\state\regressions`。

| 轮次 | 内容 | 结果 |
|---|---|---|
| `round-001-unrotated-head-full-pass` | 未旋转 signed-int8 输出头修复后的完整回归 | `IQR_GPU_QUALIFICATION_PASS` |
| `round-002-real-vocab-full-pass` | 新增真实词表 `N=130560` 数值与边界测试 | `IQR_GPU_QUALIFICATION_PASS` |
| `round-003-review-clean-full-pass` | diff 审查后的注释与测试缩进整理 | `IQR_GPU_QUALIFICATION_PASS` |
| `round-004-final-binary-full-pass` | 最终交付 DLL 的完整回归与部署哈希链 | `IQR_GPU_QUALIFICATION_PASS` |

第 1、2 轮最初的 diff 由旧版 PowerShell 管道写出，非 ASCII 注释发生显示编码损坏；源码未受影响。两轮均已补充原始字节写出的 `libr3diqr-vs-baseline-utf8.patch`。第 3 轮起证据脚本直接复制 Git 的原始输出字节。

最终真实输出头用例及第四轮末尾：

```text
max_abs=1.5258789e-05 PASS signed unrotated logits M1 N130560 K2048 padded pitches, exact layout round-trip, guards
IQR_GPU_QUALIFICATION_PASS
```

第四轮完整证据在：

```text
evidence/round-004-final-binary-full-pass/
```

最终补丁在基线源码根目录通过：

```text
GIT_APPLY_CHECK_EXIT=0
```

补丁文件本身的 SHA256：

```text
BCD3BCB52AB17C577B08162D78B828C6E73845EC6A52FE11E6B19C37BD94AE2A
```

## 3. 最终 DLL 的真实算子选择

`final-630c/iq8r-group256-20261227-013204.log` 开头记录：

```text
Plugin SHA256: 630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B
```

同一日志中的真实模型图为：

```text
logits_gemm  n_vocab=130560 n_embd=2048 dtype=bf16
    M <=    1  ->  r3di_signed_logits      (libr3diqr, prio 70)
```

因此本次没有凭“未崩溃”推断内核选择；日志直接确认最终 DLL 使用新增输出头。

## 4. 最终 DLL 的真实模型与性能

服务日志：`final-630c/iq8r-group256-20261227-013236.log`。模型加载后报告权重占用约 2.61 GiB VRAM，并出现 `model minicpm5-iq8r: ready`。

| 测试 | 输入/输出 | 实测结果 |
|---|---:|---|
| 确定性短回答 | 23 / 36 token | 正确返回 `OK`；decode 25.54 token/s；总耗时 1.49 秒 |
| 连续生成 | 21 / 128 token | 服务稳定；decode 16.50 token/s；因上限停止 |
| 长上下文 | 4573 / 96 token | prefill 336.12 token/s；decode 1.94 token/s；总耗时 62.54 秒 |

短回答和连续生成测试的推理内容占用了一部分 token；连续 128-token 测试只证明持续生成稳定，不作为文本质量评分。原始响应与汇总为：

```text
final-630c-short-response.json
final-630c-continuous-128-response.json
final-630c-kvmem-long-response.json
final-630c-end-to-end-summary.json
final-630c-end-to-end.log
```

汇总中的 `all_passed` 为 `true`。

### 长上下文恢复

最终服务日志记录：

```text
KVMEM_RESELECT session=3 frontier=4096 visible=1024 spill=1 restore=5 mode=page-softmax
KVMEM_SELECTION_SUMMARY session=3 rounds=16 spill=29 restore=5
```

响应的推理内容同时读回：

```text
ARCHIVE_MARKER_START = ZEPHYR-731904
ARCHIVE_MARKER_END = COPPER-285163
```

两个标记分别位于 4573-token 输入的开头与结尾。最终正文因 `max_tokens=96` 在 `ARCHIVE_MARKER_START =` 处截断，所以证据表述是“标记在推理内容中成功恢复”，不是“最终格式化答案完整”。

## 5. BAT 与网页实测

实际通过 `01-启动IQ8R服务.bat` 和 `02-启动网页UI.bat` 启动服务，并在应用内浏览器操作 `http://127.0.0.1:18481/`：

- 服务状态为“模型已就绪”；
- 三次 `POST /api/chat` 均为 HTTP 200、`text/event-stream`；
- 关闭思考后，网页正文返回 `OK`，显示 22.79 token/s；
- 思考内容可以折叠和展开；
- 新建对话可清空消息；
- 停止生成后显示“已停止”，发送按钮恢复；
- 未出现 HTTP 404。第三次流式请求为 `completed=false`，是主动停止导致的预期结果。

详细记录见 `final-630c/final-630c-browser-validation.md`。网页测试是功能冒烟，不替代数值或模型质量评测。

## 6. LocalAI-Lab 迁移与实时监控实测

实验环境曾迁移到独立 `<LAB>`，旧目录保留作备份。新位置重新创建了 `monitor-env`，安装 `psutil 7.2.2`；启动与测试脚本按自身位置定位根目录，不再依赖旧实验目录。

通过新位置的两个 BAT 实际启动后，在 Edge/Chromium 真实浏览器验证 `http://127.0.0.1:18481/monitor/`：

- 页面初始化提示正确隐藏，服务显示已连接，模型为 `minicpm5-iq8r`；
- 单卡绑定到 AMD Radeon RX 7800 XT，显示真实 GPU 负载、整卡显存、温度和功耗；
- CPU、31.9 GiB 系统内存、磁盘读写、KVMem RAM 历史缓存均显示真实采样；
- 一次 21/128-token 请求成功，decode `17.127 token/s`、prefill `157.622 token/s`、TTFT `140.05 ms`；页面显示 `17.1 tok/s` 和 `149 / 8192` 上下文；
- 主题、语言、布局密度、运行详情、请求详情和“关于”页面均通过交互检查；
- `pageErrors=[]`，没有意外 HTTP 失败。Radiance 的 `/slots` 仍返回 404，属于该前端支持的回退路径，浏览器会记录相应资源提示。

证据位于 `evidence/monitor-migration/`：`browser-validation.json`、`monitor-rx7800xt.png` 和 `migration-monitor-request.json`。本次性能只是该请求的现场采样，不替代第 4 节最终 DLL 测试。

## 7. BF16 与 IQ8R 同条件质量对照

为定位早期算术错误和长上下文降速，追加了 MiniCPM5-2B BF16 与现有 IQ8R 的配对实验。BF16 使用独立 RAD1 容器，不修改原 IQ8R 模型：

```text
模型元数据：openbmb/MiniCPM5-2B，LlamaForCausalLM，bfloat16
文件：minicpm5-2b-bf16.rad
大小：5,501,632,512 字节
SHA256：F3C69DDA8A22FD5D2007711800AF8D8C23CBC753B419BAA0832058A5184413A1
控制台检查：quantization 字段为空，分词器与聊天模板完整，can_start=true
```

两次运行使用同一 RX 7800 XT、同一服务 EXE 和最终插件目录。除模型文件与模型别名外，固定条件均为：上下文 8192、GPU KV 预算 512、生成预留 512、RAM 历史缓存 2048 MiB、Prefill 256、BF16 KV、状态缓存 f32、权重全部放入 VRAM、单并发、关闭投机解码、`temperature=0`、`top_p=1`、`seed=12345`。主要测试关闭思考，后续探针只改变思考开关。

### 7.1 相同题目与原始判定

| 测试 | IQ8R | BF16 | 判定 |
|---|---|---|---|
| 关闭思考，`137 × 268` | `36656` | `36656` | 两者均错，正确答案为 `36716`，且错误输出完全相同 |
| 关闭思考，`238 × 197` | `46726` | `46726` | 两者均错，正确答案为 `46886`，且错误输出完全相同 |
| 中文精确指令 | `本地模型正常` | `本地模型正常` | 两者均通过 |
| JSON 格式与字段值 | `{"name": "小明", "age": 18, "ok": true}` | 相同 | 两者均通过 |
| 短逻辑：甲比乙高、乙比丙高，谁最矮 | `丙` | `丙` | 两者均通过 |
| 约 100 字中文短文 | 连贯 | 连贯 | 人工审查，两者文本不同，未自动评优劣 |
| 4575-token 首尾标记召回 | 两个标记均准确返回 | 两个标记均准确返回 | 两者均通过 |

两道乘法继续做了只开启思考的探针，其他采样条件不变：

| 题目 | IQ8R 最终答案／总耗时 | BF16 最终答案／总耗时 |
|---|---|---|
| `137 × 268` | `36716`，15.924 秒 | `36716`，30.324 秒 |
| `238 × 197` | `46886`，9.897 秒 | `46886`，19.817 秒 |

因此，**本次两道算术错误不归因于 Group256 补丁或 IQ8R 量化损失**。BF16 重现了完全相同的错误；开启思考后两种精度又都给出正确答案，当前直接可区分的因素是“关闭思考并强制直接报答案”的作答方式，而不是 Group256 GEMM 路径。

早期未受控算术冒烟曾把 `137 × 268` 错答为 `4856`；那是另一次历史请求，不与本轮固定输入下的 `36656` 混合统计。其他功能测试均通过也不等于完整模型精度评测通过。

### 7.2 同条件 decode 性能

| 测试 | IQ8R token/s | BF16 token/s | IQ8R／BF16 |
|---|---:|---:|---:|
| 第一道直接乘法 | 39.670 | 10.860 | 3.653× |
| 第二道直接乘法 | 39.709 | 10.713 | 3.707× |
| 中文精确指令 | 36.170 | 10.167 | 3.558× |
| JSON | 24.309 | 9.278 | 2.620× |
| 短逻辑 | 37.150 | 10.266 | 3.619× |
| 中文连续短文 | 19.355 | 8.257 | 2.344× |
| 4575-token 首尾标记 | 3.803 | 3.028 | 1.256× |

本轮所有 decode 测量中，IQ8R 均快于 BF16。短文本和连续生成差距明显，4575-token 长上下文中 IQ8R 也更快，因此 BF16 对照不支持“Group256 补丁或 IQ8R 量化导致主要长上下文降速”的猜想。

长上下文剩余瓶颈位于两种精度共享的 **BF16 attention 路径**，具体是 `libr3d` 的 `attn_paged_bf16_decode`／collect，而不是 Group256 GEMM。此前现场计时中 collect 曾从 59.77 ms 增至 530.92 ms，而 ranks 保持约 1.5～1.8 ms；本次 BF16 模型在同设置下同样出现长上下文低速，进一步支持这一责任层划分。该结论是瓶颈定位，不表示 attention 优化已经完成。

### 7.3 证据与结论边界

完整报告、结构化对比、逐项请求、原始响应、`usage`、`timings`、服务日志、配置快照和二进制哈希位于：

```text
evidence/quality-comparison/
evidence/context-speed/
```

对外引用时必须同时保留这些限定：只实测了 **RX 7800 XT／gfx1101／Windows／MiniCPM5-2B**，只覆盖本文列出的输入长度和配置，不能直接推广到所有 RDNA3、所有 IQ8R 模型或所有上下文长度。4575-token 下 IQ8R 只快约 **25%（3.803 对 3.028 token/s，约 25.6%）**；共享的 BF16 attention decode／collect 占了大头，剩余主要瓶颈不是 Group256。这是 **AI-assisted 补丁的实卡验证结果**，速度对比使用同一模型、同一环境和配对配置；样本还不多，但性能与责任层判断的方向可信，不能当成全面精度评测或通用性能榜单。

当前证据支持：专项数值回归通过、最终 DLL 的真实模型链路打通、KVMem spill/restore 与首尾信息恢复通过、上述配对功能测试通过，以及算术错误和剩余长上下文瓶颈的责任层划分。

当前证据不支持：所有回答正确、所有模型或 RDNA3 显卡通用、完整模型精度评测通过、所有形状和更长上下文均无问题、长上下文性能已优化。未运行官方支持环境下的 IQ8R 参考结果；中文短文质量也未自动量化评分。实验结束后已恢复 IQ8R 优化配置并确认 `ready`，未改变补丁、EXE 或 DLL。

## 8. 最终二进制哈希链

第四轮完整回归与真实模型服务使用同一个最终插件哈希：

```text
r3di_iqr_gpu_test.exe
SHA256 B465B0EE9169F8299A2F452A0B5B0E17B6E4EC7040B663D7ABDD18F887ED69D4

work/build/radiance_home/kernels/libr3diqr.dll
SHA256 630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B

runtime-group256/radiance_home/kernels/libr3diqr.dll
SHA256 630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B
```

旧实验插件已备份到本机 `state/end-to-end/pre-final-runtime-libr3diqr-961C5233.dll`：

```text
SHA256 961C5233A40381EE0B81BA700485C1FF0751F810E2399A37D138D215DB18C198
```

旧插件不再作为最终端到端结论的依据。

主线插件保持原哈希：

```text
runtime/radiance_home/kernels/libr3diqr.dll
SHA256 AF6DE7A48E01E1F7CEF6C112E7B90F1F1EF38DD6A6591880120AF7EC8908A581
```

历史验证结束后停止了当时启动的网页服务和模型服务。最新完整控制台验证的状态如下节所述。

## 9. 完整 Radiance 启动控制台实测

完整控制台已复制到独立目录 `<LAB>\console`，后端运行目录为 `<LAB>\radiance-console`。它不读取旧轻量网页的配置 API，而是使用同一套经过检查的 Radiance launch plan；实验资源目录明确指向 `radiance-console/radiance_home`。

浏览器与 API 联合验证结果：

- `/api/launcher/save` 配置保存成功，`/api/launcher/inspect-model` 返回 `can_start=true`；
- 启动计划包含 Group256 插件目录、ROCm SDK、`--host-headroom-mib 8192`、`--deterministic`、BF16 KV、8192 上下文、1024 GPU KV、512 生成预留及 512 replay；
- 通过控制台启动后状态为 `ready`，随后停止并重新启动，再次回到 `ready`；
- Edge/Chromium 中“启动配置、聊天、监控、后台日志、关于”以及七个配置标签均存在，未出现 JavaScript page error；
- 页面实际显示 RX 7800 XT、8192 上下文、1024 GPU KV、512 生成预留、2048 MiB RAM 历史缓存、1024 MiB 显存预留、BF16 KV 和单并发；
- 真实 API 请求关闭思考后返回 `1+1等于2。`，输入 24 token、输出 7 token；本次 decode 为 `39.97 token/s`、prefill 为 `346.81 token/s`；
- 另一次保留思考、限制 48 输出 token 的请求 decode 为 `30.05 token/s`。这些都是短请求现场采样，不能替代长回答、长上下文或质量测试；
- Radiance 的 `/slots` 仍返回 404，属于该前端支持的回退路径；配置、监控和聊天功能不依赖该可选接口。

最终复制到完整控制台运行目录的插件哈希没有变化：

```text
radiance-console/radiance_home/kernels/libr3diqr.dll
SHA256 630C1714B77FEC4DFC0EB66F78BB85276B2C33B86B10E539D7576F753213164B

radiance-console/bin/radiance-kvmem-server.exe
SHA256 71DB1994D42E9FFB7B7FB128B4298B237985D25531E6A73B1A552711B0C53CC9
```

证据位于 `evidence/full-console/`：`console-check-result.json`、`console-status-result.json`、`test-request.json`、`test-response.json`、`full-console-browser.json`、三张页面截图和 `service.log`。最终 CRLF 版 `02-启动网页UI.bat` 已实际启动，配置检查及模型启动通过；复核时模型状态为 `ready`。验证结束后保留完整控制台和模型处于 `ready`，方便用户直接操作；18199 的 Qwen 控制台未停止。
