# md2wiki

将 Markdown 文档自动上传到 Wiki（Confluence）。

## 安装

```bash
pip install -e .
```

## 配置

复制 `.env.example` 为 `.env` 并填写配置：

```bash
cp .env.example .env
```

| 变量 | 说明 |
|------|------|
| `CONFLUENCE_URL` | Confluence 地址，如 `https://xxx.atlassian.net/wiki` |
| `CONFLUENCE_EMAIL` | 登录邮箱 |
| `CONFLUENCE_API_TOKEN` | [API Token](https://id.atlassian.com/manage-profile/security/api-tokens) |
| `SPACE_KEY` | 目标 Space 的 key，如 `DEV` |
| `PARENT_PAGE_ID` | 可选，父页面 ID，留空则创建在根层级 |

## 使用

上传单个文件：

```bash
md2wiki upload path/to/file.md
```

上传整个目录：

```bash
md2wiki upload path/to/docs/
```

预览（不实际上传）：

```bash
md2wiki dry-run path/to/docs/
```

自定义页面标题：

```bash
md2wiki upload path/to/file.md --title "My Custom Title"
```

## 功能

- 单文件或整目录上传
- 自动检测已有页面并执行更新（而非重复创建）
- 页面标题变更时仍能正确更新原页面（通过 `.page_registry.json` 记录文件路径与页面 ID 的映射）
- Markdown 代码块自动转换为 Confluence `<ac:structured-macro>` 格式
- 目录结构映射为页面层级（`a/b/c.md` → `A / B / C`）
