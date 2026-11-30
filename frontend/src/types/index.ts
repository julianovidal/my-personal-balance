export type User = {
  id: number;
  name: string;
  email: string;
};

export type UserStatus = "PENDING" | "ACTIVE";

/** `status` and `email_sent` are optional so an older backend's response still type-checks. */
export type RegisterResponse = {
  id: number;
  name: string;
  email: string;
  status?: UserStatus;
  email_sent?: boolean;
};

export type ResendConfirmationResponse = {
  status: "sent" | "already_confirmed";
  last_sent_at?: string | null;
};

export type Account = {
  id: number;
  name: string;
  currency: string;
  user_id: number;
};

export type AccountImportMapping = {
  account_id: number;
  date_column: string | null;
  description_column: string | null;
  amount_column: string | null;
  currency_column: string | null;
  tag_id_column: string | null;
};

export type AccountBalanceItem = {
  account_id: number;
  account_name: string;
  currency: string;
  balance: string;
};

export type CurrencyBalance = {
  currency: string;
  balance: string;
};

export type AccountsBalanceResponse = {
  totals: CurrencyBalance[];
  by_account: AccountBalanceItem[];
};

export type Tag = {
  id: number;
  label: string;
  user_id: number;
};

export type Transaction = {
  id: number;
  date: string;
  description: string;
  account_id: number;
  tag_id: number | null;
  amount: string;
  currency: string;
  is_transfer: boolean;
  transfer_group_id: string | null;
  transfer_direction: "in" | "out" | null;
  linked_account_id: number | null;
  parent_transaction_id: number | null;
};

export type DashboardSummary = {
  current_month_income: string;
  current_month_expenses: string;
  current_month_net: string;
  latest_transactions: Transaction[];
};

export type DashboardPatrimonyPoint = {
  year: number;
  patrimony: string;
};

export type DashboardIncomeExpensePoint = {
  month: string;
  income: string;
  expenses: string;
  net: string;
  net_trend: string;
};

export type DashboardChartsResponse = {
  patrimony_by_year: DashboardPatrimonyPoint[];
  income_vs_expenses_last_12_months: DashboardIncomeExpensePoint[];
};

export type PaginatedTransactionsResponse = {
  items: Transaction[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

export type MonthlyAnalyticsItem = {
  currency: string;
  label: string;
  total_expense: string;
};

export type MonthlyAnalyticsAccountItem = MonthlyAnalyticsItem & {
  account_id: number;
};

export type MonthlyAnalyticsResponse = {
  by_tag: MonthlyAnalyticsItem[];
  by_account: MonthlyAnalyticsAccountItem[];
};

export type TagMonthlyTrendItem = {
  month: string;
  total_expense: string;
};

export type TagMonthlyTrendSeries = {
  currency: string;
  points: TagMonthlyTrendItem[];
};

export type TagMonthlyTrendResponse = {
  tag_id: number;
  series: TagMonthlyTrendSeries[];
};

export type MonthlySummaryCard = {
  currency: string;
  income: string;
  expenses: string;
  net: string;
};

export type MonthlyAccountSummary = {
  account_id: number;
  account_name: string;
  currency: string;
  income: string;
  expenses: string;
  net: string;
};

export type MonthlySummaryResponse = {
  totals: MonthlySummaryCard[];
  by_account: MonthlyAccountSummary[];
};

export type ImportPreviewItem = {
  row: number;
  date: string;
  description: string;
  amount: string;
  currency: string;
  tag_id: number | null;
  status: "ok" | "error";
  message: string | null;
};

export type ImportPreviewError = {
  row: number;
  message: string;
};

export type ImportPreviewResponse = {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  preview: ImportPreviewItem[];
  errors: ImportPreviewError[];
};

export type SplitTransactionRow = {
  id?: number;
  description: string;
  amount: string;
  tag_id: number | null;
};

export type SplitTransactionResponse = {
  parent: Transaction;
  rows: Transaction[];
  remaining_amount: string;
};

export type ClassifierUntaggedTransaction = {
  id: number;
  date: string;
  description: string;
  account_id: number;
  amount: string;
  currency: string;
};

export type ClassifierModelMeta = {
  account_id: number;
  user_id: number;
  trained_at: string;
  model_name: string;
  score: number;
  sample_count: number;
  class_count: number;
};

export type ClassifierTrainResponse = {
  trained: boolean;
  reason: string | null;
  meta: ClassifierModelMeta | null;
};

export type ClassifierPredictionItem = {
  transaction_id: number;
  suggested_tag_id: number;
  confidence: number;
  // No close tagged row and an unsure model: check before applying.
  low_confidence: boolean;
};

export type ClassifierPredictResponse = {
  model_ready: boolean;
  reason: string | null;
  meta: ClassifierModelMeta | null;
  predictions: ClassifierPredictionItem[];
};

// ---- Dashboard insights (GET /dashboard/insights, /dashboard/balance-history)

export type InsightTransaction = Transaction & { is_remainder: boolean }

export type AccountFreshness = {
  account_id: number
  name: string
  currency: string
  last_date: string | null
  days_behind: number | null
  stale: boolean
  inactive: boolean
}

export type TagSignal = {
  tag_id: number
  label: string
  kind: "spike" | "new"
  month_to_date: string
  usual: string
  difference: string
}

export type LargeExpense = {
  transaction: InsightTransaction
  typical: string
  ratio: string
  reason: "tag" | "untagged"
}

export type CurrencyInsights = {
  currency: string
  baseline_months: string[]
  spending: {
    month_to_date: string
    usual: string | null
    difference: string | null
    full_month_usual: string | null
  }
  income_to_date: string
  tags: { tag_id: number | null; label: string; month_to_date: string; usual: string | null }[]
  signals: TagSignal[]
  large_expenses: LargeExpense[]
  top_expenses: InsightTransaction[]
  trend: { month: string; income: string; expenses: string; net: string; has_data: boolean }[]
}

export type DashboardInsights = {
  anchor_date: string | null
  month: string | null
  is_partial_month: boolean
  accounts: AccountFreshness[]
  currencies: CurrencyInsights[]
  recent: InsightTransaction[]
}

export type BalanceHistory = {
  anchor_date: string | null
  series: { currency: string; points: { month: string; balance: string }[] }[]
}
