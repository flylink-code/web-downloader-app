# 网页下载工具

这是一个带桌面界面的 Python 网页保存工具，用于将网页内容下载到本地。

当前仓库中可运行的应用位于 [`web_downloader_app`](./web_downloader_app)。

English documentation: [`README.md`](./README.md)

## 功能概览

- 仅下载 HTML
- 下载 HTML 及常见资源文件
  包括 CSS、JavaScript、图片、字体、媒体、manifest、图标
- 通过 Playwright 保存渲染后的 HTML，适合部分前端动态页面
- 在桌面界面中维护多个下载任务
- 显示任务状态、进度、错误信息和实时日志
- 默认使用系统 `Downloads` 目录作为下载目录
- 自动避免文件重名，生成 `index.html`、`index_1.html`、`index_2.html` 等文件

## 当前定位

这个工具的目标是“实用的网页保存工具”，不是完整的网站爬虫或镜像工具。

目前做得比较好的部分：

- 可以快速保存单个页面
- 会将很多资源链接改写为本地文件
- 会继续下载 CSS 依赖和常见页面资源

当前已知边界：

- 站内链接不会自动转换成完整的多页面离线网站
- 某些网站仍可能依赖远程 API、统计脚本或动态运行时
- 渲染模式当前只保存渲染后的 HTML，不会构建完整的渲染后离线资源包

## 项目结构

```text
web_downloader_app/
  main.py
  requirements.txt
  app/
    downloader.py
    models.py
    parser.py
    renderer.py
    storage.py
    ui_main.py
    utils.py
    workers.py
```

## 环境要求

- 推荐 Python 3.11 及以上
- 当前仓库主要在 Windows 环境下验证

## 安装

建议先创建虚拟环境，再安装依赖：

```bash
pip install -r web_downloader_app/requirements.txt
```

如果要使用“渲染后下载”模式，还需要安装 Playwright 浏览器运行时：

```bash
playwright install chromium
```

## 运行方式

在仓库根目录运行：

```bash
python web_downloader_app/main.py
```

或者进入 `web_downloader_app` 目录后运行：

```bash
python main.py
```

## 构建发布包

Windows 和 Linux 的 GitHub Release 产物通过 GitHub Actions 构建。

- 工作流文件：[`.github/workflows/release.yml`](./.github/workflows/release.yml)
- 触发方式：推送一个版本标签，例如 `v0.1.0`
- 输出产物：
  `webpage-downloader-windows-x64.zip`
  `webpage-downloader-linux-x64.tar.gz`

示例：

```bash
git tag v0.1.0
git push origin v0.1.0
```

说明：

- Linux 可执行文件应当在 Linux 环境中构建，因此工作流会在 `ubuntu-latest` 上完成 Linux 打包
- 渲染模式运行时仍依赖 Playwright，发布包本身不内置 Chromium 浏览器

## 下载模式

### 1. 仅 HTML

直接下载网页响应内容，并保存为本地 HTML 文件。

### 2. HTML + 资源

下载 HTML 文档及常见关联资源，并尽可能将页面中的引用改写为本地路径。

### 3. 渲染后 HTML

使用 Playwright 打开网页，等待 `networkidle` 后获取 `page.content()`，保存渲染后的 HTML。

## 输出目录结构

典型输出目录如下：

```text
<output-dir>/
  example.com/
    index.html
    assets/
      css/
      js/
      images/
      fonts/
      media/
      other/
```

## 说明

- 某些资源下载失败时会记录日志并跳过，任务本身仍可完成
- 某些外部资源可能仍然保留在线引用，这取决于页面结构和当前实现范围
- 判断页面是否“显示正常”时，应优先以浏览器实际渲染结果为准，不要只看终端输出

## 开发说明

原始需求说明保存在 [`python_web_downloader_spec.md`](./python_web_downloader_spec.md)。

应用子目录中的快速说明 [`web_downloader_app/README.md`](./web_downloader_app/README.md) 仍然保留，但根目录 README 应作为项目主入口文档。
