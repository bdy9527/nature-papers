# NMI · NCS · NMeth 论文速览（GitHub Pages）

每日自动追踪 *Nature Machine Intelligence*（NMI）、*Nature Computational Science*（NCS）与 *Nature Methods*（NMeth，仅计算方法类）新发表论文，生成面向 AI for Science 的中文结构化摘要并提供可筛选、可检索的静态网页。

- **在线页面**：https://bdy9527.github.io/nature-papers/
- **数据目录**：`data/`（`papers.json`、`commentary.json`、`skipped.json`、`legacy_dedup_ids.json`、`meta.json`）
- **抓取脚本**：`scripts/fetch_nature.py`（仅依赖 Python 标准库）
- **云端定时任务配置说明**：见 [CLOUD_AUTOMATION_PROMPT.md](./CLOUD_AUTOMATION_PROMPT.md)

## 本地预览

```bash
python3 -m http.server 8000
```

然后浏览器打开 `http://localhost:8000`。

## 上线步骤

1. 在 GitHub 新建公开仓库 `bdy9527/nature-papers`（不要勾选 README 初始化）。
2. 在本目录推送代码：
   ```bash
   git remote add origin https://github.com/bdy9527/nature-papers.git
   git push -u origin main
   ```
3. 打开仓库 **Settings → Pages**，Source 选择 **Deploy from a branch** → Branch 选 **`main` / `/ (root)`** → Save。约 1 分钟后访问 `https://bdy9527.github.io/nature-papers/`。
4. 前往 [antigravity.google.com](https://antigravity.google.com) 绑定 `bdy9527/nature-papers`，使用 `/automation` 粘贴 [CLOUD_AUTOMATION_PROMPT.md](./CLOUD_AUTOMATION_PROMPT.md) 中的 Prompt，设定每天新加坡时间 **9:53 AM** 运行。
