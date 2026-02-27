import type { SystemConfigCategory } from '../types/systemConfig';

const categoryTitleMap: Record<SystemConfigCategory, string> = {
  base: 'Basic Settings',
  data_source: 'Data Sources',
  ai_model: 'AI Model',
  notification: 'Notifications',
  system: 'System Settings',
  agent: 'Agent Settings',
  backtest: 'Backtest Settings',
  uncategorized: 'Other',
};

const categoryDescriptionMap: Partial<Record<SystemConfigCategory, string>> = {
  base: 'Manage watchlist and basic runtime parameters.',
  data_source: 'Manage market data sources and priority strategies.',
  ai_model: 'Manage model providers, model names, and inference parameters.',
  notification: 'Manage bots, webhooks, and push notification settings.',
  system: 'Manage scheduling, logging, ports, and other system-level parameters.',
  agent: 'Manage Agent mode, skills, and strategy configuration.',
  backtest: 'Manage backtest switches, evaluation windows, and engine parameters.',
  uncategorized: 'Other uncategorized configuration items.',
};

const fieldTitleMap: Record<string, string> = {
  STOCK_LIST: 'Watchlist',
  TUSHARE_TOKEN: 'Tushare Token',
  TAVILY_API_KEYS: 'Tavily API Keys',
  SERPAPI_API_KEYS: 'SerpAPI API Keys',
  BRAVE_API_KEYS: 'Brave API Keys',
  REALTIME_SOURCE_PRIORITY: 'Realtime Data Source Priority',
  ENABLE_REALTIME_TECHNICAL_INDICATORS: 'Intraday Realtime Technical Indicators',
  GEMINI_API_KEY: 'Gemini API Key',
  GEMINI_MODEL: 'Gemini Model',
  GEMINI_TEMPERATURE: 'Gemini Temperature',
  OPENAI_API_KEY: 'OpenAI API Key',
  OPENAI_BASE_URL: 'OpenAI Base URL',
  OPENAI_MODEL: 'OpenAI Model',
  WECHAT_WEBHOOK_URL: 'WeChat Webhook',
  DINGTALK_APP_KEY: 'DingTalk App Key',
  DINGTALK_APP_SECRET: 'DingTalk App Secret',
  PUSHPLUS_TOKEN: 'PushPlus Token',
  REPORT_SUMMARY_ONLY: 'Summary Only',
  SCHEDULE_TIME: 'Scheduled Task Time',
  HTTP_PROXY: 'HTTP Proxy',
  LOG_LEVEL: 'Log Level',
  WEBUI_PORT: 'WebUI Port',
  AGENT_MODE: 'Enable Agent Mode',
  AGENT_MAX_STEPS: 'Agent Max Steps',
  AGENT_SKILLS: 'Agent Active Skills',
  AGENT_STRATEGY_DIR: 'Agent Strategy Directory',
  BACKTEST_ENABLED: 'Enable Backtest',
  BACKTEST_EVAL_WINDOW_DAYS: 'Backtest Evaluation Window (Trading Days)',
  BACKTEST_MIN_AGE_DAYS: 'Backtest Min History Days',
  BACKTEST_ENGINE_VERSION: 'Backtest Engine Version',
  BACKTEST_NEUTRAL_BAND_PCT: 'Backtest Neutral Band Threshold (%)',
};

const fieldDescriptionMap: Record<string, string> = {
  STOCK_LIST: 'Comma-separated stock codes, e.g.: 600519,300750.',
  TUSHARE_TOKEN: 'Credentials for accessing Tushare Pro data service.',
  TAVILY_API_KEYS: 'Tavily keys for news search, supports comma-separated multiple keys.',
  SERPAPI_API_KEYS: 'SerpAPI keys for news search, supports comma-separated multiple keys.',
  BRAVE_API_KEYS: 'Brave Search keys for news search, supports comma-separated multiple keys.',
  REALTIME_SOURCE_PRIORITY: 'Comma-separated data source call priority.',
  ENABLE_REALTIME_TECHNICAL_INDICATORS: 'During intraday analysis, use realtime prices to calculate MA5/MA10/MA20 and bullish alignment (Issue #234); when disabled, uses previous close.',
  GEMINI_API_KEY: 'Key for Gemini service calls.',
  GEMINI_MODEL: 'Set Gemini analysis model name.',
  GEMINI_TEMPERATURE: 'Controls model output randomness, typically ranges from 0.0 to 2.0.',
  OPENAI_API_KEY: 'Key for OpenAI-compatible service calls.',
  OPENAI_BASE_URL: 'OpenAI-compatible API URL, e.g. https://api.deepseek.com/v1.',
  OPENAI_MODEL: 'OpenAI-compatible model name, e.g. gpt-4o-mini, deepseek-chat.',
  WECHAT_WEBHOOK_URL: 'WeChat Work bot webhook URL.',
  DINGTALK_APP_KEY: 'DingTalk application mode App Key.',
  DINGTALK_APP_SECRET: 'DingTalk application mode App Secret.',
  PUSHPLUS_TOKEN: 'PushPlus push token.',
  REPORT_SUMMARY_ONLY: 'Only push analysis result summary without individual stock details. Suitable for quick browsing with multiple stocks.',
  SCHEDULE_TIME: 'Daily scheduled task execution time, format: HH:MM.',
  HTTP_PROXY: 'Network proxy address, can be left empty.',
  LOG_LEVEL: 'Set log output level.',
  WEBUI_PORT: 'Web UI service listening port.',
  AGENT_MODE: 'Whether to enable ReAct Agent for stock analysis.',
  AGENT_MAX_STEPS: 'Maximum steps for Agent thinking and tool calls.',
  AGENT_SKILLS: 'Comma-separated list of active skills/strategies, e.g.: trend_following,value_investing.',
  AGENT_STRATEGY_DIR: 'Directory path for Agent strategy YAML files.',
  BACKTEST_ENABLED: 'Whether to enable backtest functionality (true/false).',
  BACKTEST_EVAL_WINDOW_DAYS: 'Backtest evaluation window length in trading days.',
  BACKTEST_MIN_AGE_DAYS: 'Only backtest analysis records older than this number of days.',
  BACKTEST_ENGINE_VERSION: 'Backtest engine version identifier for distinguishing result versions.',
  BACKTEST_NEUTRAL_BAND_PCT: 'Neutral band threshold percentage, e.g. 2 means -2%~+2%.',
};

export function getCategoryTitleZh(category: SystemConfigCategory, fallback?: string): string {
  return categoryTitleMap[category] || fallback || category;
}

export function getCategoryDescriptionZh(category: SystemConfigCategory, fallback?: string): string {
  return categoryDescriptionMap[category] || fallback || '';
}

export function getFieldTitleZh(key: string, fallback?: string): string {
  return fieldTitleMap[key] || fallback || key;
}

export function getFieldDescriptionZh(key: string, fallback?: string): string {
  return fieldDescriptionMap[key] || fallback || '';
}
