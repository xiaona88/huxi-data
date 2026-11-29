# data/rizhao —— 第四个研究对象（日照大陆）

只放公开行情算出来的东西：日期、北京时间、股票代码、类型、计算结果。群聊原话和人物分析不放这里（在项目知识库里）。

- calls.csv：事前点名/买卖登记（type: buy 自报买入 / watch 点名 / sell_or_bear 卖出或看空 / hold 长线持有）
- calls_scored.csv：`python3 scripts/rizhao_score.py` 生成。起点=说话当天收盘，5个交易日后相对同行业等权超额（ex）；pre5x=之前5天超额；hi3=之后3天最高价相对起点
- holds.csv：没有卖出记录的持仓，起点到 2026-11-27 的收益、同行业、超额、期间最深回撤
- market_calls.csv：大势方向判断对账（对照全A等权）
- rules.md：纸面账户规则草案（未开始）

港股、ETF 不在内（仓库没有数据）。
