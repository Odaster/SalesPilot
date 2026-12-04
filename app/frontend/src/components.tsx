import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { MONTHS, WEEKDAYS, formatRu, monthLabel, parseISO, toISO } from "./format";

export type ChartLine = { name: string; values: (number | null)[]; color: string };

export function LineChart({
  categories,
  name = "",
  values = [],
  unit,
  zoom = false,
  tall = false,
  lines,
}: {
  categories: string[];
  name?: string;
  values?: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
  lines?: ChartLine[];
}) {
  return <Chart kind="line" categories={categories} name={name} values={values} unit={unit} zoom={zoom} tall={tall} lines={lines} />;
}

export function BarChart({
  categories,
  name,
  values,
  unit,
  onSelect,
  zoom = false,
  tall = false,
  axisName,
}: {
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  onSelect?: (index: number) => void;
  zoom?: boolean;
  tall?: boolean;
  axisName?: string;
}) {
  return <Chart kind="bar" categories={categories} name={name} values={values} unit={unit} onSelect={onSelect} zoom={zoom} tall={tall} axisName={axisName} />;
}

function Chart({
  kind,
  categories,
  name,
  values,
  unit,
  zoom = false,
  tall = false,
  onSelect,
  axisName,
  lines,
}: {
  kind: "line" | "bar";
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
  onSelect?: (index: number) => void;
  axisName?: string;
  lines?: ChartLine[];
}) {
  const node = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const range = useRef({ start: 0, end: 100 });
  const history = useRef<{ start: number; end: number }[]>([]);
  const applying = useRef(false);

  useEffect(() => {
    if (!node.current) return;
    const chart = echarts.init(node.current);
    chartRef.current = chart;
    range.current = { start: 0, end: 100 };
    history.current = [];
    const series = lines
      ? lines.map((line) => ({
          name: line.name,
          type: "line" as const,
          data: line.values,
          smooth: true,
          connectNulls: false,
          showSymbol: categories.length <= 18,
          itemStyle: { color: line.color },
          lineStyle: { color: line.color, width: 2 },
        }))
      : [{
          name,
          type: kind,
          data: values,
          smooth: kind === "line",
          showSymbol: values.length <= 18,
          itemStyle: { borderRadius: kind === "bar" ? [4, 4, 0, 0] : 0 },
        }];
    const many = Boolean(lines && lines.length > 2);
    chart.setOption({
      animationDurationUpdate: 0,
      color: lines ? lines.map((line) => line.color) : ["#1d4e89"],
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: number | string | null) =>
          value == null || value === "" ? "—" : `${formatNumber(Number(value))} ${unit}`,
      },
      legend: many
        ? { type: "scroll", top: 0, left: 8, right: 8, textStyle: { color: "#5c6570" } }
        : { bottom: zoom ? 26 : 0, textStyle: { color: "#5c6570" } },
      dataZoom: zoom
        ? [
            { type: "inside", xAxisIndex: 0, start: 0, end: 100 },
            { type: "slider", xAxisIndex: 0, height: 18, bottom: 4, start: 0, end: 100 },
          ]
        : undefined,
      grid: {
        left: many ? 72 : 56,
        right: 16,
        top: many ? 44 : 16,
        bottom: zoom ? (many ? 56 : 92) : 48,
      },
      xAxis: { type: "category", name: axisName || (kind === "bar" ? "Ряд" : "Месяц"), data: categories, axisLabel: { color: "#5c6570" } },
      yAxis: {
        type: "value",
        name: unit,
        nameLocation: many ? "middle" : "end",
        nameGap: many ? 52 : 15,
        axisLabel: { color: "#5c6570" },
        nameTextStyle: { color: "#5c6570" },
      },
      series,
    });
    chart.on("datazoom", () => {
      if (applying.current) return;
      const zoomed = chart.getOption().dataZoom as { start?: number; end?: number }[] | undefined;
      const current = zoomed?.[0];
      if (!current) return;
      range.current = { start: Number(current.start ?? 0), end: Number(current.end ?? 100) };
    });
    if (onSelect) {
      chart.on("click", (params) => {
        if (typeof params.dataIndex === "number") onSelect(params.dataIndex);
      });
    }
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, [axisName, categories, kind, lines, name, onSelect, unit, values, zoom]);

  function applyZoom(start: number, end: number) {
    applying.current = true;
    range.current = { start, end };
    chartRef.current?.dispatchAction({ type: "dataZoom", dataZoomIndex: 0, start, end });
    chartRef.current?.dispatchAction({ type: "dataZoom", dataZoomIndex: 1, start, end });
    applying.current = false;
  }

  function zoomIn() {
    const current = range.current;
    history.current.push(current);
    const span = Math.max(8, (current.end - current.start) / 2);
    const middle = (current.start + current.end) / 2;
    applyZoom(Math.max(0, middle - span / 2), Math.min(100, middle + span / 2));
  }

  function zoomBack() {
    const previous = history.current.pop();
    if (previous) applyZoom(previous.start, previous.end);
  }

  function zoomReset() {
    history.current = [];
    applyZoom(0, 100);
  }

  return (
    <div className="chart-block">
      {zoom && (
        <div className="chart-tools">
          <button type="button" data-tip="Приблизить" title="Приблизить" aria-label="Приблизить" onClick={zoomIn}>
            <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M0 13.5h26.9M13.5 26.9V0M32.1 13.5H58V58H13.5V32.1" /></svg>
          </button>
          <button type="button" data-tip="Назад" title="Назад" aria-label="Назад" onClick={zoomBack}>
            <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M22 1.4 9.9 13.5 22.2 25.8M10.3 13.5H54.9V58H10.3V32" /></svg>
          </button>
          <button type="button" data-tip="Сбросить" title="Сбросить" aria-label="Сбросить" onClick={zoomReset}>
            <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M47 18.9h9.8V8.7M56.3 20.1C52.1 9 40.5.6 26.8 2.1 12.6 3.7 1.6 16.2 2.1 30.6M13 41.1H3.1v10.2M3.7 39.9c4.2 11.1 15.8 19.5 29.5 18 14.2-1.6 25.2-14.1 24.7-28.5" /></svg>
          </button>
        </div>
      )}
      <div className={tall ? "chart chart-tall" : "chart"} ref={node} />
    </div>
  );
}

const PIE_COLORS = ["#5470c6", "#91cc75", "#fac858", "#ee6666", "#73c0de", "#3ba272", "#fc8452", "#9a60b4", "#ea7ccc", "#3f6f9f", "#c47b2b", "#2f8f7a"];

export function PieChart({ slices, unit }: { slices: { name: string; value: number }[]; unit: string }) {
  const node = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const slicesRef = useRef(slices);
  slicesRef.current = slices;
  const [hidden, setHidden] = useState<string[]>([]);
  const signature = slices.map((slice) => `${slice.name}\t${slice.value}`).join("\n");

  useEffect(() => {
    setHidden([]);
  }, [signature]);

  useEffect(() => {
    if (!node.current) return;
    const chart = echarts.init(node.current);
    chartRef.current = chart;
    const current = slicesRef.current;
    const shown = current.filter((slice) => slice.value > 0 && !hidden.includes(slice.name));
    chart.setOption({
      tooltip: {
        trigger: "item",
        formatter: (item: { name?: string; percent?: number; value?: number }) =>
          `${item.name}<br/>${item.percent}%<br/>${formatNumber(Number(item.value || 0))} ${unit}`,
      },
      series: [
        {
          type: "pie",
          radius: ["42%", "76%"],
          center: ["50%", "50%"],
          data: shown.map((slice) => ({
            name: slice.name,
            value: slice.value,
            itemStyle: { color: PIE_COLORS[current.findIndex((item) => item.name === slice.name) % PIE_COLORS.length] },
          })),
          label: { show: false },
          labelLine: { show: false },
        },
      ],
    });
    const onResize = () => chart.resize();
    const observer = new ResizeObserver(onResize);
    observer.observe(node.current);
    window.addEventListener("resize", onResize);
    const frame = window.requestAnimationFrame(onResize);
    return () => {
      window.cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, [hidden, signature, unit]);

  function toggle(name: string) {
    setHidden((current) => (current.includes(name) ? current.filter((item) => item !== name) : [...current, name]));
  }

  return (
    <div className="pie-card">
      <div className="chart chart-pie" ref={node} />
      <div className="pie-side">
        <div className="chart-tools">
          <button type="button" data-tip="Показать все страны" title="Показать все страны" aria-label="Сбросить" onClick={() => setHidden([])}>
            <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M47 18.9h9.8V8.7M56.3 20.1C52.1 9 40.5.6 26.8 2.1 12.6 3.7 1.6 16.2 2.1 30.6M13 41.1H3.1v10.2M3.7 39.9c4.2 11.1 15.8 19.5 29.5 18 14.2-1.6 25.2-14.1 24.7-28.5" /></svg>
          </button>
        </div>
        <div className="pie-legend">
          {slices.map((slice, index) => {
            const off = hidden.includes(slice.name);
            return (
              <button key={slice.name} type="button" className={off ? "off" : ""} onClick={() => toggle(slice.name)}>
                <span className="pie-swatch" style={{ background: off ? "#c5ccd4" : PIE_COLORS[index % PIE_COLORS.length] }} />
                <span>{slice.name}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format(value);
}

export function axisLabels(months: string[]): string[] {
  return months.map(monthLabel);
}

export function MonthRange({
  start,
  end,
  min,
  onChange,
}: {
  start: string;
  end: string;
  min: string;
  onChange: (start: string, end: string) => void;
}) {
  const minDate = parseISO(min);
  const startDate = parseISO(start < min ? min : start);
  const endDate = parseISO(end < start ? start : end);
  const years = [];
  for (let year = minDate.getFullYear(); year <= 2050; year += 1) years.push(year);

  function emit(nextStart: Date, nextEnd: Date) {
    const startIso = toISO(new Date(nextStart.getFullYear(), nextStart.getMonth(), 1));
    const endIso = toISO(new Date(nextEnd.getFullYear(), nextEnd.getMonth(), 1));
    onChange(startIso < min ? min.slice(0, 8) + "01" : startIso, endIso < startIso ? startIso : endIso);
  }

  return (
    <div className="month-range">
      <span className="small">с</span>
      <select
        value={startDate.getMonth()}
        onChange={(event) => emit(new Date(startDate.getFullYear(), Number(event.target.value), 1), endDate)}
      >
        {MONTHS.map((label, index) => (
          <option key={label} value={index}>{label}</option>
        ))}
      </select>
      <select
        value={startDate.getFullYear()}
        onChange={(event) => emit(new Date(Number(event.target.value), startDate.getMonth(), 1), endDate)}
      >
        {years.map((year) => <option key={year} value={year}>{year}</option>)}
      </select>
      <span className="small">по</span>
      <select
        value={endDate.getMonth()}
        onChange={(event) => emit(startDate, new Date(endDate.getFullYear(), Number(event.target.value), 1))}
      >
        {MONTHS.map((label, index) => (
          <option key={label} value={index}>{label}</option>
        ))}
      </select>
      <select
        value={endDate.getFullYear()}
        onChange={(event) => emit(startDate, new Date(Number(event.target.value), endDate.getMonth(), 1))}
      >
        {years.map((year) => <option key={year} value={year}>{year}</option>)}
      </select>
    </div>
  );
}

export function PeriodPicker({
  start,
  end,
  min,
  onChange,
}: {
  start: string;
  end: string;
  min: string;
  onChange: (start: string, end: string) => void;
}) {
  const initial = parseISO(start < min ? min : start);
  const minDate = parseISO(min);
  const minIndex = minDate.getFullYear() * 12 + minDate.getMonth();
  const maxIndex = 2050 * 12 + 11;
  const [open, setOpen] = useState(false);
  const [phase, setPhase] = useState<"start" | "end">("start");
  const [cursorYear, setCursorYear] = useState(initial.getFullYear());
  const [cursorMonth, setCursorMonth] = useState(initial.getMonth());
  const [notice, setNotice] = useState("");
  const cursorIndex = cursorYear * 12 + cursorMonth;
  const years = [];
  for (let year = minDate.getFullYear(); year <= 2050; year += 1) years.push(year);

  function goTo(index: number) {
    const next = Math.min(maxIndex, Math.max(minIndex, index));
    setCursorYear(Math.floor(next / 12));
    setCursorMonth(next % 12);
  }

  function pick(day: string) {
    if (day < min) {
      setNotice(`Раньше ${formatRu(min)} выбрать нельзя: в выбранном источнике нет более ранних записей.`);
      return;
    }
    setNotice("");
    if (phase === "start") {
      onChange(day, day);
      setPhase("end");
      return;
    }
    const from = day < start ? day : start;
    const to = day < start ? start : day;
    onChange(from, to);
    setPhase("start");
    setOpen(false);
  }

  const cells = buildMonth(cursorYear, cursorMonth);

  return (
    <div className="stack">
      <div className="picker">
        <button type="button" className={open ? "picker-button open" : "picker-button"} onClick={() => setOpen((value) => !value)}>
          <span>
            {formatRu(start)} — {formatRu(end)}
          </span>
        </button>
        {open && (
          <div className="calendar">
            <div className="stack">
              <div className="row">
                <button type="button" className="btn ghost" disabled={cursorIndex <= minIndex} onClick={() => goTo(cursorIndex - 1)}>
                  Прошлый
                </button>
                <select value={cursorMonth} onChange={(event) => goTo(cursorYear * 12 + Number(event.target.value))}>
                  {MONTHS.map((label, index) => (
                    <option key={label} value={index}>
                      {label}
                    </option>
                  ))}
                </select>
                <select value={cursorYear} onChange={(event) => goTo(Number(event.target.value) * 12 + cursorMonth)}>
                  {years.map((year) => (
                    <option key={year} value={year}>
                      {year}
                    </option>
                  ))}
                </select>
                <button type="button" className="btn ghost" disabled={cursorIndex >= maxIndex} onClick={() => goTo(cursorIndex + 1)}>
                  Следующий
                </button>
              </div>
              <p className="small">{phase === "start" ? "Выберите начало периода" : "Выберите конец периода"}</p>
              <div className="days">
                {WEEKDAYS.map((name) => (
                  <span key={name}>{name}</span>
                ))}
                {cells.map((cell) => {
                  const disabled = cell.iso < min;
                  const edge = cell.iso === start || cell.iso === end;
                  const inside = cell.iso > start && cell.iso < end;
                  const className = [edge ? "edge" : "", inside ? "inside" : "", cell.outside ? "outside" : ""].filter(Boolean).join(" ");
                  return (
                    <button key={cell.iso} type="button" disabled={disabled} className={className} onClick={() => pick(cell.iso)}>
                      {cell.day}
                    </button>
                  );
                })}
              </div>
              <p className="small">Первая доступная дата: {formatRu(min)}. Более ранние дни закрыты.</p>
            </div>
          </div>
        )}
      </div>
      {notice && (
        <div className="callout warn">
          <strong>Дата недоступна</strong>
          {notice}
        </div>
      )}
    </div>
  );
}

function buildMonth(year: number, month: number): { iso: string; day: number; outside: boolean }[] {
  const first = new Date(year, month, 1);
  const lead = (first.getDay() + 6) % 7;
  const start = new Date(year, month, 1 - lead);
  const cells = [];
  for (let index = 0; index < 42; index += 1) {
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index);
    cells.push({ iso: toISO(day), day: day.getDate(), outside: day.getMonth() !== month });
  }
  return cells;
}
