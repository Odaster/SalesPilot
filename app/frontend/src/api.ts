export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!response.ok) {
    let detail = "Ошибка запроса";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      detail = response.statusText || detail;
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export type Role = "sales" | "admin" | "superadmin";
export type Source = "asufp" | "onec";

export type User = {
  login: string;
  name: string;
  role: Role;
  role_label: string;
  active: boolean;
};

export type Column = { key: string; label: string };
export type TableMeta = { key: string; label: string; forecast: boolean; columns: Column[] };

export type Meta = {
  user: User;
  tables: TableMeta[];
  sources: { key: Source; label: string; floor: string }[];
  roles: { key: Role; label: string }[];
  local_login: boolean;
};

export type Point = { month: string; value: number };

export type OverviewModel = {
  model: string;
  sum: (number | null)[];
  qty: (number | null)[];
  forecast_sum: number;
  forecast_qty: number;
  mape_sum: number | null;
  mape_qty: number | null;
};

export type Overview = {
  table: string;
  label: string;
  source: Source;
  months: string[];
  fact_sum: (number | null)[];
  fact_qty: (number | null)[];
  fact_total_sum: number;
  fact_total_qty: number;
  models: OverviewModel[];
  empty: boolean;
  history_months: number;
  forecast_start: string;
  forecast_end: string;
};

export type Summary = {
  table: string;
  label: string;
  source: Source;
  fact_sum: number;
  fact_qty: number;
  forecast_sum: number;
  forecast_qty: number;
  sum_points: Point[];
  qty_points: Point[];
  fact_labels: string[];
  mape_sum: number | null;
  mape_qty: number | null;
  mae_sum: number | null;
  mae_qty: number | null;
  rmse_sum: number | null;
  rmse_qty: number | null;
  r2_sum: number | null;
  r2_qty: number | null;
  forecast_start: string;
  forecast_end: string;
  history_months?: number;
  sum_series?: Point[];
  qty_series?: Point[];
  empty: boolean;
  nomenclature?: string;
  model?: string;
};

export type Bounds = {
  min_date: string;
  max_date: string | null;
  source_mode: "column" | "missing";
};
