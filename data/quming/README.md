# data/quming —— 研究对象：取名姐

只放公开行情算出来的东西：日期、北京时间、股票代码、类型、计算结果。群聊原话和人物分析不放这里（在项目知识库里）。

- calls.csv：事前点名/买卖登记。type: buy 自报买入 / watch 点名没说买 / sell_or_bear 卖出或看空 / hold 已有底仓。conf: high 原话明确 / medium 指代不完全确定 / inferred 票名是推断的
- calls_scored.csv：`python3 scripts/quming_score.py` 生成。起点=说话当天收盘，5个交易日后相对同行业等权超额（ex）；pre5x=之前5天超额；hi3=之后3天最高价相对起点；N<5 表示还没满5天
- rules.md：纸面账户规则草案（未开始）

覆盖 2026-10-29 ~ 12-03 的发言（12-04~12-10 她没有发言；11-27 只有部分）。港股、ETF 不在内。
