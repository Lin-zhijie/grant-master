# 开源运行依赖

保存 Markdown 与 PDF 阅读所需的浏览器运行文件；页面解析无需外部 CDN。版本核验日期：2026-09-07。

| 文件 | 上游与固定版本 | 许可 |
|---|---|---|
| `pdfjs/` | [Mozilla PDF.js](https://github.com/mozilla/pdf.js)，5.6.205；PDF 渲染及字体、字符映射 | Apache-2.0 与各资源目录内原始许可 |
| `marked.umd.js` | [Marked](https://github.com/markedjs/marked/tree/v18.0.11)，18.0.11 | `marked-LICENSE`，MIT |
| `purify.min.js` | [DOMPurify](https://github.com/cure53/DOMPurify/tree/3.4.15)，3.4.15 | `DOMPurify-LICENSE`，Apache-2.0 或 MPL-2.0 |
| `marked-LICENSE` | Marked 原始许可声明 | 随分发保留 |
| `DOMPurify-LICENSE` | DOMPurify 原始许可声明 | 随分发保留 |

Marked 官方说明要求对生成 HTML 另行净化。本项目在 `views.js` 中解析后使用 DOMPurify 的标签与属性白名单，移除脚本和自定义操作属性。

下载地址：

- [Marked 浏览器分发文件](https://cdn.jsdelivr.net/npm/marked@18.0.11/lib/marked.umd.js)
- [DOMPurify 浏览器分发文件](https://raw.githubusercontent.com/cure53/DOMPurify/3.4.15/dist/purify.min.js)

SHA-256：

```text
marked.umd.js 69451C8541C9C1E7A4BF3FFC6F73C4D89633DE92BFBE3E484DFE182EF8091F88
purify.min.js F263B05369E050FA175D4ECB9C9358EB4253602D510297ADFB31DF48B2F1C4D5
```
