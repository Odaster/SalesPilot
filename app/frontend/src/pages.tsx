import { useEffect, useState } from "react";
import { ApiError, Bounds, Column, Meta, Role, Source, Summary, api } from "./api";
import type { Selection } from "./App";
import { BarChart, LineChart, PeriodPicker, axisLabels } from "./components";
import { cell, clampDate, compact, formatRu, metric, percent } from "./format";

const SOURCE_LABEL: Record<Source, string> = { asufp: "АСУФП", onec: "1С" };
const SERIES = [
  { key: "sales", label: "Продажи" },
  { key: "requests", label: "Заявки" },
  { key: "production", label: "Производство" },
] as const;

export function OverviewPage({ selection, setSelection }: { selection: Selection; setSelection: (value: Selection) => void }) {
  const [rows, setRows] = useState<Summary[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams({
      fact_months: String(selection.factMonths),
      sales_source: selection.sources.sales,
      requests_source: selection.sources.requests,
      production_source: selection.sources.production,
      forecast_start: selection.forecastStart,
      forecast_end: selection.forecastEnd,
      model: selection.model,
    });
    setError("");
    api<{ rows: Summary[] }>(`/api/overview?${params}`)
      .then((body) => setRows(body.rows))
      .catch((reason: ApiError) => setError(reason.message));
  }, [selection]);

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2>Сводка для планёрки</h2>
        <div className="row">
          {([3, 6, 12] as const).map((months) => (
            <button
              key={months}
              type="button"
              className={selection.factMonths === months ? "pill active" : "pill"}
              onClick={() => setSelection({ ...selection, factMonths: months })}
            >
              {months} месяцев
            </button>
          ))}
        </div>
      </div>
      <p>
        Все три ряда. У каждой таблицы свой источник. Период прогноза {formatRu(selection.forecastStart)} — {formatRu(selection.forecastEnd)} задаётся на вкладке «Прогноз».
      </p>
      {error && <div className="callout warn">{error}</div>}
      {rows && (
        <>
          <div className="stats">
            <div className="stat">
              <b>{compact(rows[0]?.forecast_sum || 0)}</b>
              <span>Прогноз суммы продаж, BYN</span>
            </div>
            <div className="stat">
              <b>{compact(rows[0]?.forecast_qty || 0)}</b>
              <span>Прогноз количества продаж</span>
            </div>
            <div className="stat">
              <b>{SOURCE_LABEL[selection.sources.sales]}</b>
              <span>Источник продаж</span>
            </div>
          </div>
          <div className="grid-2">
            <div className="stack">
              <h3>Прогноз суммы по рядам</h3>
              <BarChart
                categories={rows.map((row) => row.label)}
                name="Сумма, тыс. BYN"
                values={rows.map((row) => row.forecast_sum / 1000)}
                unit="тыс. BYN"
              />
              <p className="small">Ось X: ряд. Ось Y: сумма прогноза, тыс. BYN.</p>
            </div>
            <div className="stack">
              <h3>Прогноз количества по рядам</h3>
              <BarChart
                categories={rows.map((row) => row.label)}
                name="Количество, тыс. ед."
                values={rows.map((row) => row.forecast_qty / 1000)}
                unit="тыс. ед."
              />
              <p className="small">Ось X: ряд. Ось Y: количество прогноза, тыс. единиц.</p>
            </div>
          </div>
          <h3>Источник каждой таблицы</h3>
          <DataTable
            headers={["Ряд", "Источник", "Факт, сумма", "Факт, количество", "Прогноз, сумма", "Прогноз, количество"]}
            rows={rows.map((row) => [
              row.label,
              SOURCE_LABEL[row.source],
              compact(row.fact_sum),
              compact(row.fact_qty),
              compact(row.forecast_sum),
              compact(row.forecast_qty),
            ])}
          />
        </>
      )}
    </div>
  );
}

export function ForecastPage({ selection, setSelection }: { selection: Selection; setSelection: (value: Selection) => void }) {
  const [table, setTable] = useState<(typeof SERIES)[number]["key"]>("sales");
  const [bounds, setBounds] = useState<Bounds | null>(null);
  const [query, setQuery] = useState("");
  const [names, setNames] = useState<{ name: string; rows: number }[]>([]);
  const [result, setResult] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const source = selection.sources[table];

  useEffect(() => {
    api<Bounds>(`/api/bounds?table=${table}&source=${source}`)
      .then((value) => {
        setBounds(value);
        const start = clampDate(selection.forecastStart, value.min_date);
        const end = selection.forecastEnd < start ? start : selection.forecastEnd;
        if (start !== selection.forecastStart || end !== selection.forecastEnd) {
          setSelection({ ...selection, forecastStart: start, forecastEnd: end });
        }
      })
      .catch((reason: ApiError) => setError(reason.message));
  }, [table, source]);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      api<{ items: { name: string; rows: number }[] }>(`/api/nomenclature?table=${table}&source=${source}&q=${encodeURIComponent(query)}`)
        .then((body) => setNames(body.items))
        .catch(() => setNames([]));
    }, 250);
    return () => window.clearTimeout(handle);
  }, [table, source, query]);

  useEffect(() => {
    const params = new URLSearchParams({
      table,
      source,
      start: selection.forecastStart,
      end: selection.forecastEnd,
      nomenclature: selection.nomenclature,
      fact_months: String(selection.factMonths),
      model: selection.model,
    });
    api<Summary>(`/api/forecast?${params}`)
      .then((body) => {
        setResult(body);
        setError("");
      })
      .catch((reason: ApiError) => setError(reason.message));
  }, [table, source, selection.forecastStart, selection.forecastEnd, selection.nomenclature, selection.factMonths, selection.model]);

  return (
    <div className="stack">
      <h2>Разбор одного среза</h2>
      <p>Один ряд, одна номенклатура и один источник. Сумма и количество считаются вместе. Обзор показывает все три ряда без этих фильтров.</p>
      <div className="row">
        <label className="field">
          <span className="small">Ряд</span>
          <select value={table} onChange={(event) => setTable(event.target.value as typeof table)}>
            {SERIES.map((item) => (
              <option key={item.key} value={item.key}>{item.label}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="small">Источник</span>
          <select
            value={source}
            onChange={(event) => setSelection({ ...selection, sources: { ...selection.sources, [table]: event.target.value as Source } })}
          >
            <option value="asufp">АСУФП</option>
            <option value="onec">1С</option>
          </select>
        </label>
        <label className="field">
          <span className="small">Модель</span>
          <select value={selection.model} onChange={(event) => setSelection({ ...selection, model: event.target.value })}>
            <option value="linear">Линейная регрессия</option>
            <option value="forest">Случайный лес</option>
            <option value="gbr">Градиентный бустинг</option>
            <option value="mlp">Нейросеть</option>
            <option value="holt">Хольт–Уинтерс</option>
            <option value="boost">Бустинг по номеру месяца</option>
            <option value="naive">Сезонный наивный</option>
          </select>
        </label>
      </div>
      <label className="field">
        <span className="small">Номенклатура</span>
        <input className="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Поиск номенклатуры" />
      </label>
      <div className="row">
        <button type="button" className={selection.nomenclature === "" ? "pill active" : "pill"} onClick={() => setSelection({ ...selection, nomenclature: "" })}>
          Вся номенклатура
        </button>
        {names.map((item) => (
          <button
            key={item.name}
            type="button"
            className={selection.nomenclature === item.name ? "pill active" : "pill"}
            onClick={() => setSelection({ ...selection, nomenclature: item.name })}
          >
            {item.name}
          </button>
        ))}
      </div>
      <div className="field">
        <span className="small">Период прогноза</span>
        <PeriodPicker
          start={selection.forecastStart}
          end={selection.forecastEnd}
          min={bounds?.min_date || (source === "onec" ? "2025-09-01" : "2018-01-01")}
          onChange={(start, end) => setSelection({ ...selection, forecastStart: start, forecastEnd: end })}
        />
      </div>
      {bounds?.source_mode === "date" && (
        <p className="small">В таблице пока нет колонки источника. АСУФП — строки до 1 сентября 2025, 1С — с этой даты.</p>
      )}
      {error && <div className="callout warn">{error}</div>}
      {result && !result.empty && (
        <>
          <div className="grid-2">
            <div className="stack">
              <h3>Сумма, {result.nomenclature}</h3>
              <LineChart
                categories={axisLabels(result.sum_points.map((point) => point.month))}
                name="Сумма, тыс. BYN"
                values={result.sum_points.map((point) => point.value / 1000)}
                unit="тыс. BYN"
              />
              <p className="small">Ось X: месяц периода. Ось Y: сумма, тыс. BYN. Источник: {SOURCE_LABEL[source]}.</p>
            </div>
            <div className="stack">
              <h3>Количество, {result.nomenclature}</h3>
              <LineChart
                categories={axisLabels(result.qty_points.map((point) => point.month))}
                name="Количество, тыс. ед."
                values={result.qty_points.map((point) => point.value / 1000)}
                unit="тыс. ед."
              />
              <p className="small">Ось X: месяц периода. Ось Y: количество, тыс. единиц.</p>
            </div>
          </div>
          <p>
            {result.nomenclature}, {result.label.toLowerCase()}, {SOURCE_LABEL[source]}, {modelLabel(selection.model)}, {formatRu(result.forecast_start)} — {formatRu(result.forecast_end)}: сумма {compact(result.forecast_sum)} BYN, количество {compact(result.forecast_qty)}. На отложенных трёх месяцах сумма: MAPE {percent(result.mape_sum)}, MAE {metric(result.mae_sum)}, RMSE {metric(result.rmse_sum)}, R² {metric(result.r2_sum, 3)}. Количество: MAPE {percent(result.mape_qty)}, MAE {metric(result.mae_qty)}, RMSE {metric(result.rmse_qty)}, R² {metric(result.r2_qty, 3)}.
          </p>
        </>
      )}
      {result?.empty && <div className="callout">В выбранном источнике нет строк для этого среза.</div>}
    </div>
  );
}

export function DataPage({
  meta,
  selection,
  setSelection,
}: {
  meta: Meta;
  selection: Selection;
  setSelection: (value: Selection) => void;
}) {
  const [table, setTable] = useState(meta.tables[0]?.key || "sales");
  const [bounds, setBounds] = useState<Bounds | null>(null);
  const [start, setStart] = useState("2026-06-01");
  const [end, setEnd] = useState("2026-11-27");
  const current = meta.tables.find((item) => item.key === table) || meta.tables[0];
  const [picked, setPicked] = useState<string[]>(current.columns.map((column) => column.key));
  const [preview, setPreview] = useState<{ columns: Column[]; rows: Record<string, unknown>[] } | null>(null);
  const [error, setError] = useState("");
  const source = selection.sources[table as keyof Selection["sources"]];
  const sales = meta.user.role === "sales";

  useEffect(() => {
    const next = meta.tables.find((item) => item.key === table);
    if (next) setPicked(next.columns.map((column) => column.key));
  }, [table, meta.tables]);

  useEffect(() => {
    api<Bounds>(`/api/bounds?table=${table}&source=${source}`)
      .then((value) => {
        setBounds(value);
        setStart((prevStart) => {
          const from = clampDate(prevStart, value.min_date);
          setEnd((prevEnd) => (prevEnd < from ? from : prevEnd));
          return from;
        });
      })
      .catch((reason: ApiError) => setError(reason.message));
  }, [table, source]);

  async function load() {
    setError("");
    const params = new URLSearchParams({ table, source, start, end });
    if (!sales) params.set("columns", picked.join(","));
    try {
      setPreview(await api(`/api/preview?${params}`));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось прочитать таблицу");
    }
  }

  return (
    <div className="stack">
      <h2>{sales ? "Таблицы" : "Выборка данных"}</h2>
      <p className="muted">Колонки в DWH общие. Источник у таблицы один: 1С или АСУФП. Курсы валют доступны администратору и суперадмину.</p>
      <DataTable
        headers={["Источник", "Учёт с", "Что выгружается в DWH"]}
        rows={[
          ["АСУФП", "примерно с 2018 года", "Продажи, склады, заявки, производство и курсы"],
          ["1С", "1 сентября 2025", "Те же таблицы отдельным источником"],
        ]}
      />
      <div className="row">
        <label className="field">
          <span className="small">Таблица</span>
          <select value={table} onChange={(event) => setTable(event.target.value)}>
            {meta.tables.map((item) => (
              <option key={item.key} value={item.key}>{item.label}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="small">Источник</span>
          <select
            value={source}
            onChange={(event) =>
              setSelection({ ...selection, sources: { ...selection.sources, [table]: event.target.value as Source } })
            }
          >
            <option value="asufp">АСУФП</option>
            <option value="onec">1С</option>
          </select>
        </label>
        {!sales && <button type="button" className="btn primary" onClick={load}>Показать выборку</button>}
      </div>
      <div className="field">
        <span className="small">Период анализа</span>
        <PeriodPicker
          start={start}
          end={end}
          min={bounds?.min_date || "2018-01-01"}
          onChange={(from, to) => {
            setStart(from);
            setEnd(to);
          }}
        />
      </div>
      {!sales && (
        <div className="checks">
          {current.columns.map((column) => (
            <label key={column.key}>
              <input
                type="checkbox"
                checked={picked.includes(column.key)}
                onChange={(event) =>
                  setPicked((items) => (event.target.checked ? [...items, column.key] : items.filter((item) => item !== column.key)))
                }
              />
              {column.label}
            </label>
          ))}
        </div>
      )}
      {table === "rates" && (
        <div className="callout">
          <strong>Курсы не прогнозируются</strong>
          Таблица связывает валюту документа с BYN. Её видят администратор и суперадмин.
        </div>
      )}
      {bounds?.source_mode === "date" && (
        <p className="small">Колонки источника в DWH ещё нет. Деление идёт по дате документа: до 1 сентября 2025 — АСУФП, дальше — 1С.</p>
      )}
      {error && <div className="callout warn">{error}</div>}
      {sales && <button type="button" className="btn primary" onClick={load}>Показать</button>}
      {preview && (
        <DataTable
          headers={preview.columns.map((column) => column.label)}
          rows={preview.rows.map((row) => preview.columns.map((column) => cell(row[column.key])))}
        />
      )}
    </div>
  );
}

export function SqlPage() {
  const [query, setQuery] = useState(
    `select nomenclature as "наименование", sum(amount_in_units) as "количество"\nfrom iceberg.db.realisation\ngroup by nomenclature\norder by nomenclature`,
  );
  const [result, setResult] = useState<{ columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [error, setError] = useState("");

  async function run() {
    setError("");
    try {
      setResult(await api("/api/sql", { method: "POST", body: JSON.stringify({ query }) }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Запрос не выполнен");
    }
  }

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2>SQL к Trino</h2>
        <button type="button" className="btn primary" onClick={run}>Выполнить</button>
      </div>
      <p className="muted">Один SELECT. Запись в таблицы DWH из этого окна закрыта.</p>
      <textarea value={query} onChange={(event) => setQuery(event.target.value)} />
      {error && <div className="callout warn">{error}</div>}
      {result && (
        <DataTable
          headers={result.columns}
          rows={result.rows.map((row) => result.columns.map((column) => cell(row[column])))}
        />
      )}
    </div>
  );
}

type TrainRun = {
  series: string;
  source: string;
  model: string;
  mape_sum: number | null;
  mape_qty: number | null;
  mae_sum: number | null;
  mae_qty: number | null;
  rmse_sum: number | null;
  rmse_qty: number | null;
  r2_sum: number | null;
  r2_qty: number | null;
};

export function TrainPage({ selection, setSelection }: { selection: Selection; setSelection: (value: Selection) => void }) {
  const [table, setTable] = useState<(typeof SERIES)[number]["key"]>("sales");
  const [bounds, setBounds] = useState<Bounds | null>(null);
  const [runs, setRuns] = useState<TrainRun[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const source = selection.sources[table];

  useEffect(() => {
    api<{ runs: typeof runs }>("/api/train").then((body) => setRuns(body.runs)).catch(() => setRuns([]));
  }, []);

  useEffect(() => {
    api<Bounds>(`/api/bounds?table=${table}&source=${source}`)
      .then(setBounds)
      .catch((reason: ApiError) => setError(reason.message));
  }, [table, source]);

  async function train() {
    setError("");
    setNote("");
    try {
      const body = await api<TrainRun & { runs: TrainRun[] }>("/api/train", {
        method: "POST",
        body: JSON.stringify({ table, source, model: selection.model, nomenclature: selection.nomenclature || null }),
      });
      setRuns(body.runs);
      setNote(
        `Обучение завершено. Сумма: MAPE ${percent(body.mape_sum)}, MAE ${metric(body.mae_sum)}, RMSE ${metric(body.rmse_sum)}, R² ${metric(body.r2_sum, 3)}. Количество: MAPE ${percent(body.mape_qty)}, MAE ${metric(body.mae_qty)}, RMSE ${metric(body.rmse_qty)}, R² ${metric(body.r2_qty, 3)}.`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Обучение не выполнено");
    }
  }

  return (
    <div className="stack">
      <h2>Обучение и настройка модели</h2>
      <p className="muted">На выбранный ряд и один источник учатся две величины: сумма в BYN и количество. Курсы в обучение не подаются.</p>
      <div className="row">
        <label className="field">
          <span className="small">Ряд</span>
          <select value={table} onChange={(event) => setTable(event.target.value as typeof table)}>
            {SERIES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
          </select>
        </label>
        <label className="field">
          <span className="small">Источник</span>
          <select
            value={source}
            onChange={(event) => setSelection({ ...selection, sources: { ...selection.sources, [table]: event.target.value as Source } })}
          >
            <option value="asufp">АСУФП</option>
            <option value="onec">1С</option>
          </select>
        </label>
        <label className="field">
          <span className="small">Модель</span>
          <select value={selection.model} onChange={(event) => setSelection({ ...selection, model: event.target.value })}>
            <option value="linear">Линейная регрессия</option>
            <option value="forest">Случайный лес</option>
            <option value="gbr">Градиентный бустинг</option>
            <option value="mlp">Нейросеть</option>
            <option value="holt">Хольт–Уинтерс</option>
            <option value="boost">Бустинг по номеру месяца</option>
            <option value="naive">Сезонный наивный</option>
          </select>
        </label>
      </div>
      <PeriodPicker
        start={selection.forecastStart}
        end={selection.forecastEnd}
        min={bounds?.min_date || "2018-01-01"}
        onChange={(start, end) => setSelection({ ...selection, forecastStart: start, forecastEnd: end })}
      />
      <button type="button" className="btn primary" onClick={train}>Обучить сумму и количество</button>
      {note && <div className="callout">{note}</div>}
      {error && <div className="callout warn">{error}</div>}
      <DataTable
        headers={["Ряд", "Источник", "Модель", "MAPE суммы", "MAE суммы", "RMSE суммы", "R² суммы", "MAPE количества", "MAE количества", "RMSE количества", "R² количества"]}
        rows={runs.map((run) => [
          labelOf(run.series),
          SOURCE_LABEL[run.source as Source] || run.source,
          modelLabel(run.model),
          percent(run.mape_sum),
          metric(run.mae_sum),
          metric(run.rmse_sum),
          metric(run.r2_sum, 3),
          percent(run.mape_qty),
          metric(run.mae_qty),
          metric(run.rmse_qty),
          metric(run.r2_qty, 3),
        ])}
      />
      <p className="small">Метрики считаются на последних трёх месяцах факта, которые модель не видела. Числа масштабируются, как в Final.py. На ряде короче 80 месяцев у леса меньше порог листа, иначе он предсказывает только среднее.</p>
    </div>
  );
}

export function AccessPage({ roles }: { roles: { key: Role; label: string }[] }) {
  const [users, setUsers] = useState<{ login: string; role: Role; active: boolean }[]>([]);
  const [login, setLogin] = useState("");
  const [role, setRole] = useState<Role>("sales");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  async function reload() {
    const body = await api<{ users: { login: string; role: Role; active: boolean }[] }>("/api/users");
    setUsers(body.users);
  }

  useEffect(() => {
    reload().catch((reason: ApiError) => setError(reason.message));
  }, []);

  async function add() {
    setError("");
    try {
      await api("/api/users", { method: "POST", body: JSON.stringify({ login, role }) });
      setLogin("");
      await reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось добавить");
    }
  }

  async function save(item: { login: string; role: Role; active: boolean }) {
    setError("");
    try {
      await api(`/api/users/${encodeURIComponent(item.login)}`, {
        method: "PATCH",
        body: JSON.stringify({ role: item.role, active: item.active }),
      });
      await reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось сохранить");
    }
  }

  const visible = users.filter((item) => item.login.includes(query.trim().toLowerCase()));

  return (
    <div className="stack">
      <h2>Права доменных пользователей</h2>
      <p>Суперадмин указывает учётную запись, которая уже есть в домене, и ставит роль. Пароль в PostgreSQL не пишется.</p>
      <DataTable
        headers={["Контейнер", "База", "Таблица"]}
        rows={[["salespilot-postgres", "salespilot", "app_user"]]}
      />
      <div className="row">
        <label className="field">
          <span className="small">Учётная запись домена</span>
          <input value={login} onChange={(event) => setLogin(event.target.value)} placeholder="user@company.local" />
        </label>
        <label className="field">
          <span className="small">Роль</span>
          <select value={role} onChange={(event) => setRole(event.target.value as Role)}>
            {roles.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
          </select>
        </label>
        <button type="button" className="btn primary" onClick={add}>Добавить</button>
      </div>
      {error && <div className="callout warn">{error}</div>}
      <input className="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Найти учётную запись" />
      <DataTable
        headers={["Учётная запись", "Роль", "Активен"]}
        rows={visible.map((item) => [
          item.login,
          roles.find((entry) => entry.key === item.role)?.label || item.role,
          item.active ? "да" : "нет",
        ])}
      />
      <h3>Сменить роль</h3>
      {visible.map((item) => (
        <div className="row" key={item.login}>
          <span style={{ minWidth: 220 }}>{item.login}</span>
          <select
            value={item.role}
            onChange={(event) => save({ ...item, role: event.target.value as Role })}
          >
            {roles.map((entry) => <option key={entry.key} value={entry.key}>{entry.label}</option>)}
          </select>
          <label>
            <input type="checkbox" checked={item.active} onChange={(event) => save({ ...item, active: event.target.checked })} /> активен
          </label>
        </div>
      ))}
    </div>
  );
}

function DataTable({ headers, rows }: { headers: string[]; rows: string[][] }) {
  if (headers.length === 0) return null;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>{row.map((value, cellIndex) => <td key={headers[cellIndex] || cellIndex}>{value}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function labelOf(key: string): string {
  return SERIES.find((item) => item.key === key)?.label || key;
}

function modelLabel(model: string): string {
  if (model === "holt") return "Хольт–Уинтерс";
  if (model === "boost") return "Бустинг по номеру месяца";
  if (model === "linear") return "Линейная регрессия";
  if (model === "forest") return "Случайный лес";
  if (model === "gbr") return "Градиентный бустинг";
  if (model === "mlp") return "Нейросеть";
  return "Сезонный наивный";
}
