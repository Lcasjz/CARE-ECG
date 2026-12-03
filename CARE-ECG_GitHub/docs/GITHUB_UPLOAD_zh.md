# 上传 GitHub

把本目录作为仓库根目录上传。保留 `.gitignore`、`LICENSE` 和 `THIRD_PARTY_NOTICES.md`。
不要把上一级研究目录、原始数据或本地使用包一并拖入仓库。

GitHub Desktop：选择“添加本地仓库”，指向本目录；如尚无 Git 仓库，按提示创建。
查看待提交文件后发布到自己的 GitHub 账号。也可以在 GitHub 新建空仓库后使用命令行：

```bash
git init
git add .
git commit -m "Initial CARE-ECG and CAREagent source release"
git branch -M main
git remote add origin https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git
git push -u origin main
```

远程地址换成自己刚建的真实仓库地址。本文档中的 `YOUR_ACCOUNT/YOUR_REPOSITORY`
仅是命令示例，不是项目已经存在的地址。本次整理没有创建远程仓库或执行上传。

权重、数据、环境配置和生成的报告已通过 `.gitignore` 排除。后续新增文件仍应在提交列表中检查，
不要使用 `git add -f` 强行提交被忽略的模型或数据。

代码使用 GPL-3.0，并保留现用 Inception 骨干的来源及许可；不要直接改成与其不兼容的许可证。
仓库发布后可建立 `v0.1.0` 标签；如需归档 DOI，可再对该版本进行 Zenodo 归档。
论文的真实仓库 URL 和永久归档信息应在仓库建成后填写，本次没有修改手稿。
