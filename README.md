# NMI · NCS · NMeth 论文速览（GitHub Pages）

每日自动追踪 *Nature Machine Intelligence*（NMI）、*Nature Computational Science*（NCS）与 *Nature Methods*（NMeth，仅计算方法类）新发表论文，生成面向 AI for Science 的中文结构化摘要，并提供支持搜索、多维筛选、自动/手动折叠低相关论文的静态网页。

- **在线页面**：https://bdy9527.github.io/nature-papers/
- **两阶段纯云端架构（电脑关机也可稳定运行）**：
  1. **GitHub Actions（每天 05:17 与 07:37 SGT）**：`.github/workflows/fetch-nature.yml` 联网运行 `scripts/fetch_inbox.py`，抓取三刊最近 10 天内未收录的候选论文与点评，写入 `data/inbox.json`。
  2. **Antigravity Cloud Automation（每天 09:00 SGT）**：完全离线读取 `data/inbox.json`，按 [CLOUD_AUTOMATION_PROMPT.md](./CLOUD_AUTOMATION_PROMPT.md) 完成 *Nature Methods* 过滤与中文摘要，更新 `data/*.json` 并清空队列、推送 `main`（自动触发 GitHub Pages 更新）。
- **数据目录**：`data/`（`papers.json`、`commentary.json`、`skipped.json`、`legacy_dedup_ids.json`、`meta.json`、`inbox.json`）
- **抓取脚本**：`scripts/fetch_nature.py` & `scripts/fetch_inbox.py`（仅依赖 Python 标准库）

## 本地预览

```bash
python3 -m http.server 8000
```

然后浏览器打开 `http://localhost:8000`。
