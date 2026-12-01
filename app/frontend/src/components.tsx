import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import "echarts-gl";
import { MONTHS, WEEKDAYS, formatRu, monthLabel, parseISO, toISO } from "./format";

export function LineChart({
  categories,
  name,
  values,
  unit,
  zoom = false,
  tall = false,
}: {
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
}) {
  return <Chart kind="line" categories={categories} name={name} values={values} unit={unit} zoom={zoom} tall={tall} />;
}

export function BarChart({
  categories,
  name,
  values,
  unit,
  onSelect,
}: {
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  onSelect?: (index: number) => void;
}) {
  return <Chart kind="bar" categories={categories} name={name} values={values} unit={unit} onSelect={onSelect} />;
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
}: {
  kind: "line" | "bar";
  categories: string[];
  name: string;
  values: number[];
  unit: string;
  zoom?: boolean;
  tall?: boolean;
  onSelect?: (index: number) => void;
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
    const series = {
      name,
      type: kind,
      data: values,
      smooth: kind === "line",
      showSymbol: values.length <= 18,
      itemStyle: { borderRadius: kind === "bar" ? [4, 4, 0, 0] : 0 },
    };
    chart.setOption({
      animationDurationUpdate: 0,
      color: ["#1d4e89"],
      tooltip: { trigger: "axis", valueFormatter: (value: number) => `${formatNumber(value)} ${unit}` },
      legend: { bottom: 0, textStyle: { color: "#5c6570" } },
      dataZoom: zoom
        ? [
            { type: "inside", xAxisIndex: 0, start: 0, end: 100 },
            { type: "slider", xAxisIndex: 0, height: 18, bottom: 28, start: 0, end: 100 },
          ]
        : undefined,
      grid: { left: 56, right: 16, top: 16, bottom: zoom ? 78 : 48 },
      xAxis: { type: "category", name: kind === "bar" ? "Ряд" : "Месяц", data: categories, axisLabel: { color: "#5c6570" } },
      yAxis: { type: "value", name: unit, axisLabel: { color: "#5c6570" }, nameTextStyle: { color: "#5c6570" } },
      series: [series],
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
  }, [categories, kind, name, onSelect, unit, values, zoom]);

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
          <button type="button" onClick={zoomIn}>Приблизить</button>
          <button type="button" onClick={zoomBack}>Назад</button>
          <button type="button" onClick={zoomReset}>Сбросить</button>
        </div>
      )}
      <div className={tall ? "chart chart-tall" : "chart"} ref={node} />
    </div>
  );
}

export function PieChart({ slices }: { slices: { name: string; qty: number }[] }) {
  const node = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!node.current) return;
    const chart = echarts.init(node.current);
    chart.setOption({
      tooltip: {
        trigger: "item",
        formatter: (item: { name?: string; percent?: number; value?: number }) =>
          `${item.name}<br/>${item.percent}%<br/>${formatNumber(Number(item.value || 0))} ед.`,
      },
      legend: { type: "scroll", orient: "vertical", right: 8, top: 24, textStyle: { color: "#1c1e21" } },
      series: [
        {
          type: "pie",
          radius: ["36%", "62%"],
          center: ["38%", "52%"],
          data: slices.map((slice) => ({ name: slice.name, value: slice.qty })),
          label: { show: false },
          labelLine: { show: false },
        },
      ],
    });
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [slices]);
  return <div className="chart chart-pie" ref={node} />;
}

export function CountryBars({
  categories,
  values,
  highlight,
}: {
  categories: string[];
  values: number[];
  highlight: number;
}) {
  const node = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const view = useRef({ distance: 150, alpha: 24, beta: 30 });
  const history = useRef<{ distance: number; alpha: number; beta: number }[]>([]);

  useEffect(() => {
    if (!node.current) return;
    const chart = echarts.init(node.current);
    chartRef.current = chart;
    view.current = { distance: 150, alpha: 24, beta: 30 };
    history.current = [];
    drawCountryBars(chart, categories, values, highlight, view.current);
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, [categories, highlight, values]);

  function remember(next: { distance: number; alpha: number; beta: number }) {
    history.current.push(view.current);
    view.current = next;
    if (chartRef.current) drawCountryBars(chartRef.current, categories, values, highlight, next);
  }

  return (
    <div className="chart-block">
      <div className="chart-tools">
        <button type="button" onClick={() => remember({ ...view.current, distance: Math.max(90, view.current.distance * 0.72) })}>Приблизить</button>
        <button type="button" onClick={() => { const previous = history.current.pop(); if (previous && chartRef.current) { view.current = previous; drawCountryBars(chartRef.current, categories, values, highlight, previous); } }}>Назад</button>
        <button type="button" onClick={() => { history.current = []; view.current = { distance: 150, alpha: 24, beta: 30 }; if (chartRef.current) drawCountryBars(chartRef.current, categories, values, highlight, view.current); }}>Сбросить</button>
      </div>
      <div className="chart chart-tall" ref={node} />
      <p className="small">Колесо приближает объём. Зажатая кнопка мыши поворачивает диаграмму.</p>
    </div>
  );
}

function drawCountryBars(
  chart: echarts.ECharts,
  categories: string[],
  values: number[],
  highlight: number,
  camera: { distance: number; alpha: number; beta: number },
) {
  const option = {
    tooltip: {
      formatter: (item: { value?: number[] }) => {
        const index = Number(item.value?.[0] ?? 0);
        return `${categories[index] || ""}<br/>${formatNumber(Number(item.value?.[2] ?? 0))} тыс. ед.`;
      },
    },
    xAxis3D: { type: "category", name: "Страна", nameGap: 28, data: categories, axisLabel: { interval: 0, margin: 8, color: "#1c1e21" }, nameTextStyle: { color: "#5c6570" } },
    yAxis3D: { type: "value", min: 0, max: 1, name: "", axisLabel: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
    zAxis3D: { type: "value", name: "тыс. ед.", nameTextStyle: { color: "#5c6570" }, axisLabel: { color: "#5c6570" } },
    grid3D: {
      top: 20,
      bottom: 16,
      boxWidth: Math.max(120, categories.length * 36),
      boxHeight: 100,
      boxDepth: 20,
      viewControl: { projection: "perspective", distance: camera.distance, alpha: camera.alpha, beta: camera.beta, minDistance: 70, maxDistance: 400, zoomSensitivity: 1 },
      light: { main: { intensity: 1.2, shadow: true }, ambient: { intensity: 0.55 } },
    },
    series: [
      {
        type: "bar3D",
        shading: "lambert",
        barSize: 16,
        data: values.map((value, index) => ({
          value: [index, 0, value],
          itemStyle: { color: index === highlight ? "#c47b2b" : "#1d4e89" },
        })),
      },
    ],
  };
  chart.setOption(option as echarts.EChartsCoreOption);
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
  for (let year = minDate.getFullYear(); year <= 2028; year += 1) years.push(year);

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
  const maxIndex = 2028 * 12 + 11;
  const [open, setOpen] = useState(false);
  const [phase, setPhase] = useState<"start" | "end">("start");
  const [cursorYear, setCursorYear] = useState(initial.getFullYear());
  const [cursorMonth, setCursorMonth] = useState(initial.getMonth());
  const [notice, setNotice] = useState("");
  const cursorIndex = cursorYear * 12 + cursorMonth;
  const years = [];
  for (let year = minDate.getFullYear(); year <= 2028; year += 1) years.push(year);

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
