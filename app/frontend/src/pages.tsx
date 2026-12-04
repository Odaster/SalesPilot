import { useEffect, useState } from "react";
import { ApiError, Bounds, Column, Meta, Overview, Role, Source, Summary, api } from "./api";
import type { Selection } from "./App";
import { BarChart, LineChart, MonthRange, PeriodPicker, PieChart, axisLabels } from "./components";
import { cell, clampDate, compact, formatRu, formatStamp, metric, percent } from "./format";

const SOURCE_LABEL: Record<Source, string> = { asufp: "АСУФП", onec: "1С" };
const SERIES = [
  { key: "sales", label: "Продажи" },
  { key: "requests", label: "Заявки" },
  { key: "production", label: "Производство" },
] as const;

export function OverviewPage({ selection, setSelection }: { selection: Selection; setSelection: (value: Selection) => void }) {
  const [table, setTable] = useState<(typeof SERIES)[number]["key"]>("sales");
  const [bundle, setBundle] = useState<Overview | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const source = selection.sources[table];

  useEffect(() => {
    const params = new URLSearchParams({
      table,
      fact_start: selection.factStart,
      fact_end: selection.factEnd,
      sales_source: selection.sources.sales,
      requests_source: selection.sources.requests,
      production_source: selection.sources.production,
      forecast_start: selection.forecastStart,
      forecast_end: selection.forecastEnd,
    });
    setError("");
    setLoading(true);
    api<Overview>(`/api/overview?${params}`)
      .then((body) => setBundle(body))
      .catch((reason: ApiError) => {
        setBundle(null);
        setError(reason.message);
      })
      .finally(() => setLoading(false));
  }, [table, source, selection.factStart, selection.factEnd, selection.forecastStart, selection.forecastEnd, selection.sources]);

  const labels = bundle ? axisLabels(bundle.months) : [];

  return (
    <div className="stack">
      <h2>Сводка для планёрки</h2>
      <div className="row">
        <label className="field">
          <span className="small">Таблица прогноза</span>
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
      </div>
      <p className="muted">
        У каждой из трёх таблиц десять графиков: восемь — факт и прогноз одной модели, два последних — факт и все четыре модели вместе. Период прогноза {formatRu(selection.forecastStart)} — {formatRu(selection.forecastEnd)} задаётся на вкладке «Прогноз».
      </p>
      {error && <div className="callout warn">{error}</div>}
      {loading && <p className="small">Считаю прогноз четырёх моделей…</p>}
      {bundle && !bundle.empty && (
        <div className="stack">
          <div className="field">
            <span className="small">Период факта</span>
            <MonthRange
              start={selection.factStart}
              end={selection.factEnd}
              min="2018-01-01"
              onChange={(factStart, factEnd) => setSelection({ ...selection, factStart, factEnd })}
            />
          </div>
          <h3>{bundle.label}, {SOURCE_LABEL[bundle.source]}</h3>
          <p className="small">
            Факт за период {compact(bundle.fact_total_sum)} BYN и {compact(bundle.fact_total_qty)} ед. Синяя линия — факт. Цветная линия — прогноз выбранной модели, он лежит только на месяцах прогноза.
          </p>
          <div className="grid-2">
            {bundle.models.map((model) => (
              <div key={model.model} className="stack" style={{ gridColumn: "1 / -1" }}>
                <div className="grid-2">
                  <div className="stack">
                    <h3>{modelLabel(model.model)}: сумма</h3>
                    <LineChart
                      zoom
                      tall
                      categories={labels}
                      unit="тыс. BYN"
                      lines={overlayLines(bundle.fact_sum, model.sum, modelLabel(model.model), MODEL_COLOR[model.model])}
                    />
                  </div>
                  <div className="stack">
                    <h3>{modelLabel(model.model)}: количество</h3>
                    <LineChart
                      zoom
                      tall
                      categories={labels}
                      unit="тыс. ед."
                      lines={overlayLines(bundle.fact_qty, model.qty, modelLabel(model.model), MODEL_COLOR[model.model])}
                    />
                  </div>
                </div>
              </div>
            ))}
            <div className="stack">
              <h3>Все модели: сумма</h3>
              <LineChart zoom tall categories={labels} unit="тыс. BYN" lines={allLines(bundle, "sum")} />
            </div>
            <div className="stack">
              <h3>Все модели: количество</h3>
              <LineChart zoom tall categories={labels} unit="тыс. ед." lines={allLines(bundle, "qty")} />
            </div>
          </div>
        </div>
      )}
      {bundle?.empty && <div className="callout">В выбранной таблице нет строк для графика.</div>}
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
  const [view, setView] = useState<"nomenclature" | "country">("nomenclature");
  const [countryRows, setCountryRows] = useState<{ country: string; nomenclature: string; qty: number; total_byn: number }[]>([]);
  const [drug, setDrug] = useState("");
  const [drugQuery, setDrugQuery] = useState("");
  const [drugOpen, setDrugOpen] = useState(false);
  const [pickedCountry, setPickedCountry] = useState("");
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
      fact_months: "12",
      model: selection.model,
    });
    api<Summary>(`/api/forecast?${params}`)
      .then((body) => {
        setResult(body);
        setError("");
      })
      .catch((reason: ApiError) => setError(reason.message));
  }, [table, source, selection.forecastStart, selection.forecastEnd, selection.nomenclature, selection.model]);

  useEffect(() => {
    if (view !== "country") return;
    const params = new URLSearchParams({
      table,
      source,
      start: selection.forecastStart,
      end: selection.forecastEnd,
    });
    api<{ rows: { country: string; nomenclature: string; qty: number; total_byn?: number }[] }>(`/api/countries?${params}`)
      .then((body) => {
        setCountryRows(body.rows.map((row) => ({ ...row, total_byn: row.total_byn || 0 })));
        setError("");
      })
      .catch((reason: ApiError) => setError(reason.message));
  }, [view, table, source, selection.forecastStart, selection.forecastEnd]);

  const drugs = drugsFor(countryRows);
  const needle = drugQuery.trim().toLowerCase();
  const found = (needle ? drugs.filter((item) => item.name.toLowerCase().includes(needle)) : drugs).slice(0, 20);
  const shown = countryRows.filter((row) => !drug || row.nomenclature === drug);
  const activeCountry = pickedCountry && shown.some((row) => row.country === pickedCountry) ? pickedCountry : "";
  const visible = activeCountry ? shown.filter((row) => row.country === activeCountry) : shown;
  const slices = countryTotals(visible);
  const sumSlices = countrySums(visible);
  const bar = countryBars(visible, "");

  function resetCountries() {
    setPickedCountry("");
    setDrug("");
    setDrugQuery("");
  }

  return (
    <div className="stack">
      <h2>Разбор одного среза</h2>
      <p>Один ряд и один источник. Показатель можно смотреть по номенклатуре или по странам.</p>
      <div className="row">
        <button type="button" className={view === "nomenclature" ? "pill active" : "pill"} onClick={() => setView("nomenclature")}>По номенклатуре</button>
        <button type="button" className={view === "country" ? "pill active" : "pill"} onClick={() => setView("country")}>По странам</button>
      </div>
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
        {view === "nomenclature" && (
          <label className="field">
            <span className="small">Модель</span>
            <ModelSelect value={selection.model} onChange={(model) => setSelection({ ...selection, model })} />
          </label>
        )}
      </div>
      {view === "nomenclature" && (
        <>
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
        </>
      )}
      {view === "country" && (
        <label className="field suggest">
          <span className="small">Номенклатура</span>
          <input
            className="search"
            value={drugQuery}
            placeholder="Поиск номенклатуры"
            onChange={(event) => {
              setDrugQuery(event.target.value);
              setDrugOpen(true);
            }}
            onFocus={() => setDrugOpen(true)}
            onBlur={() => window.setTimeout(() => setDrugOpen(false), 150)}
          />
          {drugOpen && (
            <div className="suggest-list" role="listbox">
              <button type="button" onMouseDown={(event) => event.preventDefault()} onClick={() => { setDrug(""); setDrugQuery(""); setDrugOpen(false); }}>
                Все препараты
              </button>
              {found.map((item) => (
                <button
                  key={item.name}
                  type="button"
                  className={drug === item.name ? "active" : ""}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => { setDrug(item.name); setDrugQuery(item.name); setDrugOpen(false); }}
                >
                  {item.name}
                </button>
              ))}
              {found.length === 0 && <p className="small">Ничего не найдено</p>}
            </div>
          )}
        </label>
      )}
      <div className="field">
        <span className="small">Период прогноза</span>
        <PeriodPicker
          start={selection.forecastStart}
          end={selection.forecastEnd}
          min={bounds?.min_date || "2018-01-01"}
          onChange={(start, end) => setSelection({ ...selection, forecastStart: start, forecastEnd: end })}
        />
      </div>
      {bounds?.source_mode === "missing" && (
        <p className="small">В таблице нет ключа source_system. Источник задаётся кодом ASYFP или 1C при загрузке, не датой документа.</p>
      )}
      {error && <div className="callout warn">{error}</div>}
      {view === "country" && (slices.length > 0 || sumSlices.length > 0) && (
        <div className="stack">
          <div className="row spread">
            <h3>Доля стран{drug ? `: ${drug}` : ""}{activeCountry ? `, ${activeCountry}` : ""}</h3>
            <div className="chart-tools">
              <button type="button" data-tip="Показать все страны" title="Показать все страны" aria-label="Сбросить" onClick={resetCountries}>
                <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M47 18.9h9.8V8.7M56.3 20.1C52.1 9 40.5.6 26.8 2.1 12.6 3.7 1.6 16.2 2.1 30.6M13 41.1H3.1v10.2M3.7 39.9c4.2 11.1 15.8 19.5 29.5 18 14.2-1.6 25.2-14.1 24.7-28.5" /></svg>
              </button>
            </div>
          </div>
          <div className="grid-2">
            <div className="stack">
              <h3>По количеству</h3>
              <PieChart slices={slices.map((item) => ({ name: item.name, value: item.qty }))} unit="ед." onSelect={setPickedCountry} />
              <p className="small">При наведении: страна, доля и количество. Нажатие на сектор оставляет эту страну.</p>
            </div>
            <div className="stack">
              <h3>По сумме</h3>
              <PieChart slices={sumSlices} unit="BYN" onSelect={setPickedCountry} />
              <p className="small">Та же доля стран, но по сумме в BYN. Значок сверху возвращает все страны.</p>
            </div>
          </div>
          <div className="stack">
            <h3>Количество по странам, тыс. ед.{drug ? `: ${drug}` : ""}</h3>
            <BarChart zoom tall axisName="Страна" categories={bar.categories} name={drug || activeCountry || "Все препараты"} values={bar.values} unit="тыс. ед." />
            <p className="small">
              {drug
                ? `Столбцы — количество «${drug}»${activeCountry ? ` в стране ${activeCountry}` : " по всем странам"}.`
                : "Столбцы — количество по странам. Выберите препарат в поиске, и диаграмма построит только его."}
            </p>
          </div>
        </div>
      )}
      {view === "country" && slices.length === 0 && sumSlices.length === 0 && !error && (
        <div className="callout">{drug ? "По этому препарату в выбранном периоде нет количества." : "В выбранном периоде нет строк со страной."}</div>
      )}
      {view === "nomenclature" && result && !result.empty && (
        <>
          <div className="grid-2">
            <div className="stack">
              <h3>Сумма, {result.nomenclature}</h3>
              <LineChart
                zoom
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
                zoom
                categories={axisLabels(result.qty_points.map((point) => point.month))}
                name="Количество, тыс. ед."
                values={result.qty_points.map((point) => point.value / 1000)}
                unit="тыс. ед."
              />
              <p className="small">Ось X: месяц периода. Ось Y: количество, тыс. единиц.</p>
            </div>
          </div>
          <p>
            {result.nomenclature}, {result.label.toLowerCase()}, {SOURCE_LABEL[source]}, {modelLabel(selection.model)}, {formatRu(result.forecast_start)} — {formatRu(result.forecast_end)}: сумма {compact(result.forecast_sum)} BYN, количество {compact(result.forecast_qty)}. На отложенных трёх месяцах сумма: MAPE {percent(result.mape_sum)}, MAE {metric(result.mae_sum)}, RMSE {metric(result.rmse_sum)}, R² {metric(result.r2_sum, 3)}. Количество: MAPE {percent(result.mape_qty)}, MAE {metric(result.mae_qty)}, RMSE {metric(result.rmse_qty)}, R² {metric(result.r2_qty, 3)}. {scoreNote(result.history_months, result.r2_sum, result.r2_qty)}
          </p>
        </>
      )}
      {view === "nomenclature" && result?.empty && <div className="callout">В выбранном источнике нет строк для этого среза.</div>}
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
  const [sourceStarts, setSourceStarts] = useState<{ asufp: string; onec: string }>({ asufp: "", onec: "" });
  const source = selection.sources[table as keyof Selection["sources"]];
  const sales = meta.user.role === "sales";

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api<Bounds>("/api/bounds?table=sales&source=asufp").catch(() => null),
      api<Bounds>("/api/bounds?table=sales&source=onec").catch(() => null),
    ]).then(([asufp, onec]) => {
      if (cancelled) return;
      setSourceStarts({
        asufp: asufp?.max_date ? asufp.min_date : "",
        onec: onec?.max_date ? onec.min_date : "",
      });
    });
    return () => {
      cancelled = true;
    };
  }, []);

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
          ["АСУФП", sourceStarts.asufp ? formatRu(sourceStarts.asufp) : "нет записей в продажах", "Продажи, склады, заявки, производство и курсы"],
          ["1С", sourceStarts.onec ? formatRu(sourceStarts.onec) : "нет записей в продажах", "Те же таблицы отдельным источником"],
        ]}
      />
      <div className={`source-banner ${source}`}>
        <strong>{source === "asufp" ? "Открыт источник АСУФП" : "Открыт источник 1С"}</strong>
        {source === "asufp"
          ? "В таблице только строки с кодом ASYFP. Документы 1С в эту выборку не попадают."
          : "В таблице только строки с кодом 1C. Документы АСУФП в эту выборку не попадают."}
      </div>
      <div className="row row-end">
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
        <button type="button" className="btn primary" onClick={load}>{sales ? "Показать" : "Показать выборку"}</button>
      </div>
      <div className="field">
        <span className="small">Период</span>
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
      {bounds?.source_mode === "missing" && (
        <p className="small">В таблице нет ключа source_system. Источник задаётся кодом ASYFP или 1C при загрузке, не датой документа.</p>
      )}
      {error && <div className="callout warn">{error}</div>}
      {preview && (
        <>
          <p className="small">Показано {preview.rows.length} строк, не больше 500. Таблица крутится вниз и вправо, шапка остаётся на месте.</p>
          <DataTable
            headers={preview.columns.map((column) => column.label)}
            rows={preview.rows.map((row) => preview.columns.map((column) => cell(row[column.key])))}
          />
        </>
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
  mape_country_sum: number | null;
  mape_country_qty: number | null;
  trained_at: string | null;
};

type TrainResult = {
  results: TrainRun[];
  runs: TrainRun[];
  trained_on: "rows" | "months";
  history_months: number;
  document_rows: number | null;
  truncated: boolean;
  learn_rows: number | null;
  test_rows: number | null;
  learn_start: string | null;
  learn_end: string | null;
  test_start: string | null;
  test_end: string | null;
  country_count?: number;
};

export function TrainPage({ selection, setSelection }: { selection: Selection; setSelection: (value: Selection) => void }) {
  const [table, setTable] = useState<(typeof SERIES)[number]["key"]>("sales");
  const [bounds, setBounds] = useState<Bounds | null>(null);
  const [runs, setRuns] = useState<TrainRun[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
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
    setBusy(true);
    try {
      const body = await api<TrainResult>("/api/train", {
        method: "POST",
        body: JSON.stringify({
          table,
          source,
          nomenclature: selection.nomenclature || null,
          start: selection.trainStart,
          end: selection.trainEnd,
        }),
      });
      setRuns(body.runs);
      setNote(trainNote(body));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Обучение не выполнено");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <h2>Обучение и настройка модели</h2>
      <p className="muted">
        Период ниже — это окно данных. Одна кнопка учит сразу четыре модели: линейную регрессию, случайный лес, градиентный бустинг и нейросеть. Сумма, количество и страна учатся вместе на строках документов. Learn — все месяцы, кроме трёх последних, Test — эти три месяца. Метрики всех четырёх моделей попадают в таблицу.
      </p>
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
      </div>
      <div className="field">
        <span className="small">Период данных для обучения</span>
        <PeriodPicker
          start={selection.trainStart}
          end={selection.trainEnd}
          min={bounds?.min_date || "2018-01-01"}
          onChange={(start, end) => setSelection({ ...selection, trainStart: start, trainEnd: end })}
        />
      </div>
      {bounds?.max_date && (
        <button
          type="button"
          className="btn"
          onClick={() => setSelection({ ...selection, trainStart: bounds.min_date, trainEnd: bounds.max_date || bounds.min_date })}
        >
          Весь доступный период источника
        </button>
      )}
      <button type="button" className="btn primary" disabled={busy} onClick={train}>
        {busy ? "Идёт обучение четырёх моделей…" : "Обучить четыре модели"}
      </button>
      {note && <div className="callout">{note}</div>}
      {error && <div className="callout warn">{error}</div>}
      <div className="row spread">
        <h3>Журнал обучения</h3>
        <button
          type="button"
          className="btn"
          disabled={runs.length === 0}
          onClick={async () => {
            setError("");
            try {
              await api("/api/train", { method: "DELETE" });
              setRuns([]);
              setNote("Таблица обучения очищена.");
            } catch (reason) {
              setError(reason instanceof Error ? reason.message : "Не удалось очистить таблицу");
            }
          }}
        >
          Очистить таблицу
        </button>
      </div>
      <DataTable
        headers={["Дата обучения", "Ряд", "Источник", "Модель", "MAPE суммы", "MAE суммы", "RMSE суммы", "R² суммы", "MAPE количества", "MAE количества", "RMSE количества", "R² количества", "MAPE суммы по странам", "MAPE количества по странам"]}
        rows={[...runs]
          .sort((left, right) => (right.trained_at || "").localeCompare(left.trained_at || ""))
          .map((run) => [
            run.trained_at ? formatStamp(run.trained_at) : "—",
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
            percent(run.mape_country_sum),
            percent(run.mape_country_qty),
          ])}
      />
      <p className="small">
        MAPE, MAE и RMSE не бывают отрицательными. Отрицательным бывает R²: тогда модель на Test хуже, чем просто среднее по Test. На ряде короче двух лет процент ошибки на трёх точках легко оказывается около 10% и не показывает реальную точность. Лес на коротком ряде снижает порог листа, иначе он предсказывает только среднее.
      </p>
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
      <div className="table-wrap access-table">
        <table>
          <thead>
            <tr>
              <th>Учётная запись</th>
              <th>Роль</th>
              <th>Активен</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((item) => (
              <tr key={item.login}>
                <td>{item.login}</td>
                <td>
                  <select value={item.role} onChange={(event) => save({ ...item, role: event.target.value as Role })}>
                    {roles.map((entry) => <option key={entry.key} value={entry.key}>{entry.label}</option>)}
                  </select>
                </td>
                <td>
                  <input type="checkbox" checked={item.active} onChange={(event) => save({ ...item, active: event.target.checked })} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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

function countrySums(rows: { country: string; total_byn: number }[]): { name: string; value: number }[] {
  const totals = new Map<string, number>();
  rows.forEach((row) => totals.set(row.country, (totals.get(row.country) || 0) + row.total_byn));
  return [...totals.entries()].map(([name, value]) => ({ name, value })).sort((left, right) => right.value - left.value);
}

function countryTotals(rows: { country: string; qty: number }[]): { name: string; qty: number }[] {
  const totals = new Map<string, number>();
  rows.forEach((row) => totals.set(row.country, (totals.get(row.country) || 0) + row.qty));
  return [...totals.entries()].map(([name, qty]) => ({ name, qty })).sort((left, right) => right.qty - left.qty);
}

function drugsFor(rows: { nomenclature: string; qty: number }[]): { name: string; qty: number }[] {
  const totals = new Map<string, number>();
  rows.forEach((row) => totals.set(row.nomenclature, (totals.get(row.nomenclature) || 0) + row.qty));
  return [...totals.entries()].map(([name, qty]) => ({ name, qty })).sort((left, right) => right.qty - left.qty);
}

function countryBars(rows: { country: string; nomenclature: string; qty: number }[], drug: string): { categories: string[]; values: number[] } {
  const totals = new Map<string, number>();
  rows.filter((row) => !drug || row.nomenclature === drug).forEach((row) => {
    totals.set(row.country, (totals.get(row.country) || 0) + row.qty);
  });
  const ordered = [...totals.entries()].sort((left, right) => right[1] - left[1]);
  return { categories: ordered.map(([name]) => name), values: ordered.map(([, qty]) => qty / 1000) };
}

const FACT_COLOR = "#1d4e89";
const MODEL_COLOR: Record<string, string> = {
  linear: "#c2410c",
  forest: "#0f766e",
  gbr: "#7c3aed",
  mlp: "#be123c",
};

function thousands(values: (number | null)[]): (number | null)[] {
  return values.map((value) => (value == null ? null : value / 1000));
}

function overlayLines(fact: (number | null)[], forecast: (number | null)[], name: string, color: string) {
  return [
    { name: "Факт", values: thousands(fact), color: FACT_COLOR },
    { name, values: thousands(forecast), color },
  ];
}

function allLines(bundle: Overview, kind: "sum" | "qty") {
  const fact = kind === "sum" ? bundle.fact_sum : bundle.fact_qty;
  return [
    { name: "Факт", values: thousands(fact), color: FACT_COLOR },
    ...bundle.models.map((model) => ({
      name: modelLabel(model.model),
      values: thousands(kind === "sum" ? model.sum : model.qty),
      color: MODEL_COLOR[model.model] || "#111111",
    })),
  ];
}

function ModelSelect({ value, onChange }: { value: string; onChange: (model: string) => void }) {
  const current = value in MODEL_COLOR ? value : "linear";
  return (
    <select value={current} onChange={(event) => onChange(event.target.value)}>
      <option value="linear">Линейная регрессия</option>
      <option value="forest">Случайный лес</option>
      <option value="gbr">Градиентный бустинг</option>
      <option value="mlp">Нейросеть</option>
    </select>
  );
}

function scoreNote(months: number | undefined, r2Sum: number | null, r2Qty: number | null): string {
  const parts = [];
  if (months !== undefined && months < 24) {
    parts.push(`В ряде ${months} мес. На таком коротком ряде MAPE около 10% на трёх проверочных точках не является реальной точностью.`);
  }
  if ((r2Sum !== null && r2Sum < 0) || (r2Qty !== null && r2Qty < 0)) {
    parts.push("Отрицательный R² значит, что на проверке модель хуже среднего значения.");
  }
  return parts.join(" ");
}

function trainNote(body: TrainResult): string {
  const window = body.learn_start && body.test_end
    ? ` Learn ${formatRu(body.learn_start)} — ${formatRu(body.learn_end || body.learn_start)}, Test ${formatRu(body.test_start || body.test_end)} — ${formatRu(body.test_end)}.`
    : "";
  const size = ` Обучено на ${body.document_rows ?? 0} строках документов${body.truncated ? ", выборка обрезана на 250000 строк" : ""}. Learn ${body.learn_rows ?? 0} строк, Test ${body.test_rows ?? 0} строк.`;
  const metrics = body.results.map((item) => `${modelLabel(item.model)}: MAPE суммы ${percent(item.mape_sum)}, MAPE количества ${percent(item.mape_qty)}, по странам ${percent(item.mape_country_sum)} / ${percent(item.mape_country_qty)}.`).join(" ");
  return `Обучены четыре модели.${window}${size} ${metrics}`;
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
