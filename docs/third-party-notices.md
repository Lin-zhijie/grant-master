# 第三方声明

本文件记录 Grant-Master 参考、改造或包含的第三方项目和材料。

## Academic-Search

Grant-Master 的学术搜索相关模块参考并改造自 Academic-Search：

- 项目名称：Academic-Search
- 仓库地址：https://github.com/ustc-ai4science/academic-search
- 许可证：MIT
- 版权声明：Copyright (c) 2026 Chengmingyue
- 本仓库中的相关路径：
  - `references/academic-search/`
  - `scripts/academic-search/`
  - `skills/auto/SKILL.md`（文献阶段调用入口）

Grant-Master 在 Academic-Search 的学术搜索流程基础上，将文献检索规划、多源检索、开放获取 PDF 处理、元数据规范化、论文精读、证据综合和中文项目申请书写作流程进行了集成。

上游原始 MIT 许可证声明保留如下：

```text
MIT License

Copyright (c) 2026 Chengmingyue

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 网页运行依赖

五阶段前端包含 Marked 18.0.11、DOMPurify 3.4.15 和 Mozilla PDF.js 5.6.205。原始许可、上游来源和固定版本见 [浏览器依赖索引](../workbench/site/vendor/README.md)；随分发保留各许可文件和 PDF.js 资源许可。这里记录仓库实际固定版本，不表示上游最新版本。

Demo 中的 Harmonic PDF 来自 USENIX 官方公开页面 https://www.usenix.org/conference/nsdi24/presentation/lou，论文版权属于原权利人。
