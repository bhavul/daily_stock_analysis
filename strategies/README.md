# Trading Strategies

This directory contains **natural language strategy files** (YAML format). The system automatically loads all `.yaml` files in this directory at startup.

## How to Write Custom Strategies

Simply create a `.yaml` file and describe your trading strategy in natural language -- **no coding required**.

### Minimal Template

```yaml
name: my_strategy          # Unique identifier (English, underscore-separated)
display_name: My Strategy   # Display name
description: Brief description of the strategy's purpose

instructions: |
  Your strategy description...
  Write your criteria, entry conditions, exit conditions, etc. in natural language.
  You can reference tool names (e.g., get_daily_history, analyze_trend) to guide the AI on which data to use.
```

### Full Template

```yaml
name: my_strategy
display_name: My Strategy
description: Brief description of the market scenario the strategy applies to

# Strategy category: trend, pattern, reversal, framework
category: trend

# Associated core trading rule numbers (1-7), optional
core_rules: [1, 2]

# List of tools required by the strategy, optional
# Available tools: get_daily_history, analyze_trend, get_realtime_quote,
#                  get_sector_rankings, search_stock_news
required_tools:
  - get_daily_history
  - analyze_trend

# Detailed strategy instructions (natural language, supports Markdown format)
instructions: |
  **My Strategy Name**

  Criteria:

  1. **Condition One**:
     - Use `analyze_trend` to check MA alignment.
     - Describe the trend characteristics you expect to see...

  2. **Condition Two**:
     - Describe volume requirements...

  Scoring Adjustments:
  - Suggested sentiment_score adjustments when conditions are met
  - Note the strategy name in `buy_reason`
```

### Core Trading Rules Reference

| Number | Rule |
|--------|------|
| 1 | Strict Entry: Only consider entry when deviation rate < 5% |
| 2 | Trend Trading: Bullish MA alignment MA5 > MA10 > MA20 |
| 3 | Efficiency First: Volume confirms trend validity |
| 4 | Entry Preference: Prioritize pullback to MA support |
| 5 | Risk Screening: Negative news is a veto |
| 6 | Volume-Price Alignment: Volume validates price movement |
| 7 | Relax for Strong Trend Stocks: Leader stocks may have relaxed criteria |

## Custom Strategy Directory

In addition to this directory (built-in strategies), you can specify an additional custom strategy directory via environment variable:

```env
AGENT_STRATEGY_DIR=./my_strategies
```

The system loads both built-in and custom strategies simultaneously. If there is a name conflict, custom strategies override built-in strategies.
