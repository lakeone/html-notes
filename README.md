# HTML 技术笔记库（GitHub Pages）

把任意独立 HTML 技术笔记放入 `notes/` 目录，自动生成带搜索、分类筛选、深浅色切换的目录页，并通过 GitHub Actions 自动发布到 GitHub Pages。

## 目录结构

- `notes/<分类>/xxx.html`：存放你的 HTML 笔记，子文件夹名会自动作为分类（直接放在 `notes/` 下则归为「未分类」）。
- `scripts/build_index.py`：零依赖 Python 索引生成脚本，自动解析 `<title>`、摘要、字数、更新时间，以及是否包含交互图表（`<script>` / `<canvas>` / `<svg>`）。
- `.github/workflows/pages.yml`：推送到 `main` 分支后自动重建索引并部署到 GitHub Pages。
- `update.ps1`：本地一键更新索引 / 预览 / 推送脚本。

## 日常使用

1. 把新的 `.html` 笔记放进 `notes/<分类>/`（例如 `notes/渲染技术/`、`notes/UE源码/`）。
2. 本地重建索引并预览（可选）：
   ```powershell
   .\update.ps1 -Serve
   ```
3. 提交并推送到 GitHub（推送后 GitHub Actions 会自动重新生成目录并上线）：
   ```powershell
   .\update.ps1 -Push -Message "新增 xxx 笔记"
   ```

> 可选进阶：在 HTML 的 `<head>` 中加入以下 `<meta>` 标签可自定义摘要、标签和分类：
> ```html
> <meta name="description" content="一句话核心摘要" />
> <meta name="keywords" content="ReSTIR, 光线追踪, 实时渲染" />
> <meta name="category" content="渲染技术" />
> ```

## 首次部署到 GitHub Pages（仅需一次）

1. 在 GitHub 新建一个空仓库（例如 `html-notes`，Public 仓库免费支持 GitHub Pages）。
2. 在本目录执行：
   ```powershell
   git remote add origin https://github.com/<你的用户名>/<仓库名>.git
   git push -u origin main
   ```
3. 打开 GitHub 仓库 → **Settings** → **Pages** → **Build and deployment** → Source 选择 **GitHub Actions**。
4. 等待 Actions 跑完（约 20 秒），访问 `https://<你的用户名>.github.io/<仓库名>/` 即可。
