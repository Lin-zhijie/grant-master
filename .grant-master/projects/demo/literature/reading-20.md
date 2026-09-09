> 教学示例：此报告用于展示阅读记录结构。本项目未附此论文原文，不能将该记录作为已核实全文的证明。

# Reimagining RDMA Through the Lens of ML (Celeris)

**作者**: Ertza Warraich, Ali Imran, Annus Zulfiqar, Shay Vargaftik, Sonia Fahmy, Muhammad Shahbaz
**年份**: 2025 | **会议/期刊**: IEEE Computer Architecture Letters
**引用数**: 0 | **关联度**: core | **优先级**: high

---

## 1. 论文概况

Celeris 是一篇立场/愿景论文（position paper），提出 ML-感知的 RDMA NIC 传输设计。核心主张：ML 工作负载容忍部分数据丢失和乱序，因此应在 NIC 层面取消重传和保序，实现 best-effort RDMA 传输，将丢包恢复委托给 ML pipeline 自身的冗余机制（如 Hadamard Transform）。FPGA 原型和仿真初步结果显示 P99 延迟降低 2.3x，BRAM 减少 67%，硬件故障容忍度提升近 2x。

---

## 2. 研究问题与动机

**核心问题**: 传统 RDMA 传输（RoCE 等）强制执行可靠按序交付——Go-Back-N 重传、PFC 防丢包、保序逻辑。这在存储和数据库等通用场景中合理，但在大规模 ML 集群中造成系统性尾延迟放大。

**关键观察**:
- 集体通信可占大规模训练迭代时间的 70%
- ML 对部分数据丢失具有固有容忍度：SGD 天然平滑噪声，梯度稀疏化/量化已证明有限丢失不影响收敛
- 作者展示在 5% 网络丢包率下，LLaMA-3.2-1B、DeepSeek-1.5B、Gemma-3-1B 训练和推理精度稳定
- 容忍性不仅限于梯度——中间 activation、attention map、routing metadata 通常稀疏、可重计算或被后续步骤覆盖
- "单节点罕见丢包在大规模集群中变得频繁"——经典的 tail-at-scale 效应

**可靠性损害故障容忍度**: 传输层可靠性机制（重试计数器、序列号、恢复定时器）存储在 NIC SRAM 中，与关键数据路径逻辑紧密耦合，易受软错误影响。10,000 节点集群中每 40 小时可能出现一次故障。

---

## 3. 核心方法与设计

### 3.1 硬件：无状态 RDMA 传输

- **取消所有包级可靠性机制**: 无重传、无重排队列、无选择性重复缓冲区、无未完成请求表
- **基于偏移的直接放置**: 每包携带目标缓冲区逻辑偏移，支持无序到达直接放置
- **极小 QP 状态**: per-QP 仅 20 字节（+32 字节可选 DCQCN 状态），对比 RoCE 407B、IRN 596B、SRNIC 242B
- **仅保留硬件拥塞控制**: DCQCN 等 CC 逻辑保留在硬件以确保公平带宽分配
- **扩展性**: 相同 SRAM 预算（4MB）下支持 80K QP（10x vs RoCE），集群可扩展至 40K 节点

### 3.2 软件：有界超时与集群协调

- **Step-level timeout**: 每个集合操作有独立超时窗口，超时后仅使用已到达数据完成
- **动态超时调整**: 用指数平均平滑实测耗时，下一轮超时基于历史估计
- **集群协调**: 各节点在每步结束时共享本地超时估计，取中位数作为下一步规范值，防止 straggler 主导步长时间
- **误差缓解**: 关键信息（如 activation shard）可跨包优先分片，使用轻量级编码（XOR、Hadamard）重建丢失片段

### 3.3 与已有方案的比较

| 特性 | RoCE | IRN | SRNIC | Celeris |
|------|------|-----|-------|---------|
| PFC | 需要 | 否 | 否 | 否 |
| 传输可靠性 | Go-Back-N | Selective Repeat (HW) | Selective Repeat (SW) | 无 (best-effort) |
| 包重排 | 丢弃 | NIC 缓冲 | SW 重排 | 偏移放置 |
| Per-QP 状态 | 407B | 596B | 242B | 52B |
| QP 扩展性 | 10K | 8K | 20K | 80K |

---

## 4. 与课题相关性

结合本轮的 round_goal（"系统调研 RDMA 多租户性能隔离和分布式训练通信调度的现有方法"）：

- **高度相关**: Celeris 直接论证 ML-感知 RDMA 传输的范式转换价值。它是本批次中最简洁地构建"ML 容忍性 → 简化传输"逻辑链的论文。
- **对假设 H1 的支持**: Celeris 的实证和论证直接支持"ML 对部分数据丢失的容忍度可用来重新设计 RDMA 传输层，实现显著尾延迟改善"这一假设。
- **对假设 H2 的间接支持**: Celeris 的软件超时管理和集群协调机制暗示软件可编程性在 ML-RDMA 融合中的关键作用。但其控制平面仍较简化——CC 保留在硬件。
- **潜在 gap**: 与 OptiNIC 类似，Celeris 未讨论多租户隔离。其软件超时管理在多任务竞争场景下的行为未知。

---

## 5. 关键结果与评估

### 尾延迟
- 128 节点 AllReduce（AstraSim + NS-3 仿真），含随机突发背景流量
- Celeris P99 延迟降低 **2.3x**（vs RoCE），中位延迟保持不变
- 超时前 <1% 数据丢失，在 ML 收敛容忍范围内

### 资源效率（FPGA 综合，AMD Alveo U250，10K QP）
- LUT 减少 4.4-6.6%，FF 减少 3.3-5.2%
- BRAM 减少 **63.5-72.7%**（vs RoCE/IRN）
- 功耗降低最高 9%

### 故障容忍度（Xilinx SEU Estimator，15,000 节点，100°C）
- MTBF: RoCE 42.8 小时、IRN 34.3 小时、SRNIC 57.8 小时、Celeris **80.5 小时**（近 2x）

### ASIC 估算（7nm TSMC 缩放模型）
- 面积最小，比 IRN 少约 57%，比 SRNIC 少约 28%

---

## 6. 局限与 Gap

1. **初步结果**: 这是一篇 IEEE CAL（Computer Architecture Letters）短文（4 页），评估主要基于 FPGA 综合和仿真。缺少端到端真实训练/推理的分布式实验验证。

2. **无端到端 ML 实验**: 没有在真实 ML 框架（PyTorch、DeepSpeed、NCCL）中运行的训练或推理性能数据。无法评估丢包对最终模型质量的完整影响。

3. **单任务视角**: 与 OptiNIC 相同，仅关注单一集合通信的性能，未涉及多任务/多租户场景。

4. **软件恢复机制未充分验证**: Hadamard Transform 等恢复机制在 NIC 层面的具体集成方案和性能影响未详细评估。

5. **与 OptiNIC 重叠**: 作为立场论文，Celeris 的核心论点在 OptiNIC（同团队更完整的 15 页论文）中得到了更深入的论证和实验验证。Celeris 的价值更多在于以简洁形式阐述核心设计哲学。

6. **拥塞控制假设**: 保留了硬件 CC（DCQCN），但 DCQCN 在 ML 工作负载下的局限性已被 Meta、DeepSeek 等实践者指出。论文未讨论替代 CC 方案的兼容性。

7. **集群协调开销**: 每步结束时各节点交换超时估计的通信开销和延迟影响未量化。

---

## 7. 精读笔记

- **与 OptiNIC 的关系**: Celeris 和 OptiNIC 出自同一作者团队，Celeris 可视为 OptiNIC 的设计哲学宣言/早期版本。Celeris（4 页，IEEE CAL）阐述"为什么"，OptiNIC（15 页，arXiv）展示"怎么做"和全面评估。
- **Celeris 的独特价值**: 第 II-B 节对 ML 容忍性的系统论证（训练+推理、多种模型、多数据集）在 Celeris 中以更简洁的形式呈现。第 II-D 节对"可靠性损害 fault tolerance"的分析视角独特。
- **Table I 的对比框架**: 干净地将 RoCE、IRN、SRNIC、Celeris 在 PFC、可靠性、保序、CC、WQE Cache、per-QP 状态等维度展开对比。可复用为后续文献调研的分析框架。
- **关键参考文献**: OptiReduce (NSDI 2025)、MLT (NSDI 2024)、RoCE at Meta Scale (SIGCOMM 2024)、SRNIC (NSDI 2023)、IRN (SIGCOMM 2018)
