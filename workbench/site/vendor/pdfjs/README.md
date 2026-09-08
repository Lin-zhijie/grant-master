# PDF.js 浏览器运行文件

Mozilla PDF.js / pdfjs-dist 5.6.205，Apache-2.0，原始许可见 LICENSE。
源自本机已安装的固定版本，不执行额外构建。上游：https://github.com/mozilla/pdf.js

| 资产 | 作用 |
|---|---|
| pdf.mjs | 浏览器加载与渲染接口 |
| pdf.worker.mjs | PDF 解析 worker |
| cmaps/ | 中文等字符映射与许可 |
| standard_fonts/ | PDF 标准字体与原始许可 |
| wasm/ | 图像解码与字体处理运行文件、许可 |

应用只实现翻页、缩放、文本辅助阅读和原文下载，PDF 保持只读。调用方式参照 Mozilla 官方 examples。
