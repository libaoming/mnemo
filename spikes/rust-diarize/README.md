# spike: Rust 侧说话人分离（U2 收尾）

关掉 U2 最后一个尾巴：**Rust 能不能真的编译链接 sherpa-onnx 并跑通分离**。
在此之前只确认了「官方 example 和 crate 存在」——那不算验证。

## 结论

**能，且与 Python 版行为完全一致。** 但踩到两个只有真编译才会暴露的问题，都记在下面。

| | Rust (sherpa-rs 0.6.8) | Python (sherpa-onnx 1.13.4) |
|---|---|---|
| 输出 RTTM | **逐字节相同** | 基准 |
| DER (collar=0.25) | 0.00% | 0.00% |
| 说话人 / 段数 | 2 / 6 | 2 / 6 |
| 分离耗时（46.29s 音频） | 11.80s（3.9x 实时） | 5.47s（8.5x 实时） |
| 首次编译 | 38.29s（含下载预编译库，无需 cmake） | — |
| onnxruntime 版本 | **1.17.1** | 1.27.0 |

`diff rust.rttm sherpa.rttm` → 无差异。绑定没有引入任何行为偏差，
所以前面在 Python 上测出的全部质量结论（DER、说话人数、段边界）**可以直接迁移到 Rust 侧**。

## 踩到的两个坑

### 1. 编译过了，一跑就 dyld 崩

```
dyld: Library not loaded: @rpath/libonnxruntime.1.17.1.dylib
Reason: no LC_RPATH's found
```

`download-binaries` 把预编译 dylib 丢进 `target/<profile>/`，但**不给二进制写 rpath**。
临时解法是 `DYLD_LIBRARY_PATH=target/release`，但那不能打包。

真解法在 `.cargo/config.toml`：

```toml
[build]
rustflags = ["-C", "link-args=-Wl,-rpath,@executable_path"]
```

`@executable_path` 让二进制在自己所在目录找 dylib —— 这正是 Tauri 打包时
dylib 与可执行文件同放 `.app/Contents/MacOS/` 的形态。加上之后不设任何环境变量可直接运行
（本 spike 已验证）。

### 2. Rust 版比 Python 版慢一倍，体积还更大

反直觉，但根因是同一个：**sherpa-rs 0.6.8 绑的 onnxruntime 是 1.17.1，而 Python wheel 里是 1.27.0**。
差了很多个版本，性能优化没吃到，二进制也更大（49M vs 28M）。

3.9x 实时仍然可用（1 小时会议约 15 分钟出结果，且是后台跑），但这是明确的优化项：

- 用 `static` feature 自己编 sherpa-onnx（需要装 cmake），可绑新版 onnxruntime
- 或改用 k2-fsa 官方仓库的 Rust API
- 或手动替换 dylib（最脏但最快）

**在 S1 真正搭管线之前应该先把这个解决**，否则性能基线是虚的。

## 打包体积（实测，macOS arm64 / release + strip）

| 项 | 大小 |
|---|---|
| 二进制本体 | 0.4 MB |
| `libonnxruntime.1.17.1.dylib` | 49 MB |
| `libsherpa-onnx-c-api.dylib` | 8.5 MB |
| 运行时小计 | **58 MB** |
| segmentation 模型 (fp32) | 5.7 MB |
| speaker embedding 模型 | 38 MB |
| **总计** | **≈ 102 MB** |

⚠️ 表中 segmentation 用 fp32：[U1 真实录音 spike](../real-recording/) 证明 int8 在真实录音上
语音召回只有 14.3%，不可用。这个数字也**更正了早先 spike 文档里写的 72 MB**——那份是按 Python wheel 里的
onnxruntime 28 MB 估的，Rust 侧实际绑的版本更大。结论不变（对比 pyannote 路线的 410 MB+
仍有 4 倍优势），但公开的数字必须是实测的那个。

换到新版 onnxruntime 后这个数字还会降。

## 复现

```bash
# 模型（GitHub Releases，国内直连可下）
curl -L -O https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2
tar xjf sherpa-onnx-pyannote-segmentation-3-0.tar.bz2
curl -L -o emb.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx

cargo build --release
./target/release/rust-diarize-spike \
  sherpa-onnx-pyannote-segmentation-3-0/model.onnx emb.onnx <wav> out.rttm
```

参数与 Python 版严格对齐（`num_clusters=-1` 自动 / `threshold=0.5` /
`min_duration_on=0.3` / `min_duration_off=0.5`），改任一项都会让两边不可比。

DER 计算与 ground truth 见
[meet-scribe/docs/spike-sherpa](https://github.com/libaoming/meet-scribe/tree/main/docs/spike-sherpa)。
