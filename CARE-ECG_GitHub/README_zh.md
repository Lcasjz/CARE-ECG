# CARE-ECG 与 CAREagent

本仓库包含 CARE-ECG 模型、训练和推理代码，PTB-XL 预处理、患者划分、标签映射和评估代码，以及已经完成的中英文 CAREagent 网页。

**不提供 CARE 权重、Qwen 权重、原始 ECG 数据、患者记录、API 密钥或个人配置。** 网页可以直接启动；真实 ECG 分析需要使用者自行训练或提供兼容的 CARE 检查点。不配置 Qwen 时，波形查看、CARE 推理、规则报告、问卷和导出仍可使用（CARE 推理需要 CARE 权重）。Qwen 仅用于报告解释和对话，不修改 CARE 输出。

## 1. 安装

推荐 Python 3.10–3.12，在仓库目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

如需 GPU，按 [PyTorch 官方说明](https://pytorch.org/get-started/locally/)安装匹配 CUDA 的版本。CPU 也支持运行。

## 2. 打开网页

```powershell
python start_app.py
```

浏览器访问 **http://127.0.0.1:8765**。右上角按钮切换中英文。关闭服务按 `Ctrl+C`。也可在已配置 Python 环境后双击 `start.bat`。未配置 CARE 权重时不会生成诊断分数。

## 3. 自行训练 CARE

从 [PhysioNet](https://physionet.org/content/ptb-xl/1.0.3/) 获取 PTB-XL 1.0.3，保留官方目录结构。将下面路径替换为自己电脑上的目录：

```powershell
care-prepare --source 'D:/datasets/ptb-xl' --output data/ptbxl
care-train --data data/ptbxl --output runs/diag_full_100pct_seed42 --task diag --variant full --seed 42
care-evaluate --data data/ptbxl --model-dir runs/diag_full_100pct_seed42 --split test --output outputs/diag_seed42_test
```

数据输入也支持官方 ZIP，无需预先完整解压。`super/sub/diag` 分别对应 5/23/44 标签。预处理生成官方 fold 1–8/9/10 划分、训练集归一化统计，以及三个种子的嵌套患者子集。标签按诊断 SCP 代码是否出现构建，包含 likelihood 为 0 的诊断代码。

训练、消融和低标注实验说明见 [复现协议](docs/REPRODUCIBILITY.md)。本代码包不包含其他论文的全部历史基线，也不包含生理关联分析或受限外部数据库。

## 4. 将 CARE 接入网页

```powershell
$env:CAREAGENT_MODEL_DIR = (Resolve-Path 'runs/diag_full_100pct_seed42').Path
python start_app.py
```

网页使用 `full` 版本的 44 标签模型，目录中须有 `model.json` 及对应检查点。训练脚本自动生成模型配置、训练归一化统计和验证集确定的阈值。已有兼容检查点可用 `tools/register_model.py` 登记，见[网页使用说明](docs/WEB_APP.md)。

## 5. 需要 Qwen / AI 对话时

按 [Qwen 接入说明](docs/QWEN.md) 自行准备模型服务，再配置 `CAREagent/config.local.json`。支持 Ollama 和本机/局域网的 OpenAI 兼容服务。当前版本不接受公网模型地址，也没有多人登录或在网页中填写云端 API Key 的功能。密钥只通过服务端环境变量传入，不写入仓库。

## 6. 输入病例与验证

网页接受 NPZ 或配套的 HEA+DAT / HEA+MAT。需要完整 12 导联、至少 10 秒及明确物理单位。从自己下载的 PTB-XL 生成原有正常/异常病例入口：

```powershell
python tools/prepare_examples.py --source 'D:/datasets/ptb-xl'
```

生成的数据保留在本地，由 `.gitignore` 排除。测试：`python -m unittest discover -s tests -v`，无需数据集或预训练权重。

本软件用于研究，分数不是经过临床校准的患病概率，自动测量、规则与问卷未作为临床工具验证。许可证为 GPL-3.0；保留的 Inception 骨干来自 PTB-XL benchmark，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
